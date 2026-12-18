from pathlib import Path
import shutil
import subprocess

from cocotb_tools.runner import get_runner
import numpy as np
import pytest

from compiler.mlp_compiler import compile_mlp, example, reference


def test_validation(tmp_path):
    x, layers = example()
    layers[0].shift = 32
    with pytest.raises(ValueError):
        compile_mlp(x, layers, tmp_path)
    layers[0].shift = 0
    layers[0].weights[:] = 1
    layers[0].bias[:] = 2**31-1
    assert not reference(np.ones_like(x), layers)[0].any()


def test_end_to_end(tmp_path):
    root = Path(__file__).resolve().parents[1]
    runner = get_runner("verilator")
    runner.build(sources=sorted((root/"rtl").glob("*.sv")), hdl_toplevel="ai_soc_top",
                 build_args=["-Wall", "--trace-depth", "1"], build_dir=tmp_path, waves=True)
    runner.test(hdl_toplevel="ai_soc_top", test_module="sim.test_end_to_end",
                build_dir=tmp_path, waves=True)
    trace = tmp_path/"dump.vcd"
    assert trace.stat().st_size > 0
    if shutil.which("vcd2fst"):
        subprocess.run(["vcd2fst", str(trace), str(root/"reports/mlp.fst")], check=True)
    else:
        shutil.copyfile(trace, root/"reports/mlp.vcd")
