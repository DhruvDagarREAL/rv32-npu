import random

import cocotb
import numpy as np

from sim.machine import Machine, regs, val


@cocotb.test()
async def differential(d):
    rng = random.Random(0x32)
    source = """
    addi zero,zero,99
    lui x4,0x80000
    addi x5,x4,-1
    auipc x6,0xfffff
    addi x7,x0,-2048
    addi x8,x0,2047
    addi x9,x0,31
    srai x10,x4,31
    srli x11,x4,31
    slli x12,x5,31
    sra x13,x4,x9
    add x14,x5,x8
    sub x15,x4,x8
    lui sp,4
    sw x4,-4(sp)
    sb x5,-3(sp)
    sh x7,-2(sp)
    lb x16,-3(sp)
    lbu x17,-3(sp)
    lh x18,-2(sp)
    lhu x19,-2(sp)
    lw x20,-4(sp)
    fence rw,rw
    addi x3,x0,3
    loop: addi x3,x3,-1
    bne x3,x0,loop
    jal ra,subroutine
    jal x0,branches
    subroutine: jalr x21,1(ra)
    branches:
    """
    for i, (branch, x, y) in enumerate([("beq", 4, 4), ("bne", 4, 5), ("blt", 4, 5),
                                       ("bge", 5, 4), ("bltu", 5, 4), ("bgeu", 4, 5)]):
        source += f"{branch} x{x},x{y},ok{i}\necall\nok{i}: addi x0,x0,0\n"
    for op, x, y in [("beq", 4, 5), ("bne", 4, 4), ("blt", 5, 4),
                     ("bge", 4, 5), ("bltu", 4, 5), ("bgeu", 5, 4)]:
        # An untaken branch must ignore a misaligned target.
        source += f"{op} x{x},x{y},2\n"
    for i in range(48):
        op = rng.choice(["sb", "sh", "sw", "lb", "lbu", "lh", "lhu", "lw"])
        width = {"b": 1, "h": 2, "w": 4}[op[1]]
        source += f"{op} x{rng.randrange(4,32)},{rng.randrange(-32,32,width)}(sp)\n"
    for _ in range(12):
        for op in "add sub sll slt sltu xor srl sra or and".split():
            source += f"{op} x{rng.randrange(32)},x{rng.randrange(32)},x{rng.randrange(32)}\n"
        for op in "addi slti sltiu xori ori andi slli srli srai".split():
            imm = rng.randrange(32) if op in ("slli", "srli", "srai") else rng.randint(-2048,2047)
            source += f"{op} x{rng.randrange(32)},x{rng.randrange(32)},{imm}\n"
    m = Machine(d, source+"ebreak")
    await m.run(oracle=True)
    assert m.stalls > 0
    d._log.info("RV32I retirements=%d request stalls=%d", m.retirements, m.stalls)


@cocotb.test()
async def traps(d):
    for program, cause in [
        ([0xffffffff], 2), ([0x02000033], 2), ([0x02001013], 2),
        ([0x800b], 2), ([0x8b], 2), ("dma_load", 2), ("matmul_tile", 2),
        ("ecall", 11), ("ebreak", 3), ("lw x1,2(x0)", 4), ("sh x1,1(x0)", 6),
        ("lh x1,3(x0)", 4), ("sw x0,1(x0)", 6), ("jal x1,2", 0),
        ("jalr x1,2(x0)", 0), ("beq x0,x0,2", 0),
        ("lui x1,0x50000\nlb x2,0(x1)", 5), ("lui x1,0x50000\nsw x2,40(x1)", 7),
        ("lui x1,0x40000\njalr x0,0(x1)", 1),
        ("lui x1,0x50000\naddi x2,x0,1\nsw x2,8(x1)\nvec_relu", 2)
    ]:
        m = Machine(d, program)
        await m.run(cause)
        assert not m.launches and val(d.pc) == (0x40000000 if cause == 1 else 4*m.retirements)
        stop = (val(d.pc), val(d.registers))
        await m.cycle()
        assert d.halted.value and stop == (val(d.pc), val(d.registers))
    for program, addr, cause in [("ebreak", 0, 1), ("lw x1,64(x0)", 64, 5),
                                 ("sw x1,64(x0)", 64, 7)]:
        m = Machine(d, program)
        m.fail.add(addr)
        await m.run(cause)
        assert m.retirements == 0


