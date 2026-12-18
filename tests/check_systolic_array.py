import os

import cocotb
import numpy as np

from cycles import tick


def packed(array):
    return int.from_bytes(array.tobytes(), "little")


def lines(array):
    data = array.tobytes()
    return [int.from_bytes(data[i:i+32], "little") for i in range(0, len(data), 32)]


@cocotb.test()
async def tiles(d):
    m, n, k = (int(os.getenv(name, "8")) for name in ("ROWS", "COLS", "K"))
    rng = np.random.default_rng(0x5A17)
    d.start.value = d.accumulate.value = d.line_valid.value = 0
    d.line_data.value = d.inject_enable.value = d.result_ready.value = 0

    async def reset():
        d.rst_n.value = 0
        await tick(d)
        for sig in (d.busy, d.done, d.line_ready, d.computing, d.result_valid,
                    d.mac_valid, d.east_valid, d.south_valid):
            assert int(sig.value) == 0
        d.rst_n.value = 1

    async def run(a, b, c=None, bubbles=(), stalls=False, abort=False):
        d.start.value = 1
        d.accumulate.value = int(c is not None)
        await tick(d)
        d.start.value = 0
        d.accumulate.value = int(c is None)  # acceptance snapshots mode
        assert d.busy.value and not d.done.value
        cycles = 0

        async def advance():
            nonlocal cycles
            assert d.busy.value and not d.done.value
            await tick(d)
            cycles += 1

        stream = lines(a) + lines(b)
        if c is not None:
            stream.extend(packed(row) for row in c)
        for pos, data in enumerate(stream):
            assert d.line_ready.value and not d.result_valid.value
            if stalls and pos % 2 == 0:
                d.line_data.value = (1 << 256)-1
                d.line_valid.value = 0
                await advance()
                assert d.line_ready.value
            d.line_data.value = data
            d.line_valid.value = 1
            await advance()
        d.line_valid.value = 0
        if c is None:
            assert not d.line_ready.value and not d.computing.value
            await advance()

        launches = []
        counts = []
        for t in range(k + len(bubbles) + m + n - 2):
            assert d.computing.value and not d.result_valid.value and not d.line_ready.value
            fire = t not in bubbles and len(launches) < k
            if fire:
                launches.append(t)
            d.inject_enable.value = int(fire)
            d.start.value = int(t == 1)  # must ignore while busy
            await advance()
            d.start.value = 0
            expected = sum(1 << (i*n+j) for i in range(m) for j in range(n)
                           if t-i-j in launches)
            actual = int(d.mac_valid.value)
            assert actual == expected, (t, hex(actual), hex(expected))
            counts.append(actual.bit_count())
            for size, distance, valid, data, matrix in (
                (m, n-1, d.east_valid, d.east, a),
                (n, m-1, d.south_valid, d.south, b.T),
            ):
                for lane in range(size):
                    source = t - distance - lane
                    assert (int(valid.value) >> lane) & 1 == (source in launches)
                    if source in launches:
                        byte = int(matrix[lane, launches.index(source)]) & 255
                        assert (int(data.value) >> (8*lane)) & 255 == byte
            if abort and t == 3:
                await reset()
                return
        assert sum(counts) == m*n*k
        assert not d.computing.value
        first = cycles
        # INT64 keeps the reference exact. Conversion to INT32 wraps modulo 2^32.
        ref = a.astype(np.int64) @ b.astype(np.int64)
        if c is not None:
            ref += c.astype(np.int64)
        ref = ref.astype("<i4")
        observed = []
        for i in range(m):
            assert d.result_valid.value and not d.line_ready.value
            data = int(d.result_data.value)
            if stalls:
                d.result_ready.value = 0
                await advance()
                assert d.result_valid.value and int(d.result_data.value) == data
            observed.append(np.frombuffer(data.to_bytes(n*4, "little"), dtype="<i4"))
            d.result_ready.value = 1
            await advance()
            assert not d.mac_valid.value
        d.result_ready.value = 0
        assert d.done.value and not d.busy.value and not d.result_valid.value
        np.testing.assert_array_equal(np.stack(observed), ref)
        overhead = (len(stream)+1)//2 + m if stalls else 0
        assert cycles == len(stream) + int(c is None) + len(counts) + m + overhead
        d._log.info("ACC=%d first=%d done=%d compute=%d MACs=%d peak=%d utilization=%.3f%%",
                    c is not None, first, cycles, len(counts), sum(counts), max(counts),
                    100*sum(counts)/(m*n*len(counts)))
        return np.stack(observed)

    await reset()
    a = np.full((m, k), -128, dtype=np.int8)
    b = np.full((k, n), 127, dtype=np.int8)
    await run(a, b, abort=True)
    await run(np.zeros_like(a), np.zeros_like(b))
    await run(a, np.eye(k, n, dtype=np.int8))
    await run(np.eye(m, k, dtype=np.int8), b)
    await run(a, b, np.full((m, n), -(1 << 31), dtype="<i4"))
    await run(a, np.full_like(b, -128), np.full((m, n), (1 << 31)-1, dtype="<i4"))
    previous = None
    for trial in range(16):
        a = rng.integers(-128, 128, (m, k), dtype=np.int8)
        b = rng.integers(-128, 128, (k, n), dtype=np.int8)
        previous = await run(a, b, previous if trial % 4 else None,
                             bubbles=(0, 2, 3, 6) if trial % 3 == 1 else (),
                             stalls=trial % 5 == 2)
    await tick(d)
    assert not d.done.value and not d.busy.value
