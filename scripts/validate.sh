#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p reports
tops=(ai_isa_decode pe skew_fifo systolic_array sram_bank scratchpad dma_engine vector_unit
      alu register_file cpu_core acc_command_fifo acc_scoreboard acc_controller
      acc_stream_port system_bus ai_soc_top)
for top in "${tops[@]}"; do
    echo "Lint $top"
    verilator --lint-only -Wall --top-module "$top" rtl/*.sv
done 2>&1 | tee reports/lint.log
scripts/synthesize.sh
.venv/bin/pytest -s 2>&1 | tee reports/pytest.log
