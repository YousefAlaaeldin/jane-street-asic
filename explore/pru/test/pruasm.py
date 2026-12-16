"""D2 pru: instruction encoder, host-port frames and a cycle-exact reference model of the core.

The model is the instruction set's specification in executable form: the RTL must match it clock for clock.
Keep it in step with explore/pru/src/pru_core.v. Host frames are the same as D1's (explore/pio/test/pioasm.py).
"""

AW = 5
DEPTH = 1 << AW
LDI, ALU, ADDI, SHIFT, PIN, PINW, BRA, DJNZ, WAIT, PULL, PUSH, DELAY = range(12)
ALWAYS, ZERO, NONZERO = 0, 1, 2


def _w(op, a=0, b=0, imm=0):
    assert 0 <= op < 16 and 0 <= a < 8 and 0 <= b < 8 and 0 <= imm < (1 << 14)
    return (op << 20) | (a << 17) | (b << 14) | imm


def ldi(rd, value):
    return _w(LDI, rd, 0, value)


def addi(rd, value):
    assert -8192 <= value < 8192
    return _w(ADDI, rd, 0, value & 0x3FFF)


def pin_set(pin, value, direction=False):
    assert 0 <= pin < 8 and value in (0, 1)
    return _w(PIN, 0, 0, (int(direction) << 5) | (value << 3) | pin)


def bra(target, cond=ALWAYS, rs=0):
    assert 0 <= target < DEPTH
    return _w(BRA, 0, rs, (cond << 6) | target)


def djnz(rd, target):
    return _w(DJNZ, rd, 0, target)


def delay(n):
    """1 + n clocks in all."""
    return _w(DELAY, 0, 0, n)


def nop():
    return _w(15)


# ---- host frames (same as D1) ----

def write_imem(program, addr=0):
    out = [0x01, addr]
    for w in program:
        out += [(w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]
    return out


def write_reg(index, *values):
    return [0x02, index, *values]


# ---- reference model ----

class Core:
    def __init__(self, program):
        self.imem = list(program) + [0] * (DEPTH - len(program))
        self.pc = 0
        self.r = [0] * 8
        self.pins_out = self.pins_oe = 0
        self.wait = None  # clocks left in a DELAY

    def step(self):
        w = self.imem[self.pc]
        op, a, b, imm = w >> 20, (w >> 17) & 7, (w >> 14) & 7, w & 0x3FFF
        if op == DELAY and imm:
            if self.wait is None:
                self.wait = imm
                return
            self.wait -= 1
            if self.wait:
                return
            self.wait = None
        nxt = (self.pc + 1) % DEPTH
        if op == LDI and a:
            self.r[a] = imm
        elif op == ADDI and a:
            self.r[a] = (self.r[a] + (imm - (1 << 14) if imm & 0x2000 else imm)) & 0xFFFF
        elif op == PIN:
            bit = 1 << (imm & 7)
            v = (imm >> 3) & 1
            if imm & 0x20:
                self.pins_oe = (self.pins_oe | bit) if v else (self.pins_oe & ~bit)
            else:
                self.pins_out = (self.pins_out | bit) if v else (self.pins_out & ~bit)
        elif op == BRA:
            cond, rb = (imm >> 6) & 7, self.r[b]
            if {ALWAYS: True, ZERO: rb == 0, NONZERO: rb != 0}.get(cond, False):
                nxt = imm & (DEPTH - 1)
        elif op == DJNZ:
            v = (self.r[a] - 1) & 0xFFFF
            if a:
                self.r[a] = v
            if v != 0:
                nxt = imm & (DEPTH - 1)
        self.pc = nxt

    def trace(self, cycles):
        out = []
        for _ in range(cycles):
            self.step()
            out.append((self.pins_out, self.pins_oe))
        return out
