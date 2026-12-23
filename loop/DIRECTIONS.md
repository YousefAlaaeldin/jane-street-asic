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
- **Status:** **the Converge design (Yousef, 2026-12-18).** R098: program memory 64 words (Yousef), a new ISA freeze.
  Explore's remaining work is on D1 only; it is promoted to `src/` on 2027-01-01. (Before: explored (R018), exit
  criteria met, kept as a Converge candidate; budget used, 10 steps, R007-R017; open risk timing, see R018 below.)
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
- **Review R012 (after step 5 of 10):**
  - *Results:* UART TX (13 instructions) and SPI master in modes 0-3 (11 instructions) from programs alone, tests
    18/18, each new piece of hardware mutation-checked. The continue rule's first half is met; the held-out half
    (WS2812 or 1-Wire) is open.
  - *Park rule, applied honestly:* local depth is 46 levels. By D0's single calibration (11 levels -> 5.2 ns used),
    46 extrapolates to about 22 ns, above 16.6 ns, so on its face the rule fires. It is not applied because of its
    own second clause: the rule parks only if meeting 60 MHz needs pipelining that breaks deterministic timing, and
    R009 cut 17 levels with a registered fetch that programs cannot see; the remaining path (IN/OUT variable shifters,
    L10) can be restructured the same way (fixed 1-bit shifts or counts limited to 8). The unreliability of the proxy
    (L11) is not the reason; it was noted after the depth rose.
  - *Guard:* no D1 step may raise local depth above 46 until a real slack figure exists. Getting one needs Yousef
    (STATUS, "Questions for you").
  - *Area is a live criterion again (L4):* one engine is about 19 % of the core (estimate). Before a second engine,
    D1 must decide shared vs private program memory and FIFO depth, and record flip-flops per engine.
  - *Next steps, in order:* (6) WAIT on a pin (with the 3-clock latency documented), then an I2C master with clock
    stretching from a program, open drain through side-set directions, which also tests `design_puller`;
    (7) optional per-engine clock divider if it shrinks UART without costing depth; then **freeze the ISA by
    recording the freeze commit hash here** (`git diff <hash> -- explore/pio/src` must stay empty for held-out
    passes, GUARDRAILS rule 6; no tag is pushed); (8-9) WS2812 and 1-Wire from programs alone; (10) shared memory /
    second engine decision with flip-flop counts.
- **ISA freeze (R014, 2026-12-16):** `e1c89ef7e9d66181cf80a27acfb96ff280ef82cb`. A held-out protocol counts for D1
  only if `git diff e1c89ef -- explore/pio/src` is empty when it passes (GUARDRAILS rule 6), with a new program and a
  bench model. Any later RTL change to `explore/pio/src` needs a new freeze hash here, and held-out passes are
  re-earned against it.
- **Real build (R046, gds_explore run 49819884046 attempt 2, commit 3451f46, RTL identical to the freeze
  `e1c89ef`):** meets 60 MHz, setup slack +4.40 ns (worst corner, critical path about 12.2 ns), hold +0.056 ns,
  10995 cells after place and route (8346 synthesised, 1436 flip-flops), 16.0 % of the 8x4 core, precheck 10/10.
  *Park rule settled: it does not fire.* No pipelining is needed, so the R012 guard (no step may raise local depth
  above 46) is lifted; any later D1 RTL change still needs a new real build before it is trusted at 60 MHz.
- **Real build of the 64-word RTL (R099, gds_explore run 50164838288, commit `c09d6df` = the new freeze, gl_test):**
  meets 60 MHz, setup slack +3.63 ns (worst corner; R046: +4.40), hold +0.112 ns, 15765 cells after place and route
  (11980 synthesised, 2206 flip-flops), 23.2 % of the 8x4 core (R046: 16.0 %), precheck 10/10, **gate-level test
  14/14** (the R097 subset, on the real netlist). Yousef's stop rule (negative slack) does not fire.
- **Review R018 (budget used):**
  - *Continue rule:* met. Designed protocols from programs: UART TX (13 instructions, 9 with the divider), SPI master
    in modes 0-3 (11), I2C master with stretching, repeated START and NACK (23). Held-out protocols on the frozen ISA
    with an empty RTL diff: WS2812 (9 instructions) and 1-Wire master (21). 28/28 tests, every hardware feature
    mutation-checked, negative tests for every protocol.
  - *Revise rule:* did not fire, because every addition is a general primitive from FUNDAMENTALS, not because each
    is already used twice: side-set is used by SPI and I2C, the divider by UART and 1-Wire, but WAIT only by I2C and
    JMP PIN by no program yet (corrected in R019; R018 overstated this). JMP PIN was added in R014 after reading the
    held-out list (PS/2, Manchester); if one of those later passes with it, the write-up must say so. The largest
    program (I2C, 23) fits in 32.
  - *Park rule:* still open, not fired. Local depth stayed at the guard (46) through R013-R017, but no real slack
    figure exists. Promoting D1 without one is the main risk; the STATUS question to Yousef stands.
  - *Area:* about 16 % (MUX-aware) to 20 % (cmos2) of the core for one engine with host port and FIFOs, by one CI
    calibration point. A second engine with shared memory saves only 7-11 % (R017), so private memories stay.
  - *What D1 does not cover yet:* receive-side protocols (UART RX, SPI slave), two protocols at once (one engine),
    data-dependent decisions in hardware (CRC, 1-Wire search stay on the host).
- **Timeline check (R006):** Explore ends 2026-12-31 (15 days). If D1 is on track at its mid-point review, start a
  timeboxed D2 comparison (about 6 steps, same bench, same measures) before Converge, so Yousef chooses between two
  measured options on 2027-01-01 rather than one (GUARDRAILS rule 14: the choice is his).

## D2 pru: one small deterministic core with I/O instructions
- **Status:** **parked (Yousef, 2026-12-18): D1 was chosen.** Kept in the repo with its tests passing, as reference
  and for the write-up's comparison; no new D2 work. (Before: explored (R026), exit criteria met; 6 steps, R019-R025.)
- **Hypothesis:** a small single-issue core (about 8 registers of 16 bits, add/sub/and/or/xor/shift, compare-and-
  branch, load immediate, pin read/write/direction registers, wait-for-pin, a delay or cycle counter, and the same
  host FIFOs) runs UART TX, SPI master and the two held-out protocols from programs of similar size to D1's, at
  similar local area and depth, and can do data-dependent work D1 leaves to the host (1-Wire CRC-8, parity), because
  general branching and arithmetic replace D1's special fields (side-set, OUT windows) at the cost of more
  instructions per bit.
- **Reuses from D1 (so only the core differs):** `explore/pio/src/host_spi.v`, the FIFOs and register file layout of
  the top, the test harness patterns (reference model compared clock for clock, loopback, mutation checks), the
  protocol program tests rewritten for the new ISA, `explore/pio/area_sweep.sh` (copied for D2).
- **Measures (same as D1, so the two can be compared):** tests per bench model; local cells (cmos2 and MUX-aware) and
  flip-flops; local depth; instructions and program bits per protocol; whether a protocol needed an ISA change.
- **Exit criteria (judged in the review after step 6):** comparable if UART TX, SPI master and one held-out protocol
  (WS2812 or 1-Wire) pass from programs, on a frozen D2 ISA for the held-out one. Report as weaker than D1 if WS2812's
  timing bands cannot be met at full speed (a software core may need several instructions per edge) or if area or
  depth exceeds D1's for the same protocols without a flexibility gain to show for it.
- **Budget:** 6 steps (R019 onward, reviews not counted), to finish before Converge on 2027-01-01.
- **Inherits:** lessons L1-L13 and the candidates C6-C8 (stall side effects, divider tick, MUX-aware area).
- **Review R024 (after step 5 of 6):** continue to step 6 (1-Wire with CRC-8 on the chip), the one test of D2's
  claimed advantage. So far D2 is about 78 % of D1's local area, 20 levels deeper (generic gates), and needs 1.1-2.4x
  D1's instructions (UART 14/13, SPI 20/11, WS2812 22/9); WS2812 passed as held-out. Not stalled: every step added a
  protocol or the ISA. The comparison table is in FUNDAMENTALS and STATUS.
- **Review R026 (budget used):** "comparable" criterion met: UART TX, SPI master (modes 0-3) and two held-out
  protocols (WS2812, 1-Wire) from programs, the held-out ones on the frozen ISA with an empty RTL diff. "Weaker"
  criteria: WS2812 bands were met at full speed; area is lower than D1's (about 78 %), depth higher (66 vs 46 generic
  levels, from the 16-bit adder), and the expected flexibility gain (CRC on the chip) did not fit beside a protocol in
  32 instructions (C9). Net: D2 is a smaller, simpler core with programs 1.1-2.4x longer. Both stay candidates; the
  choice is Yousef's.
- **ISA freeze (R022, 2026-12-16):** `11653decded6b3bce00b7b362f2d55bacceef723`. A held-out protocol counts for D2
  only if `git diff 11653de -- explore/pru/src` is empty when it passes (GUARDRAILS rule 6). A later RTL change (for
  example registering the adder if real timing fails) needs a new hash here, and held-out passes are re-earned.
- **Real build (R045, gds_explore run 49819895941, commit 3451f46, RTL identical to the freeze):** meets 60 MHz,
  setup slack +2.79 ns (worst corner), hold +0.115 ns, 8835 cells after place and route (6693 synthesised, 1241
  flip-flops), 13.1 % of the 8x4 core, precheck 10/10. Registering the adder is not needed; the "weaker" timing
  worry from R026 is closed.

## B1 comparison campaign: receive side and more held-out protocols on both frozen designs
- **Status:** done (R036 review): 8 of 8 steps (R027-R029, R031-R035). UART RX, SPI slave, NEC IR and PS/2 host pass on
  both frozen designs with no RTL change; held-out counts D1 2 -> 4, D2 2 -> 4; lessons L19, L20 and additions to L15,
  L17, L18. Outcome for the Converge choice: same held-out coverage, D1 with headroom (largest program 26 of 32), D2
  at its ceiling twice (32 of 32), D2 about 78 % of D1's area. Active from R027 (decided in the R026 review).
- **Goal:** complete the D1/D2 table before Converge without touching either design: receive-side protocols (UART RX,
  then SPI slave) from programs on both frozen ISAs, and each new held-out model (added one per review) tried on
  both. No RTL change to `explore/pio/src` or `explore/pru/src` (both diffs against their freeze hashes stay empty).
- **Why now:** the bench has UART RX and SPI slave models that no design has been run against, and clock recovery
  (FUNDAMENTALS primitive 9) is untested on both; this is the largest gap in what the table can say.
- **Done when:** UART RX and SPI slave tried on both designs (pass, or a written reason it cannot be done without an
  RTL change), or 2026-12-31, whichever comes first.
- **Budget:** 8 steps.
- **R030 review (3 of 8 steps used: R027-R029): continue.** UART RX passed on both designs (D1 10 instructions, D2
  12, same tests, samples within 1 clock of mid-bit) and the SPI slave in all modes on D1 (14 / 11 instructions, SCK
  up to 4.3 / 5 MHz). Not stalled: every step measured something new and gave L19. Revised order for the remaining
  5 steps, putting held-out protocols (the top score item) first: R031 SPI slave on D2; R032 and R033 NEC IR on D1
  and D2 (its model has been ready since R018 and no design has tried it); R034 and R035 PS/2 host on D1 and D2
  (model added in this review). R036 is the next review.

## B2 held-out breadth campaign: every new held-out model on both frozen designs
- **Status:** **done (R057 review): 14 of 15 steps (R037-R041, R043, R047, R049-R053, R055, R056).** Active from
  R037 (decided in the R036 review).
- **Goal:** raise the flexibility score (the top judging item) and test the D1/D2 ceiling before Converge: each
  held-out model, new or untried, run on both frozen designs with no RTL change. First Manchester (model R036; the
  design as receiver recovers the clock from an edge in every bit, the open half of FUNDAMENTALS primitive 9), then
  one new model per review (DMX512, SWD, JTAG). A protocol that does not fit a design is a result: write down by how
  many instructions it overflows and what would make it fit.
- **Inherits:** B1's harnesses (`*_session`, guarded device tasks), L17-L20, the planning-on-paper habit (L18).
- **Done when:** 2026-12-31 (end of Explore) or 13 steps.
- **Budget:** 13 steps (revised from 8 in the R042 review: R037-R041 used 5 on Manchester, both directions on both
  designs; each further model needs 2 steps, one per design, plus a possible follow-up such as R039's. Planned: R043 a
  compact D1 Manchester transmitter (is R041's gap the ISA or my program?), R044-R045 SWD on D1 and D2, then JTAG and
  DMX512 after the R048 review, 1 spare).
- **R042 review:** continue. 5 steps gave Manchester in both directions on both designs, both at 10 clocks per bit
  receiving and 18 transmitting; the held-out count stays 5 on each (Manchester counts once). Next model SWD
  (written in R042): of the three left it is the one that tests something new (one bidirectional pin with a
  turnaround, a three-way ACK decision with retry, 33-bit data phases through 16-bit registers) and the one most
  likely to press D2's 32-word ceiling; DMX512 is mostly UART TX plus a long break, JTAG mostly SPI plus a TMS pin.
- **Progress:** step 7 (R047): SWD host on D1, 29 instructions, passes on the frozen ISA (held-out D1 5 -> 6). Steps
  R044-R046 were spent on CI and the real builds, so the plan shifts: the R048 review, then SWD on D2.
- **R048 review:** continue. 7 of 13 steps used; held-out D1 6, D2 5; every model so far passes on D1, and D2 has
  failed none it was tried on, but it sits at 28-32 of 32 words on four of them. Not stalled: R043 and R047 each
  added a lesson (now L22) and R047 a protocol. JTAG model written (benchmark addition in a review run, rule 5),
  because it is the remaining model that tests something new: a 16-state TAP driven by TMS, with TMS = 1 required on
  a scan's last bit, in the same cycle (DMX512 is UART TX plus a timed break, which both designs already do).
  Plan for the 6 steps left: R049 SWD on D2 (paper count first; if it overflows 32 words, record by how much and what
  would fit, L18), R050 JTAG on D1, R051 JTAG on D2, R052-R053 DMX512 on both once the R054 review adds the model,
  1 spare. Explore ends 2026-12-31; B2 ends then whatever is left.
- **Progress:** step 8 (R049): SWD host on D2 passes on the frozen ISA (held-out D2 5 -> 6) as a 20-word bit engine
  with the host deciding after every ACK; D1's split did not fit on paper (about 33-36 words).
- **Progress:** step 9 (R050): JTAG host on D1, 27 instructions, the chip walking the TAP (held-out D1 6 -> 7).
- **Progress:** step 10 (R051): JTAG host on D2 as a 14-word bit engine, the host walking the TAP (held-out D2
  6 -> 7). Both designs now pass all 7 written held-out models; on the last two D2 needed the bit-engine split.
- **Progress:** step 11 (R052, the spare): D1 under D2's split, measured: SWD 13 words (D2 20), JTAG 8 (D2 14).
  Under the same split D1's programs are 0.57-0.65x D2's, the L17 ratio; the gap between designs is the split D2
  is forced into, not only the ISA.
- **Progress:** step 12 (R053): sample-margin check with a target 1 clock slower; D1's JTAG program fixed (TDO read at
  the rise, 26 words); D1's SWD rate quoted with its margin (6 clocks per cycle at zero margin, 8 with 1).
