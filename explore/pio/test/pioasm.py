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
    Counts take the values the registers can hold, as on the RTL: a pin count of 0 or over 8 is 8, a side count of 3 is 2.
    """

    def __init__(self, program, base: int = 0, count: int = 8, out_base: int = 0, out_count: int = 8,
                 shift_right: bool = True, in_base: int = 0, in_right: bool = True, side_base: int = 0,
                 side_count: int = 0, side_dirs: bool = False, jmp_pin: int = 0, clkdiv: int = 0, fifo=(),
                 pins_in=None):
        self.imem = list(program) + [0] * (DEPTH - len(program))
        self.base, self.count = base, count if 1 <= count <= 8 else 8
        self.out_base, self.out_count, self.shift_right = out_base, out_count if 1 <= out_count <= 8 else 8, shift_right
        self.in_base, self.in_right = in_base, in_right
        self.side_base, self.side_count, self.side_dirs = side_base, min(side_count, 2), side_dirs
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
        sel, n = (arg >> 5) & 7, (arg & 0x1F) or 32   # as the RTL: OUT and IN ignore [9:8] (R185)
        mask_n = (1 << n) - 1
        if op == OP_JMP:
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


# ---- text assembler and disassembler (R111, C0) ----
#
# One instruction per line, PIO-like:   [label:] mnemonic operands [side N] [[delay]]
#   jmp [cond,] target      cond: !x  x--  !y  y--  pin   (target: a label, a number or an expression)
#   set pins|pindirs|x|y, value
#   pull                    always waits for a TX word (no ifempty/noblock forms)
#   out pins|pindirs|x|y|null, bits      (1-32)
#   in pins|x|y|null, bits               (null shifts in zeros; 1-32)
#   push                    always waits for room in the RX FIFO
#   wait 0|1 pin index      index is relative to INCFG's base (mod 8)
#   nop                     a reserved opcode (15), not a MOV
#   .word value             any raw 24-bit word (fields with no name, e.g. JMP cond 6-7, reserved opcodes 7-14)
#   .config NAME=.. ...     the registers the program needs (R188): no word, see config_registers below
#   .define NAME value      a constant for later expressions; a value passed in `defines` (or -D on the command
#                           line) replaces the text's, so a file's .define lines are its defaults
# Comments start with ';' (or '//' at the start of a line: inside a line '//' is integer division). Expressions: integers (0x.., 0b..), names (labels and .define constants),
# + - * // % and parentheses. Mnemonics and operand keywords are case-insensitive; labels and names are not.

import ast as _ast
import re as _re

_JMP_CONDS = {"!x": X_ZERO, "x--": X_DEC, "!y": Y_ZERO, "y--": Y_DEC, "pin": PIN}
_SET_DESTS = {"pins": PINS, "pindirs": PINDIRS, "x": X, "y": Y}
_OUT_DESTS = {"pins": PINS, "pindirs": PINDIRS, "x": X, "y": Y, "null": NULL}
_IN_SRCS = {"pins": SRC_PINS, "x": SRC_X, "y": SRC_Y, "null": SRC_ZEROS}
_NAME = _re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")


class AsmError(ValueError):
    pass


def _eval(expr: str, names: dict, where: str) -> int:
    def ev(n):
        if isinstance(n, _ast.Expression):
            return ev(n.body)
        if isinstance(n, _ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, _ast.Name):
            if n.id not in names:
                raise AsmError(f"{where}: unknown name {n.id!r}")
            return names[n.id]
        if isinstance(n, _ast.UnaryOp) and isinstance(n.op, (_ast.USub, _ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, _ast.USub) else v
        if isinstance(n, _ast.BinOp):
            ops = {_ast.Add: lambda a, b: a + b, _ast.Sub: lambda a, b: a - b, _ast.Mult: lambda a, b: a * b,
                   _ast.FloorDiv: lambda a, b: a // b, _ast.Mod: lambda a, b: a % b}
            f = ops.get(type(n.op))
            if f:
                return f(ev(n.left), ev(n.right))
        raise AsmError(f"{where}: bad expression {expr!r}")
    try:
        tree = _ast.parse(expr.strip(), mode="eval")
    except SyntaxError:
        raise AsmError(f"{where}: bad expression {expr!r}") from None
    return ev(tree)


def _split_line(line: str):
    """-> (labels, body) with comments removed."""
    line = line.split(";", 1)[0].strip()
    if line.startswith("//"):
        return [], ""
    labels = []
    while True:
        m = _re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", line)
        if not m or line.startswith("."):
            break
        labels.append(m.group(1))
        line = m.group(2).strip()
    return labels, line


def _opts(body: str, where: str):
    """Strip the trailing `side N` and `[delay]` (either order) -> (body, side expr, delay expr)."""
    side = delay = None
    for _ in range(2):
        m = _re.search(r"\[([^\]]*)\]\s*$", body)
        if m and delay is None:
            delay, body = m.group(1), body[:m.start()].rstrip()
            continue
        m = _re.search(r"\bside\s+([^\s\[\]]+)\s*$", body, _re.I)
        if m and side is None:
            side, body = m.group(1), body[:m.start()].rstrip()
            continue
    if "[" in body or _re.search(r"\bside\b", body, _re.I):
        raise AsmError(f"{where}: side and [delay] must end the line")
    return body, side, delay


def assemble_text(src: str, defines: dict | None = None):
    """Assemble D1 program text -> (words, labels). `defines` replace the text's .define values (and may add names).
    Raises AsmError with the line number on any error."""
    lines = []          # (lineno, body) of every word-producing line
    labels: dict = {}
    given = dict(defines or {})
    names, seen = dict(given), set()
    for no, raw in enumerate(src.splitlines(), 1):
        where = f"line {no}"
        labs, body = _split_line(raw)
        for lab in labs:
            if lab in labels or lab in names or lab in seen:
                raise AsmError(f"{where}: {lab!r} defined twice")
            labels[lab] = len(lines)
        if not body:
            continue
        if body.lower().startswith(".define"):
            parts = body.split(None, 2)
            if len(parts) != 3 or not _NAME.match(parts[1]):
                raise AsmError(f"{where}: .define NAME value")
            if parts[1] in labels or parts[1] in seen:
                raise AsmError(f"{where}: {parts[1]!r} defined twice")
            seen.add(parts[1])
            if parts[1] not in given:                          # the caller's value wins (like -D)
                names[parts[1]] = _eval(parts[2], names, where)   # constants see earlier constants only
            continue
        if body.lower().startswith(".config"):
            continue                                              # config_registers reads it
        lines.append((no, body))
    if len(lines) > DEPTH:
        raise AsmError(f"{len(lines)} words: program memory holds {DEPTH}")
    names.update(labels)
    words = []
    for no, body in lines:
        where = f"line {no}"
        try:
            words.append(_assemble_one(body, names, where))
        except AssertionError:
            raise AsmError(f"{where}: field out of range: {body!r}") from None
    return words, labels


# The .config line: the values of registers 1-8, in names. Fields are separated by spaces, values are expressions
# without spaces, and a register that is not named keeps its reset value:
#   set=BASE:COUNT   out=BASE:COUNT[:left|right]   in=BASE[:left|right]   side=BASE:COUNT[:pins|dirs]   jmp=PIN   div=N
_CONFIG = {"set": (2, ()), "out": (2, ("left", "right")), "in": (1, ("left", "right")), "side": (2, ("pins", "dirs")),
           "jmp": (1, ()), "div": (1, ())}


def config_registers(src: str, defines: dict | None = None):
    """The values of registers 1-8 that program text asks for in its .config line, or None if it has none."""
    names, found = dict(defines or {}), None
    for no, raw in enumerate(src.splitlines(), 1):
        where = f"line {no}"
        _, body = _split_line(raw)
        if body.lower().startswith(".define"):
            parts = body.split(None, 2)
            if len(parts) == 3 and parts[1] not in (defines or {}):
                names[parts[1]] = _eval(parts[2], names, where)
        if not body.lower().startswith(".config"):
            continue
        if found is not None:
            raise AsmError(f"{where}: .config given twice")
        found = {}
        for field in body.split()[1:]:
            key, eq, rest = field.partition("=")
            key = key.lower()
            if not eq or key not in _CONFIG or key in found:
                raise AsmError(f"{where}: .config: bad or repeated field {field!r} (one of {', '.join(_CONFIG)})")
            n, words = _CONFIG[key]
            vals = rest.split(":")
            word = vals.pop().lower() if words and vals[-1].lower() in words else None
            if len(vals) != n:
                raise AsmError(f"{where}: .config: {key} takes {n} number(s)")
            found[key] = [_eval(v, names, where) for v in vals], word
    if found is None:
        return None
    num = lambda k, default: found[k][0] if k in found else default
    word = lambda k, default: (found[k][1] if k in found else None) or default
    div, jmp_pin, in_base = num("div", [0])[0], num("jmp", [0])[0], num("in", [0])[0]
    try:
        assert 0 <= div < 1 << 16 and 0 <= jmp_pin < 8 and 0 <= in_base < 8
        side = num("side", [0, 0])
        return [setcfg(*num("set", [0, 8])), setcfg(*num("out", [0, 8])),
                int(word("out", "right") == "right") | int(word("in", "right") == "right") << 1, in_base,
                sidecfg(*side, word("side", "pins") == "dirs"), jmp_pin, div & 0xFF, div >> 8]
    except AssertionError:
        raise AsmError(".config: value out of range") from None


def _assemble_one(body: str, names: dict, where: str) -> int:
    if body.lower().startswith(".word"):
        v = _eval(body[5:], names, where)
        if not 0 <= v < 1 << 24:
            raise AsmError(f"{where}: .word must fit 24 bits")
        return v
    body, side_e, delay_e = _opts(body, where)
    kw = dict(side=_eval(side_e, names, where) if side_e else 0, delay=_eval(delay_e, names, where) if delay_e else 0)
    parts = body.split(None, 1)
    op = parts[0].lower()
    rest = parts[1] if len(parts) > 1 else ""
    args = [a.strip() for a in rest.split(",")] if rest.strip() else []

    def need(n):
        if len(args) != n:
            raise AsmError(f"{where}: {op} takes {n} operand(s), got {len(args)}")

    def pick(table, name, what):
        k = name.lower()
        if k not in table:
            raise AsmError(f"{where}: {op}: unknown {what} {name!r} (one of {', '.join(table)})")
        return table[k]

    if op == "jmp":
        if len(args) == 1:
            return jmp(_eval(args[0], names, where), ALWAYS, **kw)
        need(2)
        return jmp(_eval(args[1], names, where), pick(_JMP_CONDS, args[0], "condition"), **kw)
    if op == "set":
        need(2)
        return set_(pick(_SET_DESTS, args[0], "destination"), _eval(args[1], names, where), **kw)
    if op == "out":
        need(2)
        return out(pick(_OUT_DESTS, args[0], "destination"), _eval(args[1], names, where), **kw)
    if op == "in":
        need(2)
        return in_(pick(_IN_SRCS, args[0], "source"), _eval(args[1], names, where), **kw)
    if op in ("pull", "push", "nop"):
        need(0)
        return {"pull": pull, "push": push, "nop": nop}[op](**kw)
    if op == "wait":
        m = _re.match(r"(\S+)\s+pin\s+(.+)$", rest.strip(), _re.I)
        if not m:
            raise AsmError(f"{where}: wait LEVEL pin INDEX")
        return wait(_eval(m.group(1), names, where), _eval(m.group(2), names, where), **kw)
    raise AsmError(f"{where}: unknown mnemonic {parts[0]!r}")


def disassemble_word(w: int) -> str:
    """One word -> text that assemble_text turns back into exactly w (`.word` where a field has no name)."""
    assert 0 <= w < 1 << 24
    op, delay, side, arg = w >> 20, (w >> 12) & 0xFF, (w >> 10) & 3, w & 0x3FF
    sel, n = (arg >> 5) & 7, (arg & 0x1F) or 32
    inv = lambda t: {v: k for k, v in t.items()}
    text = None
    if op == OP_JMP and not arg >> 9 and sel in inv(_JMP_CONDS) | {ALWAYS: None}:
        target = ((arg >> 8) & 1) << 5 | (arg & 0x1F)
        text = f"jmp {target}" if sel == ALWAYS else f"jmp {inv(_JMP_CONDS)[sel]}, {target}"
    elif op == OP_SET:
        text = f"set {inv(_SET_DESTS)[arg >> 8]}, {arg & 0xFF}"
    elif op in (OP_PULL, OP_PUSH) and arg == 0:
        text = "pull" if op == OP_PULL else "push"
    elif op == OP_OUT and not arg >> 8 and sel in inv(_OUT_DESTS):
        text = f"out {inv(_OUT_DESTS)[sel]}, {n}"
    elif op == OP_IN and not arg >> 8 and sel in inv(_IN_SRCS):
        text = f"in {inv(_IN_SRCS)[sel]}, {n}"
    elif op == OP_WAIT and not arg & 0x378:
        text = f"wait {(arg >> 7) & 1} pin {arg & 7}"
    elif op == 15 and arg == 0:
        text = "nop"
    if text is None:
        return f".word 0x{w:06x}"
    return text + (f" side {side}" if side else "") + (f" [{delay}]" if delay else "")


def disassemble(words) -> str:
    return "\n".join(f"{disassemble_word(w):<32}; {i}" for i, w in enumerate(words)) + "\n"
