# RV32I tile extension v1

Instructions are 32 bits, little endian, aligned to four bytes. This is a
project-local custom-0 extension. All eight instructions execute through the Phase 4 CPU and accelerator. See [architecture](ARCHITECTURE.md) for configuration addresses.

|31..15|14..12|11..7|6..0|
|---|---|---|---|
|zero (including both source fields)|funct3|rd|0001011|

|funct3|Assembly|Word with rd zero|Snapshot fields used|Effect|
|---|---|---|---|---|
|000|MATMUL_TILE|0000000b|A B C ACC|C = A × B, optionally plus C|
|001|VEC_RELU|0000100b|C|Rectify C in place|
|010|VEC_ADD_BIAS|0000200b|C BIAS|Add column bias in place|
|011|REQUANT|0000300b|C Q SHIFT|Pack shifted C into Q|
|100|DMA_LOAD|0000400b|EXT LOCAL LEN|RAM to scratchpad|
|101|DMA_STORE|0000500b|EXT LOCAL LEN|Scratchpad to RAM|
|110|FENCE_ACC|0000600b|none|Wait for drain|
|111|ACC_STATUS rd|0000700b|none|Read status without waiting|

Only ACC_STATUS accepts rd (x0 through x31, x0 discards). All other rd
fields must be zero. Any reserved bit set in custom-0 causes a synchronous
illegal instruction fault at the current PC without enqueue, writeback or
retirement. Other opcodes fall through to the base decoder. Runtime descriptor
validation belongs to issue logic. Invalid used fields or forbidden overlaps
cause the same fault before waiting for space. Unused fields are ignored.

## Ordering

A legal command (000 through 101) holds the CPU at issue until FIFO ready.
On the rising edge with valid and ready, copy the entire configuration and
operation into one entry and retire exactly once. Data itself is read at
execution. Later configuration writes affect only subsequent commands.
Completion requires all destination writes committed, including the last
external store acknowledgement, or terminal error as specified in the
architecture. Independent engines may complete out of order.

FENCE_ACC consumes no slot. It retires only when the queue and all engines
(including outstanding transfers) are empty at the sampling edge. In-order
issue excludes younger commands until then. A faulted command counts as
terminal, so check ERROR after fencing. Base FENCE orders CPU accesses only.
ACC_STATUS samples pre-edge state atomically even with a full queue.

|Status bits|Meaning when set|
|---|---|
|0 BUSY|FIFO nonempty or any engine active|
|1 FULL|Four queued entries|
|2 MATRIX|Matrix engine active|
|3 VECTOR|Vector engine active|
|4 DMA|Transfer active|
|5 ERROR|Sticky external DMA response error since reset|
|8..6|Unsigned FIFO occupancy excluding dispatched commands|
|31..9|Read zero|

## Numerical contract

All bytes representing numbers are signed two's complement INT8. Words are
signed two's complement INT32. Let wrap(x) retain the low 32 bits and
reinterpret as signed. For every i,j in 0..7 start with old C[i,j] if ACC=1,
otherwise zero. For k=0..7 in increasing order compute

    s = wrap(s + signed8(A[i,k]) * signed8(B[k,j]))
    C[i,j] = s                         (store after k=7)

The signed product is exact in 16 bits and sign extended before addition.
For larger K, issue the first tile with ACC=0 then subsequent tiles with
ACC=1 at the same C. Zero-pad incomplete tiles in software. No implicit
postprocessing occurs. Each vector command processes all eight rows.

* VEC_ADD_BIAS writes wrap(C[i,j] + signed32(BIAS[j])).
* VEC_RELU writes max(0, signed32(C[i,j])).
* REQUANT computes floor(signed32(C[i,j]) / 2^SHIFT) by arithmetic right
  shift (0..31), clamps to [-128,127], then stores its low byte in Q[i,j].
  C is unchanged. No rounding offset or zero point. At shift 1, -3 becomes
  -2, -257 becomes -128 and 256 becomes 127.

## Assembler

Run `.venv/bin/python compiler/assembler.py program.s -o build_name` for
build_name.bin (little-endian bytes) and build_name.hex (one eight-digit
word per line, lowest address first). Default prefix strips the input suffix.
Flat code starts at zero. Use one instruction per line, comma-separated
operands, x registers or ABI names, and #, // or ; comments. Labels are
case-sensitive. Mnemonics and registers ignore case. No directives, relocation
expressions or pseudo-instructions. Integer literals use Python base prefixes.

Use rd,rs1,rs2 for R, rd,rs1,imm for ALU immediates, rd,imm20 for U,
rs1,rs2,target for branches, rd,target for JAL, and reg,offset(base) for
memory and JALR. JALR also accepts rd,rs1,offset. I/S offsets are signed
12-bit, shifts unsigned 5-bit, U fields unsigned 20-bit. Branch/JAL targets
are labels or even signed 13/21-bit byte displacements from the instruction.
Taken targets still require four-byte alignment on this CPU. FENCE defaults
to iorw,iorw or accepts two ordered subsets (0 for empty). ECALL and EBREAK
are operand-free. Separate extensions such as Zicsr and Zifencei are excluded.