- **R054 review:** continue. 12 of 13 steps used; held-out D1 7, D2 7 on the raw count. **Counting rule (from now
  on):** a held-out pass is *chip-handled* when the program makes the protocol's decisions and timing on the chip
  (the host supplies data and reads results, with parity/CRC allowed on the host, as before), and *host-assisted*
  when the program is a generic bit engine and the host makes the protocol decisions (TAP walk, ACK handling). Both
  count under GUARDRAILS rule 6 (new program, new model, no RTL change); STATUS shows both numbers: D1 7 chip-handled;
  D2 5 chip-handled + 2 host-assisted (SWD, JTAG). How to weigh them in the Converge choice is Yousef's (STATUS
  question). Cost of host assistance, from the program structure: one SWD read is 1-2 host round trips on D1's
  chip-handled program and 4-5 on a bit engine; one 32-bit JTAG scan 1 against 6.
  **Budget:** 13 -> 15 steps: DMX512 (model written in this review) needs one step per design (R055, R056); the
  spare was used by R052. **Deferred to the next review (R060):** an output-delay option for `SwdTarget` and
  `JtagTarget` and re-quoting the fastest rates with it (C21), because this review's time went to the DMX512 model,
  which gates the last held-out protocol. B2 ends after R056 or on 2026-12-31.
- **Progress:** step 13 (R055): DMX512 transmitter on D1, 17 instructions, chip-handled (held-out D1 7 -> 8).
- **Progress:** step 14 (R056): DMX512 transmitter on D2, 20 instructions, chip-handled (held-out D2 7 -> 8). Every
  held-out model in the benchmark now passes on both frozen designs: D1 8 chip-handled, D2 6 + 2 host-assisted. B2's
  goal is met with 1 step of its budget left; the R060 review closes it and plans the run-up to Converge.
- **R057 review: closed** (brought forward from R060: B2 had no step left to take, so a work run had no direction).
  Outcome: all 8 held-out models pass on both frozen designs with no RTL change since each freeze (`git diff`
  against `e1c89ef` and `11653de` empty): D1 8 chip-handled (largest program 29 of 32, SWD); D2 6 chip-handled + 2
  host-assisted (SWD and JTAG as bit engines; the chip-handled split does not fit 32 words). Held-out counts went
  D1 4 -> 8, D2 4 -> 8 in 14 steps. Lessons: L21 (model first, shared host encoding), L22 (fix the split before
  comparing), evidence for L17's shape; candidates C21 (output delay) and C22 (start-up glitch) open into B3.

## B3 margins and start-up campaign: make every passing program robust on both frozen designs
- **Status:** **done (R065 review): 6 of 6 steps (R058, R059, R061-R064).** Active from R058 (decided in the R057
  review).
- **Why now, and why this:** Explore has 14 days left and the Converge choice (D1 or D2) is Yousef's (rule 14), so the
  next work must pay off under either choice. B2 showed that a passing test can hide a real bug when the bench model
  is more forgiving than hardware: D1's JTAG read at the synchroniser minimum (R053), D1's DMX512 start-up pulse
  (R055). The judges weigh verification depth (scoring item 4) and the write-up; numbers quoted with no margin would
  be wrong in the write-up. A new architecture (D3-D5) now would be built on one design's lessons with no time to
  converge it; D4's assists in particular would mean choosing a base design.
- **Hypothesis:** if every program that reads a target-driven pin is run with the target 1 clock slower
  (`out_delay = 1`, R057) and every program that drives an idle-high pin is checked for a start-up pulse, then
  1-3 more programs will show a zero-margin read or a start-up glitch like R053's and R055's, each fixable in the
  program alone (no RTL change), and the fastest rates in STATUS will drop by about 1 clock of half period where
  they were quoted at zero margin.
- **Plan:** R058 SWD and JTAG tests at `out_delay = 1` on D1 and D2 (added as stronger tests, the old ones kept),
  re-quote the rates; R059 C22: every program driving an idle-high pin (UART TX, DMX512, SWD/JTAG idle levels,
  Manchester, NEC) on both designs, checked on the model for a pulse before the first frame; R060 review; then the
  other reads of a device-driven pin (1-Wire presence and read slots, PS/2 device data, SPI slave's MISO is the
  design's own) if their models can take a delay, and C16's sustained host-port rate measured once.
- **Inherits:** the bench (now with `out_delay`), L7, L13, L19, L20, L21; both frozen designs and their suites.
- **Done when:** every program that reads a target-driven pin has passed with 1 clock of target output delay or has
  a written limit, every program that drives an idle-high pin is checked from reset, and STATUS quotes every fastest
  rate with its margin; or 2026-12-31.
- **Budget:** 6 steps (R058-R059, R061-R064; R060 is a review).
- **Exit / park rule:** if the first two steps find nothing to fix, C21/C22 are judged in R060 and the rest of the
  budget is cut to what still measures something new.
- **Rule 6 still holds:** no RTL change in `explore/pio/src` or `explore/pru/src`; a fix is a program change.
- **Progress:** step 1 (R058): SWD and JTAG margins measured on both designs with the target late (7 new tests, each
  with its failing limit). D1: h - 3 clocks in all four programs (SWD and SWD bit engine 0 at 6 clocks per cycle,
  1 at 8; JTAG and JTAG bit engine 1 at 8). D2: SWD 2 at 6, JTAG 5 at 9. No program needed a fix: every quoted
  rate already had a known margin except D1's SWD bit engine at 6 (R052), now quoted as zero margin.
- **Progress:** step 2 (R059): start-up check from reset on the RTL of both designs (`test_startup_idle_levels`, 10
  and 9 programs, plus a test that sees it fail). It failed on 4 program families: UART TX (D1, D1 with the divider,
  D2), SPI master CS in every mode (D1 1 clock, D2 2), and D2 SCK rising inside that CS pulse in modes 2-3. All fixed
  by reordering (value before direction), no size change, SPI frames 1 clock longer between CS. New finding for a
  later step: both SPI slave programs drive MISO from reset whether CS is high or low (a second slave on the bus
  would see contention).
- **R060 review: continue.** 2 of 6 steps used; both found real faults the tests had hidden (zero-margin rates, start-up
  pulses in 5 programs), so B3 is far from stalled; C21 -> L24, C22 -> L25. Benchmark (review run, rule 5):
  `SpiSlave` takes `out_delay` (self-tested at 0, 1 and a whole SCK period) because the SPI master, a designed
  protocol, quotes minimum half periods (D1 3, D2 5) that were measured at zero delay. Plan for the 4 steps left:
  R061 SPI master margins on both designs (the minimum half period with the slave 1 clock late, each with its
  failing limit); R062 SPI slave programs release MISO while CS is high (both designs, if they fit; else write the
  overflow); R063 C16: the sustained host-port rate measured once per design (UART TX back to back from the host);
  R064 spare, or delay options for the 1-Wire, PS/2 and I2C slave models in a review if R061 shows margins matter
  for designed protocols. B3 ends after R064 or on 2026-12-31; the R066 review plans the run-up to Converge.
- **Progress:** step 3 (R061): SPI master margins, all 4 modes on both designs (`test_spi_master_margin`). D1: half -
  3 clocks (0 at the quoted minimum 3, 1 at 4); D2: 3 at its minimum 5. Margins matter for designed protocols too;
  delay options for the 1-Wire, PS/2 and I2C slave models are benchmark changes, so they wait for the next review.
- **Progress:** step 4 (R062): both SPI slave programs leave MISO undriven from reset until CS_N first falls
  (reordering, same sizes and minimum half periods; a new test fails on the old programs). Releasing MISO between
  frames is written down as a limit, not done: neither program watches CS_N while following SCK (D1's WAIT and JMP
  PIN see one pin each), so it needs the host to mark each frame's last byte; on paper D1 CPHA 1 11 -> 15 words, CPHA
  0 14 -> about 20 with the next byte's first bit 2 clocks later (minimum half period about 9 instead of 7).
- **Progress:** step 5 (R063): C16 measured on the pins of both designs (`test_host_port_word_rate`, a 6-instruction
  program pulsing a pin per word pulled): 256 clocks per word in one WRITE_FIFO frame, 332 one word per frame, 408
  with a status poll per word; identical on both (one port). A first attempt that streamed Manchester with no flow
  control failed at every rate (first word late, then FIFO over- or underrun): written down, not kept.
- **Progress:** step 6 (R064, the last): open-drain discipline on both designs. The tests' `design_puller` now fails
  a test whenever an open-drain pin (I2C, 1-Wire, PS/2) is driven high; a new test sees it fail on a program that
  does. B3's budget is used up: the next step is a review.
- **R065 review: closed.** Outcome against the exit criteria: every program that reads a device-driven pin has a
  measured margin with its failing limit (SWD, JTAG and both bit engines, SPI master; D1 h - 3 clocks, D2 2-5 at its
  fastest), and STATUS quotes the rates with it; every program that drives an idle-level pin is checked from reset
  (5 start-up pulses found and fixed by reordering); plus three properties now checked that were assumed (SPI slave
  MISO free until selected, the host port's word rate, open-drain discipline). The hypothesis predicted 1-3 hidden
  faults; B3 found 7 (2 zero-margin rates, 5 start-up pulses), all fixed in programs or re-quoted, with no RTL change
  on either design. Lessons L24, L25, L26. Left open, for the benchmark (R066): the open-drain check inside the
  bench's `design_puller`, output-delay options for the 1-Wire, PS/2 and I2C models.

## B4 held-out breadth, second round: new held-out models on both frozen designs
- **Status:** **done (R081 review): 11 of 11 steps (R067-R071, R073-R075, R077, R079, R080).** Active from R066
  (decided in the R065 review). R066 is a review (multiple of 6) and adds the first model.
  *R066: the CAN 2.0A transmit model is written (`bench/protocols/can.py`, 6 self-tests, 4 mutation checks). Steps
  used: 0 of 8 (models come from reviews). Next: R067 CAN on D1 (paper count first), R068 CAN on D2.*
- **Progress:** step 1 (R067): CAN 2.0A transmit on D1, 30 instructions, chip-handled with bit stuffing on the chip
  and every bit exactly 480 clocks (held-out D1 8 -> 9). Paper count before writing: 29-31; came out at 30.
- **Progress:** step 2 (R068): CAN 2.0A transmit on D2, 32 of 32 instructions, chip-handled, every bit exactly 480
  clocks (held-out D2 8 -> 9: 7 chip-handled + 2 host-assisted). The hypothesis that stuffing would overflow D2's 32
  words is refuted: reading the last bit back from the bus instead of storing it made it fit exactly. CAN is done on
  both designs; the spare step for it is unused. Next model (MDIO) comes from the R072 review.
- **Progress:** step 3 (R069, CAN's spare): the stuff bit after the last CRC bit (ID 0x009) is checked clock for
  clock on both designs (pins = model, bus = encoder, every bit 480 clocks), where before only the receiver's 2 %
  grid judged it.
- **Progress:** step 4 (R070, paper only, L18): CAN *receive* with an on-time ACK (destuff, recover the bit clock on
  recessive-to-dominant edges, drive the ACK slot only at the right bit) estimated on paper for both designs. It
  needs, at once: the run length (destuffing), the bits left to the end of the CRC (to place the ACK; the host can
  supply it from the DLC with about 1.4 bits to answer), a resync timeout, and a bits-per-RX-word counter (or one RX
  word per bit). **Estimate (R070, uncalibrated; R068 disproved a similar overflow estimate):** D1 has two counters
  for three or four jobs, so a full receiver needs a split; D2 about 32-36 words. Neither can check the CRC before
  the ACK cheaply (no XOR on D1; about 9 words on D2), so either would ACK a bad frame. A full CAN node may be past
  what either instruction set does in 32 words: evidence to weigh for D4 (edge-tracking clock recovery, destuffing,
  CRC) and the 64-word question, after a real listing.
- **Progress:** step 5 (R071, measurement): the listen-only part built on D1 (31 instructions; not a held-out pass,
  since the benchmark lists CAN as a transmitter only). It destuffs on the chip and finds the frame's end from 6
  recessive bits (no length needed); it stores exactly SOF..CRC for R067's frames. With hard sync on SOF only (X and
  Y are both used: word packing and the run), senders within 0.5 % pass a 98-bit frame (8 bytes) and 0.7 % fails: measured,
  where R070 guessed 0.3 %. So on D1 the counters, not the words, are the limit: resync, the ACK's position and the
  CRC check are what is missing, each needing a counter or an XOR.
- **R072 review:** continue. 5 of 8 steps used (R067-R071); held-out D1 8 -> 9, D2 8 -> 9 (CAN transmit, both
  chip-handled with stuffing on the chip). The hypothesis held for D1 and was beaten on D2 (stuffing was expected to
  overflow its 32 words; it fit exactly). **CAN receive is not added as a benchmark role:** a listen-only receiver
  is not a CAN node (no ACK, 0.5 % tolerance against 1.58 %), and a full node does not fit D1 (R070, R071), so a
  receive role would measure the instruction sets' limit rather than flexibility; it stays a measurement and
  evidence for D4 (FUNDAMENTALS). One protocol counts once, as Manchester does with both roles. **Next model written
  in this review:** MDIO (`bench/protocols/mdio.py`), clause 22 station. Plan: R073 MDIO on D1, R074 on D2, 1 spare
  (8 of 8). I2S (the third model) would need a budget extension at R078; decided there against the time left (the
  Explore phase ends 2026-12-31).
- **Progress:** step 6 (R073): MDIO station on D1, 26 instructions, chip-handled (held-out D1 9 -> 10). Paper
  count 26, the same; read margin measured: the PHY may be 21 clocks late.
- **Progress:** step 7 (R074): MDIO station on D2, 32 of 32 instructions, **chip-handled** (held-out D2 9 -> 10: 8
  chip-handled + 2 host-assisted). The R073 sketch expected about 32-34 chip-handled; the listing came to 32 by
  one shared bit loop for everything after the preamble (r1:r3 shifted as one 32-bit register, the line sampled
  into r7 on every bit, so a write reads itself back), the read/write decision taken from what is left of the
  header word after 14 bits, and a phase counter whose DJNZ falls through once and branches the second time.
  Read margin measured: the PHY may be 20 clocks late (D1 21). MDIO is done on both designs; 1 spare step left
  (8 of 8 after it), then the budget is used up and the next step is a review (PROTOCOL section 3).
- **Progress:** step 8 (R075, the spare): R059's from-reset start-up check (L25) run on the four B4 programs,
  written after it: CAN TX recessive and MDC low from the first driven clock on both designs, both passing; each
  case seen to fail under a mutation (driver before value on CAN, MDC driven high). **Budget used up (8 of 8):**
  R076 is a review.
- **R076 review: extend, by 3 steps, for the third model.** Against the exit criteria: 2 of 3 models pass on both
  designs (CAN transmit, MDIO), all chip-handled, zero RTL change; budget 8 of 8 used; no model failed to fit (the
  park rule did not fire). The hypothesis held for D1 and was beaten on D2 twice (both models fit at 32 of 32, L18).
  Extending is chosen because the third model tests a primitive nothing has tested (a stream with no idle state),
  a held-out pass counts for either Converge choice, and 14 days of Explore remain. **Model written in this
  review:** I2S (`bench/protocols/i2s.py`, 3 self-tests, 4 mutation checks). **Steps:** R077 I2S on D1 (paper count
  first); R078 is a review (multiple of 6: the `design_puller` open-drain check, output-delay options for 1-Wire,
  PS/2 and I2C, program memory evidence); R079 I2S on D2; R080 spare. **Done when:** I2S tried on both designs, or
  2026-12-31. **Exit rule:** unchanged (a model that fits neither design in 2 steps is written up with its
  overflow). Hypothesis for I2S: both designs stream 16-bit stereo with every bit clock period exact at 48 kHz-ish
  rates chip-handled; the host port (L26) stops D2 at about twice D1's slowest gap-free bit clock (two 16-bit
  words per frame against one).
- **Progress:** step 9 (R077): I2S controller on D1, 14 instructions, chip-handled (held-out D1 10 -> 11). Paper
  count 14, the same; the first RTL run found the PULL in the wrong phase (in the last bit's low phase, a stream
  that ends never clocks its last LSB), which the model showed at once (L21 skipped, then applied). The host port
  binds as predicted: gap-free down to h = 5 batched (h = 4, 256 clocks per word, stalls), h = 6 unbatched.
- **R078 review: continue** (9 of 11 steps used; I2S passes on D1; next R079 I2S on D2, R080 spare). This review's
  benchmark work: open-drain discipline moved into the bench's `design_puller`, and the open-drain line fixed to
  ask the design's puller while a device pulls (it did not, so the check never ran in the fight it exists for;
  candidate C25). Deferred to the next review (R084): output-delay options for 1-Wire, PS/2 and I2C devices.
