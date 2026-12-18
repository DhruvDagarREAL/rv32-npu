import cocotb
from cocotb.triggers import Timer
from compiler.assembler import assemble


@cocotb.test()
async def contract(dut):
    names = "MATMUL_TILE VEC_RELU VEC_ADD_BIAS REQUANT DMA_LOAD DMA_STORE FENCE_ACC ACC_STATUS".split()

    async def check(word, expected):
        dut.instr.value = word
        await Timer(1, unit="ns")
        actual = tuple(int(getattr(dut, port).value) for port in
                       "custom illegal enqueue fence_acc status op rd".split())
        assert actual == expected, hex(word)

    bad = (1, 1, 0, 0, 0, 0, 0)
    for op, name in enumerate(names):
        for rd in range(32):
            word = op << 12 | rd << 7 | 11
            if rd and op != 7:
                await check(word, bad)
                continue
            assert assemble(name + (f" x{rd}" if op == 7 else "")) == [word]
            await check(word, (1, 0, op < 6, op == 6, op == 7, op, rd))
            for bit in range(15, 32):
                await check(word | 1 << bit, bad)
    for opcode in range(128):
        if opcode != 11:
            await check(0xffffff80 | opcode, (0,)*7)
