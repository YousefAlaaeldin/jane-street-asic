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