@cocotb.test()
async def accelerator_program(d):
    # A0, A1, B, bias and padding arrive in one DMA. Reconfigure each
    # queued command before the first transfer can finish.
    m = Machine(d, """
        lui s0,0x50000
        lui s1,0x40000
        lui a0,4
        sw a0,28(s0)
        addi t0,zero,256
        sw t0,36(s0)
        sw t0,8(s0)
        addi t0,zero,128
        sw t0,4(s0)
        addi t0,zero,192
        sw t0,12(s0)
        addi t0,zero,544
        sw t0,16(s0)
        addi t0,zero,7
        sw t0,24(s0)
        dma_load
        matmul_tile
        addi t0,zero,64
        sw t0,0(s0)
        addi t0,zero,1
        sw t0,20(s0)
        matmul_tile
        vec_add_bias
        vec_relu
        acc_status s2
        requant
        sw zero,24(s0)
        lui a1,6
        sw a1,28(s0)
        addi t0,zero,544
        sw t0,32(s0)
        addi t0,zero,64
        sw t0,36(s0)
        dma_store
        fence_acc
        acc_status s3
        lw s4,256(s1)
        lw s5,544(s1)
        ebreak
    """)
    rng = np.random.default_rng(303)
    a, a1, b = rng.integers(-128, 128, (3, 8, 8), dtype=np.int8)
    bias = rng.integers(-1024, 1024, 8, dtype="<i4")
    m.ram[0x4000:0x40e0] = a.tobytes()+a1.tobytes()+b.tobytes()+bias.tobytes()
    golden = np.maximum((a.astype(np.int64)+a1) @ b.astype(np.int64) + bias, 0).astype("<i4")
    quant = np.clip(golden >> 7, -128, 127).astype(np.int8).tobytes()
    await m.run()
    assert m.launches == [1, 2, 2, 4, 4, 4, 1]
    assert m.at_launch == [0]*7  # all pairs depend or share an engine
    assert m.ram[0x6000:0x6040] == quant
    assert regs(d)[18] & 3 == 3 and regs(d)[19] == 0
    assert regs(d)[20] == int(golden[0, 0]) and regs(d)[21] == int.from_bytes(quant[:4], "little")
    assert val(d.queue_stalls) > 0 and val(d.dispatch_stalls) > 0
    assert val(d.dma_bytes) == 320 and not d.acc_status.value
    d._log.info("Tile cycles=%d FIFO stalls=%d dispatch stalls=%d DMA bytes=%d",
                val(d.cycles), val(d.queue_stalls), val(d.dispatch_stalls), val(d.dma_bytes))


@cocotb.test()
async def ownership(d):
    # Write the same C after a DMA load, then read it by DMA before the
    # next update. A disjoint vector and matrix run during another load.
    m = Machine(d, """
        lui s0,0x50000
        lui s1,0x40000
        addi t0,zero,-1
        sw t0,24(s0)
        lw s2,24(s0)
        sw t0,0(s1)
        sb zero,1(s1)
        sh zero,2(s1)
        lw s3,0(s1)
        lui a0,4
        sw a0,28(s0)
        addi t0,zero,1024
        sw t0,36(s0)
        addi t0,zero,256
        sw t0,8(s0)
        addi t0,zero,128
        sw t0,4(s0)
        dma_load
        fence_acc
        lui a1,6
        sw a1,28(s0)
        dma_store
        vec_relu
        fence_acc
        lw s4,256(s1)
        addi t0,zero,1024
        sw t0,32(s0)
        dma_load
        matmul_tile
        addi t0,zero,512
        sw t0,8(s0)
        vec_relu
        addi s5,zero,123
        fence
        acc_status s6
        fence_acc
        lw s7,512(s1)
        lw s8,256(s1)
        ebreak
    """, seed=0x444)
    m.ram[0x4000:0x4400] = bytes([255])*1024
    await m.run()
    assert m.ram[0x6000:0x6400] == bytes([255])*1024
    assert regs(d)[18:22] == [31,255,0,123]
    assert regs(d)[22] & 16 and regs(d)[23:25] == [0,8]
    assert any(s & 28 == 28 for s in m.history)
    assert val(d.conflict_cycles) > 0
    assert m.launches == [1,1,4,1,2,4]
    assert m.at_launch[:4] == [0]*4  # DMA store finishes before C is modified
    assert m.at_launch[4:] == [16,20]
    d._log.info("Three-engine overlap=%d cycles, bank conflicts=%d",
                sum(s & 28 == 28 for s in m.history), val(d.conflict_cycles))


