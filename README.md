![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Protocol Emulator ASIC

My entry for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
The design is built on the [Tiny Tapeout IHP template](https://github.com/TinyTapeout/ttihp-verilog-template)
(IHP 130nm CMOS5L, 8x4 tiles).

## Competition at a glance

| | |
|---|---|
| **Deadline** | **Jan 18, 2027, 11:59pm AoE** |
| Goal | A chip that can be *reprogrammed* to speak protocols: UART, SPI, I2C first; USB low-speed, 10M Ethernet, JTAG, SWD, PS/2 and CAN are stretch goals |
| Area | 8x4 tiles max (~1 mm², roughly 1K cells per tile) |
| Pins | 8 in, 8 out, 8 bidirectional, plus clk and rst_n |
| Clock | 60 MHz from the demo board (RP2350 120 MHz / 2) |
| Prize | Jane Street fabricates about 4 favourite designs; winners get their chip on a demo board |
| Judged on | Flexibility first (can it do protocols it was not designed for?), then protocols shown, novel features, design and verification method. The write-up weighs heavily |
| Submit | Link to the public repo: RTL, tests, passing GDS and precheck, architecture and ISA docs, assembler or toolchain with example programs, verification write-up. The submission form appears on the blog page near the deadline |
| Contact | asic-competition@janestreet.com |
| Teammates | Tiny Tapeout Discord, competitions channel: https://discord.gg/rMmn8kXJng |
| Updates sign-up (optional) | https://docs.google.com/forms/d/e/1FAIpQLSeF7fq756MegxZRQxotBwUJYZx-cL9MrGjxV0z4uD_J0sADxQ/viewform |

## Current state: milestone 1, a UART transmitter

| Pin | Use |
|---|---|
| `ui_in[7:0]` | byte to send |
| `uio_in[0]` | SEND: a rising edge starts a transmission |
| `uo_out[0]` | UART TX, 115200 baud 8N1 |
| `uo_out[1]` | BUSY |

- [src/project.v](src/project.v): top module `tt_um_yousefalaaeldin_protoemu`
- [src/uart_tx.v](src/uart_tx.v): fixed-function UART transmitter
- [test/test.py](test/test.py): cocotb tests with a software UART receiver
- [src/config.json](src/config.json): `CLOCK_PERIOD` set to 16.6 ns (60 MHz)

## The improvement loop

A scheduled Claude task works on this repo every 4 hours, one small measured step at a time. To follow along and steer:

| Read | What it tells you |
|---|---|
| [loop/STATUS.md](loop/STATUS.md) | One-screen dashboard: phase, current direction, scores, what's next, what needs you |
| [loop/JOURNAL.md](loop/JOURNAL.md) | Every run: hypothesis, what changed, measurements, result, lesson |
| [loop/LESSONS.md](loop/LESSONS.md) | Transferable principles learned so far, with evidence |
| [loop/DIRECTIONS.md](loop/DIRECTIONS.md) | Architectures tried or planned, with budgets and exit criteria |
| [loop/SCORE.csv](loop/SCORE.csv) | Every measurement over time |

To steer it, write in [loop/INBOX.md](loop/INBOX.md); the next run handles that first. The rules it follows are
[loop/PROTOCOL.md](loop/PROTOCOL.md) (it may refine these) and [loop/GUARDRAILS.md](loop/GUARDRAILS.md) (only you
change these).

## Running the tests

The tests run in WSL Ubuntu, which already has Icarus Verilog and make. Python 3.11 and cocotb live in `~/.venvs/tt`, and
`~/jsasic` is a symlink to this folder (make breaks on the space in `R projects`).

```powershell
wsl -d Ubuntu -- bash -lc "source ~/.venvs/tt/bin/activate && cd ~/jsasic/test && make clean && make"
```

Open `test/tb.fst` in GTKWave or Surfer to see the waveforms. GitHub Actions runs the same tests on every push.

## Plan

1. ~~UART TX on a pin~~ (done, tests pass)
2. Put it on GitHub and get the `gds` action (synthesis, place and route, precheck) green, to learn the real area and timing
3. Replace the fixed UART with a small programmable engine: instructions to set and read pins, wait N cycles,
   wait for a pin level, shift in and out, jump and loop (in the style of RP2040 PIO and TI PRU)
4. A program loader: the demo board's RP2350 writes programs into the chip
5. An assembler (Python) and example programs: UART TX and RX, SPI master, I2C master
6. Verification: cocotb tests per protocol, then gate-level simulation (`make GATES=yes`), plus formal or random tests if time allows
7. Stretch: several engines in parallel, low-speed USB, more protocols
8. Write-up: architecture, instruction set, verification approach

## Putting it on GitHub

The folder is a shallow git clone of the Tiny Tapeout template (remote `template`). Run git from Windows
(PowerShell or Git Bash), not from WSL: WSL's git sees every file as changed because of line endings and file modes.
To publish it (it can stay private until you submit):

```powershell
git fetch --unshallow template
```

```powershell
git add -A
```

```powershell
git commit -m "Milestone 1: UART transmitter"
```

```powershell
gh repo create jane-street-asic --private --source . --remote origin --push
```

Then, in the repo's settings, enable GitHub Pages with "GitHub Actions" as the source so the `docs` and `gds` actions can publish their results.
