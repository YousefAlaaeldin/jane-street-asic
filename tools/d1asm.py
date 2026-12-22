#!/usr/bin/env python3
"""D1 text assembler / disassembler (R111). A thin command line over pioasm.assemble_text and pioasm.disassemble,
which the tests use, so this tool and the test suite cannot disagree. Syntax: the comment block above
assemble_text in pioasm.py, and explore/pio/README.md ("Program text").

    python tools/d1asm.py prog.pio              one 24-bit word per line, in hex
    python tools/d1asm.py prog.pio --frame      the host port's WRITE_IMEM frame (bytes in hex) that loads it at 0
    python tools/d1asm.py prog.pio --registers  the WRITE_REG frame for registers 1-8, from the program's .config line
    python tools/d1asm.py -D T=60 prog.pio      a constant from the command line, as .define
    python tools/d1asm.py -d words.hex          disassemble: one hex word per line (or '-' for stdin)
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("test", os.path.join("explore", "pio", "test")):   # after promotion D1's pioasm.py is in test/
    if os.path.exists(os.path.join(ROOT, d, "pioasm.py")) and "assemble_text" in open(os.path.join(ROOT, d, "pioasm.py")).read():
        sys.path.insert(0, os.path.join(ROOT, d))
        break
import pioasm as pa  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", help="program text (or hex words with -d); '-' for stdin")
    ap.add_argument("-d", "--disassemble", action="store_true")
    ap.add_argument("--frame", action="store_true", help="print the WRITE_IMEM frame instead of the words")
    ap.add_argument("--registers", action="store_true", help="print the frame that sets registers 1-8")
    ap.add_argument("-D", action="append", default=[], metavar="NAME=VALUE")
    a = ap.parse_args(argv)
    src = sys.stdin.read() if a.file == "-" else open(a.file).read()
    if a.disassemble:
        words = [int(t, 16) for ln in src.splitlines() for t in ln.split(";")[0].split()]
        sys.stdout.write(pa.disassemble(words))
        return 0
    defines = {k: int(v, 0) for k, v in (d.split("=", 1) for d in a.D)}
    try:
        words, _ = pa.assemble_text(src, defines)
        regs = pa.config_registers(src, defines)
    except pa.AsmError as e:
        print(f"{a.file}: {e}", file=sys.stderr)
        return 1
    if a.registers:
        if regs is None:
            print(f"{a.file}: no .config line", file=sys.stderr)
            return 1
        print(" ".join(f"{b:02x}" for b in pa.write_reg(1, *regs)))
    elif a.frame:
        print(" ".join(f"{b:02x}" for b in pa.write_imem(words)))
    else:
        print("\n".join(f"{w:06x}" for w in words))
    return 0


if __name__ == "__main__":
    sys.exit(main())
