#!/usr/bin/env python3
"""Make the data of tools/selftest.py (S1, R199): random programs whose answers depend on nothing but the chip.

    python tools/selftest_gen.py            rewrite the PROGRAMS table in tools/selftest.py

A finished chip is asked through its host port only, so an answer may not depend on when the host reads or writes, on the
level of a pin nobody drives, or on what X, Y and the OSR held before. No rule in the generator ensures that: each candidate
runs on the reference model many times with all of these random, and is kept only if its answers never change.
A pin the engine drives reads its own level back, 3 clocks later.
"""
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("test", os.path.join("explore", "pio", "test")):   # after promotion pioasm.py is in test/
    if os.path.exists(os.path.join(ROOT, d, "pioasm.py")):
        sys.path.insert(0, os.path.join(ROOT, d))
        break
import pioasm as pa  # noqa: E402

ANSWERS, LIMIT = 16, 6000          # words asked of each random program, and the clocks it may take on the model

# Short programs for what the random ones missed (R200). The first uses the registers' reset values: selftest.py runs it
# before it writes any. Each: (text, words to send, number of answers).
SHORT = (("""
    set pindirs, 255
    set pins, 0 [7]
    set pins, 255             ; a pin is read back 3 clocks later: 0, 0, then 1. So delays of 0, 1 and 2 are told apart,
    in pins, 8                ; and full speed from any divider
    set pins, 0 [7]
    set pins, 255 [1]
    in pins, 8
    set pins, 0 [7]
    set pins, 255 [2]
    in pins, 8
    in null, 8
    push
    set pins, 1 [4]           ; windows from pin 0, 8 pins
    in pins, 8
    pull
    out pins, 8 [4]           ; the word's low byte: OUT shifts right
    in pins, 3
    in pins, 5
    out pins, 8 [4]
    in pins, 8
    set pins, 254 [4]
    jmp pin, bad              ; the JMP pin is pin 0
    in pins, 8
    push
    set y, 1                  ; counters at 1 and 0
    jmp !y, bad
    jmp y--, a
bad:
    push
    jmp bad
a:  set x, 1
    jmp !x, bad
    jmp x--, b
    jmp bad
b:  jmp !x, c
    jmp bad
c:  jmp !y, d
    jmp bad
d:  jmp x--, bad
    jmp y--, bad
    in x, 16
    in y, 16
    push
e:  jmp e
""", [0x00C5A369], 3), ("""
.config out=2:3 in=0:left side=5:2:dirs
    set pindirs, 255 side 3
    pull side 3
    out pindirs, 3 side 3     ; ones over ones: every pin must stay driven, and follow both patterns
    set pins, 85 side 3 [5]
    in pins, 8 side 3
    set pins, 170 side 3 [5]
    in pins, 8 side 3
    set pins, 85 side 3 [5]
    in pins, 8 side 3
    set pins, 170 side 3 [5]
    in pins, 8 side 3
    push side 3
e:  jmp e side 3
""", [0xFFFFFFFF], 1), ("""
.config div=256
    set pindirs, 255
    set pins, 0 [2]
    set pins, 255             ; at a 256th of the speed the next instruction sees the pins already
    in pins, 32
    push
e:  jmp e
""", [], 1))


def engine_args(regs):
    """Registers 1-8 -> the model's arguments."""
    s, o, sh, i, side, j, lo, hi = regs
    return dict(base=s & 7, count=s >> 4, out_base=o & 7, out_count=o >> 4, shift_right=bool(sh & 1), in_right=bool(sh & 2),
                in_base=i & 7, side_base=side & 7, side_count=side >> 4 & 3, side_dirs=bool(side >> 7), jmp_pin=j & 7,
                clkdiv=lo | hi << 8)


def answers(words, regs, tx, rng=None, seen=None, limit=LIMIT, n=ANSWERS):
    """(RX words, TX words used) of one run with looped-back pins, up to n words. With `rng`, what a real host and board
    leave open is random: stalls at PULL and PUSH, undriven pins, X, Y and the OSR at the start."""
    hist, float_ = [], (lambda: rng.getrandbits(8)) if rng else (lambda: 0)

    def pins_in(t):
        out, oe = hist[t - 3] if t >= 3 else (0, 0)
        return out & oe | level[0] & ~oe
    level = [0]
    eng = pa.Engine(words, fifo=tx, pins_in=pins_in, **engine_args(regs))
    if rng:
        eng.x, eng.y, eng.osr = rng.getrandbits(16), rng.getrandbits(16), rng.getrandbits(32)
    got, late = [], 0
    for t in range(limit * eng.div):
        level[0] = float_()
        w, acts = eng.imem[eng.pc], t % eng.div == 0 and not eng.delay
        op = w >> 20
        if acts and op in (pa.OP_PULL, pa.OP_PUSH) and rng and late == 0:
            late = rng.choice((1, 1, 2, 3, 4, 5, 9, 40))       # 1: no stall
        if acts and late > 1:
            fifo, eng.fifo, eng.rx = eng.fifo, [], [0] * pa.FIFO_DEPTH
            eng.step()
            eng.fifo, eng.rx, late = fifo, [], late - 1
        else:
            if acts:
                late = 0
                if seen is not None:
                    seen.add(what(eng, w))
            eng.step()
            got += eng.rx
            eng.rx = []
        hist.append((eng.pins_out, eng.pins_oe))
        if len(got) == n:
            break
    return got, len(tx) - len(eng.fifo)


