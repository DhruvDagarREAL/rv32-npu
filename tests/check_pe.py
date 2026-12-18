import cocotb
from cycles import tick


@cocotb.test()
async def arithmetic(d):
    expected = 0

    async def step(a, b, av=1, bv=1, en=1, seed=None, clear=0, reset=False):
        nonlocal expected
        d.rst_n.value = int(not reset)
        d.clear.value = clear
        d.preload.value = int(seed is not None)
        d.seed.value = seed or 0
        d.enable.value = en
        d.a_in.value, d.b_in.value = a, b
        d.a_valid.value, d.b_valid.value = av, bv
        await tick(d)
        active = not reset and not clear and seed is None and en and av and bv
        if reset or clear:
            expected = 0
        elif seed is not None:
            expected = seed
        elif active:
            expected += a*b
        assert int(d.acc.value) == expected & 0xffffffff
        assert int(d.mac_valid.value) == active
        assert int(d.east_valid.value) == (av and not reset)
        assert int(d.south_valid.value) == (bv and not reset)
        assert int(d.east.value) == (0 if reset else a & 255)
        assert int(d.south.value) == (0 if reset else b & 255)

    await step(1, 1, reset=True)
    for a in (-128, -1, 0, 1, 127):
        for b in range(-128, 128):
            await step(a, b)
    await step(1, 2, av=0)
    await step(-7, 3, bv=0)
    await step(5, 6, en=0)
    await step(1, 1, seed=2147483647)
    await step(1, 1)
    await step(-1, 1)
    await step(7, 8, clear=1, seed=17)
    await step(-128, -128)
    await step(7, 8, reset=True)
