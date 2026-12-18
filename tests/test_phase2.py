from pathlib import Path
import shutil

from cocotb_tools.runner import get_runner
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("top,params", [
    ("pe", {}),
    ("skew_fifo", {"DELAY": 4}),
    ("systolic_array", {}),
    ("systolic_array", {"ROWS": 3, "COLS": 5, "K": 7}),
])
def test_phase2(tmp_path, top, params):
    waves = top == "systolic_array" and not params
    runner = get_runner("verilator")
    sources = ["pe", "skew_fifo", top] if top == "systolic_array" else [top]
    runner.build(sources=[ROOT/"rtl"/f"{name}.sv" for name in sources],
                 hdl_toplevel=top, parameters=params, build_dir=tmp_path,
                 build_args=["-Wall"], waves=waves)
    runner.test(hdl_toplevel=top, test_module=f"check_{top}", build_dir=tmp_path,
                extra_env={key: str(value) for key, value in params.items()},
                waves=waves)
    if waves:
        trace = tmp_path/"dump.vcd"
        assert trace.stat().st_size > 0
        (ROOT/"reports").mkdir(exist_ok=True)
        shutil.copyfile(trace, ROOT/"reports/systolic_array.vcd")
