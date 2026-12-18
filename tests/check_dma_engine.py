import random

import cocotb
from cycles import tick


@cocotb.test()
async def transfers(d):
    rng = random.Random(0xD4A)
    ram = bytearray(rng.randbytes(8192))
    local = bytearray(rng.randbytes(65536))
    moved = stalls = 0

    async def reset():
        nonlocal moved, stalls
        for pin in ("start", "store", "ext_base", "local_base", "length", "mem_ready",
                    "rsp_valid", "rsp_error", "rsp_data", "sp_ready", "sp_error",
                    "sp_rvalid", "sp_rdata", "rst_n"):
            getattr(d, pin).value = 0
        await tick(d)
        moved = stalls = 0
        assert not any(int(s.value) for s in (d.busy, d.done, d.error, d.mem_valid,
                                               d.sp_valid, d.stall_cycles, d.bytes_moved))
        d.rst_n.value = 1

    async def start(store, ext, addr, size):
        d.store.value, d.ext_base.value = store, ext
        d.local_base.value, d.length.value = addr, size
        d.start.value = 1
        await tick(d)
        d.start.value = d.length.value = d.local_base.value = d.ext_base.value = 0
        d.store.value = 1-store

    async def transfer(store, ext, addr, size, fail=None):
        nonlocal moved, stalls
        await start(store, ext, addr, size)
        target, source = (ram, local) if store else (local, ram)
        dst, src = (ext, addr) if store else (addr, ext)
        expected = target.copy()
        count = size if fail is None else 4
        expected[dst:dst+count] = source[src:src+count]
        for offset in range(0, size, 4):
            e, p = ext+offset, addr+offset
            word = int.from_bytes(source[src+offset:src+offset+4], "little")
            for stage in (("sp", "read", "ext", "rsp") if store else ("ext", "rsp", "sp")):
                ack = {"sp": d.sp_ready, "read": d.sp_rvalid,
                       "ext": d.mem_ready, "rsp": d.rsp_valid}[stage]
                bad = offset == 4 and stage == fail
                for wait in range(rng.randrange(5), -1, -1):
                    assert d.busy.value and not d.done.value
                    assert bool(d.mem_valid.value) == (stage == "ext")
                    assert bool(d.sp_valid.value) == (stage == "sp")
                    assert bool(d.rsp_ready.value) == (stage == "rsp")
                    if stage == "ext":
                        assert int(d.mem_addr.value) == e
                        assert int(d.mem_write.value) == store
                        assert int(d.mem_strb.value) == (15 if store else 0)
                        if store:
                            assert int(d.mem_wdata.value) == word
                    if stage == "sp":
                        assert int(d.sp_addr.value) == p
                        assert int(d.sp_write.value) == 1-store
                        if not store:
                            assert int(d.sp_wdata.value) == word
                    ack.value = int(wait == 0)
                    d.rsp_data.value = d.sp_rdata.value = word if wait == 0 else 0
                    d.rsp_error.value = int(bad and stage == "rsp")
                    d.sp_error.value = int(bad and stage == "sp")
                    await tick(d)
                    stalls += int(wait != 0)
                    assert int(d.stall_cycles.value) == stalls
                ack.value = d.sp_error.value = d.rsp_error.value = 0
                if bad:
                    break
            if bad:
                break
            data = int((d.mem_wdata if store else d.sp_wdata).value)
            target[dst+offset:dst+offset+4] = data.to_bytes(4, "little")
            moved += 4
        assert target == expected
        assert d.done.value and not d.busy.value and bool(d.error.value) == (fail is not None)
        assert int(d.bytes_moved.value) == moved

    await reset()
    for store in (0, 1):
        for ext, addr, size in [(0, 0, 0), (1, 0, 4), (0, 2, 4), (0, 0, 6),
                                (0, 65532, 8), (0, 0, 65540), (0, 0xfffffffc, 8),
                                (0xfffffffc, 0, 8), (0xffffffc, 0, 8)]:
            await start(store, ext, addr, size)
            assert d.done.value and d.error.value and not d.busy.value
            assert not d.mem_valid.value and not d.sp_valid.value
            await reset()
        for fail in ("sp", "rsp"):
            await transfer(store, 128, 512, 12, fail)
            await tick(d)
            assert d.error.value and not d.done.value
            await reset()
    await start(0, 0x0ffffffc, 65532, 4)
    assert d.mem_valid.value
    d.mem_ready.value = 1
    await tick(d)
    assert d.rsp_ready.value
    await reset()
    await start(1, 0, 0, 65536)
    assert d.sp_valid.value
    await reset()
    await transfer(0, 0, 65532, 4)
    for i in range(20):
        size = 4*rng.randint(1, 32)
        base = rng.randrange(0, 65536-size, 4)
        await transfer(0, i*128, base, size)
        await transfer(1, 4096+i*128, base, size)
    d._log.info("DMA bytes=%d stalled cycles=%d", moved, stalls)
