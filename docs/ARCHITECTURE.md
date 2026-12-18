# Tile CPU architecture v1

Phase 4 integrates the bare-metal RV32I core and accelerator on a single
clock. The [memory specification](MEMORY.md) describes the bank protocol.
[ISA](ISA.md) defines command encodings, arithmetic and software ordering.
All transfers occur on rising clk edges with rst_n high.

## Implemented hierarchy

    ai_soc_top — address decode, scratchpad routing and counters
      cpu_core — multicycle control
        register_file, alu, ai_isa_decode
      system_bus — CPU and DMA external RAM arbiter
      acc_controller — MMIO registers and issue validation
        acc_command_fifo — four 154-bit snapshots
        acc_scoreboard — engine ownership and local claim generation
      systolic_array — 64 PEs and 14 skew FIFOs
      vector_unit — eight lanes and a bias latch
      acc_stream_port × 2 — matrix and vector bank adapters
      dma_engine — one word of staging
      scratchpad — local ranges and per-bank arbitration
        sram_bank × 8 — single-port synchronous SRAM

## Scalar execution and faults

The CPU starts at PC 0. The core holds one instruction at a time.
FETCH requests the instruction and FETCH_WAIT captures the reply. EXEC reads
both registers combinationally, decodes and executes. Scalar ALU and control
instructions write back and retire on that edge. Loads and stores continue
through DATA and DATA_WAIT and retire on a successful response. Stalled
instructions retain PC and operands. With a response in the cycle after
each request and no arbitration delay, an ALU instruction takes three cycles
and an external load or store takes five. The 32 × 32 register file has two read
ports and one write port. x0 always reads zero and ignores writes. PC defaults
to PC+4. Branch and JAL use PC-relative byte offsets, JALR clears target bit
zero, and jumps link PC+4. The ALU wraps at 32 bits and register shifts use
the low five bits. Loads select byte lanes and sign or zero extend. No
caches, speculation, interrupts or privileged mode. Illegal instructions,
ECALL, EBREAK, access faults, misaligned data or taken targets halt with
fault PC and cause latched until reset. Prior accepted work continues.

ai_isa_decode takes instr[31:0] combinationally. custom claims the opcode,
illegal flags malformed claimed words, and enqueue, fence_acc and status
are mutually exclusive legal routes. op[2:0] carries legal funct3, rd[4:0]
the status destination. Inactive payloads are zero. enqueue is a decode
qualifier. The core gates command valid with issue state and validation.
The accelerator returns cmd_ready, cmd_invalid and a 32-bit status word.
The core tests status bit 0 for drain. Dispatch transfers the head descriptor
on a successful resource claim. Engine completion releases its scoreboard
entry.

Base FENCE (opcode 0x0f, funct3 zero) retires in EXEC. Prior CPU transactions
are already acknowledged. The implementation conservatively orders every
CPU access regardless of the predecessor, successor and mode bits. FENCE.I,
CSR accesses, M, A, C and other unsupported encodings halt as illegal.
ECALL and EBREAK halt without retirement or trap-vector redirection. This
core has no privilege levels, interrupt controller, virtual memory, debug
exception handler or OS execution environment.

|cause when halted|Meaning|
|---|---|
|0|Misaligned taken control target|
|1|Instruction access fault|
|2|Illegal instruction or invalid accelerator descriptor|
|3|EBREAK|
|4 / 6|Misaligned load / store|
|5 / 7|Load / store access fault|
|11|ECALL (project halt code)|

The faulting PC remains on pc until reset. A failed access does not write
a register. A jump to a word-aligned inaccessible address retires, then
fetch faults at the destination. retired qualifies retire_pc and
retire_instr after the edge. registers[32*i +: 32] exposes post-retirement
xi, and pc is already the successor. These outputs are read-only.

## Memory map

All addresses are bytes. Multi-byte quantities are little endian.

|CPU range inclusive|Use|
|---|---|
|0x00000000–0x0fffffff|External RAM, executable, CPU and DMA|
|0x40000000–0x4000ffff|CPU scratchpad window, data only|
|0x50000000–0x50000027|Accelerator configuration, data only|
|Everything else|Access fault|

MMIO uses aligned full-word reads and writes. Offsets below are hexadecimal.
All registers are RW, reset zero. Reserved bits read zero and ignore writes.
Validate used ranges at command issue with widened end arithmetic, no wrap.

|Offset|Name|Writable bits|Meaning|
|---|---|---|---|
|00|A|15..0|64-byte activation tile offset|
|04|B|15..0|64-byte weight tile offset|
|08|C|15..0|256-byte accumulator tile offset|
|0c|BIAS|15..0|32-byte column vector offset|
|10|Q|15..0|64-byte output tile offset|
|14|ACC|0|Read old C before MACs|
|18|SHIFT|4..0|Arithmetic shift count|
|1c|EXT|31..0|Absolute RAM address|
|20|LOCAL|15..0|DMA scratchpad offset|
|24|LEN|16..0|Byte count, 4 through 65536|

All local spans must fit within 65536 bytes. Compute bases require 32-byte
alignment. Distinct named compute spans used together must be disjoint.
DMA bases and lengths require four-byte alignment and the full external
span must fit in RAM. No stride or implicit transpose.