- **Progress:** step 10 (R079): I2S controller on D2, 25 instructions, chip-handled (held-out D2 10 -> 11: 9
  chip-handled + 2 host-assisted). Model first (L21): the RTL passed at once. One loop over two 32-bit shifts, the
  WS pattern shifted like data. Host-port bound as predicted: about 2.2x D1's slowest gap-free bit clock (h = 11
  batched, 13 unbatched). **I2S done on both designs: B4's third model, so B4 has met its "done when" (3 models
  on both designs).** 1 spare step left (R080).
- **Progress:** step 11 (R080, the spare): I2S started with an empty TX FIFO, measured on both designs: both ran
  their lead bit clocks before the first PULL and stalled, so the receiver locked to the stall (383 / 706 clocks)
  and rejected the stream. D1 fixed by pulling the first frame before any SCK edge (14 -> 17 instructions; SCK now
  idle low until there is data, added to the start-up check). D2's same fix counts to about 33 words on paper (a
  flag to tell the start from a frame end, an explicit lead, and the branch the DJNZ fall-through then needs), so
  D2 keeps its program and the host requirement is tested instead: preload the first frame. **Budget used up (11
  of 11): the next step is a review.**
- **Why now, and why this:** held-out protocols are the top scoring item, and a pass on both frozen designs counts
  whichever design Yousef picks for Converge (rule 14), so this is the highest-value work that does not wait on his
  choice. B2 passed all 8 listed models on both designs, so the list itself is now the limit. New models should test
  primitives nothing has tested yet (FUNDAMENTALS: bit stuffing, a stream bound by the host port, a two-wire
  management bus), not more of the same.
- **Hypothesis:** if each review adds one held-out model that exercises an untested primitive, D1 passes it
  chip-handled within 32 instructions and D2 passes it at least host-assisted, so the held-out counts rise by one per
  model on both designs with zero RTL change; bit stuffing is the most likely to overflow D2's 32 words.
- **Candidate models, in order:** (1) CAN 2.0A transmitter (bit stuffing after 5 equal bits, CRC-15, an ACK slot read
  back; 125 kbit/s = 480 clocks per bit, so time is plentiful and program size is the test); (2) MDIO (IEEE 802.3
  clause 22 management: preamble, turnaround like SWD's, 16-bit read and write); (3) I2S transmitter (a continuous
  stream, the first protocol bound by the host port, L26). The model, its self-tests and its mutations are written in
  a review (rule 5, unless Yousef extends the work-run exception: STATUS question).
- **Inherits:** the bench and harness patterns of B2 and B3, L17-L26, the counting rule (chip-handled vs
  host-assisted), the paper count first (L18), model first (L21).
- **Done when:** 2026-12-31 (end of Explore), or 3 new models each tried on both designs.
- **Budget:** 8 steps (2 work steps per model plus one spare each for a follow-up; models come from reviews).
- **Exit / park rule:** a model that fits neither design within 2 steps is written up with its overflow on paper
  (what would make it fit) and B4 moves to the next model.

- **Outcome (R081 review):** done; "done when" met (3 new models, each tried on both designs). Held-out D1 8 -> 11,
  all chip-handled; D2 8 -> 11 (9 chip-handled + 2 host-assisted); zero RTL change on either. The hypothesis held on
  D1 (every model fit within 32: 30, 26, 17) and was beaten on D2 (stuffing, expected to overflow, fit at 32 of 32;
  MDIO 32 of 32; I2S 25), but D2 met its ceiling again in a robustness fix (I2S start, about 33). Primitives newly
  tested: bit stuffing (CAN), a managed turnaround with a 32-bit preamble (MDIO), a stream with no idle state (I2S).
  Lessons: L27, L28 (promoted R072); L18, L21, L25, L26 gained evidence; C25 (R078) open. Not done: a full CAN node
  (counters on D1, words on D2: FUNDAMENTALS); output-delay options for open-drain devices (moved into B5).

