# Inbox: notes from Yousef to the loop

Add anything here: ideas, hunches, corrections, "stop doing X", "look at Y", questions. Plain sentences are fine.
The next run reads every open item before doing anything else, answers it in its journal entry, and moves it to
"Addressed" with a short reply.

To get an item into the very next run, add it, commit and push (or just save it here: the run reads this folder
directly from your PC).

## Open

(none)

## Addressed

- 2026-12-18, answering "Needs you: the Converge choice": **D1 (`explore/pio`, the PIO-style engine) is the
  Converge design.** The decision is made, so from now on:
  - Stop limiting work to steps that pay off either way. Spend the rest of Explore on D1 only: whatever makes D1
    stronger as the entry, or makes promoting it to `src/` on 2027-01-01 smooth. Keep its frozen-ISA held-out rule as
    it is.
  - D2 (`explore/pru`) is parked. Keep it in the repo, keep its tests passing, and use it as reference and in the
    write-up's comparison, but start no new D2 work. That includes V1: do V1 on D1 only.
  - The phase dates in GUARDRAILS stay as they are; Converge still starts 2027-01-01.
  - **Program memory: D1 gets 64 words** (decided the same day; the extra ~3.3k cells are accepted). Do it as one
    deliberate step, before any other D1 work that depends on it:
    1. Grow D1's program memory to 64 words, and make every field that holds a program address (jump targets, wrap
       or loop addresses, the PC) reach all 64. If the 24-bit encoding has no spare bit for that, pick the cleanest
       change, and document it in D1's ISA notes and in the journal.
    2. Every existing test and every held-out program must pass unchanged on the new RTL (they all fit in 32).
    3. This is a new ISA freeze: record its commit the way the first freeze was recorded. The held-out passes so
       far keep counting (they re-pass on the new freeze); from then on, held-out credit needs zero RTL change since
       the new freeze.
    4. Push, then run one `gds_explore` build of explore/pio and record real area and slack. If setup or hold slack
       goes negative, stop and tell me instead of trimming the memory.
    After that, programs that needed more than 32 words are in scope for D1, starting with the full CAN receiver
    (destuff, resync and ACK together).
  *R098: done. D1 is the Converge design and D2 is parked (DIRECTIONS, STATUS, FUNDAMENTALS). Program memory: 64
  words. JMP keeps its condition at [7:5] and takes target bit 5 from operand bit 8, which was unused, so every
  existing program word is unchanged (cleanest: no re-encoding, two gates of decode). The host port's address and
  the PC are 6 bits. All 88 existing tests (every held-out program) pass unchanged, plus `test_imem_64_words` (code
  at 32-63, the wrap from 63 to 0, the model clock for clock): 89/89. Local area 9173 -> 12553 cells, 1437 -> 2207
  flip-flops. New freeze = the R098 commit (hash recorded in the journal and D1's README). One gds_explore build of
  explore/pio (with the R097 GL subset) was started after the push; the next step records area and slack, and stops
  to tell you if either slack is negative. V1 continues on D1 only.*

- 2026-12-16, answering the STATUS question about real timing for explore designs: option (a) is done. There is now a
  manual workflow, `.github/workflows/gds_explore.yaml`, that builds any `explore/<name>` design with the real IHP
  flow (gds + precheck, optional gate-level test of that design's own tests, no Pages). You may trigger it yourself;
  the limits are in GUARDRAILS rule 10b. First builds of `explore/pio` and `explore/pru` were started when it was added. Use the real
  slack to settle D1's and D2's park rules, and put real timing in the D1 vs D2 table. The path filter for
  `gds.yaml` is not done yet; I'll decide that separately.
  *R045, partial (kept open until D1 is read): D2's build is recorded: it meets 60 MHz with +2.79 ns slack, 8835
  cells, 13.1 %, precheck pass, so D2 needs no timing change. D1's build (run 49819884046, attempt 2) is still
  running; the next step records it and settles D1's park rule.*
  *R046: done. D1 meets 60 MHz with +4.40 ns slack (10995 cells, 16.0 %, precheck 10/10), so its park rule does not
  fire; real timing for both designs is in the STATUS table and DIRECTIONS. The `gds.yaml` path filter stays your call.*

- 2026-12-15, answering the STATUS question about tile count: keep 8x4 as a deliberate budget. Every winner gets a
  full 8x4 slot anyway, so shrinking saves nothing. Spend the area on flexibility (more engines, bigger program
  memory, useful assists), but keep watching gds build time and routing risk as the design grows.
  *R005: understood. The tile question is closed, the R006 review rewrites lesson C5 to match, and STATUS now shows
  the gds build time (about 50 min at 278 cells) so growth in build time and routing risk is visible run to run.*
- 2026-12-15, GUARDRAILS rule 5 during B0: work runs may add to the benchmark while B0 is active.
  *R004: understood; R004's 1-Wire model is logged in `bench/CHANGELOG.md` under this exception, and the loop returns
  to review-only benchmark changes once B0 is marked done.*
