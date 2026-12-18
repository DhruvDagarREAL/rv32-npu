# Engineering rules

* Preserve existing valid work. Inspect the workspace before editing. Keep
  implementation within the requested phase. Document future blocks without
  adding empty modules.
* Keep rtl/ synthesizable SystemVerilog-2012 accepted by native Yosys
  read_verilog -sv. Use posedge clk with synchronous active-low rst_n for
  every sequential block. No initial blocks, delays, simulation shortcuts,
  implicit latches or blanket warning suppressions.
* Keep testbench behavior in sim/ and Python tests in tests/. Use .venv.
  Keep docs/ISA.md, docs/ARCHITECTURE.md, compiler encodings and RTL in sync.
  Include independent expected words and negative cases when changing ISA.
* Specify widths, signedness, wrap, alignment and ownership explicitly.
  Test backpressure, reset and completion ordering when adding state.
* Run scripts/validate.sh before reporting completion. Extend explicit top
  coverage for new RTL. Resolve lint warnings, synthesis/check failures and
  test failures. Preserve real logs in reports/ and update docs/BUILD_STATUS.md.
  Never claim verification for unimplemented blocks.
