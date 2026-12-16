# Directions

A direction is one architecture idea, prototyped in `explore/<name>/` with its own RTL and tests.
Before starting one, fill in every field. Only a review run may change a direction's status.

Status values: `candidate` (not started), `active`, `parked` (stopped, may come back), `dropped` (evidence says no),
`promoted` (copied into `src/` as the entry).

---

## D0 baseline: fixed UART transmitter
- **Status:** done (it lives in `src/` until a direction is promoted)
- **Purpose:** prove the template, the tests and the chip build work. Not programmable, scores 0 on flexibility.

## B0 benchmark (not a direction, but comes first)
- **Status:** done (R006 review; used 5 of 6 runs)
- **Goal:** protocol models in `bench/` that any direction's tests can reuse, so every direction is measured the same way.
- **Done when:** `bench/` has self-tested models for UART (TX and RX side), SPI (slave side, all 4 modes) and I2C
  (slave side with ACK/NACK and clock stretching), a written held-out list with a model for at least 2 of them,
  and `loop/ci_metrics.py` reads real area and timing from a `gds` run.
- **Outcome:** all met by R005: UART, SPI (modes 0-3), I2C models; held-out list of 8 with 1-Wire and WS2812 models;
  `loop/ci_metrics.py`; 22/22 self-tests. Six held-out models are still to do. With B0 done, the GUARDRAILS rule 5
  exception ends: from R007 on, benchmark changes happen only in review runs (asked Yousef in STATUS whether to
  extend it). Plan meanwhile: each review adds at most one held-out model.

## D1 pio: several small state machines with a tiny instruction set
- **Status:** active (from R007)
- **Hypothesis:** a few PIO-like engines, each with a small register-file program memory and a tiny instruction set
  (set/out pins and pin directions, wait for pin level, in/out shift with a selectable direction, jump on condition
  with a loop counter, push/pull to the host, a delay field on every instruction), cover UART TX, SPI master and
  I2C master with programs of at most about 16 instructions, and reach held-out protocols (WS2812, 1-Wire) with a new
  program only, because every protocol in the bench reduces to the primitives in FUNDAMENTALS and the waits needed
  (1 to about 540,000 clocks) are reachable with a loop counter plus delay fields.
- **Plan (first steps, each one step):**
  1. One engine in `explore/pio/` with a program memory the testbench loads through pins, and only set-pins, delay
     and jump; tests through the top-level pins (L2) using `explore/pio/test/` and `loop/test.sh`.
  2. Shift register + out + pull from a host FIFO: UART TX from a program, checked by `uart.UartSink`.
  3. Side-set or multi-pin out: SPI master modes 0-3 checked by `spi.SpiSlave`.
  4. Wait on pin + open-drain pin directions: I2C master with stretching, checked by `i2c.I2cSlave`. This is also
     the first real test of `design_puller` (R002 debt).
  5. Tag the ISA, then WS2812 and 1-Wire from programs alone against the held-out models.
  Write the ISA in `explore/pio/README.md` as it grows; it becomes `docs/` content if promoted.
- **Measures every step:** tests passed per bench model, local cells and flip-flops per engine
  (`loop/synth.sh`), local logic depth (yosys `ltp`) as the timing proxy (CI timing exists only for `src/`),
  instructions per protocol program.
- **Exit criteria (judged in the review after its 8th step, or earlier if a drop rule fires):**
  - Continue if UART TX and SPI master pass from programs alone, and at least one held-out protocol (WS2812 or
    1-Wire) passes with only a new program and no RTL aimed at it by name.
  - Revise if a designed protocol needs an instruction that exists for that protocol alone (a sign the ISA is too
    narrow), or a program does not fit the program memory.
  - Park if the engine's local logic depth suggests it cannot meet 60 MHz without pipelining that breaks
    deterministic timing, or if two steps in a row fail on the same sub-problem.
  - Area is not an exit criterion (L4); cells per engine are recorded so the review can size the engine count.
- **Budget:** 10 steps (R007-R016 at most, reviews in between do not count).
- **Inherits:** all bench models and pin helpers (`bench/protocols/`), lessons L1-L9, the timing table in
  FUNDAMENTALS, `loop/test.sh` and `loop/synth.sh`; debt: `design_puller` has no test yet, the first I2C program is it.
- **Timeline check (R006):** Explore ends 2026-12-31 (15 days). If D1 is on track at its mid-point review, start a
  timeboxed D2 comparison (about 6 steps, same bench, same measures) before Converge, so Yousef chooses between two
  measured options on 2027-01-01 rather than one (GUARDRAILS rule 14: the choice is his).

## D2 pru: one small deterministic core with I/O instructions
- **Status:** candidate
- **Hypothesis:** a single-cycle RISC-like core with direct pin registers, cycle-exact timing and a
  wait-for-pin instruction is more flexible than D1 (real branching and arithmetic, e.g. CRC in software)
  at similar area.

## D3 timing table / event sequencer
- **Status:** candidate
- **Hypothesis:** a table of (pin pattern, duration, wait condition) entries driving shift registers is the smallest
  design that covers slow protocols. Risk: weak at decisions (ACK, arbitration).

## D4 hybrid: engines plus line-coding assists
- **Status:** candidate
- **Hypothesis:** add small hardware assists (NRZI, bit stuffing, CRC, edge-tracking clock recovery) to the best of
  D1/D2 to reach low-speed USB and 10BASE-T, which software alone cannot do at 6 to 40 clocks per bit.

## D5 tiny reconfigurable fabric
- **Status:** candidate (long shot)
- **Hypothesis:** a small LUT fabric plus counters can express protocols an instruction set cannot. Risk: area and the
  bitstream toolchain. Only worth a look if reviews show the instruction-set directions hitting a flexibility ceiling.
