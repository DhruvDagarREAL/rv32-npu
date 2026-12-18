# Phase 5 build status

Validated 2026-12-18 UTC using Verilator 5.055 devel, Yosys 0.72+30,
pytest 9.2.0, cocotb 2.1.0 and NumPy 2.5.5. Run `scripts/validate.sh`
from the project root to regenerate the reports and waveform.

## Validation

* [Verilator lint](../reports/lint.log) uses `--lint-only -Wall` with
  explicit tops for all 17 production modules, including ai_soc_top. No warnings.
* [Yosys synthesis](../reports/yosys.log) uses native read_verilog -sv,
  hierarchy -check, synthesis, ABC mapping, check -assert and stat per top.
  Memory-bearing tops retain inferred SRAMs through memory -nomap and
  technology mapping of the surrounding logic. The SoC retains eight
  memory instances, 64 PEs and two independent stream ports.
* [Full generic SoC synthesis](../reports/soc_full.log) also runs
  `synth -top ai_soc_top -noabc` including memory_map, followed by
  `check -assert` and `stat`. It reports 1,265,538 generic cells and zero
  problems. The generic expansion includes the SRAM storage as logic.
  Neither synthesis flow estimates physical area, clock frequency or power.
* The [synthesis table](../reports/synthesis.md) includes CPU-only and
  array-only results, FF counts and memory resources for both SoC flows.
  The SRAM-preserving SoC contains 138,240 cells including 8,943 flip-flops
  and eight 2048 × 32 SRAMs.

* [Full regression](../reports/pytest.log) passed all 82 tests in 125.80s, including both CPU-driven MLP programs.

## Phase 5 verification

The [compiler](../compiler/mlp_compiler.py) emitted 1,060 bytes of code and
a deterministic [tensor memory map](../reports/mlp/manifest.json). The
[cocotb test](../sim/test_end_to_end.py) runs the CPU against the same
[external memory model](../sim/machine.py) as the scalar regression. NumPy
provides the oracle only. Both benchmark and partial-tile programs check
ACC_STATUS after every layer and terminate with EBREAK on success.

|Workload|Verified logical outputs|
|---|---|
|Batch 8, 16 → 32 → 16 → 8|256 + 128 + 64 matching bytes|
|Batch 9, 11 → 13 → 5|117 + 45 matching bytes|

The benchmark used 4,523 cycles, 9,216 MACs, 1,280 committed vector
lane operations and 1,952 DMA bytes. See the [performance report](../reports/performance.md)
for counter definitions and [waveform notes](WAVEFORMS.md) for inspection.
The workload demonstrates integer inference with seeded parameters. Training,
accuracy evaluation, graph optimization and dynamic shapes are outside scope.

## Phase 4 verification

Run `.venv/bin/pytest -s tests/test_phase4.py` for just this phase.
The [SoC harness](../tests/check_soc.py) loads assembled words into its RAM
model and drives the external memory interface and reset. The CPU fetches
every instruction, performs MMIO stores and issues commands. The harness
does not inject commands, alter registers or preload scratchpad hierarchy.

The [RV32I oracle](../sim/rv32i.py) steps legal scalar instructions only.
At each retirement the test compares the fetched word, retiring PC, next PC,
all 32 registers and the full test RAM. Separate directed tests check halt
causes, alignment, bad descriptors, response errors, reset with outstanding
DMA and queued work, and draining a prior command after CPU halt.
The [FIFO test](../tests/check_fifo.py) compares 1,024 seeded input cycles
against a deque, including reset, simultaneous push/pop and full conditions.

|Phase 4 program or test|Observed results|
|---|---|
|RV32I differential|327 matching retirements with 121 external request stalls|
|Tile program|778 cycles from reset release through EBREAK, 320 committed DMA bytes, 265 FIFO-full stall cycles and 550 dispatch stall cycles|
|Ownership and overlap|27 cycles with all three engine slots active and 14 cycles with bank conflicts|
|FIFO|1,024 cycles matched the reference queue|

