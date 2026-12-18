"""Production CPU benchmark. Expected bytes are never placed in simulated RAM."""
import csv
import json
from pathlib import Path

import cocotb
import numpy as np

from compiler.mlp_compiler import compile_mlp, example, reference
from sim.machine import Machine, val

REPORTS = Path(__file__).resolve().parents[1]/"reports"


def report(metrics):
    (REPORTS/"benchmark.json").write_text(json.dumps(metrics, indent=2)+"\n")
    with (REPORTS/"benchmark.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=metrics)
        writer.writeheader()
        writer.writerow(metrics)
    text = """# CPU-driven INT8 MLP performance

Batch 8, dense widths 16 → 32 → 16 → 8. Model seed 501, external bus
seed 1025. All three layer tensors matched NumPy byte for byte. Run
`.venv/bin/pytest -s tests/test_phase5.py` to regenerate.

|Metric|Value|
|---|---:|
"""
    for name, value in metrics.items():
        text += f"|{name.replace('_',' ')}|{value:,.6f}|\n" if isinstance(value, float) else f"|{name.replace('_',' ')}|{value:,}|\n"
    text += """
The theoretical ceiling is 64 signed MACs per cycle (one multiply plus
one accumulation counts as one MAC). Actual MACs are registered PE valid
events. Compute utilization divides MACs by 64 × compute cycles including
fill and drain. Program utilization divides by 64 × elapsed cycles from
reset release through EBREAK. Throughput uses that same elapsed interval.
No frequency or wall-clock inference rate is assumed.

Scalar retirements exclude custom instructions. Scalar stalls count extra
request/response waits, FIFO waits and fence waits. Accelerator activity
counts the union of engine busy cycles. Vector operations count committed
lane results. DMA bytes count destination commits, excluding instruction
fetch. DMA waits count missing ready or response valid. Conflict cycles count
any contested bank once per cycle. Wait and activity counters overlap.

Memory accepts requests with seeded 75% probability and responds after
one to four cycles. These results include MMIO, instruction fetch, layer
checkpoints and synchronization. The fixed K=8 wavefront limits compute
utilization. Wider sustained workloads would require a different schedule
or array controller. The partial-tile regression is excluded from this table.
"""
    (REPORTS/"performance.md").write_text(text)


async def execute(d, x, layers, folder):
    spec = compile_mlp(x, layers, folder)
    machine = Machine(d, [])
    program = (folder/"program.bin").read_bytes()
    machine.ram[:len(program)] = program
    traffic = 0
    for name, image in spec["images"].items():
        start, size = image["address"], image["size"]
        traffic += size
        if not name.startswith("output"):
            data = (folder/f"{name}.bin").read_bytes()
            assert len(data) == size
            machine.ram[start:start+size] = data
    await machine.reset()
    idle = macs = peak = active = compute = scalar = 0
    for _ in range(50000):
        active += bool(val(d.engine_busy))
        compute += val(d.computing)
        await machine.cycle()
        count = val(d.mac_valid).bit_count()
        macs += count
        peak = max(peak, count)
        scalar += int(val(d.retired) and val(d.retire_instr) & 127 != 11)
        idle = 0 if d.retired.value or d.finished.value or count else idle+1
        assert idle < 2000, f"deadlock at {val(d.pc):#x}"
        if d.halted.value:
            break
    assert d.halted.value and val(d.cause) == 3 and val(d.pc) == len(program)-8
    assert not d.acc_status.value and not d.internal_fault.value
    assert traffic == val(d.dma_bytes)
    assert (macs, active, compute, scalar) == tuple(val(s) for s in
        (d.mac_count, d.active_cycles, d.compute_cycles, d.scalar_retired))
    for i, expected in enumerate(reference(x, layers)):
        image = spec["images"][f"output{i}"]
        start = image["address"]
        data = machine.ram[start:start+image["size"]]
        m, n = expected.shape
        tiled = np.frombuffer(data, np.int8).reshape((m+7)//8, (n+7)//8, 8, 8)
        actual = tiled.transpose(0, 2, 1, 3).reshape(-1, 8*((n+7)//8))[:m, :n]
        np.testing.assert_array_equal(actual, expected)
        assert actual.tobytes() == (folder/f"expected{i}.bin").read_bytes()
        (folder/f"actual{i}.bin").write_bytes(actual.tobytes())
        d._log.info("Layer %d matched %s", i, actual.shape)
    return peak


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def inference(d):
    x, layers = example()
    peak = await execute(d, x, layers, REPORTS/"mlp")
    metrics = {k: val(getattr(d, k)) for k in (
        "cycles", "instructions", "scalar_retired", "scalar_stalls", "active_cycles",
        "compute_cycles", "mac_count", "dma_bytes", "dma_stalls", "conflict_cycles",
        "bank_stalls", "queue_stalls", "dispatch_stalls", "vector_ops")}
    cycles, macs = metrics["cycles"], metrics["mac_count"]
    assert macs == 8*sum(layer.weights.size for layer in layers)
    assert metrics["vector_ops"] == 8*(32*3 + 16*3 + 8*2)
    metrics.update(theoretical_macs_per_cycle=64, observed_peak_macs_per_cycle=peak,
                   compute_utilization_pct=100*macs/(64*metrics["compute_cycles"]),
                   program_utilization_pct=100*macs/(64*cycles),
                   macs_per_cycle=macs/cycles, samples_per_cycle=8/cycles,
                   cycles_per_sample=cycles/8)
    await execute(d, *example((11, 13, 5), 9), REPORTS/"partial")
    report(metrics)
    d._log.info("Measured %s", metrics)
