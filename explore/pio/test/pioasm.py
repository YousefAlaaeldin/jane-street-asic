"""D1 pio: instruction encoder, host-port frames and a cycle-exact reference model of the engine.

The reference model is the instruction set's specification in executable form: the RTL must match it clock for clock.
Keep it in step with explore/pio/README.md and explore/pio/src/pio_engine.v.
"""

AW = 6  # 64 words (R098)
DEPTH = 1 << AW

OP_JMP, OP_SET, OP_PULL, OP_OUT, OP_IN, OP_PUSH, OP_WAIT = 0, 1, 2, 3, 4, 5, 6
ALWAYS, X_ZERO, X_DEC, Y_ZERO, Y_DEC, PIN = 0, 1, 2, 3, 4, 5
PINS, PINDIRS, X, Y, NULL = 0, 1, 2, 3, 4     # destinations
SRC_PINS, SRC_X, SRC_Y, SRC_ZEROS = 0, 1, 2, 3  # IN sources
FIFO_DEPTH = 4


def _word(op: int, delay: int, side: int, arg: int) -> int:
    assert 0 <= op < 16 and 0 <= delay < 256 and 0 <= side < 4 and 0 <= arg < 1024
    return (op << 20) | (delay << 12) | (side << 10) | arg


def jmp(target: int, cond: int = ALWAYS, delay: int = 0, side: int = 0) -> int:
    """Target bits [4:0] in operand [4:0], target bit 5 in operand [8] (R098: a spare bit, so 32-word programs keep
    their encoding)."""
    assert 0 <= target < DEPTH and 0 <= cond < 8
    return _word(OP_JMP, delay, side, ((target >> 5) << 8) | (cond << 5) | (target & 0x1F))


def set_(dest: int, value: int, delay: int = 0, side: int = 0) -> int:
    assert 0 <= dest < 4 and 0 <= value < 256
    return _word(OP_SET, delay, side, (dest << 8) | value)


def pull(delay: int = 0, side: int = 0) -> int:
    """OSR = next TX FIFO word; stalls while the TX FIFO is empty."""
    return _word(OP_PULL, delay, side, 0)


def out(dest: int, bits: int, delay: int = 0, side: int = 0) -> int:
    """Shift `bits` (1-32) out of the OSR to dest (PINS, PINDIRS, X, Y, NULL)."""
    assert 0 <= dest < 8 and 1 <= bits <= 32
    return _word(OP_OUT, delay, side, (dest << 5) | (bits & 0x1F))  # 32 is encoded as 0


def in_(src: int, bits: int, delay: int = 0, side: int = 0) -> int:
    """Shift `bits` (1-32) of src (SRC_PINS, SRC_X, SRC_Y, SRC_ZEROS) into the ISR."""
    assert 0 <= src < 8 and 1 <= bits <= 32
    return _word(OP_IN, delay, side, (src << 5) | (bits & 0x1F))


def push(delay: int = 0, side: int = 0) -> int:
    """RX FIFO <= ISR, ISR = 0; stalls while the RX FIFO is full."""
    return _word(OP_PUSH, delay, side, 0)


def wait(level: int, index: int, delay: int = 0, side: int = 0) -> int:
    """Stall until input pin (in_base + index) mod 8, as synchronised, equals level."""
    assert level in (0, 1) and 0 <= index < 8
    return _word(OP_WAIT, delay, side, (level << 7) | index)


def nop(delay: int = 0, side: int = 0, op: int = 15) -> int:
    """A reserved opcode: executes as a no-op taking 1 + delay clocks."""
    return _word(op, delay, side, 0)


# ---- host port frames (SPI mode 0 bytes) ----

