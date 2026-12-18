# Generic synthesis

Run `scripts/synthesize.sh`. Each top uses native SystemVerilog, hierarchy
checks, synthesis, check -assert and stat. Counts include descendants.
Do not add parent and child rows. FF counts sum one-bit DFF variants.

|Top|Cells|Flip-flops|Inferred memories|
|---|---:|---:|---:|
|ai_isa_decode|47|0|0|
|pe|954|51|0|
|skew_fifo|9|9|0|
|systolic_array|73,370|4,803|0|
|sram_bank|44|1|1|
|scratchpad|26,822|528|8|
|dma_engine|892|165|0|
|vector_unit|5,034|528|0|
|alu|1,391|0|0|
|register_file|6,031|992|0|
|cpu_core|10,162|1,227|0|
|acc_command_fifo|1,583|623|0|
|acc_scoreboard|476|3|0|
|acc_controller|4,152|841|0|
|acc_stream_port|360|273|0|
|system_bus|97|4|0|
|ai_soc_top|138,240|8,943|8|
|ai_soc_top (memory_map)|1,265,538|533,487|0|

The [ABC-mapped run](yosys.log) retains each 2048 × 32 SRAM as one
$mem_v2 cell. Eight banks hold 524,288 bits (64 KiB). The
[full generic run](soc_full.log) expands SRAM into registers and selection
logic using memory_map without ABC. These flows have different optimization
passes. Neither gives physical area, achievable clock rate or power.
