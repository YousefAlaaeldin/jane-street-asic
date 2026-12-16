# Lessons

Short principles that would change a decision on another design, not just this one. Each has evidence (run ids) and a
confidence. Reviews promote candidates, merge duplicates and delete lessons the evidence no longer supports.

Format: **L<n>. Principle.** Why it matters. *Evidence: R0xx, R0yy. Confidence: low / medium / high.*

## Design

**L1. Synchronise every input from outside the chip before using it.** An unsynchronised pin can be seen at two
different values by two flops in the same cycle. *Evidence: R000 (design rule, not yet observed). Confidence: high.*

**L2. Test only through the top-level pins.** Then the same tests run on the RTL and on the gate-level netlist after
place and route, which is where reset and timing bugs show up. *Evidence: R000. Confidence: high.*

**L4. At 8x4 tiles area is a budget to spend, not a constraint to fight.** D0 fills 0.34 % of a 1.208e6 um^2 core, so
roughly 100x D0's cells fit before routing gets hard, and Yousef keeps 8x4 on purpose (2026-12-15). Spend area on
flexibility (more engines, bigger program memory, general assists). What can actually fail is timing at 60 MHz,
routing congestion and gds build time, so exit criteria should be phrased in those terms, not "fits N engines".
*Evidence: R003, Yousef's 8x4 note (R005). Confidence: high for the area numbers, medium for where the real limit is.*

**L5. Count a clock-qualified protocol's bits as "clocks begun", and allow framing events inside the first clock.**
I2C START/STOP happen while SCL is high, during a clock a counter has already taken as bit 1 of the next byte; the
first I2C slave model flagged every STOP as a bus error. A design's I2C program meets the same off-by-one.
*Evidence: R002. Confidence: medium.*

## Verification

**L6. A once-per-clock protocol model samples the value held *before* the edge it detects, and checks it still holds.**
Sampling after the edge let an SPI master with the wrong CPHA pass with correct bytes. *Evidence: R001.
Confidence: high.*

**L7. A check is evidence only once it has been seen to fail.** Pair every model with a negative test for each wrong
configuration (wrong edge, broken timing); make the feature under test larger than the stimulus' own slack (a 6-clock
I2C stretch was invisible to a waveform that already waited 10); and when a new suite passes on the first run, narrow
each limit in the model a little and check a test fails with the matching message. *Evidence: R001 (CPHA), R002
(stretch 6 -> 20), R005 (3 limit mutations, 3 catches). Confidence: high.*

**L8. On a shared open-drain line, phrase every check as something visible on the wire** (pulse widths, gaps), never
as "the master did X": a model cannot tell who is pulling. The 1-Wire "master held the line during presence" check
broke as soon as a second device joined; the 480 us rule on the next slot catches the same fault from the wire alone.
*Evidence: R004. Confidence: medium (one case, but the reason is general).*

## Process

**L3. Measure locally first, confirm on CI.** Local Yosys with generic gates gives an area estimate in seconds; the
gds action gives real numbers in about 50 to 80 minutes at D0's size (50, 56 and 77 min for three pushes with no RTL
change, so the build time is noisy by about 25 min and only a sustained rise means anything). Compare directions with
the local number, trust the CI number. *Evidence: R000, R003, R005, R006. Confidence: medium.*

**L9. In cocotb, read-modify-write of a shared input bus loses writes within one timestep.** Several models driving
bits of `ui_in` need a shared pending value (`bench/protocols/pins.py`); with the old code the SPI suite scored 2/7.
*Evidence: R001. Confidence: high.*

## Candidates (from work runs, to be judged in the next review)

- **C1 (R007). Program memory in flip-flops dominates an engine's area.** 768 of the first engine's 930 flip-flops
  are its 32 x 24-bit program memory (about 10 % of the core estimated); L4's "area is free" holds for logic, not for
  memory. Share program memory between engines, narrow the word, or test an SRAM macro before multiplying engines.
- **C2 (R008). Keep the instruction-read-to-pin path free of wide variable shifters.** Adding OUT (1-32-bit barrel
  shift plus a pin window, same clock as the instruction read) doubled logic depth from 26 to 54 levels.
- **C3 (R009). Generic-gate logic depth finds the big path but cannot judge the last 10-20 levels.** The ltp report
  led straight to the 54 -> 37 fix; what remained was yosys resource sharing and a ripple decrement, which depend on
  cell mapping. Measure real slack once the design looks right rather than polishing the proxy.
- **C4 (R010). Write down "move a control pin in the same instruction" (side-set) before encoding an instruction
  set.** SPI was impossible with SET + OUT alone (SCK could not move without disturbing MOSI or CS); adding side-set
  later re-encoded every instruction. Also: yosys merges mutually exclusive variable shifters (IN and OUT) into one
  deep path, which supports C2.
- **C5 (R011). Undriven pins read 0 in simulation, and 0 is an active level (CS, start bit, START).** Every protocol
  test must wait for the program to drive the idle level before the bench model listens (R008 UART, R011 SPI); the
  board needs pull-ups or a defined reset level for the same reason.
- (R006 promoted C1 -> L6, C2 -> L9, C3 -> L5, C4 + C7 -> L7, C5 -> L4 rewritten for the 8x4 budget,
  C6 -> L8.)