def write_imem(program, addr: int = 0) -> list[int]:
    out_ = [0x01, addr]
    for w in program:
        out_ += [(w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]
    return out_


def write_reg(index: int, *values: int) -> list[int]:
    return [0x02, index, *values]


def write_fifo(*words: int) -> list[int]:
    out_ = [0x03]
    for w in words:
        out_ += [(w >> 24) & 0xFF, (w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]
    return out_


def read_fifo(nwords: int) -> list[int]:
    return [0x04] + [0] * (4 * nwords)


def words_from_read(reply: list[int]) -> list[int]:
    """The RX words in the MISO bytes returned for a read_fifo frame."""
    b = reply[1:]
    return [(b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3] for i in range(0, len(b), 4)]


def setcfg(base: int, count: int) -> int:
    assert 0 <= base < 8 and 1 <= count <= 8
    return ((count & 0xF) << 4) | base


def sidecfg(base: int = 0, count: int = 0, dirs: bool = False) -> int:
    assert 0 <= base < 8 and 0 <= count <= 2
    return (int(dirs) << 7) | (count << 4) | base


# ---- reference model ----

class Engine:
    """Cycle-exact model of one engine. step() advances one clock; pins_out/pins_oe are the values after it.

    `pins_in(t)` gives the synchronised input pins the engine sees in clock t (t counts step() calls from 0).
    """

    def __init__(self, program, base: int = 0, count: int = 8, out_base: int = 0, out_count: int = 8,
                 shift_right: bool = True, in_base: int = 0, in_right: bool = True, side_base: int = 0,
                 side_count: int = 0, side_dirs: bool = False, jmp_pin: int = 0, clkdiv: int = 0, fifo=(),
                 pins_in=None):
        self.imem = list(program) + [0] * (DEPTH - len(program))
        self.base, self.count = base, count
        self.out_base, self.out_count, self.shift_right = out_base, out_count, shift_right
        self.in_base, self.in_right = in_base, in_right
        self.side_base, self.side_count, self.side_dirs = side_base, side_count, side_dirs
        self.jmp_pin, self.div = jmp_pin, max(clkdiv, 1)
        self.fifo = list(fifo)
        self.rx: list[int] = []
        self.pins_in = pins_in or (lambda t: 0)
        self.t = 0
        self.pc = self.delay = self.x = self.y = self.osr = self.isr = 0
        self.pins_out = self.pins_oe = 0

    @staticmethod
    def _win(base: int, count: int, value: int, old: int) -> int:
        cmask = (1 << count) - 1
        mask = ((cmask << base) | (cmask >> (8 - base))) & 0xFF
        v = value & cmask
        val = ((v << base) | (v >> (8 - base))) & 0xFF
        return (old & ~mask) | (val & mask)

    def _rot(self, t: int) -> int:
        p = self.pins_in(t) & 0xFF
        return ((p >> self.in_base) | (p << (8 - self.in_base))) & 0xFF

    def step(self) -> None:
        t, self.t = self.t, self.t + 1
        if t % self.div:
            return  # between clock-divider ticks
        if self.delay:
            self.delay -= 1
            return
        w = self.imem[self.pc]
        op, delay, side, arg = w >> 20, (w >> 12) & 0xFF, (w >> 10) & 3, w & 0x3FF
        stall = (op == OP_PULL and not self.fifo) or (op == OP_PUSH and len(self.rx) >= FIFO_DEPTH)
        if op == OP_WAIT:
            pin = (self.in_base + (arg & 7)) & 7
            stall = ((self.pins_in(t) >> pin) & 1) != (arg >> 7) & 1
        if stall:
            self._side(side)  # side-set applies while stalled
            return
        self.delay = delay
        self.pc = (self.pc + 1) % DEPTH
        sel, n = arg >> 5, (arg & 0x1F) or 32
        mask_n = (1 << n) - 1
        if op == OP_JMP:
            sel &= 7  # cond is [7:5]; [8] is target bit 5 (R098)
            take = {ALWAYS: True, X_ZERO: self.x == 0, X_DEC: self.x != 0,
                    Y_ZERO: self.y == 0, Y_DEC: self.y != 0,
                    PIN: (self._rot(t) >> self.jmp_pin) & 1 == 1}.get(sel, False)
            if sel == X_DEC:
                self.x = (self.x - 1) & 0xFFFF
            if sel == Y_DEC:
                self.y = (self.y - 1) & 0xFFFF
            if take:
                self.pc = (((arg >> 8) & 1) << 5 | (arg & 0x1F)) & (DEPTH - 1)
        elif op == OP_SET:
            dest, value = arg >> 8, arg & 0xFF
            if dest == PINS:
                self.pins_out = self._win(self.base, self.count, value, self.pins_out)
            elif dest == PINDIRS:
                self.pins_oe = self._win(self.base, self.count, value, self.pins_oe)
            elif dest == X:
                self.x = value
            else:
                self.y = value
        elif op == OP_PULL:
            self.osr = self.fifo.pop(0)
        elif op == OP_OUT:
            if self.shift_right:
                bits, self.osr = self.osr & mask_n, (self.osr >> n) & 0xFFFFFFFF
            else:
                bits, self.osr = (self.osr >> (32 - n)) & mask_n, (self.osr << n) & 0xFFFFFFFF
            if sel == PINS:
                self.pins_out = self._win(self.out_base, self.out_count, bits, self.pins_out)
            elif sel == PINDIRS:
                self.pins_oe = self._win(self.out_base, self.out_count, bits, self.pins_oe)
            elif sel == X:
                self.x = bits & 0xFFFF
            elif sel == Y:
                self.y = bits & 0xFFFF
        elif op == OP_IN:
            src = {SRC_PINS: self._rot(t), SRC_X: self.x, SRC_Y: self.y}.get(sel, 0)
            bits = src & mask_n
            if n == 32:
                self.isr = bits
            elif self.in_right:
                self.isr = ((self.isr >> n) | (bits << (32 - n))) & 0xFFFFFFFF
            else:
                self.isr = ((self.isr << n) | bits) & 0xFFFFFFFF
        elif op == OP_PUSH:
            self.rx.append(self.isr)
            self.isr = 0
        self._side(side)

    def _side(self, side: int) -> None:
        if self.side_count:
            if self.side_dirs:
                self.pins_oe = self._win(self.side_base, self.side_count, side, self.pins_oe)
            else:
                self.pins_out = self._win(self.side_base, self.side_count, side, self.pins_out)

    def trace(self, cycles: int) -> list[tuple[int, int]]:
        out_ = []
        for _ in range(cycles):
            self.step()
            out_.append((self.pins_out, self.pins_oe))
        return out_
