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

## R002 · 2026-12-15 00:10 · WORK · B0 benchmark
**Hypothesis:** If I add an I2C slave model (open-drain lines, ACK/NACK, clock stretching, repeated START) plus a
partner master to `bench/`, then bench self-tests grow from 7 to about 12, including negative tests that a wrong
edge, a bus error and a master ignoring clock stretching all fail, because the SPI model's style carries over.
**Did:** `bench/protocols/i2c.py`: `OpenDrainLine` (wired-AND of the design's pull, via `design_puller(out, oe)`,
and the models' pulls; feeds the resolved level back to the design's input pin every clock), `I2cSlave`
(register-pointer memory, event log, `stretch` clocks after every ACK, not after a NACK) and `I2cMaster` (partner,
`honor_stretch=False` makes it a broken master). Five self-tests in `bench/selftest/test_models.py`. Updated
`bench/README.md` and `bench/CHANGELOG.md`. No RTL change.
**Measured:** bench self-tests 7/7 -> 12/12. `src/` tests 3/3 (rerun this run, unchanged). CI before push: R001
test, docs and gds all green (gds 69 min); the LF-endings gds green (54 min); R000's gds still "in progress" after
79 min, probably stuck, superseded by the later green runs.
**Result:** worked, after one model bug. The first slave counted every rising SCL as a data bit and flagged any
START/STOP with a non-zero count as a bus error, so every STOP and repeated START failed: those happen while SCL is
high, during a clock already counted as bit 1 of the next byte. Now a START/STOP is legal at bit count 1 and an error
from 2 on. Two test-side fixes: the hand waveform spends 10 clocks between an ACK and the next SCL rise, which hid a
6-clock stretch (now 20); the broken-master test now captures the slave's error instead of letting it escape.
The broken master fails as intended: the slave reports "STOP after 3 bits of a byte" and the master sees NACKs.
**Lesson:** candidate C3: count a clock-qualified protocol's bits as "clocks begun", because framing events
(START/STOP) happen inside a clock; a design's I2C program will meet the same off-by-one. Candidate C4: a check that a
timing feature is present must use a value larger than the stimulus' own slack, or it passes without seeing it.
**Inbox:** none open.
**Next:** B0: write `loop/ci_metrics.py` to read cells, utilisation, slack, precheck and GL test from a finished gds
run (R001's gds run 49367504772 is green), and record the D0 numbers. Known debts, for a later run: each
`i2c_setup()` leaves its `OpenDrainLine.run()` tasks running until the test ends (harmless while every slave
releases its pulls; add `stop()`), and `design_puller(out, oe)` has no test yet, so the first real design wired to
it doubles as its test.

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
