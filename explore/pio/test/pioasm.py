"""D1 pio: instruction encoder, host-port frames and a cycle-exact reference model of the engine.

The reference model is the instruction set's specification in executable form: the RTL must match it clock for clock.
Keep it in step with explore/pio/README.md and explore/pio/src/pio_engine.v.
"""

AW = 5
DEPTH = 1 << AW

OP_JMP, OP_SET = 0, 1
ALWAYS, X_ZERO, X_DEC, Y_ZERO, Y_DEC = 0, 1, 2, 3, 4
PINS, PINDIRS, X, Y = 0, 1, 2, 3


def _word(op: int, delay: int, arg: int) -> int:
    assert 0 <= op < 16 and 0 <= delay < 256 and 0 <= arg < 4096
    return (op << 20) | (delay << 12) | arg


def jmp(target: int, cond: int = ALWAYS, delay: int = 0) -> int:
    assert 0 <= target < DEPTH and 0 <= cond < 8
    return _word(OP_JMP, delay, (cond << 9) | target)


def set_(dest: int, value: int, delay: int = 0) -> int:
    assert 0 <= dest < 4 and 0 <= value < 1024
    return _word(OP_SET, delay, (dest << 10) | value)


def nop(delay: int = 0, op: int = 15) -> int:
    """A reserved opcode: executes as a no-op taking 1 + delay clocks."""
    return _word(op, delay, 0)


# ---- host port frames (SPI mode 0 bytes) ----

def write_imem(program, addr: int = 0) -> list[int]:
    out = [0x01, addr]
    for w in program:
        out += [(w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]
    return out


def write_reg(index: int, *values: int) -> list[int]:
    return [0x02, index, *values]


def setcfg(base: int, count: int) -> int:
    assert 0 <= base < 8 and 1 <= count <= 8
    return ((count & 0xF) << 4) | base


# ---- reference model ----

class Engine:
    """Cycle-exact model of one engine. step() advances one clock; pins_out/pins_oe are the values after it."""

    def __init__(self, program, base: int = 0, count: int = 8):
        self.imem = list(program) + [0] * (DEPTH - len(program))
        self.base, self.count = base, count
        self.pc = self.delay = self.x = self.y = 0
        self.pins_out = self.pins_oe = 0

    def _window(self, value: int, old: int) -> int:
        cmask = (1 << self.count) - 1
        mask = ((cmask << self.base) | (cmask >> (8 - self.base))) & 0xFF
        v = value & cmask
        val = ((v << self.base) | (v >> (8 - self.base))) & 0xFF
        return (old & ~mask) | (val & mask)

    def step(self) -> None:
        if self.delay:
            self.delay -= 1
            return
        w = self.imem[self.pc]
        op, delay, arg = w >> 20, (w >> 12) & 0xFF, w & 0xFFF
        self.delay = delay
        self.pc = (self.pc + 1) % DEPTH
        if op == OP_JMP:
            cond, target = arg >> 9, arg & (DEPTH - 1)
            take = {ALWAYS: True, X_ZERO: self.x == 0, X_DEC: self.x != 0,
                    Y_ZERO: self.y == 0, Y_DEC: self.y != 0}.get(cond, False)
            if cond == X_DEC:
                self.x = (self.x - 1) & 0xFFFF
            if cond == Y_DEC:
                self.y = (self.y - 1) & 0xFFFF
            if take:
                self.pc = target
        elif op == OP_SET:
            dest, value = arg >> 10, arg & 0x3FF
            if dest == PINS:
                self.pins_out = self._window(value, self.pins_out)
            elif dest == PINDIRS:
                self.pins_oe = self._window(value, self.pins_oe)
            elif dest == X:
                self.x = value
            else:
                self.y = value

    def trace(self, cycles: int) -> list[tuple[int, int]]:
        out = []
        for _ in range(cycles):
            self.step()
            out.append((self.pins_out, self.pins_oe))
        return out
