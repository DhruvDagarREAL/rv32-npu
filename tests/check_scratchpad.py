import random

import cocotb
from cocotb.triggers import Timer
from cycles import tick


def pack(fields, width):
    return sum(v << (width*i) for i, v in enumerate(fields))


@cocotb.test()
async def arbitration(d):
    rng = random.Random(0x5A4)
    memory = bytearray(65536)
    turns = [0]*8
    conflicts = stalls = 0

    async def reset():
        nonlocal conflicts, stalls
        for name in ("claim_valid", "claim_lo", "claim_hi", "claim_write", "claim_id",
                     "relinquish", "req", "line_addr", "wr", "byte_en", "wdata", "rst_n"):
            getattr(d, name).value = 0
        await tick(d)
        assert not any(int(s.value) for s in (d.owned, d.rvalid, d.grant, d.conflict_cycles,
                                               d.stall_cycles))
        turns[:] = [0]*8
        conflicts = stalls = 0
        d.rst_n.value = 1

    async def claim(client, spans, outcome="ok"):
        nonlocal stalls
        d.claim_id.value = client
        d.claim_lo.value = pack([a for a, _, _ in spans], 17)
        d.claim_hi.value = pack([b for _, b, _ in spans], 17)
        d.claim_write.value = pack([w for _, _, w in spans], 1)
        d.claim_valid.value = 1
        await Timer(1, unit="ns")
        assert bool(d.claim_ready.value) == (outcome != "blocked")
        assert bool(d.claim_error.value) == (outcome == "bad")
        await tick(d)
        d.claim_valid.value = 0
        stalls += int(outcome == "blocked")
        assert int(d.stall_cycles.value) == stalls
        assert bool(int(d.owned.value) & (1 << client)) == (outcome == "ok")

    async def release(mask):
        d.relinquish.value = mask
        await tick(d)
        d.relinquish.value = 0
        assert not (int(d.owned.value) & mask)

    async def access(bases, requests, writes=0, enables=(1 << 128)-1, faults=0, payload=None):
        nonlocal conflicts, stalls
        data = rng.getrandbits(1024) if payload is None else payload
        d.line_addr.value = pack(bases, 17)
        d.req.value, d.wr.value = requests, writes
        d.wdata.value, d.byte_en.value = data, enables
        await Timer(1, unit="ns")
        assert int(d.fault.value) == faults
        grants = valid = result = collision = 0
        for b in range(8):
            order = [(turns[b]+i) % 4 for i in range(4)]
            pending = [c for c in order if requests >> (8*c+b) & 1 and not faults >> c & 1]
            if not pending:
                continue
            if len(pending) > 1:
                collision |= 1 << b
            c = pending[0]
            turns[b] = (c+1) % 4
            lane = c*8+b
            grants |= 1 << lane
            addr = bases[c]+4*b
            if writes >> c & 1:
                for j in range(4):
                    if enables >> (4*lane+j) & 1:
                        memory[addr+j] = data >> (32*lane+8*j) & 255
            else:
                valid |= 1 << lane
                result |= int.from_bytes(memory[addr:addr+4], "little") << (32*lane)
        assert int(d.grant.value) == grants
        assert int(d.conflict.value) == collision
        await tick(d)
        assert int(d.rvalid.value) == valid
        assert int(d.rdata.value) == result
        conflicts += int(bool(collision))
        stalls += int(bool(collision))
        assert int(d.conflict_cycles.value) == conflicts
        assert int(d.stall_cycles.value) == stalls
        d.req.value = 0
        return grants

    await reset()
    for spans in ([], [(4, 4, 1)], [(0, 65540, 0)], [(2, 8, 0)],
                  [(0, 64, 0), (32, 96, 1)]):
        await claim(0, spans, "bad")
    await access([0], 1, 1, faults=1)
    await claim(0, [(0, 65536, 1)])
    for base in (2, 4, 65536):
        await access([base], 255, 1, faults=1)
    for base in range(0, 65536, 32):
        await access([base], 255, 1)
    await release(1)

    # Matrix owns A/B for reads and C for updates. DMA fills the other pair.
    for active in (0, 64, 0):
        other = 64-active
        await claim(2, [(active, active+64, 0), (128+active, 192+active, 0),
                        (256, 512, 1)])
        await claim(1, [(active, active+64, 1)], "blocked")
        await claim(3, [(256, 288, 0)], "blocked")
        await claim(3, [(256, 512, 1)], "blocked")
        await claim(0, [(active, active+64, 0)])
        await access([active], 255, 1, faults=1)
        await claim(1, [(other, other+64, 1), (128+other, 192+other, 1)])
        for pos in (0, 32, 128, 160):
            payload = rng.getrandbits(1024)
            pending = 0xffff00
            while pending:
                pending &= ~await access([0, other+pos, active+pos], pending, 2, payload=payload)
        await release(7)
    # Each owner has a private 16 KiB span. Stress all four contenders.
    for c in range(4):
        await claim(c, [(16384*c, 16384*(c+1), 1)])
    bases = [16384*c for c in range(4)]
    assert await access(bases, 0xc0300c03) == 0xc0300c03
    pending = 0xffffffff
    for _ in range(4):
        pending &= ~await access(bases, pending)
    assert pending == 0
    for _ in range(180):
        bases = [16384*c + 32*rng.randrange(512) for c in range(4)]
        await access(bases, rng.getrandbits(32), rng.randrange(16), rng.getrandbits(128))
    await release(15)
    await claim(1, [(65532, 65536, 1)])
    await access([0, 65504], 0xc000, 2, faults=2)
    await access([0, 65504], 0x8000)
    d._log.info("Conflict cycles=%d total stall cycles=%d", conflicts, stalls)
    await reset()
    await claim(0, [(0, 65536, 0)])
    for base in range(0, 65536, 32):
        await access([base], 255)
