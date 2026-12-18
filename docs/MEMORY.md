# Phase 3 memory and vector interfaces

All state advances on rising clk edges with synchronous active-low rst_n.
Reset overrides transactions. Only sample transfers outside reset. Software
must initialize every byte before use. Reset clears control state, ownership,
valid bits and counters. SRAM contents persist. In-flight operations abort
without rollback, so reinitialize partially written destinations. Reset the
external response source at the same time to discard stale replies.

## Bank and scratchpad timing

sram_bank implements 2^ADDR_WIDTH words (default 2048) with a common word
address. A high read_en at edge N returns a word with read_valid in cycle
N to N+1, sampled by the consumer at N+1. A write commits at edge N, using
byte_en[0] for bits 7..0. Simultaneous read and write return the old word
even for a partial write. Unselected bytes retain their values. The
scratchpad itself issues at most one read **or** write per bank per cycle.

Four clients share eight banks. The intended IDs are 0 CPU, 1 DMA, 2 matrix
and 3 vector. CPU accesses can acquire a short local reservation independently
of the command FIFO. This local protection complements the software ownership
rules, which also apply before accelerator dispatch and to external RAM.

### Ownership

A dispatcher presents claim_valid, claim_id and up to three half-open
local byte intervals [lo, hi). Pack slot s into bits 17*s +: 17 of claim_lo
and claim_hi. Use (0,0) for unused slots. End 65536 is legal. claim_write[s]
gives read/write permission, otherwise the range is read-only. For example,
matrix reserves A and B for reading and C for updates. Requantization
reserves C for reading and Q for writing. Bias addition reserves BIAS for
reading and C for updates. DMA reserves the entire LOCAL span, writable
only for a load.

* Hold a claim until ready. Empty claims, invalid bounds, non-word alignment
  and overlap within one claim complete with claim_error and allocate nothing.
* A client with an outstanding reservation must release it before acquiring
  another. Conflicts with another client hold ready low if either side can
  write. Shared reads and disjoint ranges coexist. A single claim handshake
  acquires all ranges together. The dispatcher orders claim attempts.
* Begin requests after acquisition. Keep ownership through the final read
  return or write commit, and for DMA through the terminal external response.
  Pulse relinquish[c] after completion. A conflicting claim may succeed the
  next cycle. Releasing a partially serviced line is a protocol violation.
* The dispatcher must still validate ISA-specific lengths, alignment and
  disjointness before issue. The local interface enforces word permissions
  independently of the command FIFO. The Phase 4 scoreboard serializes external transfers through the single DMA slot.

### Per-bank transfers

For client c and bank b define L = 8*c+b. line_addr[17*c +: 17] is a
32-byte-aligned local base. req[L] selects the word at base + 4*b.
wr[c] selects the direction of all requested words. wdata and rdata use
bits 32*L +: 32. byte_en uses 4*L +: 4. Convert a word address p to base
p & ~31 and bank (p >> 2) & 7. Use the byte enables for subword writes.

If any requested lane is outside the reservation, the base is misaligned
or out of bounds, or a write lacks permission, fault[c] is asserted and
no lane of that client's current mask is granted. Treat fault as terminal.
Earlier transfers persist. Otherwise grant[L] accepts the lane on that
edge. Retain ungranted lanes and their data, remove accepted lanes and
collect rvalid[L] returns the following cycle. Read returns cannot stall.
With continuous contention a bank grants each pending client within four
grant opportunities. Priority rotates independently after each grant.
The maximum total bandwidth is eight words (32 bytes) per cycle across
all clients. No client is guaranteed a complete line in one cycle.

Use the [architecture allocation](ARCHITECTURE.md#banking-and-layout) for
ping-pong. Reserve A0/B0 for matrix reads while DMA fills A1/B1 in separate
transfers. After completion and release, exchange the bases. Selection is by
descriptor address, so the banks need no global switch that could redirect
an in-flight access. Both pairs share physical banks and can contend.

## DMA

Pulse start while idle with store=0 for a load or 1 for a store. The engine
captures ext_base, local_base and length in bytes. Bases and length must
be multiples of four, length 4..65536. Widened end checks enforce external
[0, 0x10000000) and local [0, 65536) without wrap. Invalid descriptors
pulse done with sticky error and issue no requests. This defensive check
does not replace the ISA issue-time fault. Busy starts are ignored.

External mem_valid/ready accepts one word request. mem_strb is 0 for reads
and 15 for writes. Keep responses valid until rsp_ready. A successful
write response means visibility. Local sp_valid/ready accepts one word
with sp_addr in bytes. sp_error qualifies that handshake. Writes commit
there. Reads return on sp_rvalid with no response backpressure. The
[simulation fixture](../sim/dma_scratchpad.sv) demonstrates line alignment,
bank selection and converting a local fault to ready plus error.

|Operation|Ordered phases per word|Minimum cycles per word|
|---|---|---:|
|LOAD|External request, response, local write|3|
|STORE|Local request, read return, external request, response|4|

There is one word of staging and no outstanding request overlap. Any
failed handshake response terminates the command. done pulses once on the
last successful destination commit or failure. busy drops at that edge.
error stays high until reset. As required by the ISA, later work may still
execute after an error. Fence, inspect status and discard affected results.

## Vector

Start while idle with ISA funct3 in op and SHIFT in shift. Values 1, 2 and
3 select ReLU, bias addition and requantization. Invalid operations pulse
done and error. Busy starts are ignored. Use in_valid/in_ready and
out_valid/out_ready. Hold payloads stable until accepted. For bias addition
send one bias row before the eight C rows. Each input has eight signed
INT32 lanes, lane zero in the low word. The bias row is reused across rows.

Each C handshake registers eight parallel results. Output waits for commit
before the next input. ReLU and wrapping bias addition use all 32 bytes
(out_keep all ones). Arithmetic shift and signed saturation put Q in the
low eight bytes, column zero first (out_keep = 0xff, unused bits zero).
For Q row i write banks 2*(i mod 4) and the following bank of line
Q + 32*floor(i/4). Only acknowledge out_ready once all requested words
commit. done pulses when the eighth output transfers. Minimum latency
after start is 16 cycles or 17 with bias, excluding memory waits. See
[ISA numerical semantics](ISA.md#numerical-contract).

## Instrumentation

All counters are unsigned 32-bit, cumulative until reset and wrap modulo
2^32. DMA bytes_moved counts four bytes per successful destination commit.
DMA stall_cycles counts request cycles without ready and response cycles
without valid, including local read waits. scratchpad conflict[b] indicates
two or more eligible contenders on bank b. conflict_cycles counts cycles
with any conflict. Scratchpad stall_cycles counts the union of those cycles
and blocked claim cycles. Simultaneous causes count once per counter.