@cocotb.test()
async def recovery(d):
    m = Machine(d, """
        lui s0,0x50000
        lui a0,4
        sw a0,28(s0)
        addi t0,zero,256
        sw t0,36(s0)
        dma_load
        vec_relu
        fence_acc
        acc_status a1
        ebreak
    """)
    await m.reset()
    for _ in range(500):
        await m.cycle()
        if val(d.acc_status) & 16 and val(d.acc_status) >> 6 and m.pending:
            break
    else:
        raise AssertionError("no outstanding DMA and queued work")
    await m.run()
    assert val(d.dma_bytes) == 256 and regs(d)[11] == 0
    # Fail a store response. The fence must retire and expose sticky ERROR.
    m = Machine(d, """
        lui s0,0x50000
        lui s1,0x40000
        sw zero,0(s1)
        lui a0,4
        sw a0,28(s0)
        addi t0,zero,4
        sw t0,36(s0)
        dma_store
        fence_acc
        acc_status a1
        ebreak
    """)
    m.fail.add(0x4000)
    await m.run()
    assert regs(d)[11] == 32 and val(d.dma_bytes) == 0


@cocotb.test()
async def descriptor_limits(d):
    init = "lui s0,0x50000\n"
    for config, op in [
        ("addi t0,zero,-4\nsw t0,32(s0)\naddi t0,zero,8\nsw t0,36(s0)", "dma_store"),
        ("addi t0,zero,-4\nsw t0,28(s0)\naddi t0,zero,8\nsw t0,36(s0)", "dma_load"),
        ("addi t0,zero,-32\nsw t0,16(s0)", "requant"),
        ("addi t0,zero,224\nsw t0,12(s0)", "vec_add_bias"),
        ("addi t0,zero,-224\nsw t0,8(s0)", "vec_relu"),
        ("addi t0,zero,32\nsw t0,4(s0)\naddi t0,zero,256\nsw t0,8(s0)", "matmul_tile")
    ]:
        m = Machine(d, init+config+"\n"+op)
        await m.run(2)
        assert not m.launches and not d.acc_status.value

    # The final legal word and a busy CPU scratchpad access use the
    # same physical bank. The CPU reads a disjoint, initialized word.
    m = Machine(d, init+"""
        lui s1,0x40010
        addi t0,zero,-8
        sw t0,-36(s1)
        addi t0,zero,-4
        sw t0,32(s0)
        addi t0,zero,4
        sw t0,36(s0)
        lui t0,4
        sw t0,28(s0)
        dma_load
        lw t1,-36(s1)
        fence_acc
        lw t2,-4(s1)
        ebreak
    """)
    m.ram[0x4000:0x4004] = bytes.fromhex("78563412")
    await m.run()
    assert regs(d)[6:8] == [0xfffffff8, 0x12345678]


@cocotb.test()
async def prior_work_after_halt(d):
    m = Machine(d, """
        lui s0,0x50000
        lui t0,4
        sw t0,28(s0)
        addi t0,zero,64
        sw t0,36(s0)
        dma_load
        ecall
    """)
    await m.run(11)
    assert val(d.acc_status) & 1
    at_fault = (val(d.pc), val(d.registers))
    for _ in range(500):
        await m.cycle()
        assert d.halted.value and not d.retired.value
        assert at_fault == (val(d.pc), val(d.registers))
        if not d.acc_status.value:
            break
    assert not d.acc_status.value and val(d.dma_bytes) == 64
