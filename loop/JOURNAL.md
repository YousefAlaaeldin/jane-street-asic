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