## Banking and layout

At local byte offset p, bank = (p >> 2) & 7, word index = p >> 5 and
byte lane = p & 3. Each bank is a single-port 2048 × 32 synchronous SRAM
with four byte enables. A granted read returns next cycle, writes commit
at grant. A 32-byte aligned row occupies all eight banks. Bank requests
carry valid, write, index, data and mask. Each bank independently grants
one requester by rotating priority among CPU, DMA, matrix and vector.
Clients track outstanding lanes, retry only ungranted lanes and assemble
tagged returns before consuming a row. No bank lock is held across grants.

Row-major A[i,k], B[k,j] and Q[i,j] use offsets 8*i+k, 8*k+j and 8*i+j
from their respective bases. C[i,j] uses 32*i+4*j and BIAS[j] uses 4*j.
A suggested double buffer allocation in hex follows.

    A0 0000   A1 0040   B0 0080   B1 00c0
    C  0100   BIAS 0200 Q  0220

Use alternating A/B address pairs in snapshots. While matrix reads pair 0,
DMA can fill pair 1. Queue the next multiply after its loads. Reuse pair 0
only through ordered commands or after a CPU fence with FENCE_ACC.

## Array timing

Stage two 32-byte lines each for A and B. Initialize the 64 stationary
accumulators to zero or preload eight C rows. Local latches present A rows
and B columns. On compute beat t inject A[i,t-i] from the west and B[t-j,j]
from the north when the K index is valid. Forward each operand one PE per
beat east or south with valid bits. PE(i,j) updates on beat i+j+k.
Staging decouples the 22 uninterrupted compute beats from SRAM contention.

    beat       0   1   2  ...  7   8  ... 14  ... 21
    PE(0,0)   k0  k1  k2      k7   -       -       -
    PE(0,1)    -  k0  k1      k6  k7       -       -
    PE(7,7)    -   -   -       -   -      k0      k7

    stage A,B | clear/load C | compute 0..21 | write rows 0..7 | done

Writeback starts after beat 21. The vector engine latches bias once if
needed, then reads a C row, applies the ISA operation in eight parallel
lanes and commits the row before advancing. Packed Q writes use two words
per row. Memory phases have variable duration.

### Phase 2 array boundary

The streaming boundary separates array timing from the bank adapters. It leaves the ISA, address map and tile layout unchanged.
The default is ROWS=COLS=K=8. For standalone experiments ROWS and K are
positive and COLS is 1..8 so one C row fits a single 256-bit transfer.

* Assert start for one edge while busy is low. That edge captures accumulate
  and sets busy. Starts during busy are ignored. Reset aborts any phase and
  invalidates the output. A new start requires fresh A and B lines.
* On line_valid and line_ready, supply one assembled 32-byte line. Send A
  then B in row-major order, low byte first. Pad each tile separately to a
  whole line. For accumulate=1 follow with ROWS prior C rows, column zero in
  bits 31..0, unused upper lanes ignored. Feed back the actual previous C
  for successive K tiles. With accumulate=0 a single internal clear edge
  replaces the C transfers. Only one line is consumed per cycle.
* computing covers injection and drain. Normally tie inject_enable high.
  During the first K enabled compute edges, each enabled edge launches
  one K slice. A disabled edge inserts an invalid slot while earlier slots
  advance. After the last launch the array drains for ROWS+COLS-2 cycles
  regardless of inject_enable. The first row and column have direct inputs.
  Other inputs pass through skew_fifo delay stages. The PE accumulator
  priority is synchronous reset, clear, preload, then enabled paired MAC.
  Forwarding is independent of the accumulator enable.
* mac_valid[i*COLS+j] records the update on the just-completed edge. east
  and south expose outgoing byte lanes with separate validity masks.
  result_valid rises after the final MAC edge. result_data presents rows
  in order, column zero in the least significant word. Each row holds until
  result_ready. Assert ready only when the complete row commits. The bank adapter
  tracks partial grants and withholds ready until all lanes commit. done
  pulses for one cycle and busy drops on the final transfer.

From accepted start (edge 0), with no stalls, A/B use edges 1–4, clear
uses edge 5, compute uses 6–27 and results commit on 28–35. With C preload,
edges 5–12 initialize C, compute uses 13–34 and results commit on 35–42.
Each input wait, injection bubble or output wait adds one cycle. These
timings describe the standalone array.

### Integrated stream timing

At the SoC boundary, each uncontended input line takes
three cycles for bank grant, registered return capture and handoff. Each
uncontended output row commits in one cycle. Thus the integrated matrix
engine takes 43 cycles from launch through final commit with ACC clear or
66 with ACC set, before additional contention. Each adapter retains a mask
of accepted lanes and collects returned words separately. A granted write
lane is never replayed. Requantization shifts the low two packed output
words and their byte enables to the selected pair of banks.

## DMA, ordering and ownership

