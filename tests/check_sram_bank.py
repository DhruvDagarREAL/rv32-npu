import random

import cocotb
from cycles import tick


@cocotb.test()
async def single_port(d):
    rng = random.Random(0xB4A1)
    d.rst_n.value = 0
    d.read_en.value = d.write_en.value = 1
    d.addr.value = d.wdata.value = d.byte_en.value = 0
    await tick(d)
    assert not d.read_valid.value
    d.rst_n.value = 1
    words = {}
    for i in range(512):
        addr = rng.choice([0, 1, 2047, 1024, rng.randrange(2048)])
        data = rng.getrandbits(32)
        en = i % 16 if addr in words else 15
        d.addr.value, d.wdata.value, d.byte_en.value = addr, data, en
        d.read_en.value = int(addr in words)
        await tick(d)
        assert bool(d.read_valid.value) == (addr in words)
        if addr in words:
            assert int(d.rdata.value) == words[addr]
        mask = sum(255 << (8*j) for j in range(4) if en >> j & 1)
        words[addr] = (words.get(addr, 0) & ~mask) | (data & mask)
    d.rst_n.value = 0
    d.byte_en.value = 15
    d.wdata.value = 0
    await tick(d)
    assert not d.read_valid.value
    d.rst_n.value = d.read_en.value = 1
    d.write_en.value = 0
    for addr, value in words.items():
        d.addr.value = addr
        await tick(d)
        assert d.read_valid.value and int(d.rdata.value) == value