## B5 spec corners: run the open-drain programs against devices at the edges of their specs
- **Status:** **done (R087 review): 5 of 5 steps (R082, R083, R085, R086, and R084's bench addition).** Active from R082
  (decided in the R081 review).
- **Why now, and why this:** Explore ends 2026-12-31 and the Converge choice is Yousef's, so the loop works on what
  pays off for either design. Every protocol program so far was judged against devices at nominal timing (plus the
  SWD, JTAG, SPI and MDIO targets' output delay, B3/B4). The open-drain held-out programs (1-Wire, PS/2) and D1's
  I2C master are where real parts vary most, and the bench already models their spec ranges: `OneWireSlave` takes a
  presence delay of 15-60 us, a presence pulse of 60-240 us and a read-0 hold of 1-15 us; `Ps2Device` a clock half
  period of 30-50 us; `I2cSlave` clock stretching. So the first steps need no bench change (rule 5).
- **Hypothesis:** both designs' 1-Wire and PS/2 programs, and D1's I2C master, pass at every corner of those ranges
  with no program change, because their samples sit inside the specs' guaranteed windows; where one fails, the
  failure is a fixable sample point in the program (L24's kind), not an instruction-set limit.
- **Steps:** R082 1-Wire at the corners on both designs (8 corners of 3 parameters, or the 4 that bound the sample
  point); R083 PS/2 at 30 and 50 us half periods on both designs, plus a device that answers at the latest moment
  the spec allows; R084 is a review (a multiple of 6): the I2C slave's data hold time (an option it does not have yet;
  bench addition) and the results so far; R085 I2C at the corners on D1; R086 spare.
- **Inherits:** the bench models and their parameter checks, L7 (each corner test is seen to fail by a corner just
  outside it, where the model allows one), L24 (margins are measured, not argued), L25.
- **Done when:** the three protocols are run at their spec corners on every design that has a program for them, or
  2026-12-31.
- **Budget:** 5 steps (R082, R083, R085, R086, plus R084's bench addition).
- **Exit / park rule:** a corner that fails is fixed in the program if that fits in 32 words and one step; otherwise
  it is written up with its cause, and B5 moves on.
- **Progress:** step 1 (R082): 1-Wire on both designs passes Read ROM at all 4 presence-timing corners (start 15/60
  us, length 60/240 us), no program change. The model's `hold_us` (1-15) turned out not to be a spec range but how
  long the slave holds a 0 after the master's edge (real slaves guarantee about 15 us), so it is measured as the read
  margin instead: 10 us passes and 9 fails on both designs, so both sample 9-10 us into the slot, 5 us inside the
  spec's 15.
  Step 2 (R083): PS/2 on both designs passes the whole held-out session (scan codes, set LEDs, echo) with keyboards at
  both ends of the clock rate (30 and 50 us half periods), no program change; the session is seen to take 1.5x as
  long at 50 us, so the corner took effect. Not done: a device that answers a request-to-send at the latest moment
  the spec allows (it may wait up to 10 ms before clocking); `Ps2Device` starts at once and has no option for it,
  so that is a bench addition for the R084 review.
  **R084 review: continue, steps revised.** Correction to R083: the 10 ms in R083's notes is a device's longest
  polling interval for a request-to-send; the spec's 15 ms bound is from the host's first CLK-low edge, which a host
  that inhibits between transactions (both programs) passes long before, so the poll is the corner that binds. Bench
  (rule 5): `Ps2Device(answer_us=0-10,000)` and `I2cSlave(valid_delay=clocks)` (t_VD;DAT), both default to the old
  behaviour; self-tests 62 -> 64. Remaining steps: **R085** I2C on D1 at real bus timing (standard mode, SCL low
  >= 4.7 us via CLKDIV, and fast mode) against a slave at the longest data valid time, with stretching; **R086** the
  late PS/2 device (a 10 ms poll) on both designs. Both programs wait on edges with no timeout, so both are expected
  to pass; R085's risk is the sample point inside SCL high and whether one 5-bit delay field reaches 4.7 us.
  Step 3 (R085): D1's I2C master, unchanged, passes the whole write + repeated-START read at standard mode (CLKDIV
  60, half 5: SCL low 6.0 us, high 7.0 us) and fast mode (CLKDIV 15, half 6: 1.75 / 2.0 us) against a slave at the
  longest data valid time (207 / 54 clocks), with and without 10 us stretching; t_LOW and t_HIGH met. The limit is
  the shortest SCL low: a slave one clock slower than it is rejected (seen to bite). The delay field is 8 bits, not 5,
  so no instruction change was needed.
  Step 4 (R086): the PS/2 programs on both designs, unchanged, pass the whole held-out session against a keyboard
  that polls for a request-to-send only every 10 ms (`answer_us=10_000`); the session is 30.0 ms longer (three
  commands), and the bench checks the program holds DATA low with CLK released throughout. B5's planned steps are
  all done (budget: 5 of 5, R084's bench addition counted); every corner passed with no program change.
- **Outcome (R087 review):** done when met: 1-Wire (both designs), PS/2 (both) and I2C (D1, the only design with
  an I2C program) were run at their spec corners. Every corner passed with no program change. Measured margins:
  1-Wire reads 5 us inside the spec's 15; I2C's SCL low exceeds the slowest slave's data valid time by 2.55 us
  (standard) and 0.85 us (fast); PS/2 is indifferent to clock rate and device latency (edge-following, no
  timeouts). The hypothesis held, and no instruction-set limit was found. Bench gained two options (R084). Not
  checked: the I2C master's own START/STOP setup and hold times and bus free time (only t_LOW, t_HIGH and the
  slave's data valid time).

## B6 receive with clock recovery: a CAN receiver that resynchronises and ACKs, on both frozen designs
- **Status:** done (R093 review: "done when" met at R092, 4 of 5 steps).
- **Outcome (R093):** both designs resynchronise a CAN receiver in 32 words by moving destuffing to the host (D1 20
  words, D2 30; both 4.5 % relative rate offset, near the 5 % ceiling of a mid-bit sample over a 10-bit edge gap;
  CAN needs about 3.2 %, 2 df). Neither does destuffing, resync and the ACK at once: D1 lacks a third counter (plus
  about 40-45 words), D2 lacks words (about 63). The hypothesis was half right: resync fit (better than the 1.5 %
  guessed, at the cost of destuffing, not of the CRC check), the ACK did not. Unit correction made on the way (1.58 %
  is per node). What was not checked: a real CAN node's SJW-limited resync (both programs re-centre fully on every
  falling edge, which is fine for a receiver but is not how a CAN controller behaves), error frames, and bit rates
  other than 125 kbit/s at 60 MHz (480 clocks per bit).
- **Why now, and why this:** Explore ends 2026-12-31 and the Converge choice is Yousef's, so the loop works on what
  pays off for either design. FUNDAMENTALS' open questions name one class no program has done: a receiver that
  recovers the clock from data with bit stuffing. R071's D1 listen-only CAN receiver destuffs with hard sync only
  (0.5 % rate tolerance against CAN's 1.58 %), and does not ACK. Whether a full receiver fits a program decides
  whether the Converge design needs a line-coding assist (D4), a Converge-time decision either way. No bench change
  is needed: `can.CanSender` takes a fractional `cpb` (an off-rate sender) and reads the ACK slot.
- **Hypothesis:** D1 can resynchronise on recessive-to-dominant edges and drive the ACK slot within 32 words, by
  dropping something R071's program keeps (for example the host-side CRC check stays on the host), and so reach
  about 1.5 % rate tolerance. D2 probably cannot within 32 words (L18). Where one does not fit, the written-up gap
  names the assist that would close it (an edge-resync counter, or a destuff counter), with a cell estimate.
- **Steps:** R088 D1: resync added to R071's receiver, tolerance swept (+/-0.5, 1.0, 1.5 %); R089 D1: the ACK slot
  driven, judged by CanSender; R090 review (a multiple of 6); R091-R092 D2: the same, or a paper count if it cannot
  fit; R093 spare.
- **Inherits:** R071's receiver and its tests, `can.CanSender`, `can.wire_bits`, L18 (structural fixes before
  giving up on 32 words), L21 (run the program on a model first), L24 (margins measured), L7.
- **Done when:** both designs have either a receiver measured for tolerance and ACK, or a written-up reason it does
  not fit with the assist that would make it fit; or 2026-12-31.
- **Budget:** 6 steps (R088, R089, R091, R092, R093, plus R090's review).
- **Exit / park rule:** a design whose receiver does not fit after 2 steps is written up (words needed, what is
  missing, the assist and its cost), and B6 moves to the other design.
- **Progress:** R088 (step 1 of 5): D1 resynchronises, as a trade. R071's receiver keeps PC = last bit, Y = run,
  X = bits per word; resync needs a fourth job (an edge-search timeout). `canrx_resync_program` (20 words, CLKDIV 8)
  spends Y on it and gives up destuffing and the end-of-frame check (the host destuffs and reads the frame length
  from the DLC; the chip streams every wire bit, idle 1s included). Measured on RTL and the model: exact on 8 frames;
  relative rate offset +-3.2 % and +-4.5 % pass on a frame with six 10-bit edge gaps (the most stuffing allows) and on
  8 x 0x55, +-5 % fails (L7; 10 bits x 5 % = half a bit, the ceiling for a mid-bit sample). Unit correction: CAN's
  1.58 % is per node; two nodes may differ by 2 df = 3.2 %, which is what these sweeps measure (Bosch bit timing note),
  so R071's 0.5 % was about a sixth of the need, not a third. Open for R089: the ACK slot needs the frame's bit position,
  and with Y spent and X packing words D1 has no counter for it; R089 counts on paper first (L18) whether X can place
  the ACK (for example the host sends the wire-bit count once it has the DLC, X counts down, words pushed on a fixed
  pattern), and builds it only if the count fits.
- **R089 (step 2 of 5, paper count, L18): D1 cannot do a full node; the gap is written up.** A full CAN receiver
  needs four jobs at once: (a) the last bit, (b) the run (destuffing, and 6 recessive = frame end), (c) an edge-search
  timeout (resync), (d) a place for the ACK. Packing RX words needs (e) a bit count. D1 has the PC (a) and two
  counters, so a program gets two of {b, c, d} with X on (e), or (d) with X if it gives up packing:
  | Program | X | Y | Gets | Misses |
  |---|---|---|---|---|
  | R071 | bits per word | run | destuff, frame end on chip | resync (0.5 % offset), ACK |
  | R088 | bits per word | edge search | resync (4.5 %) | destuff and frame end (host), ACK |
  | ACK, paper | chunk length, fed by the host | run | destuff, frame end, ACK | resync |
  The ACK row, counted on R071's listing: the host feeds one control word per chunk (PULL; OUT X; X = 0 means "the
  ACK slot is next"), prefilled 19 (SOF..DLC) and 8, then, once it has read the DLC, the chunks up to the CRC
  delimiter. The ACK always follows the recessive CRC delimiter, so only the "last bit 1" copy needs the ACK test.
  Count: R071's 31, + 2 (PULL, OUT X in the "last bit 0" copy's word reload), + 3 (PULL, OUT X, JMP X == 0 in the other),
  + 3 (the ACK path: drive TX dominant one bit, release, back to the run code), - 2 (END no longer pushes X: the host
  set the chunks) = **about 37 words, over 32** even before timing trampolines; structural savings found on paper
  (sharing the two reload paths costs a tick of timing in one copy, so its trampoline grows) do not recover 5 words.
  It also asks the host to answer within 8 bit times (about 10 us of SPI for a write and a read at clk/8: under
  500 kbit/s only). A packed receiver that does all three (b, c, d) needs a third counter.
  **The assist that closes it:** a third down-counter with its own JMP condition (D1 has two free condition codes, 6
  and 7) and a load from SET/OUT, plus about 40-45 words of program (so the 64-word memory, about 3.3k cells by R017's
  103 cells per word). The counter's own cost is not measured (a 16-bit register, a decrement and a zero test, small
  next to the memory; an 8-bit one would do for CAN's 1-108 bits). **Verdict under the exit rule:** D1's receiver
  does not fit after 2 steps (R088, R089); B6 moves to D2 after the R090 review. Not built: the ACK variant without
  resync (it would show only that the host-fed chunk scheme works, at 0.5 %).
- **R090 review: continue, on D2.** Against "done when": D1 is done (receiver measured for tolerance, R088; the ACK
  written up as not fitting with the assist that would make it fit, R089). The hypothesis was half right: D1 did
  resynchronise (4.5 %, beyond the 1.5 % guessed, by dropping destuffing rather than the CRC check), but not with
  the ACK in 32 words. Next, D2 (8 registers and an ALU, so counters are not its limit; words are, L18):
  R091 the resynchronising receiver (R088's host-destuff scheme first, swept with R088's frames and offsets,
  its words counted on paper before code); R092 whether destuffing or the ACK fits beside it, or a paper count if
  not; R093 spare (or the review's write-up of B6 for the Converge question). Budget unchanged (R093 the last).
- **R091 (step 3 of 5): D2 resynchronises too, in 30 words.** R088's scheme (the host destuffs) on D2: r1 bits,
  r2 bits per word, r3 the edge search, r6 = 0x8000 to store a 1. Paper count 29, built 30 (LDI stops at 16383, so
  0x8000 takes LDI and two ADDs). Measured on RTL and the model: exact on the 8 frames; +-3.2 % and +-4.5 % pass on
  the 10-bit-gap frame and 8 x 0x55; +5 % and +-6 % fail, -5 % passes. Same tolerance as D1 (D2 polls every 2
  clocks, D1 every 32), but 30 words against 20: no delay field, so each path's padding is an instruction and
  word handling needs a balancing pair. D2 has registers to spare (r4, r5, r7 free) but only 2 words: R092 counts
  destuffing (a run register and its tests) or the ACK beside this on paper first; it will not fit 32 words if it
  needs more than 2.
- **R092 (step 4 of 5, paper count, L18): neither destuffing nor the ACK fits beside D2's resync.** Counted against
  R091's 30-word listing; D2 has the registers (r4, r5, r7 free) but 2 words.
  | Addition | What it needs | Words |
  |---|---|---|
  | Destuffing and frame end | r4 run and r5 last bit, updated on the three paths that store a bit (0, edge, timeout): about 3 each plus 1 to keep each path's length; a stuff-pending flag (r7) tested before SMP stores, a skip path that checks and does not store; 6 recessive ends the frame (push the partial word and r2) | about 20: **50** |
  | ACK slot | r5 counts wire bits to the ACK on the three paths (DJNZ, 1 each, plus 1 each to keep lengths); the count from the host by a PULL at a fixed bit (the host knows it only once it has the data and its CRC: the CRC's stuff bits depend on it); drive TX dominant for one bit and resume the timing | about 13: **43** |
  | Both (a full node) | | about **63** |
  Even R070's listen-only destuffing receiver without resync was 32-36 on paper. So D2 needs the 64-word memory for
  either addition and fills it for a full node (63 of 64, before any fix); D1 needs a third counter and about 40-45
  words. The ACK also asks the host for a count it can know only about 15 to 20 bits before the slot (the CRC field),
  through 16-bit RX words that arrive every 16 bits: not at real CAN rates on either design, so a full node wants the
  count on the chip (destuffed bits from the DLC), which is the destuffing row again. **B6 "done when" is met**: both
  designs have a receiver measured for tolerance (D1 R088, D2 R091: both 4.5 %), and the ACK and destuffing beside
  resync written up with what would make them fit (D1: a third counter + 64 words; D2: 64 words). R093 is the review
  that closes B6.

## B7 receive rate ceiling: how fast can a program recover a clock, on both frozen designs
- **Status:** done (R096 review: "done when" met at R095, 2 of 2 work steps).
- **Outcome (R096):** program-based clock recovery reaches real CAN rates on both designs: D1 keeps 3.2 % relative
  offset down to 20 clocks per bit and the exact rate to 12; D2 keeps 3.2 % down to 30 and its timing alone reaches
  about 20 (exact rate). CAN at 1 Mbit/s (60 clocks per bit at 60 MHz) is inside on both, so rate is not a reason for
  a clock-recovery assist; B6's reason (destuffing and the ACK beside resync) stands. Caveats: (1) "USB low speed"
  here means its bit time only (40 clocks); USB's NRZI, the D+/D- pair, SE0 and its stuffing after 6 ones were not
  tried. (2) D2's failures from 20 clocks per bit on two frames are a bound of the port plus the bench's host
  (SpiMaster at clk/8 and its polling loop, about 400 clocks per word read), not of D2 alone; the port's own limit
  is the clk/8 arithmetic (L26). (3) D1's "timing-bound" rests on two frames, which its 4-deep RX FIFO hides; its
  sustained host bound (about 13 clocks per bit) is arithmetic, not measured.
- **Why now, and why this:** Explore ends 2026-12-31 (13 days). FUNDAMENTALS' open questions leave "anything faster
  than 6 clocks per bit" and USB low speed untested, and B6 measured clock recovery only at 480 clocks per bit
  (125 kbit/s). Whether program-based recovery reaches real rates (CAN's 1 Mbit/s is 60 clocks per bit at 60 MHz,
  USB low speed's 1.5 Mbit/s is 40) decides whether the Converge design needs a clock-recovery assist (D4), which
  matters whichever design is chosen. Cheap: B6's two programs take the bit time as a parameter, and `CanSender`
  takes any `cpb`; no bench change.
- **Hypothesis:** both resync receivers keep at least 3.2 % relative offset down to about 20 clocks per bit, because
  the edge search's resolution (D1: 2 ticks; at CLKDIV 1, 2 clocks; D2: 2 clocks) and the 2-clock input synchroniser
  stay small against the bit; below that, the unwatched part of each bit (D1 8 ticks, D2 10 clocks) and host
  bandwidth (one RX word per 32 or 16 bits) bite. Expected limits: D1 about 12-16 clocks per bit, D2 about 16-20
  (it needs a word read every 16 bits).
- **Steps:** R094 D1: the R088 program at CLKDIV 1 and T in {60, 40, 30, 20, 16, 12, 10}, each at +-3.2 % on
  R088's frames, the host reading as fast as its port allows; the smallest T that passes, and what fails below it
  (timing or host bandwidth, told apart by the RX FIFO's full flag); R095 D2: the same; R096 review (a multiple of 6).
- **Inherits:** B6's programs and tests (R088, R091), `CANRS_GAP10`, C26 (continuous poll), L26 (host bandwidth
  arithmetic), L7, L21 (model first).
- **Done when:** both designs have a measured minimum clocks per bit at 3.2 % with the failure mode named; or
  2026-12-31.
- **Budget:** 3 steps (R094, R095, plus R096's review).
- **Exit / park rule:** if a design's program cannot be parameterised below 60 clocks per bit without a rewrite,
  write down why and stop there for that design.
- **Progress:** R094 (step 1 of 2): D1, R088's program unchanged except T, CLKDIV 1, the host reading as fast as
  its port allows, R088's two frames. +-3.2 % passes at 60, 40, 30, 20 clocks per bit; at 16 a sender 3.2 % slow
  is lost (fast passes); at 12 and 10 both are lost. The exact rate passes down to 12, lost at 10 (T = 10 is the
  program's smallest: the edge search gets one poll). The RX FIFO was never seen full, so the limit is timing: at
  16 the 8 unwatched ticks are half the bit and the synchroniser's 2 clocks an eighth (the model has no
  synchroniser, so the RTL is the measure here). CAN at 1 Mbit/s (60) and USB low speed's bit time (40) are inside
  with room. As predicted for the limit (12-16), better than predicted for the 3.2 % point (20, the hypothesis).
  Host port caveat: two frames are about 8 RX words, which the 4-deep FIFO hides; sustained, the host needs about
  400 clocks per word read (L26), one word per 32 bits, so about 13 clocks per bit on a busy bus.
- **R095 (step 2 of 2): D2**, R091's program unchanged except T, the same sweep. On R088's two frames +-3.2 % and the
  exact rate pass at 60, 40, 30; at 20 and below every run fails with the RX FIFO seen full: one 16-bit word per 16
  bits needs a read every 320 clocks at 20, the host port takes about 400 (L26), so D2 is host-bound first. With
  the host out of the way (one DLC-0 frame of 38 wire bits, which the FIFO holds): at 20 the exact rate and a fast
  sender pass, a slow one is lost; at 16 the exact rate is lost. So D2's limits: 3.2 % at 30 (between 20 and 30),
  timing about 20, host port about 25 on a busy bus; D1's: 20, 12, about 13. D2 is worse by timing (10 unwatched
  clocks a bit against D1's 8, and its 2-clock polls are no finer than D1's at CLKDIV 1) and by the port (half the
  bits per word). Both cover CAN at 1 Mbit/s (60) and USB low speed's bit time (40). **B7's "done when" is met.**

## V1 verification depth: gate-level subsets and random program checks on both frozen designs
- **Status:** done (R102 review: "done when" met for D1 at R100; R101 added the host port; 5 of 6 steps).
- **Outcome (R102):** D1 now has three kinds of checking beyond its directed tests, each seen to fail: a gate-level
  subset of 14 model-exact tests that passed on the real 64-word netlist (R099), a random-program differential test
  (2000 programs, 0 mismatches, R100) and a random host-port test against a transaction-level model plus a
  clock-by-clock race sweep (3000 frames, 0 mismatches, R101). No RTL fault was found; 6 of 7 planted faults were
  caught and the seventh is equivalent. Hypothesis (1) held (GL subset in a Makefile, no workflow change); (2) held
  in its "no mismatch" form. Not done: formal checking (no property or equivalence proof), D2 (parked by Yousef),
  and a GL run of the random tests (too slow at gate level: one random program is about 16k clocks of loading).
- **Why now, and why this:** Explore ends 2026-12-31 (13 days) and the Converge choice is Yousef's, so the loop works
  on what pays off for either design. Scoring item 4 (verification depth) names directed, random, formal and
  gate-level checking; both designs have only directed tests at RTL (each program run against the cycle-exact
  model on its own stimulus). No test is random, and neither explore design has run any test on its gate-level
  netlist, because `gds_explore -f gl_test=true` runs the whole suite (88 and 64 tests, about 10 minutes at RTL,
  likely hours at gate level). The GL job runs each design's own `test/Makefile` with `GATES=yes`, a file the loop
  may change (the workflow it may not), so a GL-only subset needs no workflow change.
- **Hypothesis:** (1) a GL subset of about 8-10 tests per design (one per program class, plus the model-exact
  checks) runs in well under an hour on the real netlist and passes, because each design met 60 MHz with positive
  slack (R045, R046) and the RTL equals the model clock for clock; (2) a random-program differential test (random
  legal instruction streams and random pin stimulus, RTL against the model, every clock) finds no mismatch in a few
  thousand programs, or finds a real one that directed tests missed (as B3's hidden faults did, L24, L25).
- **Steps:** R097 D1: GL subset (the Makefile sets a test filter only when GATES=yes; RTL runs unchanged), pushed,
  then one `gds_explore -f gl_test=true` build of explore/pio (rule 10b); R098 D1: random-program differential test
  at RTL; R099 D2: GL subset and its build; R100 D2: random differential test; R101 read the GL results (they take
  about an hour) and fix what they show; R102 review (a multiple of 6).
  *Revised R099 (Yousef, 2026-12-18: D1 chosen, D2 parked, V1 on D1 only):* the D2 steps are dropped. R099 read D1's
  GL build; R100-R101 D1's random-program differential test at RTL (generator, then a few thousand programs and
  whatever it finds); R102 review. "Done when" now means D1 only.
- **Inherits:** both models (`pioasm.Engine`, `pruasm.Core`) and `run_and_compare`, L21 (the model as the
  specification), L24-L25 (passing suites hide faults), GUARDRAILS 10b (2 builds per session, never with 2 running).
- **Done when:** both designs have a GL subset that ran on a real netlist, and a random differential test in their
  suites; or 2026-12-31.
- **Budget:** 6 steps (R097-R101, plus R102's review).
- **Exit / park rule:** if the GL job cannot take a subset through the Makefile (for example it overrides the
  variable), write in STATUS what workflow input would, as a question for Yousef, and move to the random tests.
- **Progress:** R097 (step 1 of 5): D1's GL subset. `explore/pio/test/Makefile` sets `COCOTB_TESTCASE` to 14 tests
  (one per program class: square wave, input latency, UART TX and RX, SPI master and slave, I2C NACK, WS2812,
  Manchester TX, JTAG, DMX512, CAN TX, MDIO, I2S; all model-exact or bus-exact) only when GATES=yes or GL_SUBSET=yes.
  A regex in `COCOTB_TEST_FILTER` broke the run (cocotb's make rules put the value on the shell line unquoted; `|`
  is a pipe), so it is a comma-separated name list in `COCOTB_TESTCASE`, deprecated in cocotb 2 but honoured by 2.1.
  `make GL_SUBSET=yes` at RTL: 14/14 in 7.8 s. The GL build is not triggered yet: Yousef's INBOX note (read at the
  end of this step) grows D1's program memory to 64 words next, so the build waits for that RTL and then serves both
  (one `gds_explore -f gl_test=true`).
  R099 (step 2): the build at `c09d6df` (64 words) ran the subset on the real netlist: **GL 14/14**, the job took the
  Makefile's `COCOTB_TESTCASE` (exit rule does not fire, no workflow input needed). Real numbers: 15765 cells,
  23.2 %, setup +3.63 ns, hold +0.112 ns, precheck 10/10. Whole build 2 h 14 min (queued behind main's gds runs).
  R100 (step 3): `test_random_programs_differential` in D1's suite (40 random 64-word programs, random config and
  input pins, RTL against the model every clock, RX FIFO checked, coverage gate). 2000 programs (seed 1): 0
  mismatches, coverage complete. Mutation check: three planted faults (stimulus one clock late, OUT to Y dropped,
  PUSH keeps ISR) each fail it. **Done when is met for D1** (a GL subset ran on the real netlist; a random
  differential test is in the suite).
  R101 (step 4): `test_random_host_frames` (300 random host frames against a transaction-level model of the port,
  FIFOs and an echo program; coverage gate) and `test_read_empty_push_race` (a PUSH swept clock by clock across a
  read that found the RX FIFO empty). 3000 frames with seed 1: 0 mismatches, coverage complete (115 s). Mutation check: 4 planted host-port faults; the random
  test caught 2 (TX push ignores full; status bit 0 wrong); one was equivalent (`bytecnt` reset at CS high: every
  command byte resets it too); one, a pop of an empty RX FIFO, was hidden by the top level's guard except when a
  PUSH lands between the host's load and its first SCK edge, a window the settled random timing never hits; the
  race sweep was written for it and catches it (word lost at 74 clocks).

## P1 full CAN receiver on D1 within the frozen ISA (destuff, resync and ACK together)
- **Status:** **done** (R108 review: done-when met at R104; R105-R107 made it fail safe; budget 6 of 6 used). One
  extra step granted, R109: spend the 64-word program's one spare word on a recessive-delimiter check before the ACK.
- **Outcome (R108):** the hypothesis held: code replaced R089's third counter. D1 destuffs, resynchronises and ACKs
  CAN 2.0A in 53 of 64 words with zero RTL change since `c09d6df`, exact and ACKed on the RTL from +3.5 % to -4.5 %
  (two nodes may differ by 3.2 %). Made safe on a shared bus in 64 words (`canrx_full_program(420, err_drain=True)`,
  the canonical listing for the write-up; R103's 53 words stay as the minimal one): from reset with no host it never
  drives (R105); a late host costs one frame (R106: START waits 7 recessive bits, the host stops and restarts); a
  stuff error costs one frame (R107: an error word, then the program drains the host's words to the list's 0, since
  a restart does not clear the TX FIFO). Limits, measured: no CRC check (no XOR on D1), so it ACKs a corrupt frame;
  past the rate limit (+6 %) a misread frame that hits no stuff error is ACKed 5-11 bits early. Not a held-out pass
  (CAN is listed as a transmitter); it answers FUNDAMENTALS' "two of three, never all three" with "all three".
  R109 (the extra step): `delim_check=True` (64 words; DRAIN ends at 63 and falls through the 63 -> 0 wrap, the freed
  word checks the delimiter on the Z path). A dominant delimiter after a 0: read, not ACKed, error word right after
  its last chunk, next frames exact and ACKed (R107's program ACKs it: the planted fault). After a 1 (a data 0 path
  with no ACK check): that frame and the next lost and not ACKed, the rest exact, no pull outside a slot (measured,
  same on R107's program, kept as a test). The +6 % early ACKs remain (same two pulses; +7 % one): they follow a
  recessive sample, so only a CRC check would stop them. Canonical listing for the write-up: R109's.
- **Why now, and why this:** Yousef put the full CAN receiver in scope once D1 had 64 words (2026-12-18). It is the
  one protocol class no D1 program has done (FUNDAMENTALS, open questions: a receiver that recovers the clock from
  data with bit stuffing gets two of destuff, resync and ACK, never three). Held-out credit needs zero RTL change
  since `c09d6df`, so the first question is whether it fits the frozen ISA; the third counter R089 named is an RTL
  change and is Yousef's call (STATUS "Questions for you"), to be asked only with a paper count showing no program
  fits.
- **Hypothesis:** with 64 words, code replaces the third counter. R089's ACK row (X = host-fed chunk length, Y =
  run, PC = last bit: destuff, frame end and ACK; about 37 words) plus an unrolled edge search in place of a
  timeout counter gives a full receiver in about 50-60 words: JMP tests only "pin = 1", so each poll is two words
  (JMP PIN to the next poll; a fall-through JMP to the shared re-centre code), and 6-8 polls per bit (every 64-80
  clocks at 125 kbit/s) cost about 12-16 words while keeping a relative rate offset of at least 3.2 % (2 df), since
  the poll's granularity (at most 80 clocks, a sixth of a bit) eats less than half of the 240-clock half-bit margin
  over a 10-bit edge gap.
- **Steps:** R103 paper count (L18) of the whole program, word by word, against R071, R088 and R089's listings,
  and the timing of every path; R104 the program on the `pioasm` model first (L21) with `CanSender` (destuff, frame
  end, ACK judged by the sender); R105 RTL tests: exact frames, the rate sweep (+-3.2 %, +-4.5 %; a failing limit
  kept as a test, L7), the ACK; R106 margins and start-up (L24, L25: from reset with no host data, a late host
  answer); R107 spare; R108 review (a multiple of 6).
- **Inherits:** R071 (listen-only destuffing receiver, 31 words), R088 (resync scheme, 20 words), R089 (the ACK row
  and its host-fed chunks), `can.CanSender` (fractional `cpb`, reads the ACK slot), L18, L21, L24, L25, L27, L28,
  C26 (watch the whole bit for an edge).
- **Done when:** a receiver that destuffs, resynchronises and ACKs passes on RTL with a measured rate tolerance of
  at least 3.2 %, with zero RTL change since `c09d6df` (a held-out-grade measurement, though CAN is listed as a
  transmitter); or a paper count shows it cannot fit 64 words, written up with the third counter's cost as a
  question for Yousef; or 2026-12-31.
- **Budget:** 6 steps (R103-R107, plus R108's review).
- **Exit / park rule:** if the R103 paper count is over 64 words after structural fixes (L18), or the R105 sweep is
  under 3.2 % after one more step, stop, write up the gap and the assist, and put the RTL question to Yousef.
- **Progress:** R103 (step 1 of 5): written as code instead of on paper (L18's hand counts run 1-2 words high, and
  `len()` does not), and checked on the reference model only. **53 of 64 words, no RTL change.** One shared poll
  chain (7 polls, 6-54 ticks after a recessive sample, 8 apart, 14 words) stands in for the timeout counter; entries
  that arrive late join it at the second poll (ZCH, a chunk end in O). Y == 0 in the 1-copy marks "a stuff 0 is
  due", so EDGE splits data from stuff after the shared chain; fixed chunk 1 (SET X 18), the 8-bit chunk 2 queued
  before the frame, the rest from the host, a word 0 = ACK next (ACK check in both copies, since the CRC delimiter
  is stored by Z when the last CRC bit is 0). ACK by side-set on pin 0's direction. Model (sender ANDed with the
  chip's drive, 3-clock loop delay; host reads one word per 400 clocks and answers 2000 clocks after chunk 1): the
  8 frames exact and ACKed at 0 and +-3.2 %, also at -4.0 % and -4.5 %; lost at +4 % and +5 % (a slow sender: the
  last polls before the sample come too late). The host's deadline is chunk 2: 8 bit times (3840 clocks at
  125 kbit/s; 480 at 1 Mbit/s, too short for the bench host). R104 becomes the RTL step (the model check already
  covers R104's plan); the ACK at RTL needs a loopback of the design's pin 0 into the bus, built in
  `explore/pio/test` (no bench change: rule 5). Caveat for the outcome: it ACKs without a CRC check (D1 has no XOR),
  so the claim is "destuff, resync and ACK", not a full CAN node.
  R104 (step 2): **on the RTL, done-when met.** `canfull_session`: the bench's `CanSender` and the design's pin 0
  direction share one `OpenDrainLine` (pin 0 never driven high, no other pin driven), the design reads it on pin 1,
  the host polls as fast as its port allows and queues chunk words when the TX FIFO has room. The 8 frames exact
  (destuffed on the chip, no stray word) and ACKed at 0 and +-3.2 % (`test_canrx_full`); 5 % slow lost
  (`test_canrx_full_limit`). A one-off sweep agrees with the model at all 8 points (+-1.6, +3.5, -4.0, -4.5 % ok;
  +4.0, +4.5, -5.0 % lost); removing the ACK side-set fails the test. Zero RTL change since `c09d6df`. Left in the
  budget: R105 start-up and host margins (L24, L25: from reset with no host data, a host slower than chunk 2),
  R106-R107 spare, R108 review.
  R105 (step 3): start-up and the host deadline. From reset with no host (no TX word at all) it stores frame 1's
  chunk 1 exactly, then waits at PULL and never pulls the bus (`test_canrx_full_no_host`). A host answering 3000
  clocks after reading chunk 1 is fine; 3400 and later is not (`test_canrx_full_host_deadline`; the budget is chunk
  2, 3840 clocks, less the port's read time). Worse than a lost frame: the engine resumes a bit late, the host's
  chunk words go out of step with the frames, every later frame is lost and 6 of 7 ACK pulses fall outside an ACK
  slot (a bit error for other nodes on a real bus). Found because the harness logged every pull against the slots.
  R106: make a late host fail safe: the host notices (it knows when it read chunk 1) and recovers by stop/restart
  instead of writing; START must then not take a mid-frame falling edge as SOF (wait for 11 recessive bits, about 4
  of the 11 spare words). Not an RTL change.
  R106 (step 4): a late host fails safe, 57 words. `canrx_full_program(idle_ticks=420)`: START waits for 7
  recessive bit times (3-tick polls; stuffing caps a run inside SOF..CRC at 5, and 11 recessive follow an ACK slot,
  so a restart up to the slot still catches the next SOF); the ACK goes to FRAME after the wait. The safe host
  (`give_up=2400` clocks, 5 bit times) stops, drains, restarts and queues the 7 instead of writing late. Late on
  frame 2 by 2600-4000 (steps of 200) and 12000 clocks: frame 2 lost and not ACKed, the other 7 exact and ACKed, no
  pull outside a slot; at 2400 all 8. The variant matches R103's program on the model at every rate. Still open:
  the program's own error path (6 equal bits: a sender 5 % slow) leaves the host's queued chunk words stale; one
  ACK pulse then lands outside a slot (seen with both programs). R107: make that fail safe too (for example the
  error path pushes a marker the host can tell from a chunk, so it restarts as for a late host), then R108 review.
  R107 (step 5): the error path fails safe, 64 words (`canrx_full_program(420, err_drain=True)`). A restart does not
  clear the TX FIFO, so R106's stop/restart cannot clear stale words; instead both error exits go to ERR: push the
  word 1 (`SET Y 1; IN Y 32; PUSH`; the host caps chunks at 31 bits, so a chunk word always has bit 0 = 0), then
  pull TX words up to the 0 that ends the frame's list (`PULL; OUT X 32; JMP X-- DRAIN; JMP START`). Host: on the
  error word it drops the frame, and queues 0 and 7 only if the frame's chunk 1 never came (otherwise its list
  already ends in 0, 7). 8 good frames with 3 unstuffed ones among them (dominant-stuff exit in chunk 1;
  6-recessive exit in chunks 2 and 3) at 0 and +-3.2 %: 3 error words, the broken frames not ACKed, every good
  frame exact and ACKed, no pull outside a slot. +5 %: 3 errors, no pull outside a slot (R106: stale words, one
  outside). Same rate points on the model as R103/R106; late host by 2600 and 12000 still costs one frame.
  Remaining hazard, measured: at +6 % two ACK pulses land 5 and 11 bits before the real slot without any error
  exit: a misread frame ends its chunk list early, and with no CRC or form check the receiver ACKs anyway. At -5 %
  the last frame is decoded wrong but ACKed inside its slot. Both are outside the +-3.2 % two CAN nodes may differ
  by. The 64-word program has one word to spare if DRAIN's last JMP falls through the 63 -> 0 wrap (a check that
  the CRC delimiter is recessive before ACKing).

## C0 promotion readiness: make the 2027-01-01 promotion of D1 a mechanical copy
- **Status:** **done (R114 review): 4 of 4 steps (R110-R113), "done when" met.**
- **Outcome (R114):** promotion is rehearsed end to end in a scratch tree: `tools/promote.sh` moves D0 to
  `explore/d0/`, installs D1's RTL, tests, `programs/` and the datasheet, rewrites `info.yaml`, and passes the GL
  subset 14/14, the full suite (R110: 102/102), the three text tests 3/3 and D0 3/3. Every D1 program has an exact
  text form (R111: disassemble -> assemble exact on 44 builder programs, 2000 random programs, 50000 random words);
  six example programs are `.pio` files proven equal to the builders (R112); the datasheet draft's listing and frames
  are checked by a test (R113). Hypothesis (a) and (b) held; no RTL change (`git diff c09d6df -- explore/pio/src`
  empty throughout). Left for Converge, as planned: the commit itself, the README's top paragraph, and the docs
  action on the new `docs/info.md` (it only runs on `docs/`).
- **Why now, and why this:** Yousef (2026-12-18): spend the rest of Explore on whatever makes D1 stronger or makes its
  promotion on 2027-01-01 smooth. Converge (10 days) must promote D1, build protocols, the assembler and example
  programs; Freeze then allows only tests, timing and documentation. Today every D1 program exists only as Python
  calls inside `explore/pio/test/test.py`, and `src/`, `test/`, `info.yaml` and `docs/info.md` describe D0. The
  clarity score (item 5) and the write-up need programs a reader can read as text.
- **Hypothesis:** if, before 2027-01-01, (a) a checklist lists every file promotion touches (`src/`, `info.yaml`
  source files and pinout, `test/`, `docs/info.md`, the GL subset) and is rehearsed in `explore/` without touching
  `src/`, and (b) a text assembler (`tools/`, PIO-like syntax: labels, `side`, `[delay]`) assembles every D1
  program in the suite to the same words the Python builders give, then promotion is one commit on 2027-01-01 with
  the full suite and the gds build green, and Converge's days go to programs and the write-up.
- **Steps:** R110 the checklist and a dry run (a script or listing that builds the promoted tree in a scratch folder
  and runs D1's suite there, `src/` untouched); R111 the text assembler with a round-trip test (every program
  builder's words equal the assembled text's, including the 64-word CAN receiver); R112 the example programs as
  `.pio`-style text files that the tests load (UART TX and RX, SPI, I2C, CAN), word-for-word the same; R113
  `docs/info.md` drafted for D1 (pins, host commands, ISA, how to load a program); R114 review.
- **Inherits:** `assemble()` (R103), `pioasm.py` (the executable spec), D1's README tables, L21 (share encoders
  between the model and the RTL tests), L25, L28.
- **Done when:** the dry run passes the full D1 suite in a promoted tree, and every program has a text source that
  assembles to the words the tests use; or 2026-12-31.
- **Budget:** 4 steps (R110-R113, plus R114's review).
- **Exit / park rule:** no RTL change is allowed in this direction (rule 6); if the text form cannot express a
  program the builders make, write the gap up and keep the builder for that program.
- **Held-out models:** while GUARDRAILS rule 5 holds, new held-out models come only in reviews; R114 is the next
  chance (Yousef's answer to the STATUS question would change this).
- **Progress:** R110 (step 1 of 4): `tools/promote.sh [out] [--full]` builds the promoted tree under `/tmp` (D0's RTL
  and tests moved to `explore/d0/`, so none is deleted; D1 into `src/` and `test/` with the Makefile's `PYTHONPATH`
  for depth 1; `info.yaml` source files and pinout) and tests it there; `loop/PROMOTION.md` is the checklist with the
  reasons and the day's steps. Rehearsal: GL subset 14/14 in the promoted `test/`, full suite 102/102 (1057 s), D0 3/3 in
  `explore/d0/test`. Found: generic-gate synthesis of byte-identical files gives 12553 cells from `explore/pio/src`
  and 12524 from `src` (the path alone), so local counts compare only from the same folder.
  R111 (step 2 of 4): the text assembler is `pioasm.assemble_text` (PIO-like: labels, `side`, `[delay]`,
  `.define`, expressions, `.word` for fields with no name) plus `disassemble`, and `tools/d1asm.py` (command line,
  `--frame` gives the WRITE_IMEM bytes). `test_asm_text`: the canonical 64-word CAN receiver as text equals
  `canrx_full_program(420, err_drain=True, delim_check=True)` word for word; disassemble -> assemble is exact on all
  44 builder programs (952 words, none needing `.word`), 2000 random programs and 50000 random words. README section
  "Program text" lists every difference from RP2040 PIO assembly.
  R112 (step 3 of 4): `explore/pio/programs/` holds `uart_tx.pio`, `uart_rx.pio`, `spi_master.pio` (any mode by
  `.define` defaults), `i2c_master.pio`, `ws2812.pio` and `can_rx_full.pio`, each with its registers and host word
  format in the header; `test_program_files` checks 23 (file, parameters) cases word for word against the builders
  the other tests load, and fails on a file without a case. A caller's defines now replace a file's `.define`
  values. `promote.sh` copies the folder to `programs/` and runs the two text tests in the promoted `test/` (2/2).
  R113 (step 4 of 4): D1's datasheet drafted as `explore/pio/docs/info.md` (how it works, pins, host commands,
  registers, ISA with its text form, the UART listing, the protocol table, a byte-exact "How to test" that sends
  "Hi" as UART, external hardware); `docs/info.md` still describes `src/`. `test_info_md_examples` checks the
  listing and the five frames against the UART tests' program and registers. `promote.sh` installs it as
  `docs/info.md` without its draft note and runs the three text tests in the promoted tree (3/3). C0's steps are
  done: the R114 review scores it.

## V2 formal checks of D1's RTL with yosys's built-in SAT solver
- **Status:** **done (R120 review): "done when" met at R117; 4 of 4 steps + the spare (R115-R119).**
- **Why now, and why this:** scoring item 4 names directed, random, formal and gate-level checking; D1 has all but
  formal (V1, R102: "formal checking (no property or equivalence proof)" not done). The held-out score (item 1)
  grows only through new models, which GUARDRAILS rule 5 allows only in reviews (one per review; the STATUS question
  to Yousef stands), so work runs between reviews are free for this. R114 checked feasibility: `yowasp-yosys`
  (already installed) proves a toy property by induction with `read_verilog -formal; prep; chformal -lower; sat
  -tempinduct -prove-asserts`, with no new tool. The RTL must not change (rule 6): properties go in a separate
  harness (`explore/pio/formal/`) that instantiates the design or uses yosys's `expose` on internal signals.
- **Hypothesis:** properties that the directed and random tests check only on the paths they happen to take can be
  proven for every input sequence on the real RTL: (1) the TX and RX FIFOs never hold more than 4 words, the status
  byte's full, empty and level bits always agree with them, and words leave in the order they came (a two-word
  scoreboard); (2) the engine's PC stays in 0-63 and a stalled PULL, PUSH or WAIT changes no state but the side-set
  pins; (3) CTRL 0 freezes every engine register. Expected: each proves by induction within minutes, or the solver
  finds a counterexample, which is either a real bug (fixed only through a new freeze: stop and tell Yousef) or a
  missing invariant (strengthen and retry).
- **Steps:** R115 the harness and script (`explore/pio/formal/run.sh`, run from `loop/`-style WSL commands) with the
  FIFO-level and status properties, plus a planted fault showing the proof fails; R116 FIFO order; R117 the engine's
  stall and CTRL-freeze properties; R118 a test or CI-free check that runs the proofs with the suite (a cocotb test
  that calls the script, or a line in `loop/test.sh`'s caller); then the R120 review (R119 spare).
- **Inherits:** V1's planted-fault habit (L7: every check seen to fail), L24 (a passing suite is not robustness),
  `loop/synth.sh` (yowasp-yosys in WSL).
- **Done when:** at least three property groups above are proven by induction on the unchanged RTL, each with a
  planted fault that breaks it; or 2026-12-31.
- **Budget:** 4 steps (R115-R118), plus R119 spare; review R120.
- **Exit / park rule:** if induction cannot close a property in two steps of strengthening, record the bounded depth
  reached (`sat -seq N`) as the result and move on; no RTL change in this direction.
- **Held-out models:** the R120 review adds the next model (R114 wrote none: the review began 67 minutes into the
  session, and a model with its self-tests and mutation checks is a full step on its own).
- **Progress:** R115 (step 1 of 4): `explore/pio/formal/run.sh` and `fifo_props.sv`: both FIFOs' bounds, pointer and
  level agreement and the status byte's bits 0-6 are proven by induction at length 1 (about 1 s, 85k variables).
  Found on the way: this yosys has no `bind` (so a wrapper plus `expose`), `$mem` needs `memory` before `sat`,
  undefined-value modelling (`-set-init-undef`) makes the induction step fail on impossible states (so
  `-set-init-zero`), and the WebAssembly yosys cannot read `/tmp` (planted copies go in `loop/.build/`). Three planted
  faults break the proof (push while full, RX pop while empty: no induction up to 8; status TX full/empty swapped:
  a counterexample at step 1).
  R116 (step 2 of 4): `order_props.sv`: FIFO order and integrity for both FIFOs (a one-word scoreboard on a free
  "pick" input; the word the engine is given and the word the host reads equal the pushed word, on exactly the pop
  after the words ahead of it), proven by induction at length 1 (about 1 s, 129k variables). `run.sh` now flattens,
  maps memories (`memory -nordff`) and marks exposed wires `keep` before `expose`, and has `--bmc N`. Three new
  planted faults (TX write while full, RX head at the write pointer, engine given the TX word at the write pointer)
  break it while `fifo_props.sv` still proves; R115's three faults still break `fifo_props.sv`. Limit: a bounded check
  from reset cannot reach a FIFO push (about 85 clocks; 60 steps 49 s, 100 steps out of WebAssembly memory), so
  reachability rests on the simulation tests.
  R117 (step 3 of 4): `engine_props.sv` on `pio_engine` alone with every input free (`// top:` line in `run.sh`):
  fetch (`instr == imem[pc]` except the clock after a host write to the fetched address), FIFO handshakes, stall,
  stop and "only an executed instruction changes state" (12 assertions), proven at induction length 1 (~1.6 s,
  111k variables). Four planted faults and four false variants each give a real counterexample from reset at depth
  2-3. Three property groups are now proven with planted faults, which meets V2's "done when".
  R118 (step 4 of 4): the proofs run with the suite: `test_formal_proofs` runs `formal/run.sh` from the repo root
  (3.7 s; fails, never skips, without yosys); `run.sh` finds its design from its own path, so the same files work
  after promotion (`formal/run.sh`, `src/`); `promote.sh` copies `formal/` and adds `yowasp-yosys` to the promoted
  `test/requirements.txt`. explore/pio 106/106; the test fails on a copy with a planted engine fault; promoted tree
  GL 14/14, text and formal 4/4.
  R119 (spare): D1's datasheet draft gets "How it is verified" (directed, random, formal, gate level, with sizes and
  the planted-fault count). V2's budget is used; the R120 review closes it.
- **Outcome (R120 review):** done. Three property groups proven by induction on the unchanged RTL (FIFO bounds and
  status; FIFO order and integrity; the engine alone with free inputs: fetch, handshakes, stall, stop, state changes
  only on execution), 10 planted faults each breaking a proof, and `test_formal_proofs` running them with the suite
  (about 4 s) and in the promoted tree; CI's `test` job will install yosys from `test/requirements.txt` (checked).
  The hypothesis held: everything proved at induction length 1 within seconds, no RTL fault, no invariant needed
  strengthening. It missed one thing: the reachability of properties behind the host port could not be shown by a
  bounded check (L30). Found on the way: the engine's header comment overstates the fetch (R117); the RTL comment
  stays (rule 6) and the datasheet says to load programs with the engine stopped. Correction made in this review: the
  datasheet's verification paragraph claimed every kind was seen to fail on planted faults; the gate-level run never
  was (it reuses model-exact directed tests), now said so. Lessons: L30 (from C32, C33); C30 and C31 became README
  tool notes. Not done: an equivalence check of the gate-level netlist, a proof of the host port's frame decoding.

## B8 held-out round on D1 (one model per review, until Converge)
- **Status:** **done (R132 review): "done when" met (two models tried).** Outcome: SENT (R120 model) passed on D1
  host-assisted (R121-R122: a 12-word edge timestamper; the host divides by the tick and checks the CRC); Wiegand
  (R126 model) tried and out of reach on the frozen ISA (R127, paper: one pin-branch source), its overflow measured on
  the reference model only (R128: one JMP condition on a second pin, 18 words). Held-out D1 12 (11 chip-handled + 1
  host-assisted), unchanged by Wiegand. Plainly: R123-R125 and R129-R131 raised no score, twice for the same cause:
  once a model is passed or tried, a work step has nothing left that can add a held-out (rule 5). They were spent on
  listings (every held-out program is now a checked `.pio` file) and a promotion rehearsal. The premise "only the
  R120 and R126 reviews fall before Converge" was wrong: the journal shows 11-16 steps a day lately (3-44 overall),
  so about ten Explore days leave room for many reviews; corrected in STATUS. Nothing promoted to LESSONS: C34 and
  C35 have one case each. Successor: B9.
- **Was:** active from the R120 review. *R120: the SENT model is written (`bench/protocols/sent.py`, 4
  self-tests, 5 mutation checks, sources in `bench/CHANGELOG.md`). Next: R121 paper count and the program on D1.*
- **Progress:** step 1 (R121): SENT on D1, paper count 12 words, came out at 12: an edge timestamper (X down one
  per 3 clocks through both parts of every pulse; push at each falling edge). **Host-assisted** (R054): the chip
  measures, the host divides by the tick and decodes; D1 has no division, increment or XOR, so decoding on the chip
  is out of reach, which answers the hypothesis's open question. RTL timestamps equal the model's; nominal and
  +-20 % sensors decode exactly. Held-out D1 11 -> 12 (11 chip-handled + 1 host-assisted). Found: the bench sensor's
  first segment is a clock short for a rising-edge sampler unless started on a falling edge (harness aligns it; bench
  fix for R126).
- **Progress:** step 2 (R122): pause pulses (100 ticks; RTL = model, decoded), from reset no pin driver ever on
  (L25), and the measuring limit on the model: exact down to 10 clocks per tick with +-20 % sensors (9 fails), 18x
  shorter than the nominal tick at 60 MHz; at such ticks the host port would bind first (L26), not run on the RTL.
- **Progress:** spare (R123): `programs/sent_rx.pio`, the SENT receiver as text, equal to the builder's 12 words
  (`test_program_files`). SENT's three steps are used.
- **Progress:** spare (R124): `can_tx.pio`, `mdio.pio`, `i2s.pio` as text, equal to their builders with every
  numeric negative variant as a `.define`. R125: the older held-out programs; then the R126 review.
- **Progress:** spare (R125): `onewire.pio`, `nec_tx.pio`, `ps2_host.pio`, `dmx_tx.pio` as text, equal to their
  builders. 9 of 12 held-out programs have a listing (missing: Manchester RX/TX, SWD, JTAG).
- **R126 review: continue, second model written.** Scored against the exit criteria: model 1 (SENT) passed on D1 in
  R121 within its 3-step budget (host-assisted). Stated plainly: R123-R125 produced no score gain and no new lesson
  (R123 was the spare; R124-R125 wrote program listings, useful for the write-up but outside B8's hypothesis), so by
  PROTOCOL's wording B8 was stalled. Cause: rule 5 adds models only in reviews, so work steps in B8 cannot raise the
  held-out score once a model is passed; that is now evidence under the STATUS question to Yousef, and the rule is
  unchanged. Second model chosen by the primitive it tests (not list order): **Wiegand** (`bench/protocols/wiegand.py`,
  4 self-tests, 5 mutation checks, sources in `bench/CHANGELOG.md`). DCC was dropped as the second model: its natural
  receiver (wait for an edge, sample after a fixed delay, branch on the level) is Manchester RX's primitive (R037),
  so it adds no coverage. Wiegand asks for two things no held-out has: telling which of two lines pulsed, and ending
  a frame on silence. Also: `SentSensor.send(align=True)` (C34), opt-in, harness switched to it.
- **Steps for model 2:** R127 paper count first: D1 branches on one pin (JMP PIN) and blocks on one pin (WAIT), so
  decide on paper whether a program can tell DATA0 from DATA1 on the chip (chip-handled), only by sampling both lines
  for the host (host-assisted), or not at all; R128 the program on D1 (or the overflow written up, per the park rule);
  R129 spare (timing limits, from reset L25). R132 review.
- **Progress:** model 2, step 1 (R127, paper): Wiegand is **not chip-handled on the frozen ISA**: JMP tests one pin
  (JMPCFG), WAIT blocks with no timeout, and no path leads from a second pin to X, Y or the PC, so a program cannot
  notice a DATA1 pulse without hanging on a frame of 0s. Overflow: a JMP condition on a second pin (cond 6, free) and
  about 14-18 words. A host-assisted pass exists only as a free-running sampler (about 5 words), which is not counted
  (it would pass any slow protocol; Yousef asked in STATUS). Counted as *tried*. Held-out D1 stays 12.
- **Progress:** model 2, step 2 (R128): the overflow measured on the reference model only: with cond 6 = "pin JMPCFG
  + 1 is 1" (`Pin2Engine`, test only) an 18-word panel reads H10301 exactly at nominal and SIA-limit timing; on the
  frozen ISA it reads garbage. No RTL change; still tried, not passed.
- **Progress:** spare (R129): `manchester_rx.pio`, `manchester_tx.pio`, `manchester_tx_encoded.pio` as text, equal
  to their builders. 10 of 12 held-out programs listed (SWD and JTAG next).
- **Progress:** spare (R130): `swd_host.pio`, `jtag_host.pio`: every held-out program has a checked listing; full
  explore/pio 111/111.
- **Why now, and why this:** held-out protocols are the top score item, and D1 is the Converge design (D2 parked by
  Yousef, so models are tried on D1 only). Rule 5 lets a model be written only in a review, so this direction is
  paced by reviews: R120 and R126 fall before Converge (2027-01-01), so **at most two more models** unless Yousef
  extends the work-run exception (STATUS question). Choose each model by the primitive it tests, not by whether D1
  can do it. The 11 held-outs so far almost all have the design driving the timing; only Manchester receive has the
  design decode self-timed data, and nothing yet asks the design to **measure pulse lengths** and report them.
- **Hypothesis:** D1 can measure the length of each pulse of a self-timed pulse-width code on the chip (a count-down
  loop on X with JMP on the pin, pushed per pulse), within its 64 words and with zero RTL change, accurate enough for
  the protocol's receiver tolerance; the decoding of lengths to values and the CRC may sit on the host (no increment,
  no XOR on D1), which the paper count must judge against the counting rule (R054) before any code.
- **Candidate models, in order:** (1) SENT (SAE J2716) with the design as the receiver (nibbles as 12-27 tick
  falling-edge-to-falling-edge intervals, a 56-tick sync pulse that sets the tick, CRC-4); (2) a DCC decoder (NMRA
  S-9.1, bits by half-period length) if SENT is done; (3) Wiegand reader.
- **Steps:** the model in a review (R120: SENT); R121 paper count and the program on D1; R122 the program's
  tolerance sweep (tick variation the spec allows) and the from-reset check (L25); R123 spare; R126 review (next
  model).
- **Inherits:** B4's habits (paper count first L18, model first L21, from-reset L25, harness done-word L28), the
  counting rule (R054), V2's formal harness (a measuring program's properties could be proven).
- **Done when:** 2026-12-31, or two models tried on D1.
- **Budget:** 3 work steps per model (R121-R123 for the first).
- **Exit / park rule:** a model D1 cannot pass in 2 work steps is written up with its overflow on paper (what would
  make it fit), and counts as tried; no RTL change in this direction (rule 6).

## B9 held-out round on D1, third and later models (one model per review, until 2026-12-31)
- **Status:** paused (R174 review, kept so in R180 and R186): no primitive left that the frozen ISA reaches. Was active from the R132 review. *R132: model 3 written (`bench/protocols/modbus.py`, 4 self-tests, 5
  mutation checks, sources in `bench/CHANGELOG.md`; receivers must accept +-2 % baud, 19200 the required default).*
- **Progress:** model 3, step 1 (R133, paper): chip-handled in about 22-24 words: CLKDIV 125 (25 ticks a bit at 19200
  baud), the UART receive loop for 10 samples per character, then a two-stage silence timer on JMP PIN (a start
  before t1.5 continues the frame, between t1.5 and t3.5 pushes a late marker, t3.5 pushes an end word); parity and
  CRC on the host.
- **Progress:** model 3, step 2 (R134): **passed**, chip-handled, 29 words: RTL = model word for word; boundaries
  at 1.50 and 3.50 characters on the model. Held-out D1 12 -> 13 (12 chip-handled + 1 host-assisted).
- **Progress:** model 3, step 3 (R135, partial, lost to a PC stall; R136): sample points 3 ticks early: senders
  -4..+3 % decode on the model (R134's program: -2..+4), +-2 % gives the model's words on the RTL. Step 4 (R137):
  19200 baud (CLKDIV 125) = model, `uio_oe` 0 from reset, a 256-byte frame whole, `modbus_rx.pio` listing.
- **R138 review: continue; model 3 closed, model 4 written.** Model 3 passed (chip-handled, 29 words) and met every
  step of its list; it took 5 work steps (R133-R137) against a budget of 4, because R135 was lost to the PC stall
  and redone in R136 (no design cause). The boundaries were re-swept on the final program: still 1.50 and 3.50
  characters. B9 continues (done when 2026-12-31). **Model 4: HDLC framing on an NRZI line, the design as receiver**
  (`bench/protocols/hdlc.py`, 5 self-tests, 5 mutation checks, sources in `bench/CHANGELOG.md`). Chosen by its
  primitive: NRZI puts the data in the change between two samples, which D1 cannot XOR, so the program must hold the
  last level in the program counter (two copies of the bit code, as CAN TX holds its last bit, R067); frames are
  delimited by a pattern in the data (flag = six 1s, abort = seven, stuff after five), a three-way run counter where
  CAN's destuffer had two outcomes. It does not reduce to a known failure: one line, no division, and the FCS-16 may
  go to the host (R054), as CAN's CRC did. Rejected: DCC (Manchester RX's primitive, R126), USB low speed (EOP is
  SE0, a decision on both lines: C35's failure), LIN (a UART with a long low; little new).
- **Steps for model 4:** R139 paper count (L18): words for NRZI by PC state x stuff/flag/abort, the clock re-timed on
  every edge (the longest level is 7 bits), what goes to the host (one RX word per octet, an end word with the
  bit count mod 8); R140 the program on D1, RTL equal to the model; R141 margins (sender rate, from reset, a long
  frame); R142 the `.pio` listing; then (a)-(d) below. R144 review.
- **Progress:** model 4, step 1 (R139, paper): chip-handled in about 34 words. NRZI by the program counter (a bit
  window per line level); Y times the window, X counts the run of 1s; the program pushes one word per 0 bit holding
  the run length before it (X = 0: a stuffed 0), a flag word (0xFFFF0000) and an abort word (0xFF000000), so no
  third counter packs octets: the host expands runs, packs octets, checks alignment, length and FCS.
- **Progress:** model 4, step 2 (R140): **passed**, chip-handled, 39 words: RTL = model word for word (four frames,
  an abort). Held-out D1 13 -> 14 (13 chip-handled + 1 host-assisted).
- **Progress:** model 4, step 3 (R141): re-timing delay 10 -> 12 by a sweep: senders -7..+6 % on the model (the
  width, about 14 %, does not depend on the delay); 3 % either way = model on the RTL; `uio_oe` 0 from reset.
- **Progress:** model 4, step 4 (R142): idle mark between frames (7, 15, 16, 40 1s) and a 256-octet frame (56 zero
  octets: one word per bit) = model; found and fixed a program fault the bench had hidden: after idle, a single
  opening flag from a 6 % slow sender read as an abort (hunt delay 13 -> 14: -7..+6 % after idle too);
  `hdlc_rx.pio` listing (with `-D DH=13` as the planted fault). Model 4's steps (1)-(4) are done; R143 is (a).
- **Progress:** list (a) (R143): the datasheet draft's "Known limits" table, five measured limits.
- **R144 review: continue; model 4 closed, model 5 written.** Model 4 (HDLC on NRZI) passed in R140 (chip-handled,
  39 words) and met every step: margins (R141), idle and a 256-octet frame, the listing (R142), in 4 work steps
  against a budget of 4. **The program changed after the pass, with no RTL change:** the re-timing delay `d` 10 -> 12
  (R141, centring the rate range) and the hunt delay `dh` 13 -> 14 (R142, a fault: frames lost after idle with one
  opening flag at 6 % slow); the shipped `hdlc_rx.pio` is the R142 program, and every HDLC test re-passed on it in
  the full suite (124/124). **Model 5: ISO 7816-3 T=0, the design as the reader (interface device).** Chosen by a
  tally of FUNDAMENTALS' primitives: every item is passed or a known limit except concurrency (item 11), which no
  held-out has needed. The reader supplies the card's clock, and the card counts it, so the program must keep CLK
  running without a pause while it sends and samples the I/O line in units of that clock (372 per etu), and answer
  a parity error with an error signal inside the character (and repeat a character the card refuses). Parity is an
  XOR, but over a known 8 bits it can be held in the program counter as NRZI was (R140), so it does not reduce to
  the no-XOR limit on paper; whether it fits beside the clock is the question. Rejected: DALI (Manchester at 1200
  baud plus a reply window timed by a poll: two primitives already passed, as DCC was rejected in R126), I2C target
  (START and STOP are SDA moving while SCL is high: a decision on two lines, C35), quadrature encoders (two lines).
- **Steps for model 5:** R145 paper count (L18): how CLK is made (side-set on every instruction, or another way),
  what a pause in CLK costs (the card counts clocks, so a stalled WAIT or a long delay stops its time), parity by
  PC state, the error signal and the repetition, words against 64; R146 the program on D1 (activation and ATR, model
  first, L21); R147 a READ and an UPDATE command, both error-signal directions; R148 margins (CLK frequency and duty
  in range, from reset L25) and the listing. R150 review.
- **Progress:** model 5, step 1 (R145, paper): chip-handled in about 60 of 64 words: CLK by side-set on every
  instruction (no WAIT, no PULL or PUSH that can stall: a stall stops CLK), the host keeps the FIFO ahead with script
  words (activate, idle N, send a character, receive until silence), parity in the program counter, the error signal
  and the 11-etu check on the chip. Risk: the `nop`s the side-set alternation needs.
- **Progress:** list (d) (R146): explore/pru 64/64, D2 parked and green. Model 5's steps move one on: R147 the
  program (activation, ATR), R148 commands and both error directions, R149 margins and the listing; R150 review.
- **Progress:** list (c) (R147): every held-out row in D1's README names its listing. Model 5's program moves to
  R148 (activation, ATR) and R149 (commands, both error directions); R150 review; margins and the listing after it.
- **Progress:** list (b) (R148): `promote.sh --full`: 124/124 in the promoted tree, D0 3/3, `promote_ok=1`. B9's
  spare list (a)-(d) is done. Model 5: R149 the program (activation, ATR); R150 review; then commands, margins, listing.
- **Progress:** R149 was a FIX step (gds red on 8000566, rebuilt green on 9d4750c); no B9 work.
- **R150 review: continue; model 5 stays the model.** Model 5 is neither passed nor tried: only its paper count
  (R145) is done, 1 work step of its budget of 4. Its program step was put off three times (R146-R148) because the
  program plus D1's full suite (20 min) did not fit before a session's 1 h 45 min mark; the spare list (a)-(d) filled
  those steps and is now used up. **Change:** the program step verifies with the new ISO tests plus
  `test_program_files` (`TESTCASE=` in WSL) and `src/` 3/3; the full explore/pio suite runs in the next step
  (margins), so the program step fits in one session's first hour. No new model this review: one model per review is
  the pace, and model 5 is open. **Steps:** R151 activation and ATR on D1 (side-set CLK at CLKDIV 8, RST by SET
  pins, start-bit poll, the two parity copies; model first, L21; `SmartCard(clk_hz=...)` with no violations, RTL =
  model); R152 a READ and an UPDATE command, both error-signal directions; R153 margins (CLK frequency and duty in
  range, `atr_delay` at 400 and 40000, from reset, L25) and the full suite; R154 the `.pio` listing; R155 a spare
  step (if model 5 is passed: B9's list is empty, so the README and datasheet rows for model 5); R156 review. Exit
  as B8: not passed in 2 program steps (R151-R152) means written up as tried, with its overflow on paper.
- **Progress:** model 5, step 2 (R151): activation and ATR on D1, chip-handled, 49 words (no RTL change): CLK by
  side-set on every instruction (statically checked), host script words IDLE / ACT / RECV, parity in the PC with
  the error signal; model and RTL read the ATR with no card violations, a bad-parity T0 is signalled and repeated,
  RTL = model word for word. 15 words left for SEND (R152).
- **Progress:** model 5, step 3 (R152): **passed**, chip-handled, 59 words: SEND (11 levels from the host word,
  the line read at 11 etu) and a T=0 host (`IsoT0Host`): ATR, READ, UPDATE, READ back, unknown INS, and errors both
  ways, RTL = model word for word, no card violations. Held-out D1 14 -> 15 (14 chip-handled + 1 host-assisted).
- **Progress:** model 5, step 4 (R153): margins: ATR delay 400 / 40000, CLKDIV 7-30 clean (6 and 31 flagged by the
  card), two stall points (dispatch PULL, receive PUSH), host latency clean to 17000 clocks (bound: the 3-etu IDLE,
  17856), CLK stops at 24000; full suite 130/130. For the R156 review: a late-answering card needs a bench option
  (rule 5), not added.
- **Progress:** model 5, step 5 (R154): `programs/iso7816_reader.pio`, the file the ISO tests now load, checked
  against the 59 words frozen before the move (a planted wrong operand fails it). R155 is the datasheet.
- **Progress:** model 5, step 6 (R155): the datasheet draft has the reader and a "One thread" limit. Model 5's list is
  done. Model 6's candidate (HDMI CEC arbitration) is a draft in `loop/drafts/` for the R156 review.
- **R156 review: continue; model 5 closed as passed, model 6 written.** Model 5 (ISO 7816-3 T=0 reader) passed in
  R152 (chip-handled, 59 words) with margins (R153) and the listing (R154); 5 work steps against a budget of 4 (the
  paper count, two program steps, margins, listing), plus the datasheet step R155. **One check is open:** a card that
  answers late (the bench option is new in R156). The program listens in 8-etu pieces chained by the host, so a late
  card could fall between two of them, as R142's idle case did; it runs before model 6 starts, and a fault there is
  reported as one. **Model 6: HDMI CEC, the design as an initiator that shares the bus** (`bench/protocols/cec.py`).
- **Progress:** model 5's open check (R158): a card that answers late is read correctly (start edge at most 127 clocks
  late, 0.021 etu; RTL = model); no program change. Model 5 is finished.
- **Model 6, what counts (L22, fixed before any count):** *chip-handled* means the chip itself withdraws inside the
  bit when it loses arbitration, reads every block's ACK and stops at a refused block, and times the free line before
  its start bit. The host builds the frame, chooses 3, 5 or 7 bit periods and decides on a retry. If any of the
  chip's three moves to the host, the pass is host-assisted.
- **Steps for model 6 (budget 4 work steps):** (1) paper count (L18); (2) the program on D1, model first (L21), then
  RTL = model: a frame, a refused block and its retry, a broadcast, a poll, arbitration won and lost; (3) margins:
  ACK at 0 and 350 us, a rival that starts first from its own free-time count and not only after the design's edge
  (`contend=True` always starts second; plain `send` needs no bench change), the design's own bit timing against the
  bands, from reset (L25); (4) the `.pio` listing. RTL tests run in scaled time (a bit is 144000 clocks at 60 MHz): the
  scale is stated and the real-rate CLKDIV checked on paper. Exit as B8: not passed in 2 program steps means tried.
  R162 review.
- **Progress:** model 6, steps 1-2 (R159): **passed**, chip-handled, 43 words (paper: about 44): read back at 1.05 ms on
  every 1, ACK check with stop, free-time wait, leftover host words dropped by the program; seven cases, RTL = model.
  Held-out D1 15 -> 16 (15 chip-handled + 1 host-assisted).
- **Progress:** model 6, step 3 (R160): margins: clock +-4 % (+-1 % when decided in the 4th address bit), rivals from
  300 us before to 150 us after, ACK 0-350 us, host word within 0.34 ms, 16 blocks. **Program changed after the pass,
  no RTL change:** the wait after another's frame 5 -> 5.33 bit periods (a clock 1 % fast started early).
- **Progress:** model 6, step 4 (R161): `programs/cec_initiator.pio`, checked against its 43 frozen words; datasheet
  rows; full suite 138/138. Model 6's list is done.
- **R162 review: continue; model 6 closed, model 7 written.** Model 6 (HDMI CEC initiator) passed in R159
  (chip-handled, 43 words), margins in R160, listing in R161: 3 work steps against a budget of 4. The program changed
  once after the pass (R160's free-time wait), with no RTL change. **Model 7: HD44780 character display on its 4-bit
  bus, the design as the controller** (`bench/protocols/hd44780.py`). Its primitive is a parallel, two-way data bus with
  a strobe. It is one engine's work (one strobe, no second timed job) and needs no division or XOR, so it reduces to no
  known limit. Rejected: LIN and other auto-baud slaves (a division), quadrature and I2C target (two-line decisions,
  C35), DHT22 and IR receivers (pulse lengths against a fixed threshold, already passed in other protocols).
- **Model 7, what counts (L22, fixed before any count):** *chip-handled* means the chip makes every E pulse with its
  setup and hold, splits and joins the nibbles, turns the bus round without contention, polls the busy flag itself
  before each access, and times the power-on waits (their lengths come from the host). The host gives bytes with RS and
  RW, and the power-on script. If the host has to poll the busy flag or time a wait, the pass is host-assisted.
- **Steps for model 7 (budget 4 work steps):** (1) paper count (L18); (2) the program on D1, model first (L21), then RTL
  = model: power-on, two lines of text, read back, a custom character; (3) margins: every bus time against its limit in
  clocks, read delay 1 to 22 clocks, a slow display, a display that never gets ready, from reset (L25); (4) the
  `.pio` listing and the datasheet. Exit as B8. R168 review.
- **Progress:** model 7, steps 1-2 (R163): **passed**, chip-handled, 41 words (paper: about 42): OUT window on D4-D7, RW
  and E on side-set, RS by SET, busy flag polled by the program; a whole session, RTL = model. Held-out D1 16 -> 17
  (16 chip-handled + 1 host-assisted).
- **Progress:** model 7, step 3 (R164): bus times asserted on the pins (E cycle 63 clocks against 60, E high 29 against
  27), read delay to 24 clocks, a display 3 times slower, one that stays busy (0xFFFF, nothing written), from reset.
- **Progress:** model 7, step 4 (R165): `programs/hd44780.pio`, checked against its 41 frozen words; datasheet rows;
  full suite 143/143. Model 7's list is done.
- **R168 review: continue; model 7 closed, model 8 written.** Model 7 (HD44780) passed in R163 (chip-handled, 41 words),
  margins in R164, listing in R165: 3 work steps against a budget of 4. **Model 8: 1-Wire with the design as the device**
  (`bench/protocols/onewire_host.py`), a DS18B20-like thermometer. Its primitive: be addressed. The design owns no edge
  that starts anything; it tells a 1, a 0 and a reset apart by length at any moment, answers a reset with presence, and
  must pull a 0 within 1 us of the master's edge, which no host can do for it. One line, no division (fixed
  thresholds), no XOR (the scratchpad's CRC is the host's). Rejected again: I2C target (two-line decisions, C35).
- **Model 8, what counts (L22; written after a first draft of the program, see R168's journal entry):** *chip-handled* means the chip recognises a reset at any
  moment and answers it with presence, receives and sends whole bytes slot by slot, and never pulls in a slot that is
  not its turn. The host decides what a received command means and supplies the bytes to send; it has the time from
  the last bit of a command to the next slot (at the fast corner about 30 us). If the host is needed inside a slot, the
  pass is host-assisted. If the protocol needs the bytes queued before the command is known, that is allowed, but
  said.
- **Steps for model 8 (budget 4 work steps):** (1) paper count (L18), with the reset-at-any-moment question first; (2) the
  program on D1, model first (L21), then RTL = model: read ROM, write and read the scratchpad, a reset in the middle of
  a read; (3) margins: the FAST and SLOW masters, clock 1 % off (L7), a late host, from reset (L25); (4) the `.pio`
  listing and the datasheet. Exit as B8. R174 review.
- **Progress:** model 8, steps 1-2 (R169): **passed**, chip-handled, 24 words (paper: about 25): one loop for both
  directions, reset by a timeout on the low, the next byte fetched inside the last slot. *Counted as an 18th
  held-out in R169; corrected in R171: one protocol counts once (R072's rule), so D1 stays at 17.*
- **Progress:** model 8, step 3 (R170): clock +-5 % against the fastest and slowest master, host answer due in about 30
  us, a reset in place of any of 24 slots, silent from reset.
- **Progress:** model 8, step 4 (R171): `programs/onewire_device.pio`, checked against its 24 frozen words; datasheet
  rows; full suite 151/151. Model 8's list is done.
- **R174 review: model 8 closed; B9 paused, no model 9 now.** Model 8 passed in R169 (chip-handled, 24 words), margins in
  R170, listing in R171: 3 work steps against a budget of 4. R173 gave the 1-Wire master's reset times a margin (clock
  tolerance 1 % -> 5 %). Why pause: seventeen protocols already cover every primitive in FUNDAMENTALS that the frozen
  ISA can reach; the ones left reduce to known limits (two-line decisions, division, XOR, two independent timed jobs),
  so an 18th adds a count and little information, while the documents a judge reads are one file. B9 resumes at a later
  review if W1 is done before 2026-12-31, and then with a primitive not on that list.
- **Why:** held-out protocols are the top score item; models can be added only in reviews (rule 5), and reviews come
  every 6 steps, so one model per review is the pace. B8's stall (work steps with nothing left to score) is answered
  by defining every step in advance, including what follows once a model is done.
- **How a model is chosen:** by the primitive it tests, from FUNDAMENTALS' list, skipping any that reduce to a
  known failure on the frozen ISA (a branch on which of two lines moved, a division, an XOR on the chip): another one
  of those adds neither information nor score. Numbers from vendor or standard documents, with URLs in
  `bench/CHANGELOG.md`.
- **Model 3 (R132): Modbus RTU, the design as receiver.** Primitive: a frame that ends on *silence* on one line (at
  least 3.5 character times), with a maximum gap *inside* a frame (1.5 character times), over 11-bit characters (8
  data bits and a parity bit). Wiegand needed this too but never got to it; on one line D1 can time silence (a
  JMP PIN poll with a counter), so it should be chip-handled, with parity and the CRC-16 on the host (R054 allows
  both).
- **Steps per model:** (1) paper count (L18); (2) the program on D1, RTL equal to the model; (3) margins: baud
  tolerance, the t1.5 and t3.5 boundaries, from reset (L25); (4) the `.pio` listing. When a model is passed or
  tried before the next review, the remaining steps come from this fixed list, in order: (a) the datasheet draft's
  limits section (one pin-branch source, no division, no XOR, with the R127-R128 numbers; `test_wiegand_pin2_model` is
  a model-only measurement and is not counted as a chip test or a held-out); (b) a promotion rehearsal with
  `promote.sh --full` (the whole suite in the promoted tree); (c) D1's README "Programs" table rows for SENT and the
  listings; (d) the explore/pru tests still pass (D2 parked but kept green).
- **Done when:** 2026-12-31 (Explore ends).
- **Budget:** 4 work steps per model.
- **Exit / park rule:** as B8: a model D1 cannot pass in 2 work steps is written up with its overflow on paper and
  counts as tried; no RTL change (rule 6).
- **Inherits:** B8's harness habits (align senders on the edge the design samples, C34), L18, L21, L25, L26, L28.

## S1 a self-test for the finished chip, run by the host alone
- **Status:** active from the R198 review.
- **Hypothesis:** a self-test that uses only the host port, with nothing connected to the engine pins (each driven pin reads its own level
  back), catches at least 90 % of the 326 one-token RTL faults the whole suite catches (R190), in under 100 ms of chip time.
- **Why:** the first question about a chip that comes back from the fab is "does it work?". Every check so far needs a simulator: it watches
  the pins on every clock. The demo board has the host port and little else. The verification page says "no silicon"; this is the part of that gap
  that can be closed beforehand, with a number.
- **What counts:** the program and its expected answers are data in a plain Python file over `protoemu.Chip`; the expected words come from the
  reference model and a test recomputes them; answers must not depend on the host's speed, since a board's host has its own clock.
- **Steps (budget 4):** (1) the self-test: random programs whose answers do not depend on when the host reads, all pins looped back, plus the status
  flags and FIFO levels; passes on the RTL at two host speeds, the words equal the model's; (2) `tools/mutate.py` with the self-test as
  its only stage: the share caught, and why the rest is missed; add what is cheap; (3) how long a delay lasts (delay and divider bits), which no
  answer shows unless the host times it; (4) documents: a "first minutes with the chip" section.
- **Progress:** step 1 (R199): `tools/selftest.py`, 12 random programs and the status flags, passes on the RTL in 6.9 ms at two host speeds and
  reports every pin stuck or shorted to its neighbour.
- **Progress:** step 2 (R200): 294 of 326 faults (90.2 %) with the random programs and flags; 311 (95.4 %) after three short programs and two
  checks. The other 15 are listed in the verification page. Step 4 (documents) done with it. Step 3 (R201): delay and
  divider bits, compared by counting polls. **S1's list is done**; the R204 review closes it.
- **Exit / park rule:** no RTL change. Under 70 % after step 2's additions: keep it as a smoke test, state the number, stop.
- **Inherits:** R100's random programs, R187's library, V3's sweep, L7, L31 (raw registers and words).

## T1 the chip as an I2C target
- **Status:** done (R198 review): 3 steps of a budget of 4 (R193-R195) and the cold read (R197); 24 words, the host compares the address.
- **Hypothesis:** D1 can be the addressed device on an I2C bus (START found, address compared on the chip, ACK, bytes both
  ways, STOP) within 64 words, using clock stretching where it needs time.
- **Why:** UART and SPI work in both roles; I2C, the third protocol the competition names, only as master. It is the first
  thing a user would try next, and the hard part, START and STOP (SDA moving while SCL is high), is the "one pin-branch
  source" limit in a new place: a target must watch two lines.
- **What counts:** a second role of a designed protocol: it is not a held-out and the score stays 17. The bench has the partner
  already (`I2cMaster`), so no bench change is needed.
- **Steps (budget 4):** (1) paper count, then the program on the model; (2) the RTL against `I2cMaster`, address match and
  mismatch, write, read, repeated START, a late host; (3) margins: SCL rate, from reset, STOP and START close together;
  (4) `.pio` file and documents.
- **Progress:** steps 1-2 (R193): passes on the RTL in 24 words, the host comparing the address while SCL is held; so "address
  compared on the chip" in the hypothesis is not met, since it needs a branch on the second line. Steps 3-4 (R194): margins and
  documents. **T1's list is done**; the R198 review closes it.
- **Exit / park rule:** no RTL change. If it does not fit, or START cannot be told from data, after 2 steps: write the limit
  into the datasheet with what was measured, as for Wiegand.
- **Inherits:** the 1-Wire device (R169: answer inside the slot, the host interprets), SPI slave (R029), L20, L22, L25.

## V3 mutation sweep: how many small faults in the RTL would the tests notice?
- **Status:** done (R192 review): 1 step of a budget of 2 (R190). Opened by a work step, since H1's list ended before a review; judged right.
- **Hypothesis:** the general tests (directed basics, random programs and host traffic, ignored bits, the race sweep, the formal
  proofs) catch every one-token fault in D1's RTL that changes what the chip does.
- **Why:** the verification page rests on 17 faults chosen by hand, by the author of the tests. A sweep chooses without mercy.
- **Steps (budget 2):** (1) `tools/mutate.py`: every place a simple operator applies, all of them; (2) each survivor explained:
  equivalent, or a test added that catches it; the page says the number.
- **Progress:** both steps (R190): 326 of 361 caught after two new tests (318 before); 35 explained. **V3's list is done**; the R192
  review closes it.
- **Exit / park rule:** no RTL change, whatever a survivor shows; a real design fault goes to STATUS.
- **Inherits:** L7, `loop/ptest.py`'s way of running copies.

## H1 the host's side: a driver, and every program ready to run
- **Status:** done (R192 review): 3 steps of a budget of 4 (R187-R189), and R191 on what programs take from their start.
- **Hypothesis:** if the repository holds a small tested host library and each program file carries its register settings as
  data, then running any of the 28 programs takes a few lines of Python, and "can be reprogrammed" is something a judge
  can see being done, not only read about.
- **Why:** the documents say what the host must send, but no code in the repository is a host: the tests' harness is one, tied
  to cocotb. R185's cold reader wrote a driver from the datasheet and met every trap in it (polling, flushing, side-set).
- **Steps (budget 4):** (1) `tools/protoemu.py`: plain Python over one function `xfer(bytes) -> bytes`, no imports a
  MicroPython board lacks; load, registers, start, stop, status, send, receive, flush; tested against the RTL through the
  host pins, each trap with a case that fails without its care. (2) Register settings as a line in each `.pio` that a tool can
  read, each checked against the settings its tests load; `d1asm.py` prints them as a frame. (3) Two or three whole sessions
  using only the library and a program file, against the bench's partners, switching protocol without a reset. (4) Documents.
- **Progress:** step 1 (R187): `tools/protoemu.py`, three tests on the RTL, three careless hosts seen to fail. Step 2 (R188):
  `.config` lines in all 28 files, enforced by `load()`. Steps 3-4 (R189): five programs in a row after one reset, each against
  its partner; pins must be released between programs; the guide has a tested host example. **H1's list is done**; the R192
  review closes it.
- **Done when:** the four steps are in the promoted tree and the suite passes there, or 2026-12-31.
- **Exit / park rule:** no RTL change and no change to a program's words; not claimed to work on a real board, since none
  has been tried.
- **Inherits:** R185's datasheet, `promote.sh`, `check_docs.py`, L7, L31.

## F1 full-duplex UART on the one engine
- **Status:** done (R186 review): 3 of 3 steps (R181-R183); both directions at once in 60 words, received rate +-3.5 %.
- **Hypothesis:** one engine can send and receive UART at once, chip-handled, at 115200 baud and 60 MHz, because transmit
  only needs a steady beat and receive only a phase: the bit loop puts out one bit per pass and exists once per quarter
  bit of receive phase, so the program counter holds the phase, X counts transmit bits and Y receive bits.
- **Why:** "can it send and receive at the same time?" is the first question about a one-engine chip, and the documents say
  "unlikely". UART is a designed protocol, so this adds nothing to the held-out count; it is about the concurrency limit.
- **What counts:** both directions at once with independent timing, received characters found and sampled on the chip,
  a transmit bit never stretched inside a character. The host may add start and stop bits and must keep words coming (the
  frozen ISA has no `pull` that does not wait, so an idle line is sent as 1s): that is said wherever the result is.
- **Known before starting:** a model sketch, 60 words: 13 phases, senders to +-3 % right both ways, some wrong at 4 %.
- **Steps (budget 3):** (1) the program and its tests on the model and the RTL, with the bench's `UartSink` and
  `UartSource` running at once; (2) margins: rate against phase, glitch, a late host, from reset (L25); (3) the
  listing in the datasheet, and the "one thread" limit and the architecture page corrected.
- **Progress:** step 1 (R181): passes on the RTL, 60 words, both ways at once, sent bits exactly 520 clocks. A denser sweep
  (26 phases) puts the received rate at +-2.5 %: a sender 3 % fast fails at 2 phases, so R180's +-3 % was too coarse.
- **Progress:** step 2 (R182): samples 2 ticks earlier: +-3.5 % at 26 phases. Limits: no glitch check; after a bad stop bit it
  needs one idle character; the host must keep words coming.
- **Progress:** step 3 (R183): architecture, datasheet, guide, README and FUNDAMENTALS say what was measured. **F1's list is
  done**; the R186 review closes it.
- **Exit / park rule:** no RTL change; if the RTL run needs more than 64 words or a stretched bit, write it up as a limit.

## W1 write-up: the documents a judge reads, drafted before Converge
- **Status:** done (R180 review): 5 of 5 steps (R175-R179); README, datasheet, architecture, programming and verification pages
  are in the promoted tree with `docs_ok=1`, and the whole suite passes there (160/160).
- **Hypothesis:** if the architecture, the way to write a program and the verification are each explained in a document
  whose every number, listing and link is checked by the suite or by `tools/check_docs.py`, then Converge and Freeze
  only have to update them, and the flexibility already shown becomes visible to someone who reads for ten minutes.
- **Why now:** the competition's list asks for architecture and ISA docs, example programs and a verification write-up,
  and the write-up weighs heavily. Today there is one datasheet; how the design was chosen, how to write a program and how
  the held-out rule was kept are only in the journal. Real builds cannot be started while `gh` is logged out, so RTL
  experiments could not be judged anyway.
- **Steps (budget 5 work steps):** (0) R175: split the suite's longest tests into independent ones, so a full run costs
  5 minutes instead of 9; (1) `docs/programming.md`: from a protocol's timing to a program, worked on one real held-out
  program, listing and numbers checked by a test; (2) `docs/verification.md`: the four kinds of checking, the held-out
  rule and how it was kept, planted faults, what the checks found, what is not covered; (3) `docs/architecture.md`:
  block diagram, why PIO-style and not the CPU-style D2, what each choice cost, measured; (4) a cold read: follow
  every instruction from a fresh copy of the promoted tree.
- **Where:** drafts in `explore/pio/docs/`, installed by `tools/promote.sh`; the root's documents keep describing `src/`.
- **Done when:** the four steps are in the promoted tree with `docs_ok=1`, or 2026-12-31.
- **Exit / park rule:** no RTL change; a claim that no test or journal entry supports is removed, not softened.
- **Inherits:** C0 (`promote.sh`), R172's `tools/check_docs.py`, L7 (each new check is seen to fail).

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
