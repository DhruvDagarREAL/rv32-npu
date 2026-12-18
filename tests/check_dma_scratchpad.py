import random

import cocotb
from cocotb.triggers import Timer
from cycles import tick


@cocotb.test()
async def round_trip(d):
    rng = random.Random(0xBAA4)
    ram = [rng.getrandbits(32) for _ in range(128)]
    for name in ("rst_n", "start", "store", "claim_valid", "matrix_line", "matrix_req",
                 "relinquish", "mem_ready", "rsp_valid", "rsp_error", "rsp_data",
                 "length", "local_base", "ext_base", "claim_id", "claim_write",
                 "claim_lo", "claim_hi"):
        getattr(d, name).value = 0
    await tick(d)
    d.rst_n.value = 1

    async def reserve(client, base, write):
        d.claim_valid.value = 1
        d.claim_id.value = client
        d.claim_lo.value, d.claim_hi.value = base, base+64
        d.claim_write.value = write
        await Timer(1, unit="ns")
        assert d.claim_ready.value and not d.claim_error.value
        await tick(d)
        d.claim_valid.value = 0

    async def move(store, base, offset, compete=False):
        await reserve(1, base, 1-store)
        d.local_base.value, d.ext_base.value, d.length.value = base, offset, 64
        d.store.value, d.start.value = store, 1
        await tick(d)
        d.start.value = 0
        pending = None
        words = 0
        for _ in range(500):
            d.matrix_req.value = 255 if compete else 0
            d.mem_ready.value = rng.randrange(2)
            d.rsp_valid.value = int(pending is not None and rng.randrange(2))
            d.rsp_data.value = ram[pending] if pending is not None else 0
            await Timer(1, unit="ns")
            assert not int(d.fault.value) and not d.error.value
            if d.mem_valid.value and d.mem_ready.value:
                assert pending is None
                pending = int(d.mem_addr.value)//4
                assert pending == offset//4 + words
                assert int(d.mem_write.value) == store
                if store:
                    assert int(d.mem_strb.value) == 15
                    ram[pending] = int(d.mem_wdata.value)
            if d.rsp_valid.value and d.rsp_ready.value:
                words += 1
                pending = None
            await tick(d)
            for b in range(8):
                if int(d.rvalid.value) >> (16+b) & 1:
                    assert int(d.rdata.value) >> (512+32*b) & 0xffffffff == ram[b]
            if d.done.value:
                break
        assert words == 16 and d.done.value and not d.busy.value and not d.error.value
        d.matrix_req.value = d.rsp_valid.value = 0
        d.relinquish.value = 2
        await tick(d)
        d.relinquish.value = 0

    await move(0, 0, 0)
    await reserve(2, 0, 0)
    await move(0, 64, 64, True)
    await move(1, 64, 256, True)
    await move(1, 0, 320, True)
    assert ram[64:80] == ram[16:32] and ram[80:96] == ram[:16]
    assert int(d.bytes_moved.value) == 256 and int(d.conflict_cycles.value) > 0
    # A DMA without ownership must fail before issuing any system write.
    d.start.value = 1
    await tick(d)
    d.start.value = 0
    await tick(d)
    assert d.done.value and d.error.value and not d.mem_valid.value
