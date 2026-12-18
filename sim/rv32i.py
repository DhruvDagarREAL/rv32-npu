"""Independent retirement oracle for legal, unprivileged RV32I test programs."""
MASK = (1 << 32) - 1


def signed(x, bits=32):
    sign = 1 << (bits - 1)
    return (x ^ sign) - sign


class RV32I:
    def __init__(self, ram):
        self.pc = 0
        self.regs = [0]*32
        self.ram = bytearray(ram)

    def step(self):
        pc = self.pc
        w = int.from_bytes(self.ram[pc:pc+4], "little")
        op, f, rd = w & 127, (w >> 12) & 7, (w >> 7) & 31
        x = self.regs[(w >> 15) & 31]
        y = self.regs[(w >> 20) & 31]
        imm = signed(w >> 20, 12)
        next_pc = pc + 4
        result = None
        if op in (0x37, 0x17):
            result = (w & 0xfffff000) + (pc if op == 0x17 else 0)
        elif op in (0x13, 0x33):
            if op == 0x13:
                y = imm & MASK
            amt = y & 31
            alt = (w >> 25) == 32
            result = (
                x-y if op == 0x33 and alt else x+y,
                x << amt, int(signed(x) < signed(y)), int(x < y),
                x ^ y, (signed(x) if alt else x) >> amt, x | y, x & y
            )[f]
        elif op == 0x63:
            delta = signed(((w >> 31) << 12) | (((w >> 7) & 1) << 11) |
                           (((w >> 25) & 63) << 5) | ((w >> 7) & 30), 13)
            if {0: x == y, 1: x != y, 4: signed(x) < signed(y),
                5: signed(x) >= signed(y), 6: x < y, 7: x >= y}[f]:
                next_pc = pc + delta
        elif op == 0x6f:
            result = pc + 4
            next_pc = pc + signed(((w >> 31) << 20) | (w & 0xff000) |
                                  ((w >> 9) & 2048) | ((w >> 20) & 2046), 21)
        elif op == 0x67:
            result, next_pc = pc + 4, (x + imm) & ~1
        elif op in (3, 0x23):
            size = 1 << (f & 3)
            offset = imm if op == 3 else signed((w >> 25)*32 + rd, 12)
            addr = (x + offset) & MASK
            assert addr % size == 0 and addr+size <= len(self.ram)
            if op == 3:
                result = int.from_bytes(self.ram[addr:addr+size], "little", signed=f < 4)
            else:
                self.ram[addr:addr+size] = y.to_bytes(4, "little")[:size]
        elif op != 15:
            raise ValueError(f"unsupported oracle word {w:08x}")
        if result is not None and rd:
            self.regs[rd] = result & MASK
        self.pc = next_pc & MASK
        return pc, w