def what(eng, w):
    """What executing word w shows, for choosing programs that differ."""
    op, sel = w >> 20, w >> 5 & 7
    if op == pa.OP_JMP:
        took = {1: eng.x == 0, 2: eng.x != 0, 3: eng.y == 0, 4: eng.y != 0}.get(sel)
        return op, sel, took, w >> 8 & 1
    if op == pa.OP_SET:
        return op, w >> 8 & 3
    if op in (pa.OP_OUT, pa.OP_IN):
        return op, sel, (w & 31) // 4, eng.shift_right if op == pa.OP_OUT else eng.in_right
    if op == pa.OP_WAIT:
        return op, w >> 7 & 1, w & 7
    return op, eng.pc // 8


def candidate(rng):
    side = lambda: rng.randrange(4)
    delay = lambda: rng.choice((0, 0, 0, 0, 0, 1, 1, 2, 3, 4, 7, 15))

    def word():
        o, k = dict(delay=delay(), side=side()), rng.randrange(100)
        if k < 18:
            return pa.jmp(rng.randrange(64), rng.choice((0, 1, 2, 2, 3, 4, 4, 5, 5, 5, 6, 7)), **o)
        if k < 32:
            return pa.set_(rng.choice((pa.PINS, pa.PINS, pa.PINDIRS, pa.X, pa.Y)), rng.randrange(256), **o)
        if k < 40:
            return pa.pull(**o)
        if k < 56:
            return pa.out(rng.choice((0, 0, 0, 1, 2, 3, 4)), rng.randrange(1, 33), **o)
        if k < 80:
            return pa.in_(rng.choice((0, 0, 0, 1, 2, 3)), rng.randrange(1, 33), **o)
        if k < 92:
            return pa.push(**o)
        if k < 97:
            return pa.wait(rng.randrange(2), rng.randrange(8), **o)
        return pa.nop(op=rng.randrange(7, 16), **o)
    words = [pa.set_(pa.PINDIRS, 255, side=3), pa.pull(side=side()), pa.out(pa.X, 16, side=side()), pa.out(pa.Y, 16, side=side())]
    words += [word() for _ in range(60)]
    side_count = rng.randrange(3)
    regs = [pa.setcfg(rng.randrange(8), rng.randrange(1, 9)), pa.setcfg(rng.randrange(8), rng.randrange(1, 9)), rng.randrange(4),
            rng.randrange(8), pa.sidecfg(rng.randrange(8), side_count, side_count > 0 and rng.random() < 0.3), rng.randrange(8),
            rng.choice((0, 0, 1, 2, 3)), 0]
    return words, regs, [rng.getrandbits(32) for _ in range(40)]


def steady(words, regs, tx, runs, seed=0, n=ANSWERS):
    """The answers, if they are complete and the same in `runs` random runs; else None."""
    want, used = answers(words, regs, tx, n=n)
    if len(want) < n:
        return None
    for k in range(runs):
        if answers(words, regs, tx, random.Random(f"{seed}/{k}"), n=n) != (want, used):
            return None
    return want, used


def make(n, seed):
    """n programs, each chosen from a few steady ones for what it adds."""
    rng, kept, seen, tried = random.Random(seed), [], set(), 0
    while len(kept) < n:
        pool = []
        while len(pool) < 6:
            tried += 1
            words, regs, tx = candidate(rng)
            quick = steady(words, regs, tx, 2)
            if not quick or len(set(quick[0])) < ANSWERS // 2 or not steady(words, regs, tx, 60):
                continue
            did = set()
            answers(words, regs, tx, seen=did)
            pool.append((len(did - seen), did, words, regs, tx[:quick[1]], quick[0]))
        best = max(pool, key=lambda p: p[0])
        seen |= best[1]
        kept.append(best[2:])
    print(f"{n} programs from {tried} candidates; {len(seen)} different acts", file=sys.stderr)
    return kept


def short():
    out = []
    for text, tx, n in SHORT:
        words, regs = pa.assemble_text(text)[0], pa.config_registers(text) or [0x80, 0x80, 3, 0, 0, 0, 0, 0]
        want = steady(words, regs, tx, 60, n=n)
        assert want and want[1] == len(tx), text
        out.append((words, regs, tx, want[0]))
    return out


def table(programs):
    h = lambda ws, n: "".join(f"{w:0{n}x}" for w in ws)
    wrap = lambda s: "\n     ".join(f'"{s[i:i + 120]}"' for i in range(0, len(s), 120)) or '""'
    return "PROGRAMS = (\n" + "".join(f'    ({wrap(h(w, 6))},\n     "{h(r, 2)}",\n     {wrap(h(t, 8))},\n     {wrap(h(a, 8))}),\n'
                                       for w, r, t, a in programs) + ")\n"


if __name__ == "__main__":
    path = os.path.join(ROOT, "tools", "selftest.py")
    s = open(path, encoding="utf-8").read()
    new, k = re.subn(r"^PROGRAMS = \(\n.*?^\)\n", lambda m: table(short() + make(12, 199)), s, flags=re.S | re.M)
    assert k == 1
    open(path, "w", encoding="utf-8", newline="\n").write(new)
