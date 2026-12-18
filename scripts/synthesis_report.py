"""Extract final hierarchical totals from native Yosys stat logs."""
from pathlib import Path
import re

reports = Path("reports")


def totals(log):
    assert "Found and reported 0 problems." in log and "ERROR:" not in log
    cells = list(re.finditer(r"^\s*(\d+) cells$", log, re.M))[-1]
    kinds = {k: int(n) for n, k in re.findall(r"^\s*(\d+)\s+(\$\S+)$", log[cells.end():], re.M)}
    return int(cells[1]), sum(v for k, v in kinds.items() if "DFF" in k), kinds.get("$mem_v2", 0)


rows = {}
for run in (reports/"yosys.log").read_text().split("-- Running command")[1:]:
    rows[re.search(r"-top (\w+)", run)[1]] = totals(run)
rows["ai_soc_top (memory_map)"] = totals((reports/"soc_full.log").read_text())
assert rows["ai_soc_top"][2] == 8 and list(rows.values())[-1][2] == 0
report = """# Generic synthesis

Run `scripts/synthesize.sh`. Each top uses native SystemVerilog, hierarchy
checks, synthesis, check -assert and stat. Counts include descendants.
Do not add parent and child rows. FF counts sum one-bit DFF variants.

|Top|Cells|Flip-flops|Inferred memories|
|---|---:|---:|---:|
"""
for name, (cells, ff, mem) in rows.items():
    report += f"|{name}|{cells:,}|{ff:,}|{mem}|\n"
report += """
The [ABC-mapped run](yosys.log) retains each 2048 × 32 SRAM as one
$mem_v2 cell. Eight banks hold 524,288 bits (64 KiB). The
[full generic run](soc_full.log) expands SRAM into registers and selection
logic using memory_map without ABC. These flows have different optimization
passes. Neither gives physical area, achievable clock rate or power.
"""
(reports/"synthesis.md").write_text(report)