CPU fetch/data and DMA share a 32-bit external port with round-robin
arbitration at transaction boundaries. One transaction may be outstanding.
Hold request valid, byte address, write flag, data and four strobes stable
until ready. Route the response to the saved owner. Hold response valid,
read data and error until response ready. Writes also require responses.
Successful write responses guarantee visibility. CPU memory operations
complete before the next instruction issues. DMA runs independently of CPU
execution. For each ascending word, read the source, wait for data, write
the destination, wait for commit, then increment both addresses by four.
On external error stop that transfer, set sticky ERROR and release resources.
Prior beats persist. Queued work continues and may consume incomplete data.
Discard affected results and reset before retrying.

The top-level bus uses mem_valid and mem_ready, aligned byte mem_addr,
mem_write, mem_wdata and mem_strb (zero on reads). rsp_valid and rsp_ready
transfer rsp_data and rsp_error on a subsequent edge. The slave must not
drop a response until accepted. There are no IDs, speculative requests,
bursts, timeouts or zero-cycle completions. Byte and halfword stores shift
both data and enables. Loads read a full word and select the addressed lanes.
Only RAM requests leave the chip. MMIO and invalid addresses return a local
reply in the following cycle. A CPU scratchpad request first reserves a word
on client 0, then waits for a grant. Its read data is registered at grant.
The reservation can be released on that edge since the data is captured.
Blocked accelerator claims retain priority until accepted. Otherwise a new
CPU claim has priority. Client requests are finite under a responding RAM
and the independent per-bank rotation.

## Command lifetime

In EXEC, descriptor checks use widened arithmetic and inspect only the fields
used by the selected operation. A failing descriptor traps even when full.
On acceptance the queue captures the three-bit op and all 151 writable
configuration bits. The engine samples the head on launch. The SoC latches
separate matrix and vector addresses so the queue may advance immediately.

The FIFO accepts when pre-edge occupancy is below four. Dispatch only the
oldest queued descriptor to an idle unit if its ranges are compatible with
all active entries. No bypass. Each active entry reserves the entire spans
below through completion. Overlapping reads may coexist. Any overlap with
a writer stalls dispatch, covering RAW, WAR and WAW. The scoreboard drives
an atomic claim to the scratchpad range table. The three active slots have IDs 1 DMA, 2 matrix
and 3 vector. Only DMA can access external RAM for the accelerator, so the
exclusive DMA slot serializes all accelerator RAM spans. There is no
independent second DMA master. Locks released at an edge are available
the following cycle. BUSY includes staging, final responses and writeback.

|Command|Reads|Writes|
|---|---|---|
|MATMUL_TILE|A, B, C if ACC|C|
|VEC_RELU|C|C|
|VEC_ADD_BIAS|C, BIAS|C|
|REQUANT|C|Q|
|DMA_LOAD|EXT|LOCAL|
|DMA_STORE|LOCAL|EXT|

Software grants the accelerator ownership of all referenced spans from
acceptance through FENCE_ACC. CPU and external agents must avoid conflicting
accesses during that interval, including instruction fetch from DMA targets.
The CPU uses local reservations but cannot see queued spans or protect
external addresses from DMA. Initialize sources before submission,
fence and inspect ERROR before consuming outputs. Configuration can be
rewritten immediately after issue. Neither FIFO empty alone nor base FENCE
guarantees completion.

The three finished bits pulse after terminal commit or DMA error. At the
next edge the scoreboard samples them and releases the corresponding claims.
ACC_STATUS uses the registered active set, including that completion cycle.
FENCE_ACC remains in EXEC while BUSY is set. Other scalar instructions
continue while engines run. An error does not flush the queue.

## Observability

The SoC exports the [memory counters](MEMORY.md#instrumentation), plus
32-bit wrapping cycles (all non-reset edges, including halt), instructions
(successful retirements), queue_stalls (valid issue blocked by FIFO full)
and dispatch_stalls (nonempty queue without launch). These are hardware
outputs, outside the MMIO configuration map. The engine signals, reservations,
array edge data and MAC mask support observation without writing internal
state. internal_fault latches an unexpected claim format, compute-port
permission or vector opcode failure. These indicate an internal protocol
violation requiring reset. DMA response failures use sticky ERROR instead.

### Phase 5 performance outputs

All additional counters are unsigned 32-bit, reset synchronously and wrap.
scalar_retired counts committed base instructions. scalar_stalls counts
denied CPU requests, absent responses during wait states, blocked command
issue and occupied FENCE_ACC waits. A minimum-latency CPU access contributes
no stall. active_cycles counts each cycle with any engine busy once.
compute_cycles counts the array injection and drain states. mac_count adds
the population of the registered MAC update mask one edge after each beat.
vector_ops adds eight at each vector row commit. Read totals after fencing.
The [benchmark](../reports/performance.md) uses the EBREAK halt edge as
the end of measurement, before idle halt cycles can affect the denominator.

## Reset

Sample active-low rst_n synchronously on clk. Reset overrides transfers,
clears registers, PC, fault state, queue, scoreboard, status, pending
transactions and engine valid bits. Reset the bus fabric and response
sources together to discard stale replies. No RAM or SRAM clearing is
assumed. Already committed writes persist, interrupted outputs are invalid.
Restart fetch on release and initialize buffers before use.
