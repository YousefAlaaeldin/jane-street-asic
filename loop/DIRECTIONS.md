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
- **Status:** active
- **Goal:** protocol models in `bench/` that any direction's tests can reuse, so every direction is measured the same way.
- **Done when:** `bench/` has self-tested models for UART (TX and RX side), SPI (slave side, all 4 modes) and I2C
  (slave side with ACK/NACK and clock stretching), a written held-out list with a model for at least 2 of them,
  and `loop/ci_metrics.py` reads real area and timing from a `gds` run.
- **Budget:** 6 runs.

## D1 pio: several small state machines with a tiny instruction set
- **Status:** candidate (suggested first, because it is a known-good shape to measure others against)
- **Hypothesis:** a few PIO-like engines (instructions: set/out pins, wait pin or cycles, in/out shift, jump on
  condition, push/pull FIFO, with delay and side-set fields) cover UART, SPI and I2C with small programs, and fit
  at least 4 engines in the area.
- **Exit criteria:** continue if by its 8th run it passes at least UART TX and SPI from programs alone.
  Drop if area per engine leaves room for fewer than 2 engines.
- **Budget:** 10 runs.
- **Inherits:** bench models; lessons L-all.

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
