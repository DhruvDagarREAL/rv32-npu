#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p reports
tops=(ai_isa_decode pe skew_fifo systolic_array sram_bank scratchpad dma_engine vector_unit
      alu register_file cpu_core acc_command_fifo acc_scoreboard acc_controller
      acc_stream_port system_bus ai_soc_top)
for top in "${tops[@]}"; do
    # Preserve inferred SRAM cells while mapping their surrounding logic.
    synthesis="synth -top $top -noabc"
    if [[ $top == sram_bank || $top == scratchpad || $top == ai_soc_top ]]; then
        synthesis="synth -top $top -run :fine; select -assert-count 1 t:\$mem_v2; techmap; opt"
    fi
    yosys -p "read_verilog -sv rtl/*.sv; hierarchy -check -top $top; $synthesis; abc -script +strash;dc2;map; check -assert; stat"
done 2>&1 | tee reports/yosys.log
# Also exercise the full generic synthesis path including memory_map.
yosys -p 'read_verilog -sv rtl/*.sv; hierarchy -check -top ai_soc_top; synth -top ai_soc_top -noabc; check -assert; stat' 2>&1 | tee reports/soc_full.log
.venv/bin/python scripts/synthesis_report.py
