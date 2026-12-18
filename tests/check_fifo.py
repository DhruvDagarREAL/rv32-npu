from collections import deque
import random

import cocotb
from cycles import tick


@cocotb.test()
async def ordered_snapshots(d):
    rng = random.Random(0xF1F0)
    queue = deque()
    for cycle in range(1024):
        reset = cycle % 127 == 0
        push = rng.randrange(2)
        pop = rng.randrange(2)
        payload = rng.getrandbits(154)
        d.rst_n.value = int(not reset)
        d.push.value, d.pop.value, d.payload.value = push, pop, payload
        if reset:
            queue.clear()
        else:
            space = len(queue) < 4
            if queue and pop:
                queue.popleft()
            if space and push:
                queue.append(payload)
        await tick(d)
        assert int(d.count.value) == len(queue)
        if queue:
            assert int(d.head.value) == queue[0]
