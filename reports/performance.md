# CPU-driven INT8 MLP performance

Batch 8, dense widths 16 → 32 → 16 → 8. Model seed 501, external bus
seed 1025. All three layer tensors matched NumPy byte for byte. Run
`.venv/bin/pytest -s tests/test_phase5.py` to regenerate.

|Metric|Value|
|---|---:|
|cycles|4,523|
|instructions|263|
|scalar retired|209|
|scalar stalls|3,541|
|active cycles|4,270|
|compute cycles|396|
|mac count|9,216|
|dma bytes|1,952|
|dma stalls|1,251|
|conflict cycles|12|
|bank stalls|796|
|queue stalls|1,677|
|dispatch stalls|3,463|
|vector ops|1,280|
|theoretical macs per cycle|64|
|observed peak macs per cycle|48|
|compute utilization pct|36.363636|
|program utilization pct|3.183728|
|macs per cycle|2.037586|
|samples per cycle|0.001769|
|cycles per sample|565.375000|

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
