"""Test the production SoC solely through reset and its external memory port."""
import random

from cocotb.triggers import Timer

from compiler.assembler import assemble
from sim.rv32i import RV32I


def val(signal):
    return int(signal.value)


def regs(d):
    packed = val(d.registers)
    return [(packed >> (32*i)) & 0xffffffff for i in range(32)]


class Machine:
    def __init__(self, d, source, seed=0x401):
        self.d = d
        self.rng = random.Random(seed)
        self.ram = bytearray(65536)
        words = assemble(source) if isinstance(source, str) else source
        self.ram[:len(words)*4] = b"".join(w.to_bytes(4, "little") for w in words)
        self.fail = set()

    async def reset(self):
        d = self.d
        self.pending = self.held = None
        self.retirements = self.stalls = 0
        self.history = []
        self.launches = []
        self.at_launch = []
        d.rst_n.value = d.clk.value = 0
        d.mem_ready.value = d.rsp_valid.value = d.rsp_data.value = d.rsp_error.value = 0
        await Timer(5, unit="ns")
        d.clk.value = 1
        await Timer(5, unit="ns")
        for signal in (d.pc, d.registers, d.halted, d.retired, d.acc_status, d.owned,
                       d.engine_busy, d.internal_fault, d.cycles, d.instructions):
            assert val(signal) == 0
        d.rst_n.value = 1

    async def cycle(self):
        d = self.d
        d.clk.value = 0
        ready = self.rng.randrange(4) != 0
        d.mem_ready.value = int(ready)
        respond = self.pending is not None and self.delay == 0
        d.rsp_valid.value = int(respond)
        d.rsp_error.value = int(respond and self.pending[0] in self.fail)
        if respond:
            addr, write, data, mask = self.pending
            d.rsp_data.value = int.from_bytes(self.ram[addr:addr+4], "little")
        await Timer(5, unit="ns")
        assert not d.internal_fault.value
        if self.held is not None:
            assert d.mem_valid.value
        if d.mem_valid.value:
            assert self.pending is None
            request = tuple(val(x) for x in (d.mem_addr, d.mem_write, d.mem_wdata, d.mem_strb))
            assert self.held is None or self.held == request
            assert request[0] % 4 == 0 and request[0] < len(self.ram)
            assert bool(request[3]) == bool(request[1])
            if ready:
                self.pending = request
                self.held = None
                self.delay = self.rng.randrange(4)
            else:
                self.held = request
                self.stalls += 1
        elif self.pending is not None:
            if not respond:
                self.delay -= 1
            elif d.rsp_ready.value:
                if write and addr not in self.fail:
                    for i in range(4):
                        if (mask >> i) & 1:
                            self.ram[addr+i] = (data >> (8*i)) & 255
                self.pending = None
        if d.launch.value:
            self.launches.append(val(d.launch))
            self.at_launch.append(val(d.acc_status) & 28)
        status = val(d.acc_status)
        self.history.append(status)
        d.clk.value = 1
        await Timer(5, unit="ns")
        if d.retired.value:
            self.retirements += 1
            if val(d.retire_instr) == 0x600b:
                assert status & 1 == 0 and not d.owned.value
            if val(d.retire_instr) & 0xfffff07f == 0x700b:
                rd = val(d.retire_instr) >> 7 & 31
                if rd:
                    assert regs(d)[rd] == status
        assert val(d.instructions) == self.retirements
        assert val(d.registers) & 0xffffffff == 0

    async def run(self, cause=3, oracle=False, limit=12000):
        await self.reset()
        d = self.d
        if oracle:
            ref = RV32I(self.ram)
        for _ in range(limit):
            await self.cycle()
            if oracle and d.retired.value:
                assert ref.step() == (val(d.retire_pc), val(d.retire_instr))
                assert val(d.pc) == ref.pc
                assert regs(d) == ref.regs, hex(val(d.retire_pc))
                assert self.ram == ref.ram
            if d.halted.value:
                assert val(d.cause) == cause, (val(d.cause), hex(val(d.pc)))
                assert val(d.instructions) == self.retirements
                if oracle:
                    assert val(d.pc) == ref.pc
                return
        raise AssertionError(f"timeout pc={val(d.pc):x} status={val(d.acc_status):x}")
