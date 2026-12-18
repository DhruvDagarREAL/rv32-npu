"""Two-pass assembler for flat, little-endian RV32I programs."""
import argparse
from pathlib import Path
import re
import struct

CUSTOM = "matmul_tile vec_relu vec_add_bias requant dma_load dma_store fence_acc acc_status".split()
REGS = dict(zip("zero ra sp gp tp t0 t1 t2 s0 s1 a0 a1 a2 a3 a4 a5 a6 a7 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 t3 t4 t5 t6".split(), range(32)))
REGS.update({f"x{i}": i for i in range(32)}, fp=8)
R = "add sll slt sltu xor srl or and".split()
I = {name+"i": i for i, name in enumerate(R) if i not in (1, 5, 3)}
I["sltiu"] = 3
LOAD = dict(lb=0, lh=1, lw=2, lbu=4, lhu=5)
STORE = dict(sb=0, sh=1, sw=2)
BRANCH = dict(beq=0, bne=1, blt=4, bge=5, bltu=6, bgeu=7)
LABEL = r"[A-Za-z_.$][\w.$]*"


def reg(token):
    if token.lower() not in REGS:
        raise ValueError(f"invalid register {token!r}")
    return REGS[token.lower()]


def number(token):
    try:
        return int(token, 0)
    except ValueError:
        raise ValueError(f"invalid integer {token!r}") from None


def field(value, bits, signed=True):
    limit = 1 << (bits - int(signed))
    if not (-limit if signed else 0) <= value < limit:
        raise ValueError(f"{value} outside {'signed' if signed else 'unsigned'} {bits}-bit range")
    return value & ((1 << bits) - 1)


def encode(line, pc=0, labels=None):
    parts = line.strip().split(None, 1)
    if not parts:
        raise ValueError("missing mnemonic")
    m = parts[0].lower()
    a = [s.strip() for s in parts[1].split(",")] if len(parts) > 1 else []

    def count(n):
        if len(a) != n or not all(a):
            raise ValueError(f"{m} expects {n} comma-separated operands")

    if m in CUSTOM:
        count(int(m == "acc_status"))
        return CUSTOM.index(m) << 12 | (reg(a[0]) << 7 if a else 0) | 11
    if m in ("ecall", "ebreak"):
        count(0)
        return 0x73 if m == "ecall" else 0x100073
    if m == "fence":
        if not a:
            a = ["iorw", "iorw"]
        count(2)
        def mask(s):
            if s == "0":
                return 0
            if not re.fullmatch("i?o?r?w?", s.lower()):
                raise ValueError("expected ordered iorw subset or 0")
            return sum(8 >> "iorw".index(c) for c in s.lower())
        return mask(a[0]) << 24 | mask(a[1]) << 20 | 15
    if m in ("lui", "auipc"):
        count(2)
        return field(number(a[1]), 20, False) << 12 | reg(a[0]) << 7 | (55 if m == "lui" else 23)
    if m in BRANCH or m == "jal":
        jump = m == "jal"
        count(2 if jump else 3)
        target = a[-1]
        if re.fullmatch(LABEL, target):
            if labels is None or target not in labels:
                raise ValueError(f"undefined label {target}")
            offset = labels[target] - pc
        else:
            offset = number(target)
        if offset % 2:
            raise ValueError("offset must be even")
        v = field(offset, 21 if jump else 13)
        if jump:
            return ((v >> 20) << 31 | (v & 0x7fe) << 20 | (v & 0x800) << 9 |
                    (v & 0xff000) | reg(a[0]) << 7 | 0x6f)
        return ((v >> 12) << 31 | (v & 0x7e0) << 20 | reg(a[1]) << 20 |
                reg(a[0]) << 15 | BRANCH[m] << 12 | (v & 30) << 7 | (v & 2048) >> 4 | 99)
    if m in LOAD or m in STORE or m == "jalr":
        if m == "jalr" and len(a) == 3:
            count(3)
            base, offset = a[1:]
        else:
            count(2)
            match = re.fullmatch(r"([^()]*)\(\s*(\w+)\s*\)", a[1])
            if not match:
                raise ValueError("expected offset(base)")
            offset, base = match.groups()
        v = field(number(offset.strip() or "0"), 12)
        r = reg(a[0])
        addr = reg(base) << 15
        if m in STORE:
            return (v & 0xfe0) << 20 | r << 20 | addr | STORE[m] << 12 | (v & 31) << 7 | 35
        return v << 20 | addr | LOAD.get(m, 0) << 12 | r << 7 | (103 if m == "jalr" else 3)
    if m in R or m in I or m in ("sub", "sra", "slli", "srli", "srai"):
        count(3)
        common = reg(a[0]) << 7 | reg(a[1]) << 15
        if m in I:
            return field(number(a[2]), 12) << 20 | common | I[m] << 12 | 19
        shift = m.endswith("i")
        name = m.removesuffix("i")
        f3 = R.index({"sub": "add", "sra": "srl"}.get(name, name))
        rhs = field(number(a[2]), 5, False) if shift else reg(a[2])
        return (int(name in ("sub", "sra")) << 30 | rhs << 20 | common |
                f3 << 12 | (19 if shift else 51))
    raise ValueError(f"unknown instruction {m!r}")


def assemble(source):
    labels, lines, words = {}, [], []
    for n, raw in enumerate(source.splitlines(), 1):
        line = re.split(r"#|;|//", raw)[0].strip()
        while ":" in line:
            name, line = map(str.strip, line.split(":", 1))
            if not re.fullmatch(LABEL, name) or name in labels:
                raise ValueError(f"line {n}: invalid or duplicate label {name!r}")
            labels[name] = 4 * len(lines)
        if line:
            lines.append((n, line))
    for n, line in lines:
        try:
            words.append(encode(line, len(words)*4, labels))
        except ValueError as err:
            raise ValueError(f"line {n}: {line}: {err}") from None
    return words


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="output prefix")
    args = parser.parse_args()
    prefix = str(args.output or args.source.with_suffix(""))
    try:
        words = assemble(args.source.read_text())
        Path(prefix+".bin").write_bytes(b"".join(struct.pack("<I", w) for w in words))
        Path(prefix+".hex").write_text("".join(f"{w:08x}\n" for w in words))
    except (ValueError, OSError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
