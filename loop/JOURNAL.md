# Journal

One entry per run, newest at the top. Entries are never edited after the run that wrote them.

Template:

```
## R0xx · YYYY-MM-DD HH:MM · <TYPE: WORK | REVIEW | FIX | INBOX> · <direction>
**Hypothesis:** If ..., then ... because ...
**Did:** what changed (files, commits).
**Measured:** before -> after (tests, cells, slack, protocols).
**Result:** worked / failed / partial, and why. Negative results count.
**Lesson:** one sentence, or "none". Mark "candidate" if it may generalise.
**Inbox:** items answered this run, or "none".
**Next:** the single most useful next step.
```

---

## R001 · 2026-12-14 19:00 · WORK · B0 benchmark
**Hypothesis:** If I add an SPI slave model plus a partner master to `bench/`, then the self-test suite grows from
2 to about 6 passing tests and covers all 4 SPI modes, because the pin-callable style of the UART models carries over.
**Did:** `bench/protocols/spi.py` (SpiSlave = benchmark model, SpiMaster = partner). Fixed `bench/protocols/pins.py`:
`in_bit` read the bus, changed one bit and wrote it back, but cocotb defers writes, so two models writing the same bus
in one timestep undid each other. It now builds on the pending value of the same timestep. New self-tests: pins
same-timestep writes, SPI loopback (4 modes x half-period 2 and 5 x MSB/LSB first x 1/2/4-byte frames), hand-built
waveforms per mode (MOSI valid only around the correct sampling edge), wrong CPOL / short frame / no frame raise,
wrong CPHA raises. Logged in `bench/CHANGELOG.md`.
**Measured:** bench self-tests 2/2 -> 7/7. With the old `pins.py` the new suite scores 2/7 (pins test and every SPI
test fail), so the fix is load-bearing. `src/` tests 3/3 (unchanged). No RTL change. gds CI for R000 still running.
**Result:** worked, with one surprise. The first slave sampled MOSI one clock after it saw the SCLK edge, which let a
mode-1 master talk to a mode-0 slave with correct bytes in both directions: a benchmark that cannot tell the modes
apart. The slave now samples the value held before the edge and raises if MOSI changes on the sampling edge.
**Lesson:** candidate: a sampled (once-per-clock) protocol model must sample the value *before* the edge it detects
and check hold, otherwise it accepts designs with the wrong edge; every model needs a negative test that a wrong
configuration fails.
**Inbox:** none open.
**Next:** B0: I2C slave model (open-drain SDA/SCL via output + output-enable pins, ACK/NACK, clock stretching,
repeated start) with the same kinds of self-tests, including a wrong-edge negative test.

---

## R000 · 2026-12-14 · SETUP · D0 baseline
**Hypothesis:** The Tiny Tapeout IHP template plus a fixed UART transmitter gives a working end-to-end baseline
(tests, area estimate, chip build) to measure every later direction against.
**Did:** Copied the template, set 8x4 tiles and 60 MHz, wrote `src/uart_tx.v` and cocotb tests, pushed to GitHub,
made the repo public with Pages. Wrote the loop files (`loop/`), `loop/test.sh` and `loop/synth.sh`.
**Measured:** RTL tests 3/3 pass. Local estimate: 153 cells, 27 flip-flops, 442 transistors.
CI: test and docs actions pass; first gds run in progress at time of writing.
**Result:** worked.
**Lesson:** L1, L2, L3 written as starting lessons.
**Inbox:** none.
**Next:** B0 benchmark: move the UART receiver model from `test/test.py` into `bench/` and add UART RX-side driving,
SPI and I2C models with self-tests.
