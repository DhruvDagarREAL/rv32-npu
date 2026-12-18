# RV32I tile accelerator

A bare-metal, multicycle RV32I processor executes a quantized dense network
through eight custom instructions. The RTL CPU fetches the compiled program,
configures DMA, issues asynchronous matrix and vector commands, and fences
before consuming results. The accelerator uses signed INT8 operands and
modular INT32 accumulators.

The reproducible **8 × 16 → 8 × 32 → 8 × 16 → 8 × 8** demonstration
completed in **4,523 simulated cycles**. All 448 output elements across
three layers matched NumPy exactly. This is an inference and hardware
correctness workload with seeded parameters. It makes no model accuracy claim.

## Architecture

```mermaid
flowchart LR
    CPU[RV32I CPU] --> Bus[Round-robin bus]
    Bus <--> RAM[External RAM]
    CPU -->|custom-0 and MMIO| Cmd[Configuration and 4-entry FIFO]
    Cmd --> Score[Scoreboard]
    Score --> DMA[Word DMA]
    Score --> Mat[8 × 8 systolic array]
    Score --> Vec[8 vector lanes]
    DMA <--> Bus
    DMA <--> SP[64 KiB scratchpad / 8 banks]
    Mat <--> SP
    Vec <--> SP
    CPU <--> SP
```

The array contains 64 output-stationary processing elements. Separate adapters
collect partial bank grants for matrix and vector transfers. The scoreboard
dispatches the oldest queued command once the engine and required memory
ranges are available. Disjoint commands can overlap. Software must respect
ownership until synchronization, including external DMA targets.

### Custom ISA

All instructions use opcode `0x0b`. Configuration lives at `0x50000000`.
Commands capture a snapshot on acceptance. Only ACC_STATUS uses rd.

|funct3|Instruction|Effect|
|---|---|---|
|000|MATMUL_TILE|Compute 8 × 8 × 8, optionally accumulating prior C|
|001|VEC_RELU|Clamp negative INT32 values to zero|
|010|VEC_ADD_BIAS|Add one signed bias per column|
|011|REQUANT|Arithmetic right shift, saturate and pack INT8|
|100|DMA_LOAD|Copy RAM to scratchpad|
|101|DMA_STORE|Copy scratchpad to RAM|
|110|FENCE_ACC|Wait for the queue and engines to drain|
|111|ACC_STATUS rd|Sample occupancy, activity and error flags|

See [ISA](docs/ISA.md), [architecture](docs/ARCHITECTURE.md) and
[memory protocols](docs/MEMORY.md) for encodings, timing and reset rules.

## Build and reproduce

