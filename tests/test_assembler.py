import subprocess
import sys
from pathlib import Path

import pytest

from compiler.assembler import assemble, encode


@pytest.mark.parametrize("case", """
003100b3 add x1,x2,x3
403100b3 sub x1,x2,x3
003110b3 sll x1,x2,x3
003120b3 slt x1,x2,x3
003130b3 sltu x1,x2,x3
003140b3 xor x1,x2,x3
003150b3 srl x1,x2,x3
403150b3 sra x1,x2,x3
003160b3 or x1,x2,x3
003170b3 and x1,x2,x3
80010093 addi ra,sp,-2048
01f11093 slli ra,sp,31
00312093 slti ra,sp,3
fff13093 sltiu ra,sp,-1
00314093 xori ra,sp,3
00315093 srli ra,sp,3
41f15093 srai ra,sp,31
00316093 ori ra,sp,3
7ff17093 andi ra,sp,2047
00310083 lb ra,3(sp)
00211083 lh ra,2(sp)
ffc12083 lw ra,-4(sp)
00014083 lbu ra,(sp)
00015083 lhu ra,0(sp)
00310023 sb x3,0(sp)
00311123 sh x3,2(sp)
fe312e23 sw x3,-4(sp)
00310463 beq x2,x3,8
00311463 bne x2,x3,8
00314463 blt x2,x3,8
00315463 bge x2,x3,8
00316463 bltu x2,x3,8
00317463 bgeu x2,x3,8
fffff0b7 lui ra,0xfffff
12345097 auipc ra,0x12345
004100e7 jalr ra,4(sp)
004100e7 jalr ra,sp,4
ffdff0ef jal ra,-4
00000073 ecall
00100073 ebreak
0ff0000f fence
0310000f fence rw,w
""".strip().splitlines())
def test_words(case):
    expected, line = case.split(" ", 1)
    assert encode(line) == int(expected, 16)


def test_labels():
    assert assemble("loop: jal ra,end # forward\n beq zero,zero,loop\nend: ecall") == [
        0x008000ef, 0xfe000ee3, 0x73]


@pytest.mark.parametrize("line", [
    "addi x0,x0,-2049", "ori ra,ra,2048", "srai ra,sp,32", "slli ra,sp,-1",
    "lw ra,2048(sp)", "sw ra,-2049(sp)", "sw ra,4", "jal ra,1048576",
    "jal ra,-1048578", "jal ra,3", "beq ra,ra,-4098", "blt sp,sp,4096",
    "lui ra,1048576", "acc_status x32", "matmul_tile x0", "acc_status",
    "fence_acc ra", "foo", "jal ra,missing", "a: a: ecall", "add x1,,x2",
    "fence wr,w", "jalr ra,sp,", "addi ra,sp,bad",
])
def test_reject(line):
    with pytest.raises(ValueError, match="line 2"):
        assemble("# test\n" + line)


def test_images(tmp_path):
    path = tmp_path / "demo.s"
    path.write_text("dma_load\nfence_acc\nacc_status a0")
    script = Path(__file__).resolve().parents[1]/"compiler/assembler.py"
    subprocess.run([sys.executable, script, path], check=True)
    assert path.with_suffix(".hex").read_text() == "0000400b\n0000600b\n0000750b\n"
    assert path.with_suffix(".bin").read_bytes() == bytes.fromhex("0b4000000b6000000b750000")