The tile program executes all eight custom instructions. It loads A0, A1,
B and bias, runs two K tiles with accumulation, adds bias, applies ReLU,
requantizes and stores the output. All 64 bytes matched NumPy. The test
checks launch order, queue saturation, configuration changes during
execution, status sampling and fence drain. The overlap program also checks
that a pending in-place vector update waits for an earlier DMA store.
The two stall counters can increment together. Cycle counts reflect the
seeded bus delays and specific test programs.

## Phase 3 verification

The [interface specification](MEMORY.md) defines cycle timing, permissions,
ping-pong selection and performance counters. The SRAM read register merged
into the inferred memory. All four byte writes use read-before-write
semantics. The hierarchy contains eight 2048 × 32 SRAMs. No target-specific
memory compiler or physical timing model was used.

|Test and seed|Verified behavior|
|---|---|
|SRAM 0xB4A1|512 randomized writes, collisions, byte masks and retention across reset|
|Scratchpad 0x5A4|Full 64 KiB readback, four-way contention, disjoint grants, ping-pong switching, permission and bounds faults|
|DMA 0xD4A|Python memory comparison, delayed handshakes, invalid descriptors, partial transfer errors and reset recovery|
|Vector 0xB1A5|34 complete tiles, 2,176 lane results against NumPy including all shifts, wrapping bias and signed saturation|
|DMA with SRAM 0xBAA4|256 bytes across four transfers with matrix-port contention, shared reads and rejected unowned store|

The standalone scratchpad stress interval measured 195 conflict cycles and
204 total stall cycles. The successful randomized DMA interval measured
2,724 committed bytes and 4,710 stalled cycles. Both matched independent
software counts. These values reflect the seeded workloads. The integration
fixture connects the real DMA and scratchpad with a synthetic matrix reader.

## Phase 2 measured operation timing

Counts start at the accepted start edge (edge zero). First means result_valid
assertion. Done includes the last row transfer. No additional memory latency
is modeled. The table uses uninterrupted input and output unless specified.

|Array and mode|First|Done|Compute cycles|Valid MACs|Peak active|Compute utilization|
|---|---:|---:|---:|---:|---:|---:|
|8×8 K=8 clear|27|35|22|512|48|36.364%|
|8×8 K=8 preload|34|42|22|512|48|36.364%|
|8×8 K=8 preload, four injection bubbles|38|46|26|512|43|30.769%|
|8×8 K=8 preload, six input and eight output waits|40|56|22|512|48|36.364%|
|3×5 K=7 clear|17|20|13|105|15|53.846%|

Capacity is 64 MACs per cycle for 8×8. Summing the registered per-cell
valid masks gives 512 actual MACs per completed tile. The skewed K=8
wavefront peaks at 48 active cells and averages 23.27 MACs per compute
cycle. Including fill and drain gives 512/(64 × 22) utilization. Including
staging and writeback gives 22.86% for clear and 19.05% for preload.

Both geometries completed 21 tiles each plus a reset-aborted operation.
Tests include zeros, both identity orientations, signed extremes, modular
overflow, repeated operations, four-tile K chains and deterministic random
operands (NumPy seed 0x5A17). Every output word is checked against an INT64
reference reduced to INT32. Per-cycle mask and boundary checks verify skew,
bubbles and drain timing.

## Scope

Phase 1 delivered the architecture, ISA, assembler and custom decoder.
Phase 2 adds signed output-stationary PEs, skew, tile staging, controller
and row output. See [architecture](ARCHITECTURE.md) for the stream contract.
Phase 3 adds SRAM, local range ownership, bank arbitration, DMA and
streaming vector execution. Phase 4 integrates the CPU, MMIO, command queue,
scoreboard, adapters and shared bus. See [architecture](ARCHITECTURE.md)
for fault codes, ownership requirements and counter definitions.

The CPU implements a bare-metal environment. There is no privileged
architecture, OS support, external coherency, exception return, cache or
interrupt mechanism. Only one external transaction can be outstanding.
Software must respect the ownership rules until FENCE_ACC. Verification
covers directed and seeded programs, without formal proof or an external
RISC-V compliance suite. ASIC macro selection and physical implementation
remain outside this phase.
