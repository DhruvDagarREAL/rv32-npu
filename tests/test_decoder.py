from pathlib import Path
from cocotb_tools.runner import get_runner


def test_decoder(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PYTHONPATH", str(root))
    runner = get_runner("verilator")
    runner.build(sources=[root/"rtl/ai_isa_decode.sv"], hdl_toplevel="ai_isa_decode",
                 build_dir=tmp_path)
    runner.test(hdl_toplevel="ai_isa_decode", test_module="sim.decode", build_dir=tmp_path)
