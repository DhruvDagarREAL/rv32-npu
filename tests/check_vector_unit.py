import cocotb
import numpy as np
from cycles import tick


def pack(row):
    return int.from_bytes(row.tobytes(), "little")


@cocotb.test()
async def vector(d):
    rng = np.random.default_rng(0xB1A5)
    d.rst_n.value = d.start.value = d.in_valid.value = d.out_ready.value = 0
    d.in_data.value = d.op.value = d.shift.value = 0
    await tick(d)
    d.rst_n.value = 1

    async def begin(op, shift):
        d.op.value, d.shift.value = op, shift
        d.start.value = 1
        await tick(d)
        d.op.value = d.shift.value = d.start.value = 0

    async def send(row):
        for _ in range(int(rng.integers(0, 3))):
            await tick(d)
            assert d.in_ready.value and not d.out_valid.value
        d.in_valid.value = 1
        d.in_data.value = pack(row)
        assert d.in_ready.value
        await tick(d)
        d.in_valid.value = d.in_data.value = 0

    await begin(0, 0)
    assert d.error.value and d.done.value and not d.busy.value
    await begin(1, 0)
    await send(np.ones(8, dtype="<i4"))
    d.rst_n.value = 0
    await tick(d)
    assert not d.out_valid.value and not d.busy.value and not d.done.value
    d.rst_n.value = 1
    for op, shift in [(1, 0), (2, 0)] + [(3, s) for s in range(32)]:
        x = rng.integers(-2**31, 2**31, (8, 8), dtype="<i4")
        x[0] = [-2**31, 2**31-1, -129, -128, -1, 0, 127, 128]
        x[1] = [-257, -256, -255, -3, 1, 254, 255, 256]
        await begin(op, shift)
        if op == 2:
            bias = np.array([-1, 1, 129, -7, 2**31-1, -2**31, 0, -128], dtype="<i4")
            await send(bias)
            assert not d.out_valid.value
            expected = (x.astype(np.int64) + bias.astype(np.int64)).astype("<i4")
        elif op == 1:
            expected = np.maximum(x, np.int32(0))
        else:
            expected = np.clip(x.astype(np.int64) >> shift, -128, 127).astype(np.int8)
        for i in range(8):
            await send(x[i])
            for wait in range(int(rng.integers(1, 5)), 0, -1):
                assert d.out_valid.value and not d.in_ready.value and d.busy.value
                assert int(d.out_data.value) == pack(expected[i])
                assert int(d.out_keep.value) == (255 if op == 3 else 0xffffffff)
                d.out_ready.value = int(wait == 1)
                await tick(d)
            d.out_ready.value = 0
            assert not d.out_valid.value and not d.error.value
            assert bool(d.done.value) == (i == 7)
        assert not d.busy.value
