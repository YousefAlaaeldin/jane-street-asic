![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Protocol Emulator ASIC

One small programmable engine that speaks a digital protocol by running a program: an entry for the
[Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/), built
with the [Tiny Tapeout IHP template](https://github.com/TinyTapeout/ttihp-verilog-template) (IHP 130 nm, 8x4 tiles, 60 MHz).

**What it can do.** UART, SPI and I2C are programs of 10 to 24 instructions, each in both roles (master and
slave, transmitter and receiver); UART in both directions at once takes 60 of the 64. After the instruction set was frozen,
seventeen more protocols were made to work with a new program and no hardware change, among them CAN transmit, SWD, JTAG,
HDLC, a smart card reader, HDMI CEC with bus arbitration and a character display on a parallel bus. In sixteen of
them the chip handles all timing and framing, and the host supplies data and checks CRCs; for the seventeenth (SENT) the
chip timestamps edges and the host decodes them. One protocol was
tried and is out of reach (Wiegand). The [datasheet](docs/info.md) lists every program with its size, and the known
limits with what was measured.

## Where to look

| To see | Read |
|---|---|
| Pins, host commands, instruction set, limits, a first program step by step (the datasheet) | [docs/info.md](docs/info.md) |
| Architecture: the blocks, the choices, what each one cost | [docs/architecture.md](docs/architecture.md) |
| How to write a program for a new protocol, worked on one example | [docs/programming.md](docs/programming.md) |
| The hardware: top module, engine, host port | [src/project.v](src/project.v), [src/pio_engine.v](src/pio_engine.v), [src/host_spi.v](src/host_spi.v) |
| Example programs as text, one file per protocol, with register settings and host word formats | [programs/](programs/) |
| The assembler and disassembler | [tools/d1asm.py](tools/d1asm.py) (command line), [test/pioasm.py](test/pioasm.py) (library, and the cycle-exact reference model) |
| A host library in plain Python: load a program, exchange words, change programs without a reset | [tools/protoemu.py](tools/protoemu.py) |
| A self-test for the finished chip, through its host port alone | [tools/selftest.py](tools/selftest.py) |
| The tests, and the protocol models they run against | [test/test.py](test/test.py), [bench/README.md](bench/README.md) |
| How it was verified: the rules, what the checks found, what is not covered | [docs/verification.md](docs/verification.md) |
| The formal proofs | [formal/](formal/) |
| How the design was reached: every step, with failures | [loop/JOURNAL.md](loop/JOURNAL.md), [loop/LESSONS.md](loop/LESSONS.md), [loop/DIRECTIONS.md](loop/DIRECTIONS.md) |

Numbers such as R140 in comments and program headers are step ids in the journal. The engine is called D1 there; D2
([explore/pru/](explore/pru/)) is the other architecture it was compared with, and D0 ([explore/d0/](explore/d0/)) the
fixed UART transmitter that tested the build flow first.

## The hardware in short

- A host (the demo board's RP2350, or any SPI master) loads a program of up to 64 instructions of 24 bits, sets nine
  configuration registers, and exchanges 32-bit words with the engine through two 4-word FIFOs.
- The engine drives and reads the 8 bidirectional pins. An instruction takes 1 + delay clocks (0 to 255 extra), so a
  program's timing can be read off its listing; a clock divider stretches it for slow protocols.
- Real IHP build: 15765 cells, 23.2 % of the 8x4 tiles, 3.63 ns of setup slack at 60 MHz.

## Assemble a program

Python 3 is enough:

```
python tools/d1asm.py programs/uart_tx.pio            # the instruction words, in hex
python tools/d1asm.py --frame programs/uart_tx.pio    # the bytes a host sends to load them
```

"How to test" in the [datasheet](docs/info.md) goes on from there to a UART message on a pin.

## Run the tests

Icarus Verilog, make and Python 3.11 on Linux (or WSL), in a path without spaces:

```
pip install -r test/requirements.txt
cd test && make
python -m cocotb_tools.check_results results.xml
```

`make` ends without an error even when a test fails; the last line is the one that tells. This runs the directed, random and formal tests one after another, which takes 45 to 60 minutes.
`make GL_SUBSET=yes` runs the 14 tests that also run on the gate-level netlist, in seconds. GitHub Actions runs the
tests, and the chip build with precheck and gate-level simulation, on every push.

## How it was made

Most of the work was done by Claude in scheduled sessions, one measured step at a time, under rules set by Yousef
Alaaeldin ([loop/GUARDRAILS.md](loop/GUARDRAILS.md)): never weaken a test, and count a protocol as held out only if the
hardware did not change for it. [loop/STATUS.md](loop/STATUS.md) shows the current state.