Use Linux or WSL2 with Python 3.12, a C++ toolchain, make, Verilator,
Yosys with ABC, and GTKWave with vcd2fst on PATH. Tested with Verilator
5.055 devel and Yosys 0.72+30. For a fresh Python environment run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install numpy==2.5.5 pytest==9.2.0 cocotb==2.1.0
```

From the repository root, run the full lint, synthesis and simulation flow

```bash
./scripts/validate.sh
```

Individual steps can also be run independently

```bash
.venv/bin/python -m compiler.mlp_compiler
.venv/bin/pytest -s tests/test_phase5.py
./scripts/synthesize.sh
.venv/bin/pytest -s
gtkwave reports/mlp.fst
```

The end-to-end test recompiles both networks. If vcd2fst is unavailable,
open `reports/mlp.vcd` instead. The trace includes the benchmark followed
by a reset and the partial-tile test. Inspect pc, retired, launch,
engine_busy, mac_valid, dma_bytes, queue_stalls and halted.

## Compiler and images

[mlp_compiler.py](compiler/mlp_compiler.py) accepts an INT8 batch matrix
and a sequence of Dense layers with K × N INT8 weights, N INT32 biases,
a shift in 0..31 and optional ReLU. The example uses seed 501, shift 5
after each layer and ReLU on the two hidden layers. It emits an unrolled
assembly schedule and uses the project's [assembler](compiler/assembler.py).

The [manifest](reports/mlp/manifest.json) records byte addresses and sizes.
The demo reserves 16 KiB at RAM address zero for code and allocates tensors
from 0x4000 in a 64 KiB simulation RAM. Scratchpad offsets 0..255 hold one
reusable C tile. A linear allocator places the remaining tensors on 32-byte
boundaries. This model uses 2,208 bytes including C. The compiler rejects
images beyond those limits.

Inputs and weights are zero-padded and stored by tile row, tile column,
then row-major byte within each 8 × 8 tile. Biases are padded little-endian
INT32 vectors. For each output tile, the first K slice clears C and the
remaining slices accumulate. Bias, optional ReLU and requantization run
after the final slice. Each layer issues a DMA store, fences and checks
status. The next layer reuses the resident activation. Padding outside
the logical batch is discarded when unpacking. Normal completion uses
EBREAK and the error path uses ECALL.

* [Assembly listing](reports/mlp/program.s), [machine code](reports/mlp/program.bin)
  and [word hex](reports/mlp/program.hex)
* [Tensor images](reports/mlp/) including input, weights and biases
* [Final expected bytes](reports/mlp/expected2.bin) and
  [observed bytes](reports/mlp/actual2.bin) in logical row-major order

## Verification and measurements

The full Phase 5 regression passed [82 pytest cases](reports/pytest.log).

The [cocotb test](sim/test_end_to_end.py) only drives reset, clock and
external memory. It loads program and source images, keeps expected data
outside RAM, and compares every logical layer output with an untiled NumPy
reference. It checks halt cause, status, committed DMA traffic and counter
consistency. An inactivity watchdog, cycle limit and simulation timeout guard
against deadlock. A second run uses batch 9 and widths 11 → 13 → 5 to
exercise partial M, N and K dimensions. Earlier tests cover scalar
differential execution, arithmetic boundaries, stalls, ownership and reset.

|Benchmark metric|Measured|
|---|---:|
|Retired instructions / scalar subset|263 / 209|
|Scalar stall cycles / FIFO stall cycles|3,541 / 1,677|
|Any engine busy / array compute cycles|4,270 / 396|
|MACs / vector lane operations|9,216 / 1,280|
|DMA bytes / DMA wait cycles|1,952 / 1,251|
|Bank conflict cycles|12|
|Observed peak / theoretical capacity in MACs per cycle|48 / 64|
|Compute / whole-program utilization|36.36% / 3.18%|
|Whole-program MACs per cycle|2.038|
|Amortized cycles per sample|565.375|

Each tile spends 22 compute cycles on 512 MACs. The benchmark uses
18 tiles. Dividing 9,216 by 64 times 396 counts wavefront overhead.
Replacing 396 with 4,523 includes staging, traffic and CPU execution.
Only 8.76% of program cycles are array compute cycles. Stall counters
overlap, so summing them would double-count waits. See [performance](reports/performance.md),
[JSON](reports/benchmark.json) and [CSV](reports/benchmark.csv).

### Generic Yosys synthesis

|Hierarchy|Generic cells|One-bit flip-flops|Inferred SRAMs|
|---|---:|---:|---:|
|CPU|10,162|1,227|0|
|Systolic array|73,370|4,803|0|
|SoC retaining memories|138,240|8,943|8|
|SoC expanded to generic registers and logic|1,265,538|533,487|0|

The [synthesis report](reports/synthesis.md) explains both flows. These
structural counts give no physical area, timing, power or fabrication result.

## Repository

|Path|Contents|
|---|---|
|rtl/|Synthesizable SystemVerilog-2012 and ai_soc_top|
|compiler/|Assembler and dense-network lowering|
|sim/|RAM model, RV32I oracle and neural network test|
|tests/|pytest runners and component verification|
|scripts/|Validation, synthesis and report generation|
|docs/|Contracts, [build status](docs/BUILD_STATUS.md) and waveform notes|
|reports/|Measured logs, images, benchmarks and traces|

## Limitations and roadmap

The core has no privileged execution, interrupts, virtual memory or caches.
External RAM supports one outstanding word. The compiler targets small static
dense networks with per-layer shifts and a fixed scratchpad budget. No
formal compliance or target timing closure has been performed.

1. **FPGA** — choose a board, map the eight banks to block RAM, verify byte
   enables and read-before-write timing, constrain clocks and test the RAM
   bridge with the same images. Compare hardware counters to simulation.
2. **ASIC** — select a process and SRAM macros, validate wrapper semantics,
   add scan and memory test, then perform constrained synthesis, floorplanning,
   placement, clock distribution, routing, timing and physical signoff.
