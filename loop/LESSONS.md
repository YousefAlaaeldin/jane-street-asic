# Lessons

Short principles that would change a decision on another design, not just this one. Each has evidence (run ids) and a
confidence. Reviews promote candidates, merge duplicates and delete lessons the evidence no longer supports.

Format: **L<n>. Principle.** Why it matters. *Evidence: R0xx, R0yy. Confidence: low / medium / high.*

## Design

**L1. Synchronise every input from outside the chip before using it.** An unsynchronised pin can be seen at two
different values by two flops in the same cycle. *Evidence: R000 (design rule, not yet observed). Confidence: high.*

**L2. Test only through the top-level pins.** Then the same tests run on the RTL and on the gate-level netlist after
place and route, which is where reset and timing bugs show up. *Evidence: R000. Confidence: high.*

## Process

**L3. Measure locally first, confirm on CI.** Local Yosys with generic gates gives an area estimate in seconds; the
gds action gives real numbers in about 20 to 40 minutes. Compare directions with the local number, trust the CI number.
*Evidence: R000. Confidence: medium.*

## Candidates (from work runs, to be judged in the next review)

- **C1 (R001). A protocol model that polls pins once per clock must sample the value held *before* the edge it sees,
  and check it still holds at the edge.** Sampling after the edge let an SPI master with the wrong CPHA pass. Pair every
  model with a negative test showing a wrong configuration fails.
- **C2 (R001). In cocotb, read-modify-write of a shared input bus loses writes within one timestep.** Several models
  driving bits of `ui_in` need a shared pending value (now in `bench/protocols/pins.py`).
- **C3 (R002). Count a clock-qualified protocol's bits as "clocks begun", and allow framing events in the first
  clock.** I2C START/STOP happen while SCL is high, during a clock a counter has already taken as bit 1 of the next
  byte; the first I2C slave flagged every STOP as a bus error. A design's own I2C program meets the same off-by-one.
- **C4 (R002). A check that a timing feature is present must use a value larger than the stimulus' own slack.**
  A 6-clock I2C stretch was invisible to a hand waveform that already waited 10 clocks, so the check passed without
  seeing it; 20 clocks made it bite.
- **C5 (R003). At 8x4 tiles area is not the binding constraint.** D0 uses 4095 um^2 of a 1.208e6 um^2 core (0.34 %),
  so about 100x D0 fits before routing gets hard; directions should be judged on timing at 60 MHz and flexibility
  first, and "fits N engines" exit criteria need a real number from CI, not a guess.
- **C6 (R004). On a shared open-drain line a model cannot tell who is pulling, so phrase every check as something
  visible on the wire** (pulse widths, gaps), not as "the master did X". The 1-Wire slave's "master held the line
  during presence" check broke as soon as a second device shared the line; the 480 us rule on the next slot catches
  the same fault from wire evidence alone.
- **C7 (R005). When a new model's self-tests all pass on the first run, mutate the model's limits.** Narrow each limit
  a little (a band edge, a period, the reset time) and check a test fails with the matching message. A green suite on
  the first try is exactly when the tests may not reach the limits; for the WS2812 model all three mutations were
  caught.
