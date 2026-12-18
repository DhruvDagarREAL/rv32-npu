# Inspecting the Phase 2 array

Run `scripts/validate.sh` from the repository root to regenerate the
default 8×8 trace, then open it with GTKWave.

```sh
gtkwave reports/systolic_array.vcd
```

The trace uses a 1 ps timescale and a 10 ns simulation clock. The clock is
a testbench choice and makes no silicon frequency claim.

1. Under systolic_array add clk, rst_n, start, accumulate, busy, line_valid,
   line_ready, computing, inject_enable, mac_valid, result_valid,
   result_ready, result_data and done. Display mac_valid in binary.
2. Expand row[0] → col[0] → mac and row[7] → col[7] → mac. Display a_in,
   b_in, product and acc as signed decimal. Add a_valid, b_valid and
   mac_valid. The bottom-right cell sees each pair 14 edges after the
   top-left cell. Bit 0 of the array mask corresponds to the top-left PE.
3. Zoom to 0–480 ns. The rising edge at 115 ns resets an in-flight tile.
   The first complete tile starts at 125 ns. Its first MAC is at 185 ns,
   the first result appears at 395 ns and done rises at 475 ns. Even zero
   operands cause valid MACs. Extra start pulses during busy are ignored.
4. Zoom to 1200–2060 ns for negative and positive overflow from preloaded
   C rows. Inspect the sign changes in acc. From 2420–2890 ns four launch
   bubbles propagate diagonally. From 2890–3460 ns inspect input waits and
   output holds. result_data must stay stable while valid and stalled.

The testbench logs edge counts relative to the accepted start. Count
the set bits of mac_valid immediately after each compute edge, including
the final one where computing falls and result_valid rises.

## Phase 5 MLP trace

Run `.venv/bin/pytest -s tests/test_phase5.py`, then `gtkwave reports/mlp.fst`.
If vcd2fst is unavailable the runner leaves reports/mlp.vcd instead. The
top-level trace captures both the main benchmark and the partial-tile
regression with a second reset between them. The first run ends at 45.24 µs
including reset. The 10 ns test clock only defines simulation time.

* Inspect retire_pc, retire_instr and retired alongside queue_stalls and
  acc_status to identify backpressure and fence waits.
* Compare launch and engine_busy with computing and mac_valid. The MAC
  counter samples the registered mask on the next rising edge.
* Inspect mem_write, mem_addr, mem_valid, mem_ready and rsp_valid. The final
  64-byte store begins at byte address 0x4760. Check halted and cause
  (3 for EBREAK) after the final acknowledgement.
