from pathlib import Path

from cocotb_tools.runner import get_runner


def test_soc(tmp_path):
    root = Path(__file__).resolve().parents[1]
    runner = get_runner("verilator")
    runner.build(sources=sorted((root / "rtl").glob("*.sv")),
                 hdl_toplevel="ai_soc_top", build_args=["-Wall"], build_dir=tmp_path)
    runner.test(hdl_toplevel="ai_soc_top", test_module="check_soc", build_dir=tmp_path)


def test_command_fifo(tmp_path):
    root = Path(__file__).resolve().parents[1]
    runner = get_runner("verilator")
    runner.build(sources=[root/"rtl/acc_command_fifo.sv"],
                 hdl_toplevel="acc_command_fifo", build_args=["-Wall"], build_dir=tmp_path)
    runner.test(hdl_toplevel="acc_command_fifo", test_module="check_fifo", build_dir=tmp_path)
