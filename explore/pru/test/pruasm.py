"""D2 pru: instruction encoder, host-port frames and a cycle-exact reference model of the core.

The model is the instruction set's specification in executable form: the RTL must match it clock for clock.
Keep it in step with explore/pru/src/pru_core.v. Host frames are the same as D1's (explore/pio/test/pioasm.py).
"""

AW = 5
DEPTH = 1 << AW
LDI, ALU, ADDI, SHIFT, PIN, PINW, BRA, DJNZ, WAIT, PULL, PUSH, DELAY = range(12)
ALWAYS, ZERO, NONZERO, CARRY, NOCARRY = 0, 1, 2, 3, 4
IN_ZERO, IN_C, IN_PIN = 0, 1, 2
CLR, SET, EQ_C, NOT_C = 0, 1, 2, 3
FIFO_DEPTH = 4
PIN_HIGH, PIN_LOW = 5, 6
ADD, SUB, AND, OR, XOR, MOV = range(6)
W_PINS, W_DIRS, R_PINS = 0, 1, 2


def _w(op, a=0, b=0, imm=0):
    assert 0 <= op < 16 and 0 <= a < 8 and 0 <= b < 8 and 0 <= imm < (1 << 14)
    return (op << 20) | (a << 17) | (b << 14) | imm


def ldi(rd, value):
    return _w(LDI, rd, 0, value)


def addi(rd, value):
    assert -8192 <= value < 8192
    return _w(ADDI, rd, 0, value & 0x3FFF)


def pin_set(pin, value, direction=False):
    """value: 0 / 1, or the modes CLR, SET, EQ_C (pin = C), NOT_C (pin = not C)."""
    assert 0 <= pin < 8 and value in (CLR, SET, EQ_C, NOT_C)
    return _w(PIN, 0, 0, (int(direction) << 5) | (value << 3) | pin)


def shift(rd, left=False, bit_in=IN_ZERO, pin=0):
    return _w(SHIFT, rd, 0, (pin << 3) | (bit_in << 1) | int(left))


def alu(rd, rs, op):
    return _w(ALU, rd, rs, op)


def pinw(r, mode):
    """W_PINS: pins = r[7:0]; W_DIRS: directions = r[7:0]; R_PINS: r = pins (synchronised)."""
    return _w(PINW, r, 0, mode)


def wait(pin, level):
    return _w(WAIT, 0, 0, (level << 3) | pin)


def bra_pin(target, pin, high=True):
    return _w(BRA, 0, 0, (pin << 9) | ((PIN_HIGH if high else PIN_LOW) << 6) | target)


def pull(rd):
    return _w(PULL, rd)


def push(rs):
    return _w(PUSH, rs)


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


def write_fifo(*words):
    out = [0x03]
    for w in words:
        out += [(w >> 24) & 0xFF, (w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]
    return out


def read_fifo(nwords):
    return [0x04] + [0] * (4 * nwords)


def words_from_read(reply):
    b = reply[1:]
    return [(b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3] for i in range(0, len(b), 4)]


# ---- reference model ----

class Core:
    def __init__(self, program, fifo=(), pins_in=None):
        self.imem = list(program) + [0] * (DEPTH - len(program))
        self.pc = 0
        self.r = [0] * 8
        self.c = 0
        self.fifo, self.rx = list(fifo), []
        self.pins_in = pins_in or (lambda t: 0)
        self.t = 0
        self.pins_out = self.pins_oe = 0
        self.wait = None  # clocks left in a DELAY

    def step(self):
        t, self.t = self.t, self.t + 1
        w = self.imem[self.pc]
        op, a, b, imm = w >> 20, (w >> 17) & 7, (w >> 14) & 7, w & 0x3FFF
        if (op == PULL and not self.fifo) or (op == PUSH and len(self.rx) >= FIFO_DEPTH):
            return  # stall
        if op == WAIT and ((self.pins_in(t) >> (imm & 7)) & 1) != (imm >> 3) & 1:
            return  # stall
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
        elif op == ALU and a:
            x, y, f = self.r[a], self.r[b], imm & 7
            res = {ADD: x + y, SUB: x - y, AND: x & y, OR: x | y, XOR: x ^ y, MOV: y}.get(f, x)
            self.r[a] = res & 0xFFFF
        elif op == PINW:
            m = imm & 3
            if m == W_PINS:
                self.pins_out = self.r[a] & 0xFF
            elif m == W_DIRS:
                self.pins_oe = self.r[a] & 0xFF
            elif m == R_PINS and a:
                self.r[a] = self.pins_in(t) & 0xFF
        elif op == ADDI and a:
            self.r[a] = (self.r[a] + (imm - (1 << 14) if imm & 0x2000 else imm)) & 0xFFFF
        elif op == SHIFT:
            src = (imm >> 1) & 3
            bit_in = self.c if src == IN_C else ((self.pins_in(t) >> ((imm >> 3) & 7)) & 1 if src == IN_PIN else 0)
            v = self.r[a]
            if imm & 1:
                self.c, v = (v >> 15) & 1, ((v << 1) | bit_in) & 0xFFFF
            else:
                self.c, v = v & 1, (v >> 1) | (bit_in << 15)
            if a:
                self.r[a] = v
        elif op == PULL:
            word = self.fifo.pop(0)
            if a:
                self.r[a] = word & 0xFFFF
        elif op == PUSH:
            self.rx.append(self.r[a])
        elif op == PIN:
            bit = 1 << (imm & 7)
            mode = (imm >> 3) & 3
            v = mode if mode < 2 else (self.c ^ (mode & 1))
            if imm & 0x20:
                self.pins_oe = (self.pins_oe | bit) if v else (self.pins_oe & ~bit)
            else:
                self.pins_out = (self.pins_out | bit) if v else (self.pins_out & ~bit)
        elif op == BRA:
            cond, rb = (imm >> 6) & 7, self.r[b]
            pin = (self.pins_in(t) >> ((imm >> 9) & 7)) & 1
            if {ALWAYS: True, ZERO: rb == 0, NONZERO: rb != 0, CARRY: self.c == 1,
                    NOCARRY: self.c == 0, PIN_HIGH: pin == 1, PIN_LOW: pin == 0}.get(cond, False):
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
