from collections import deque

import cocotb
from cycles import tick


@cocotb.test()
async def slots(d):
    for length in (3, 23):
        d.rst_n.value = 0
        d.in_valid.value = 1
        d.in_data.value = 255
        await tick(d)
        assert int(d.out_valid.value) == 0
        d.rst_n.value = 1
        slots = deque([(0, 0)] * 3)
        for t in range(length):
            sample = (int(t % 5 not in (1, 2)), 151+t)
            d.in_valid.value, d.in_data.value = sample
            slots.append(sample)
            await tick(d)
            assert (int(d.out_valid.value), int(d.out_data.value)) == slots.popleft()
