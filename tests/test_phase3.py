from pathlib import Path

from cocotb_tools.runner import get_runner
import pytest


@pytest.mark.parametrize("top", ["sram_bank", "scratchpad", "dma_engine", "vector_unit", "dma_scratchpad"])
def test_phase3(tmp_path, top):
    rtl = Path(__file__).resolve().parents[1] / "rtl"
    sources = [rtl / f"{top}.sv"]
    if top == "scratchpad":
        sources.append(rtl / "sram_bank.sv")
    if top == "dma_scratchpad":
        sources = [rtl / f"{name}.sv" for name in ("sram_bank", "scratchpad", "dma_engine")]
        sources.append(rtl.parent / "sim" / "dma_scratchpad.sv")
    runner = get_runner("verilator")
    runner.build(sources=sources, hdl_toplevel=top, build_dir=tmp_path, build_args=["-Wall"])
    runner.test(hdl_toplevel=top, test_module=f"check_{top}", build_dir=tmp_path)
