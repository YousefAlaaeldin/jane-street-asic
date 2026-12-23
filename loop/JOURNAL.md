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

## R200 · 2026-12-23 05:05 · WORK · S1 steps 2 and 4: how much of the chip the self-test checks, and the documents
**Hypothesis:** The self-test alone catches at least 90 % of the 326 one-token RTL faults the whole suite catches.
**Did:** INBOX empty; CI: none red. `tools/mutate.py --tests NAMES`: a sweep with these tests as its only stage. `selftest.run(stop=True)` ends at the
first fault. Three short programs for what the first sweep missed: reset values of the registers (run before any is written), delays of
0, 1 and 2, counters at 1 and 0, pin directions, divider 256; MISO after the status byte.
**Measured:** random programs and flags as in R199: **294 of 326 (90.2 %)**. With the additions: **311 (95.4 %)**, 7.6 ms. Both are whole sweeps
(361 mutants, 167 s and 156 s). The 50 survivors, run through the suite's stages: exactly R190's 35 that make no difference, and 15 real
misses, each listed with its reason in the verification page (state after a reset, a pin wrongly driven, the unused outputs, a late start).
The additions were written after seeing what was missed, so 95.4 % describes these faults; 90.2 % is the fairer guess for others.
`promote.sh --full`: **193/193** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1` (one table row of the verification page corrected after that
run); `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. Datasheet, README and verification page describe the self-test and what it cannot see.
**Lesson:** a generator's time limit must scale with the divider (it silently ran out at 256); too small for a candidate.
**Inbox:** none open.
**Next:** R201, S1 step 3: how long a delay lasts, compared by counting the host's polls.

---

## R201 · 2026-12-23 05:13 · WORK · S1 step 3: how long a delay lasts, without a clock on the host's side
**Hypothesis:** Counting the host's status polls is enough to find a delay or divider bit that does not count.
**Did:** INBOX empty; CI: none red. `selftest.timing`: 32768 clocks made up once from each of the 8 delay bits and once from each of the 16 divider
bits; the host counts polls until each answer, and every way must take about as many (within a fifth or so of the middle one).
**Measured:** passes on the RTL with the fastest host and with one whose polls are about 9 times rarer. Each bit cleared in turn on its way
to the chip: reported for all 23 that matter, and rightly not for divider bit 0 (0 and 1 are the same divider). Bits stuck at 1 were not
tried. The whole self-test now takes 1417696 clocks, 23.6 ms (7.6 before).
`promote.sh --full`: **195/195** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked; S1's four steps are done.
**Lesson:** none beyond this program.
**Inbox:** none open.
**Next:** S1's list is done before a review (R204).

---

## R202 · 2026-12-23 05:22 · WORK · S1 follow-up: the timing part with a host that rarely polls
**Hypothesis:** R201's tolerance (a fifth, and 2 polls) hides a stuck bit from a host that polls only a few times in 32768 clocks.
**Did:** INBOX empty; CI: none red. Found by reading: under about 8 polls the check passed whatever the chip did. Now a host with fewer than 32 polls
takes 4 times the clocks, and one with under 8 even then is told that it is too slow, not that the chip is good. The stuck-bit test is
split in two, so that the halves run side by side.
**Measured:** a host with about 10 polls in 32768 clocks: a good chip passes, a cleared divider bit is reported; a host with 6 or 7 in 131072 is told
so. Both `selftest.py` and `protoemu.py` compile with MicroPython's compiler (not run on a board).
`promote.sh --full`: **197/197** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked; the gap was real by arithmetic, and its first version was not run to show it.
**Lesson:** candidate C49: a check with a tolerance must know when its measurement is too coarse for it, and say so.
**Inbox:** none open.
**Next:** nothing of S1 is left; R204 review closes it.

---

## R203 · 2026-12-23 05:24 · FIX · R202 was pushed with an empty test file
**Hypothesis:** none; repair.
**What happened:** commit 6d5b6b6 (R202) emptied `explore/pio/test/test.py`. I had begun the next step in that file while R202's suite ran, and to commit
only what the suite had tested I copied the file back from the promoted tree in /tmp. WSL had stopped in between and cleared /tmp, the
copy failed, and the script went on: no `set -e`, no look at the diff before `git commit`, though it printed 8995 deletions.
**Did:** rebuilt R202's file from the working copy by taking out the next step's edits. `main` stayed submittable: `src/` and `test/` (D0, what CI
runs) were not touched.
**Measured:** against R201 the file has only R202's changes; 197 tests; the 13 self-test, library and I2C example tests 13/13. The whole
suite on the commit: started, its result goes into the next entry. R202's own result (197/197) was measured on the right file, before the accident.
`src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** fixed.
**Lesson:** candidate C50: commit from the tree that was tested; stage a step before starting the next (R199-R201 did), never restore a file from
/tmp in WSL, and stop on the first failed command in any script that ends in a push.
**Inbox:** none open.
**Next:** R204 review.

---

## R199 · 2026-12-23 04:45 · WORK · S1 step 1: a self-test of the finished chip through its host port alone
**Hypothesis:** Random programs can be found whose answers depend on nothing but the chip: not on the host's speed, not on pins nobody drives,
not on what the registers held before.
**Did:** INBOX empty; CI: none red. `tools/selftest.py`, plain Python over `protoemu.Chip`: the status byte's levels and flags step by step, then 12
random programs of 64 words with random registers, 16 answers each, every driven pin read back. `tools/selftest_gen.py` makes them.
Independence is not argued, it is tried: a candidate is kept only if its answers are the same in 60 runs of the reference model with random stalls at
PULL and PUSH, random levels on undriven pins, and random X, Y and OSR at the start (12 kept from 4684, 22 s).
**Measured:** **passes on the RTL**: all 12 programs right on the first run, 411764 clocks, **6.9 ms** at 60 MHz with the fastest host allowed; also with
a host 5 times slower that pauses between frames. Undriven pins random on every clock. Any pin stuck at 0, stuck at 1 or following
its neighbour is reported (24 cases). `test_selftest_answers` recomputes the words on the model with other random cases.
One mistake, in my flag check: it took the status 8 clocks after the start, before four echoes were done; a frame in between, whatever the host's speed.
`promote.sh --full`: **193/193** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked.
**Lesson:** candidate C48: when a test must not depend on something, make that thing random and keep what stays the same, instead of
arguing rules for the generator.
**Inbox:** none open.
**Next:** R200, S1 step 2: the share of the RTL faults it catches.

---

## R198 · 2026-12-23 04:31 · REVIEW · T1 closed; S1 (a self-test for the finished chip) opened
**Hypothesis:** The best use of the last 8 days of Explore is something that Converge cannot do itself and that needs no `gh`.
**Why a review now:** 198 is a multiple of 6.
**Did:** INBOX empty; CI: `test` and `docs` green for R196, its `gds` running; none red. Read R193-R197. LESSONS: C47 merged into **L7** with R196;
C46 and C35 became **L33** (two lines on one branch source: when one frames the other); **L32** has a third case. FUNDAMENTALS: what a
stranger needs; the self-test question. DIRECTIONS: T1 closed, S1 written. Removed `out.txt`, a stray log of mine that R197 committed.
**Decision:** T1 met its aim but for the address compare, which the host does. H1's follow-ups (R196, R197) found faults in the library, none in
the design. Considered for the rest of Explore: a ninth held-out model (no: B9's reason stands, no primitive left that the frozen ISA
reaches); a JMP on a second pin (Yousef's decision, STATUS); a demo-board port in MicroPython (no board and no interpreter here to try it);
**a self-test (chosen, S1)**: measurable with V3's sweep, useful on the day a chip comes back, and it closes part of a gap the verification
page admits.
**Time against phases:** 8 days of Explore left; S1 needs about a session. Converge starts 2027-01-01 from a tree that passes 186/186.
**Measured:** nothing new; no file of the design, tests or tools changed.
**Result:** done.
**Lesson:** L33 new; L7 and L32 extended.
**Inbox:** none open.
**Next:** R199, S1 step 1: the self-test on the RTL at two host speeds.

---

## R197 · 2026-12-23 04:30 · WORK · H1/T1 follow-up: a cold read of the host-library and I2C target texts
**Hypothesis:** A reader with only the documents (L32) can write a working host for the I2C target, and what they must guess is what is
missing.
**Did:** INBOX empty; CI: none red. A fresh agent got the promoted README, `docs/`, `programs/`, `tools/` and `pioasm.py`, not the tests, the RTL or
the journal, and the job of writing an I2C memory over `protoemu.Chip`. I read the texts against the RTL meanwhile. (The reader had help from a
reviewer of its own on test cases, so "cold" holds for the documents, not for its method.)
**Measured:** its host **passes on the RTL the first time**: writes, reads after a repeated START, pointer wrap, a foreign address, an
address-only probe, at 100 and 400 kHz, each with a slow and a quick repeated START (scratch test, not kept in the suite).
What it had to derive, or was wrong, now fixed:
- `i2c_target.pio`: a word-by-word example, which a new test replays on the RTL for both kinds of repeated START; a mark takes the place
  of a reply and must be answered; at most 9 clocks after an ACK clock; the slowest bus (SCL high under 8 us) and the SDA hold.
  My own first example was wrong twice (a bit pattern; which kind of START is usual at 100 kHz), and the RTL said so.
- The library called a dead chip healthy: `send()` returned as if all was sent with MISO stuck at 0, and `receive()` returned words of 1s with it stuck
  at 1. The status byte repeats itself (flags and level), so 226 of its 256 values are impossible: `NoChip` is raised at the first. R196's
  guard on the slice is replaced by it, and R196's test by a stronger one (six methods, both levels, and all 256 values).
- Datasheet: the frame that releases the pins ends in a jump to itself (the text's two instructions alone would have run on into the
  old program); 400 kHz needs `-D IDLE=50`. Guide: how to replace a `.define` from Python.
- The quick repeated START was met by one test case only, never at 400 kHz: a case added.
`promote.sh --full`: **186/186** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked.
**Lesson:** L32, a third case: an example in a text should be replayed by a test; writing it down by hand was wrong twice.
**Inbox:** none open.
**Next:** R198 review: close T1, judge C46 and C47, choose the work for the last 8 days of Explore.

---

## R196 · 2026-12-23 04:20 · WORK · H1 follow-up: every wait of the host library ends
**Hypothesis:** `tools/protoemu.py` says that every wait is bounded; read against a chip that does not answer, some wait is not.
**Did:** INBOX empty; CI: `test`, `docs`, `gds` green on every run through R195 (read with curl; `gh` still logged out, so no gds metrics).
A fake `xfer` with MISO stuck at 0 and at 1, and one with a slow steady stream. Three faults, all fixed in the library:
(1) MISO stuck at 1: `flush()`, so also `run()`, polled for ever; now `HostTimeout` after 4 words. (2) `receive(n)` counted its
polls over the whole call, so a stream that never stopped timed out after 10 of 40 words; now only polls that bring nothing in a row
count, as `send()` already did. (3) A TX level over 4, which only a dead chip shows, became a negative slice, and `send()` sent 6 of 9 words;
now none. `test_host_library_dead_chip` (no simulation), seen to fail on the old library and with each fix undone alone.
**Measured:** `promote.sh --full`: **185/185** in the promoted tree (399 s), D0 3/3, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff
c09d6df -- explore/pio/src` empty.
**Result:** worked: the claim was wrong in one place and loose in two.
**Lesson:** more evidence for L7 (a documented limit tried at its edge); a library's tests all used a chip that works.
**Inbox:** none open.
**Next:** R197: the cold read of the host-library and I2C target texts, by a reader who has only the documents.

---

## R195 · 2026-12-23 01:37 · WORK · T1, spare: the I2C target through the shipped host library; session end
**Hypothesis:** The new program runs with `tools/protoemu.py` and its file alone, also right after a program that left SDA's pin at 1.
**Did:** INBOX empty; CI: none red ; newest green gds b09b5b6 ; going 8. `test_i2c_target_host_library`: a UART program, then the target, no reset between them, served by a loop of
`receive` and `send`; a write, and a read of three bytes after a repeated START. LESSONS: candidates C46 and C47.
**Measured:** passes on the first run. `promote.sh --full`: **184/184** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`. `src/`
3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Session end (R185-R195, from 00:09):** suite 164 -> 184 tests, no RTL change, held-out still 17. The host's side exists: a library,
registers in every program file, protocols switched without a reset; I2C works in both roles; the mutation sweep found 8 gaps in the
tests and no fault in the design. Ended before the limit: the steps left are the R198 review's to choose. The largest open risk for
Converge is that the promoted tree has never run in the real `docs` and `gds` workflows (STATUS, "Questions for you").
**Next:** R196: repeat D2's suite if anything in the bench changed (nothing did), else a cold read of the new host-library and I2C
target texts by a fresh session; R198 review: close T1, judge C46 and C47.

---

## R194 · 2026-12-23 01:29 · WORK · T1 steps 3 and 4: margins of the I2C target, and what R193's text got wrong
**Hypothesis:** The target holds at both standard bus speeds with masters 30 % off, and never moves SDA at a wrong time.
**Did:** INBOX empty; CI: `gds` green through e6d2c86 (R185), eight still going, none red. Three tests with a monitor on the chip's
own edges; datasheet, README, a technique row in the guide; DIRECTIONS.
**Measured:** 100 kHz (IDLE 240) and 400 kHz (IDLE 50), each with the master's phases as specified, 30 % shorter and 30 % longer; START
right after STOP at 100 kHz, 78 clocks after it at 400; SDA kept only 5 clocks by the master; a host 8000 clocks late with every
answer: all right. The chip moves SDA only with SCL low, at least 18 clocks after it fell and 15 before it rises. Seen to fail,
as the text says: IDLE below a bit's high phase, IDLE beyond STOP to START, SDA not kept, a master without clock stretching.
**R193's text corrected, no word of the program changed:** (1) it allowed 16 clocks per word, but 14 clocks of 1s read exactly like
the mark for a STOP: the limit is 13, now asserted; my host never used more than 9, so no test could show it. (2) It did not say
that SCL is held in every bit (about 36 clocks) and until the host answers each word, in other devices' frames too: masters
must support stretching, the real rate is lower than the clock, and a host that stops answering stops the bus.
Both were pointed out by a second reader of the work, not found by a test.
`promote.sh --full`: **183/183** in the promoted tree, D0 3/3, `promote_ok=1`. The two corrections came after that run; with them the
nine affected tests 9/9, the GL subset, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked; T1's four steps are done, with the address compared by the host and not on the chip.
**Lesson:** candidate C47: a test's own host stays inside the range its author needed; test a documented limit at its edge.
**Inbox:** none open.
**Next:** R195, small: the target through the shipped host library.

---

## R193 · 2026-12-23 01:21 · WORK · T1 steps 1 and 2: the chip as an I2C target
**Hypothesis:** D1 can be the addressed device on an I2C bus within 64 words, though it can branch on only one pin.
**Did:** INBOX empty; CI: nothing red. **Paper first:** a target must see SDA move while SCL is high, and JMP PIN tests one pin. Branch
on SCL and sample SDA twice, as SCL rises and as it falls: 1 then 0 is a repeated START. A STOP is known by SCL staying high
longer than a bit's high phase. Comparing the address on the chip needs a branch on SDA, the second line, so the host compares it,
with SCL held low until it answers; so it has no deadline. `programs/i2c_target.pio`, frozen words, its row in the
datasheet, `test_i2c_target` with a host model (a memory with a pointer) and the bench's unchanged `I2cMaster`.
**Measured:** **passes on the RTL, 24 words**: write of 5 bytes, read of 4 and of 1 after a repeated START, an address nobody has.
Two of my mistakes on the way: the host model did not follow other devices' frames; and the first program took a slow
repeated START (SCL high 10 us) for a STOP and then waited for an SDA level that was already gone. Now a START may follow the
silence in either case, and the word says which it was. The master's SDA is delayed 300 ns after SCL falls in the harness, as the
specification asks of a real device; the bench master moves it at once, which this program cannot follow.
The affected tests 5/5; R191's suite in the promoted tree, started in R192: **179/179**, `promote_ok=1`; with this step's changes
the GL subset, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. A second role of a designed protocol: the score stays 17.
**Lesson:** candidate C46: when two lines must be watched and one can be tested, look at when the second one matters: two samples
at the first line's edges and a timeout replaced watching it. (Wiegand, R127, has no such edges.)
**Inbox:** none open.
**Next:** R194, T1 step 3: margins.

---

## R192 · 2026-12-23 01:14 · REVIEW · H1 and V3 closed; T1 (the chip as an I2C target) opened
**Hypothesis:** The most useful thing left before Converge is one a user would try first and the documents cannot answer yet.
**Why a review now:** 192 is a multiple of 6.
**Did:** INBOX empty; CI: nothing red, `gds` runs from R185 on still going. Read R187-R191. LESSONS: C44 merged into **L25** (from
reset is not enough: check what a program takes from its start), C45 into **L7** (sweep faults mechanically). FUNDAMENTALS item 12:
output values are part of what switching must restore. DIRECTIONS: H1 closed (3 of 4 steps), V3 closed (1 of 2), T1 written.
**Decision:** H1 met its aim: one chip, five protocols, one reset, from files and a library. V3's hypothesis was wrong by 8 test
gaps, now closed, and found no design fault. A ninth held-out model: still no, for R186's reason. **Next, T1:** I2C in the target
role, the one gap among the three protocols the competition names. It may fail on the one-pin-branch limit; that is worth
knowing before a judge asks. It does not raise the score: a second role is not counted.
**Time against phases:** 8 days of Explore left, T1 needs about a session.
**Measured:** the whole suite with R191's tests is running in the promoted tree; its result goes into the next entry.
**Result:** done.
**Lesson:** L7 and L25 extended.
**Inbox:** none open.
**Next:** R193, T1 step 1: paper count, then the program on the model.

---

## R191 · 2026-12-23 01:13 · WORK · C44 tested: what the 28 programs take from the state they start in
**Hypothesis:** More programs than the three found in R189 depend on what a reset leaves, and a check over all paths can list them.
**Did:** INBOX empty; CI: nothing red. `start_dependence`: over every path of a program's control flow, which of X, Y and OSR it
may read before writing, and which pins it may drive before giving them a value. Two tests; 179 in all.
**Measured:** no program depends on X or OSR. **Eleven of 28 drive a pin counting on its value being 0**, not three; `run()` in the
library restores that, and the datasheet now says eleven. **One reads Y first: `can_tx`**, if a frame's first bit were a 1. SOF is
always 0, so it cannot happen: on the RTL the bus carries the same, correct frame after programs that left Y at 0, 1 and 65535,
and on the model a frame starting with a 1 does change with Y, so the question was real. The check finds six planted cases.
Affected tests pass; `promote.sh` (GL subset) `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not
run: the other 177 tests (177/177 in R190, nothing they use changed).
**Result:** worked: with `run()`, all 28 programs start the same after any other program, except CAN's harmless Y.
**Lesson:** C44 now rests on all 28 programs (still one design).
**Inbox:** none open.
**Next:** R192, review (multiple of 6): close H1 and V3, judge C44 and C45.

---

## R190 · 2026-12-23 01:12 · WORK · V3: a mutation sweep of the RTL
**Hypothesis:** The general tests catch every one-token fault in D1's RTL that changes what the chip does.
**Did:** INBOX empty; CI: nothing red. H1's list ended before the review, so this step opened V3 in DIRECTIONS. New
`tools/mutate.py`: every place in `src/*.v` where a simple operator applies, one change per mutant, in copies under /tmp; each runs
three stages of general tests (directed basics; random programs and host frames; ignored bits, race sweep, proofs, library).
**Measured:** 363 mutants, 361 compile. First sweep: **318 caught, 43 not** (357 s, 20 workers). Read one by one: 35 make no
difference on the pins (24 reset values cleared or overwritten before use, or meaning the same; 4 redundant assignments in the
host port, among them an instruction byte counter that runs 0, 3, 2; 7 in the engine, such as shifts by 32). **8 were gaps in the
tests:** reset values of registers 1-8 (six; every test writes them first), program memory across a reset (one), MISO between
frames (one). `test_reset_values_and_kept_program` and `test_miso_between_frames` close them: the surviving lines run again leave
exactly the 35. So **326 of 361 caught**. The 35 are argued, not proven. `promote.sh --full`: **177/177** in the promoted tree, D0
3/3, `docs_ok=1`, `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Also finished here, started in R185's step:** R184's suite in the promoted tree the way CI's `test` job will run it, all tests in
one simulation: **164/164** in 58 minutes beside this session's other runs; `tb.fst` 6.4 MB. No state leaks between tests.
**Result:** the hypothesis was wrong by 8; no fault in the design was found.
**Lesson:** candidate C45: hand-picked faults (17, one missed) said nothing about the 8 gaps, all in behaviour every test sets up
the same way. Sweep mechanically, and ask what every test does before it starts.
**Inbox:** none open.
**Next:** R191, C44: what each program takes from the state it starts in.

---

## R189 · 2026-12-23 00:51 · WORK · H1 steps 3 and 4: one chip, one reset, five protocols; the documents
**Hypothesis:** The library and the program files alone are enough to switch one chip between protocols without a reset.
**Did:** INBOX empty; CI: nothing red. `test_switching_protocols`: SPI, UART, I2C (11 bytes, repeated START), WS2812 and UART again
on the same pins, one reset at the start, each against its bench partner, everything read from the files. The guide's
"Load and run" gained a host example that a test runs as printed. Installed `mpy-cross` 1.29.0 in the venv (rule 9):
`tools/protoemu.py` compiles for MicroPython; `pioasm.py` does not, so a board needs words and registers made on a PC.
**A trap found by thinking the switch through:** the pins keep their values. `i2c_master`, `onewire` and `can_rx_full` count on
the 0 a reset gives, so after a UART (idle high on SDA's pin) the I2C program would drive the open-drain bus high. The library's
`run()` now releases the pins first; the datasheet says so; a host that does not is caught by the bench's open-drain check.
I first blamed SPI's last bit: wrong, SPI's program clears MOSI after every byte, and the careless host passed.
**Measured:** all five sessions right; `promote.sh --full`: **175/175** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`.
`src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not tried on a board.
**Result:** worked; H1's four steps are done.
**Lesson:** candidate C44: a program tested only from reset hides what it takes from reset; run each one after another program.
Only the five here have been.
**Inbox:** none open.
**Next:** R190, V3: a systematic mutation sweep of the RTL, since the "17 planted faults" were chosen by hand.

---

## R188 · 2026-12-23 00:43 · WORK · H1 step 2: register settings as data in every program file
**Hypothesis:** If each `.pio` file carries its registers in a form tools can read, and the tests are made to load the same
values, the settings can no longer drift from what was shown to work.
**Did:** INBOX empty; CI: nothing red. A `.config` line in all 28 program files, for example `.config set=0:3 out=1:1:left in=3:left
side=0:1 div=8`; `pioasm.config_registers`; `d1asm.py --registers` prints the frame. No instruction word changed. The
values were not copied from the comments: a temporary copy of the suite logged every load, and each file's words had been
loaded with one set of registers, the divider aside. `load()` now refuses a program file's words with any other registers,
in every test; `test_program_config_lines` holds the recorded values. Two dividers are the real-time ones instead of the
tests' (CEC 600, scaled to 4 in the tests; Modbus 125, 19200 baud).
**Measured:** `promote.sh --full`: **173/173** in the promoted tree, D0 3/3, `docs_ok=1`, `promote_ok=1`. A wrong OUT base planted in
`uart_tx.pio` fails the new test and the UART test. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R189, H1 step 3: whole sessions with only the library and the program files, without a reset between protocols.

---

## R187 · 2026-12-23 00:29 · WORK · H1 step 1: a host library, tested against the RTL
**Hypothesis:** A host written as plain Python over `xfer(bytes) -> bytes` can be run unchanged against the RTL, and each trap
R185's reader met can be shown to bite a host that ignores it.
**Did:** INBOX empty; CI green through R184. `tools/protoemu.py` (no imports, so MicroPython can take it): load, registers,
start, stop, send, receive, flush, run. It runs in a thread through cocotb's `bridge`, one frame of the bench's SPI master per
`xfer`. Three tests; README row; 172 tests.
**Measured:** 20 words through a program slower than the host: none lost, none invented. A word pushed at 50 different moments
around a poll is received once every time. After a program left both FIFOs full, bits in the ISR, side-set on and the
divider at 65535, the next one sees none of it. Three careless hosts (no level check, poll and read in one frame, no flush)
lose words, lose words, and hang: I had expected the third to read wrong words, but with both FIFOs full the new program
waits at its first PUSH and the host can send nothing. Affected tests 4/4; `promote.sh` (GL subset) 14/14, `docs_ok=1`,
`promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the other 168 tests (nothing they use changed).
**Result:** worked in simulation. Not tried under MicroPython or on a board.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R188, H1 step 2: register settings as data in each program file.

---

## R186 · 2026-12-23 00:27 · REVIEW · F1 closed; H1 (the host's side) opened
**Hypothesis:** With the protocols and the documents done, what a judge still cannot find in the repository decides the next work.
**Why a review now:** 186 is a multiple of 6.
**Did:** INBOX empty; CI green through R184, R185's push still running. Read R181-R185. LESSONS: C43 promoted to **L31** (feed the
model every bit pattern the hardware can hold; second case R185), **L32** new (take the source away from a cold reader and give
them a job). FUNDAMENTALS item 12: emptying the queues is part of reprogramming. DIRECTIONS: F1 closed, B9 marked paused
as decided in R174, H1 written.
**Decision:** F1 done, 3 of 3 steps. **A ninth held-out model: no.** Every primitive the frozen ISA reaches is covered, and one
more would add a count, not information. **Next, H1:** a tested host library and register settings that tools can read. It
serves the flexibility score's visibility, needs no RTL change and no `gh`.
**Time against phases:** 8 days of Explore left; H1 needs about a session. Converge's risk is CI, not the design: the
promoted tree has never run in the real `test`, `docs` and `gds` workflows. Asked in STATUS.
**Measured:** no design, test or bench change since R185 (169/169, `src/` 3/3); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done.
**Lesson:** L31, L32.
**Inbox:** none open.
**Next:** R187, H1 step 1.

---

## R185 · 2026-12-23 00:26 · WORK · C0: second cold read, by a reader with only the datasheet
**Hypothesis:** R179's reader had the source beside the documents, so what is missing from the datasheet alone did not show;
a reader who must write the host side and encode words by hand from it will have to guess there.
**Did:** INBOX empty; CI: every run green through 95ed3a5 (R184), read with curl. First my own read of the datasheet against the
RTL, then a fresh agent given only the datasheet: a host driver, a 9600-baud receiver encoded by hand, its sample times.
- **A second fault in the reference model (C43's kind):** OUT and IN ignore operand bits [9:8] on the RTL; `pioasm.Engine` read
  them as part of the destination. The encoder never sets them, so 2000 random programs could not show it. Fixed; new
  `test_random_ignored_bits` failed on the old model.
- **The datasheet had no operand encodings at all**, only opcodes. New section, checked by `test_info_md_encoding`.
- **Host port:** the shortest times (`test_host_port_shortest_timing`); that clk/8 leaves one clock for pads and board, which no
  simulation covers; that a READ_FIFO frame whose status byte says "empty" can still return and remove a word (known to R101's
  race test, never written down): poll in one frame, read in the next; partial units, no RX level, writes while stopped.
- **Emptying the FIFOs without a reset** was not described: a 3-word program, `test_flush_without_reset`.
- SET and OUT write their whole window (the guide said otherwise for WS2812), bit order, widths, reset values, divider and WAIT,
  stop is final. Links in info.md now absolute, since Tiny Tapeout shows it on its own site; `check_docs.py` checks them.
**Measured:** the reader's 12 words were valid as written; on the RTL they receive every byte at 2 % fast, exact and 2 % slow,
and sample where the reader calculated (`test_uart_rx_from_datasheet_alone`). 5 planted faults in the new tests, 5 caught.
`promote.sh --full`: **169/169** (was 164; wall 400 s), D0 3/3, `docs_ok=1`, `promote_ok=1`. `src/` 3/3; `git diff c09d6df --
explore/pio/src` empty.
**Result:** worked. Not known: whether Tiny Tapeout's docs build accepts the new info.md; only CI can say.
**Lesson:** C43 has its second case: for the review.
**Inbox:** none open.
**Next:** R186, review (multiple of 6). A serial run of the promoted suite, as CI's `test` job will do it, is still going.

---

## R184 · 2026-12-22 22:15 · WORK · spare: D2's suite, and the session's end
**Hypothesis:** The parked design still passes, since nothing it uses has changed but the bench, which only grew.
**Did:** INBOX empty; CI: nothing red. `loop/ptest.sh explore/pru/test 14`. STATUS. No other change.
**Measured:** explore/pru **64/64** (wall 161 s); `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: parked and green, as Yousef asked on 2026-12-18.
**Lesson:** none.
**Inbox:** none open.
**Session end (R172-R184, from 21:32):** the write-up drafted and checked in the promoted tree, full-duplex UART on the one
engine, D1's suite 151 -> 164 tests and 534 -> about 330-400 s, no RTL change, held-out still 17. Ended before the time
limit: the steps left are a second cold read, better done by a session that has not written the documents, and the
R186 review. The rehearsal trees `/tmp/jsasic-full` and `/tmp/jsasic-promoted` may remain in WSL; `promote.sh` rebuilds them.
**Next:** R185, a second cold read of the promoted tree by a fresh session; R186 review.

---

## R183 · 2026-12-22 22:12 · WORK · F1 step 3: the documents say what was measured
**Hypothesis:** The claim that two independent timed jobs are "unlikely to fit" can now be replaced by a result and its price.
**Did:** INBOX empty; CI: `test`, `docs`, `gds` green on every finished run (newest `gds` b151e90, R164), none red.
Architecture page, datasheet (table row, the "one thread" limit), programming guide (a technique row), README and
FUNDAMENTALS item 11, each with the limits beside the result: no glitch check, one idle character after a bad stop bit,
and a host that must keep sending. DIRECTIONS: F1's three steps are done.
**Measured:** `promote.sh --full`: **164/164** in the promoted tree (wall 400 s), D0 3/3, `docs_ok=1`, `promote_ok=1`; this covers
R181's and R182's changes in the whole suite. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R184, a spare: D2's suite once (last run R146), or a second cold read. R186 review.

---

## R182 · 2026-12-22 22:04 · WORK · F1 step 2: margins of the full-duplex UART
**Hypothesis:** The received rate is lopsided (3 % fast fails, 3.5 % slow passes) because the samples sit late, so taking
them a few ticks earlier widens it at no cost in words.
**Did:** INBOX empty. Swept the shift from 0 to 4 ticks at 26 phases and six rates: 2 ticks is the middle. Only delays in
`programs/uart_duplex.pio` changed, and with them `DUPLEX_WORDS`. New: `test_uart_duplex_margins_model`,
`test_uart_duplex_rate` (RTL, and from reset). 164 tests.
**Measured:** received rate -2.5..+3.5 % -> **+-3.5 %** at every phase on the model, both corners on the RTL; some phases fail at
5 % and at 4 %. R181's sample points fail the new test (11 of 26 phases). From reset with no host data TX is never low.
A host that stops sending holds TX at 1 and loses nothing it sent. **A limit found by writing the test:** after a stop bit
of 0 the line is still low, which starts a false character; the error is always reported, but the next real character is
lost if it follows within 2 bits, and right after an idle of one character. A glitch of a quarter bit arrives as 0xFF. The
half-duplex receiver has a glitch check; here there are 4 words left and four copies that would each need one. Both are
in the program's header. The affected tests 7/7; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the
rest of the suite (R183 runs it).
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R183, F1 step 3: the documents.

---

## R181 · 2026-12-22 22:03 · WORK · F1 step 1: full-duplex UART on the RTL
**Hypothesis:** The 60-word program that works on the model works on the RTL with an independent sender and receiver
running at once, because the RTL equals the model and the host has 15600 clocks per word.
**Did:** INBOX empty; CI last read in R179's step, none red. `programs/uart_duplex.pio`; frozen words `DUPLEX_WORDS`;
`test_uart_duplex_model` (13 phases, nine random characters each way, two planted faults) and `test_uart_duplex` (RTL: the
bench's `UartSource` sends 12 characters back to back while its `UartSink` decodes 15 from the chip, the host streaming
over SPI). README row; 162 tests.
**Measured:** RTL: both directions right; every sent bit exactly 520 clocks, the stop bit before a PULL 39 clocks longer
(3 ticks), nothing else stretched. Planted faults caught, 2 of 2. The first RTL run failed on the harness: the recording
stopped in the middle of the last stop bit; it now runs one bit longer, the check is the same. **R180 corrected:** at
26 phases with harder data, a sender 3 % fast fails at 2 of them and 4 % slow at 2; clean from 2.5 % fast to 3.5 % slow.
The affected tests 5/5; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the other 157 tests (160/160
in R179; no shared code changed).
**Result:** worked. Two independent timed jobs fit on the one engine; the documents still say "unlikely" (step 3).
**Lesson:** none new (L7: a sweep as coarse as the program's own grid can miss the bad phases).
**Inbox:** none open.
**Next:** R182, F1 step 2: margins.

---

## R180 · 2026-12-22 22:01 · REVIEW · W1 closed; F1 (full-duplex UART on one engine) opened
**Hypothesis:** The best use of the remaining Explore days is the limits the documents now state without evidence.
**Why a review now:** 180 is a multiple of 6.
**Did:** INBOX empty. Read R174-R179. LESSONS: C43 (R179) written as a candidate, one case; the others unchanged. FUNDAMENTALS
item 11 corrected. DIRECTIONS: W1 closed, F1 written. PROTOCOL: when to run the document check (logged there).
**Decision:** W1 is done: 5 of 5 steps. Its cold read earned its cost: a fault in the reference model that 2000 random
programs could not reach. B9 stays paused: no new primitive to test. **Next, F1.** R178 wrote that two independent timed jobs
are "unlikely to fit"; that was a belief in a public document.
**Order of work, said plainly:** while R179's suite ran, F1's program was sketched and tried on the reference model, before
this review; its split and exit rule were written knowing the result (60 words; 13 phases of 9 characters each way:
right to +-3 %, some wrong at 4 %).
**Time against phases:** 9 days of Explore left; F1 needs one session.
**Measured:** no design, test or bench change. `src/` 3/3 (R179); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R181, F1 step 1.

---

## R179 · 2026-12-22 22:01 · WORK · W1 step 4: a cold read of the promoted tree
**Hypothesis:** If someone who has never seen the design tries to write a program from the documents alone, the places
where they guess are the faults that my own checks cannot see.
**Did:** INBOX empty; CI: nothing red, `gds` green through d7a7d69 (R163). The README's commands were run in the promoted
tree. Then a fresh agent, given only a copy of that tree, compared the documents with the source and wrote two programs of
its own (a 25 % square wave, a quadrature output): both right, slowed only by the model's undocumented arguments. Each of its
findings was checked against the RTL before acting:
- **A fault in the reference model:** a pin count of 0 or 9-15 means 8 pins on the RTL (and 0 = 8 in the datasheet) but no or
  too many pins in `pioasm.Engine`; no test could see it, since the encoder refuses those codes. The model now follows the
  RTL, side count 3 included; new `test_window_count_codes` compares both on 12 combinations and fails on the old model.
- **The SPI slave had no listing**, although the datasheet lists it: `spi_slave_cpha0.pio` (14) and `spi_slave_cpha1.pio` (11),
  equal to the builder in all four modes.
- **Datasheet:** `x--` counts down whether or not it jumps; a missing `side` drives 0; what a restart keeps (X, Y, OSR, ISR,
  FIFOs, pins); number forms, `.word`, `-D`, `-d`. **Guide:** the model's arguments against the registers, inputs and received
  words, long waits, numbers over 255. **README:** `make` does not fail when a test does; how to see it.
**Measured:** `promote.sh --full`: **160/160** in the promoted tree (394 s), D0 3/3, `docs_ok=1`, 12524 cells,
`promote_ok=1`. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. The files are the RTL's; only the model changed.
**Result:** worked: W1's four steps are done.
**Lesson:** candidate C43: an encoder that refuses unusual codes hides from every test how the model and the RTL treat
them; write the raw register once for each code the hardware can hold.
**Inbox:** none open.
**Next:** R180, review.

---

## R178 · 2026-12-22 21:51 · WORK · W1 step 3: the architecture page
**Hypothesis:** If the choices are told with their measured cost and the rejected alternative beside them, the design
reads as decided and not as copied from the PIO.
**Did:** INBOX empty. `explore/pio/docs/architecture.md`: block diagram, what the area is made of, the comparison with D2
under equal memories, then side-set, delay, divider, 64 words, one engine, registers against a macro, the SPI port, and
side-set while waiting (R013's deadlock), each with its cost or its reason; what it cannot do and the cheapest limit to
remove (R128). Linked from README and datasheet, installed by `promote.sh`.
**Measured:** numbers read against `SCORE.csv` (R045, R046, R099) and program sizes against the assembler (9, 11, 29, 59,
64); one claim cut to what is known: two independent timed jobs are untried, not proven impossible. `promote.sh`:
`docs_ok=1`, GL 14/14, text and formal 5/5, D0 3/3, `promote_ok=1`. `src/` 3/3; `git diff c09d6df -- explore/pio/src`
empty. Not run: the whole suite (documents only).
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R179, W1 step 4: a cold read of the promoted tree.

---

## R177 · 2026-12-22 21:49 · WORK · W1 step 2: the verification write-up
**Hypothesis:** If the account of the checking is written from the journal, with what each check found and what is not
covered, a judge can weigh the results; and writing it down will show any claim that does not hold.
**Did:** INBOX empty. `explore/pio/docs/verification.md`: three rules (no weakened test, a check counts once seen to fail,
held-out only with frozen hardware), the partner models and the engine model, what each kind of check adds, a table of
faults found with the check that found each (R053-R160), and the gaps: no silicon or FPGA, a gate-level subset without
wire delays, models and programs by the same author, metastability, scaled time. Linked from README and datasheet,
installed by `promote.sh`; `check_docs.py` also checks the bench's test count.
**A claim that did not hold:** the promotion check `git diff c09d6df:explore/pio/src HEAD:src` "must be empty"
(PROMOTION.md, STATUS) can never be: the promoted `src/` also holds `config.json`. Shown on a tree object built as
promotion would build it: 75 lines as written, none with `-- '*.v'`. Corrected in all three places. On promotion day it
would have looked like a broken freeze.
**Measured:** `promote.sh`: `docs_ok=1`, GL 14/14, text and formal 5/5, D0 3/3, `promote_ok=1`; a wrong count and a
stale path planted in the page: both caught. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the whole
suite (no test, program or RTL changed).
**Result:** worked.
**Lesson:** none new (L7, for a command in a checklist: run it once in the state it is meant for).
**Inbox:** none open.
**Next:** R178, W1 step 3: the architecture page.

---

## R176 · 2026-12-22 21:48 · WORK · W1 step 1: a guide to writing a program
**Hypothesis:** If one held-out program is worked from its timing table to a run the reader can repeat without a
simulator, someone new to the chip can judge how reprogrammable it is, and a test can keep every listing honest.
**Did:** INBOX empty. `explore/pio/docs/programming.md`: who does what (chip or host), timing into clocks, the WS2812
program, its registers and frames, a script that runs it on the reference model with its output, the load order, a table
of techniques each pointing to a program, and the faults to check for (L20, L25, L7, L29 in plain words).
`test_programming_md_examples` checks listing, register frame and the script's printed output. `promote.sh` installs the
guide; `tools/check_docs.py` now covers every file in `docs/`; README and datasheet link to it. 159 tests. Written while
R175's suite ran in its own copy of the tree; committed after it.
**Measured:** the new test passes; planted faults in the guide (a delay in the listing, a register byte, a number in the
output, an argument in the script): 4 of 4 fail it, control passes. `promote.sh`: `docs_ok=1`, GL 14/14, text and formal
5/5, D0 3/3, `promote_ok=1`. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the other 158 tests
(158/158 minutes before; only a test was added).
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R177, W1 step 2: the verification write-up.

---

## R175 · 2026-12-22 21:47 · WORK · W1 step 0: the suite's longest tests split
**Hypothesis:** If the smart card tests that ran several independent sessions one after another become one test per
session, the full parallel run drops from 534 s to about 320 s, because one test alone was the whole run's length.
**Did:** INBOX empty. In `explore/pio/test/test.py`, at existing session boundaries: the command session on the RTL and on
the model each split from its run with both error directions; the margins into stalls and ATR delays, clock dividers, and
host latency; the late card's sweep of 11 gaps into 6 and 5, with the long answer and the deaf host apart. Every
assertion is kept with its values; no session was shortened or dropped. 152 -> 158 tests; the datasheet's count follows.
**Measured:** **158/158 in 331 s** (`loop/ptest.sh`, 14 workers; 151 in 534 s in R171). The longest is now the command
session compared with the model word for word, 331 s; the total work over 14 workers sets a floor near 290 s, so more
splitting would gain little. This run also covers R173's changes in the whole suite. `src/` 3/3 (R174);
`git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. A step that changes shared code now costs 5.5 minutes to check in full.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R176, W1 step 1: the programming guide.

---

## R174 · 2026-12-22 21:41 · REVIEW · B9 paused after model 8; W1 (the write-up) opened
**Hypothesis:** The next hours are worth more on the documents than on an 18th held-out protocol.
**Why a review now:** 174 is a multiple of 6.
**Did:** INBOX empty. Read R168-R173. FUNDAMENTALS 9b: the device role has its measured result. DIRECTIONS: model 8 closed,
B9 paused with the condition for resuming, W1 written with steps, budget and exit. LESSONS unchanged: no candidate since
R168; R173 is a further case of L7's time programmed at its limit. PROTOCOL unchanged. No model written.
**Decision: B9 paused, switch to W1.** Since R168: 1-Wire's device role passed (not counted), count corrected to 17, a
promoted README and a document check, the 1-Wire master's margin 1 % -> 5 %. For another model: held-out protocols are the
first score item. Against: the unreached primitives are all known limits of the frozen ISA, so the next one would repeat
a primitive already shown; the write-up weighs heavily and is thin; and real builds are blocked while `gh` is logged out.
**A measurement that shapes R175:** writing the waveform file costs nothing worth having (24.3 s with, 23.7 s without; 70.1
and 68.2 s for a smart card test), so the suite's 9 minutes come from single long tests: the longest alone takes 534 s
of the 534 s run, where the total work over 14 workers is 292 s.
**Time against phases:** 9 days of Explore left; W1's 5 steps fit in one or two sessions.
**Measured:** no design, test or bench change. `git diff c09d6df -- explore/pio/src` empty.
**Result:** done.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R175, W1 step 0: split the longest tests.

---

## R173 · 2026-12-22 21:39 · WORK · B9: 1-Wire master's reset times given a margin
**Hypothesis:** If the reset low goes from 486 to 512 us (limit 480), the master works with a clock 5 % fast, at no
cost in words, because only delays change; the quiet time after the reset (487 us, limit 480) must move with it, or it
becomes the next limit at the same 1.4 %.
**Did:** INBOX empty; CI not reread (R172 minutes ago: none red). Three delays in `onewire_program` and
`programs/onewire.pio` together: low 256 + 256, quiet 70 + 1 + 256 + 185, both 512 us. README and datasheet rows.
**Tests, replaced by stronger ones (rule 1):** `test_onewire_clock_off` asserted 1 % either way and that 2 % fast is
refused; the last part described the old program's weakness and cannot hold now. In its place: 1, 2 and 5 % fast pass, 7 %
fast is refused, and the refusal must be the reset's (476.2 us low), where before any failure counted. The slow side is
its own test (`test_onewire_clock_slow`: 1 and 5 %), so the two run in parallel: 152 tests now.
**Measured:** clock tolerance 1 % -> 5 % fast; 5 % slow. The held-out session, its negatives, the spec corners, the
listing, the assembler round trip and the datasheet's frames: 7/7 with the new times, then the two clock tests in their
final form 2/2. `promote_ok=1`; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Still 21 words. Not run: the
rest of the suite (no shared code changed).
**Result:** worked. A held-out program changed after its pass, with no RTL change; the count stays 17.
**Lesson:** none new (L7's "exactly at its limit").
**Inbox:** none open.
**Next:** R174, review.

---

## R172 · 2026-12-22 21:35 · WORK · C0: what a judge reads, checked in the promoted tree
**Hypothesis:** If the promoted tree's documents are checked by a script instead of by eye, stale text shows up now and
not on promotion day, because the rehearsal has only ever tested RTL, programs and the datasheet's frames.
**Did:** INBOX empty; CI: `test` and `docs` green on every push, `gds` green through 00a3d1a and on a5f3e78 (R159), the
others still running, none red (`gh` still logged out). Found: (1) `promote.sh` never touched `README.md`, which would
have shipped D0's pin table, a link to the moved `src/uart_tx.v`, a finished plan and instructions for creating the repo;
(2) the datasheet said seventeen protocols and listed eighteen (the 1-Wire device role); (3) the full CAN receiver, 64
words, was missing from its results table. New: `explore/pio/docs/README.promoted.md`, installed by `promote.sh`, and
`tools/check_docs.py`, run there: links, paths, `info.yaml` sources, the load frame, the test count, leftover wording. The
root README, `info.yaml` and `docs/info.md` still describe D0, as they should until promotion.
**Measured:** `promote.sh` (GL subset): `docs_ok=1`, GL 14/14, text and formal 4/4, D0 3/3, 12524 cells, `promote_ok=1`.
Planted faults in copies of that tree: a broken link, an unlisted source, a changed frame, a wrong test count, leftover
wording: 5 of 5 caught, control clean. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the whole suite
(no program, test or RTL changed).
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R173: 1-Wire master's reset low 486 -> 512 us.

---

## R171 · 2026-12-22 21:31 · WORK · B9 model 8 (1-Wire device), step 4: the listing and the datasheet
**Hypothesis:** as R154, R161 and R165: words frozen before the text moves, so the listing cannot drift.
**Did:** INBOX empty; CI: every `test` and finished `docs` run of this session green; `gds` green on f6437ac and 00a3d1a,
the later ones still running, none red (metrics not recorded: `gh` is logged out; `src/` unchanged). The 24 words went
into `OWD_WORDS`, then the text into `explore/pio/programs/onewire_device.pio` with a header for the registers, the
one-word-per-word rule, the host's deadline and the times against their limits. `test_program_files` checks the file;
the list joins the round trip in `test_asm_text`. Datasheet draft: the device's row, 151 tests.
**A correction to R169, the count:** R169 took the held-out count from 17 to 18. DIRECTIONS has a rule for this
(R072 review): one protocol counts once, also with both roles. The 1-Wire master was already counted,
so **D1 stays at 17 held-out protocols (16 chip-handled + 1 host-assisted)**, and R169's and R170's SCORE rows (18) are too
high by one. R168's review was wrong to call the device role a separate protocol. The program and its tests stand.
STATUS, DIRECTIONS, README and the datasheet are corrected; whether a second role should count is a question for Yousef.
**A gap in R169, closed:** its RTL test ran only two reads, while the step asked for writes and a reset in the middle of a
read on the RTL too. `test_owd_heldout` now runs the whole `owd_session` on the RTL (ROM read, scratchpad written and
read back, Match ROM right and wrong, two resets inside bytes) and compares the host's log with the engine's: a strictly
stronger test, which contains the old one's reads. It passes: right bytes, same log, no violation.
The datasheet's row on directed tests no longer says that every program is compared clock for clock: some (the smart
card reader, the 1-Wire device) are compared by the words or bytes they return.
**Measured:** 24 words, equal to the frozen list. A planted `set x, 40` in the file fails `test_program_files` at word 9.
**D1's full suite 151/151** in 534 s (`loop/ptest.sh`, 14 workers), run with
`test_owd_heldout`'s earlier body; the new body was run alone (93 s), then `test_program_files` and
`test_info_md_examples` again after the edits; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. Model 8's steps are done in 3 work steps against a budget of 4.
**Lesson:** none new; check the counting rule before moving the score, not after.
**Inbox:** none open.
**Session end (R156-R171, 19:45 to 21:31):** held-out 15 -> 17 (HDMI CEC, HD44780) plus 1-Wire's device
role, D1's suite 130 -> 151 tests and 38 -> about 9 minutes, no
RTL change. B9's list is empty until the R174 review, so the next steps are spares: see Next.
**Next:** R172: a promotion-day check of what a judge reads (README, datasheet draft, `info.yaml`) against the promoted
tree; R173: spare (1-Wire's reset margin, 486 us against 480, can go to 512 at no cost in words); R174 review (the next
held-out model, or stop adding models and use the last days of Explore for the write-up).

---

## R170 · 2026-12-22 21:21 · WORK · B9 model 8 (1-Wire device), step 3: margins
**Hypothesis:** The device's own times (sample at 30 us, a sent 0 of 30 us, presence 30 + 120 us) sit in the middle of
their bands, so only the host's answer and the path between bytes are tight.
**Did:** INBOX empty. Three tests in `explore/pio/test/test.py`: `test_owd_margins_model`,
`test_owd_reset_any_time_model`, `test_owd_silent` (RTL). No program, bench or RTL change in this step.
**Measured:** clock 5 % fast and slow against the fastest and the slowest master: clean (four of four); 60 % off: wrong,
as it should be. Host answer 25 us after the RX word: clean with the fastest master; 35 us: wrong; so the deadline is
about 30 us (1800 clocks at 60 MHz; a status poll, a read and a write over SPI made it on the RTL in R169). A reset in
place of each of the 8 slots of a received byte, of a sent 0x00 and of a sent 0xFF: presence and the right next answer
24 of 24, no violation (this sweep found R169's first draft too slow between bytes). From reset, with no host data and
then with a host on an idle line: never pulls, 30000 clocks. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
Not run: the rest of the suite (R171 runs it).
**Result:** worked.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R171, step 4: the listing `programs/onewire_device.pio` against frozen words, the datasheet rows, the full suite.

---

## R169 · 2026-12-22 21:20 · WORK · B9 model 8 (1-Wire device), steps 1 and 2: paper count and the program: passed
**Hypothesis:** If receiving is treated as sending 1s (as the 1-Wire master program does from the other side), one
slot loop serves both directions, and a reset is only a low that outlasts the loop's timeout; so the device fits in
about 25 words.
**Paper count (L18):** about 25 words. The reset-at-any-moment question: a reset opens like any slot, so WAIT may be
used for the edge, and after the sample at 30 us a JMP PIN poll with X as timeout tells a 0 (up to 120 us) from a
reset (480 us or more). The host answers every RX word with exactly one word, so nothing is ever left in the FIFO.
**Did:** INBOX empty; CI: `test`, `docs` green on finished runs. In `explore/pio/test/test.py` only: `OWD_TEXT`, `OwdHost`
(ROM and scratchpad commands), `owd_run` (engine or RTL), `test_owd_heldout_model`, `test_owd_heldout`. README row.
**Measured:** **24 words.** Model, against the nominal, the fastest (1 us of recovery) and the slowest master: ROM read,
scratchpad written and read back, Match ROM right and wrong, a reset in the middle of a sent byte and one in place of
its last slot: every byte right, no violation. RTL at the real rate (CLKDIV 15) with the fastest master and the host
answering over SPI: ROM and scratchpad right, no violation. Planted faults caught, 3 of 3: a 0 held 10 us, no presence,
a reset taken after 50 us of low. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the rest of D1's
suite (no shared code changed).
**A fault found before this commit:** the first draft fetched the next byte after the last slot had ended. After a byte
whose last bit is 0 that path took 6 ticks (1.5 us) and the fastest master opens the next slot after 1 us, so a sent 0
could start late. It passed the three-master session and failed R170's draft sweep of resets. Fetching inside the last
slot made the path 3 ticks, and removed a special case for resets (25 -> 24 words).
**Result:** worked. By R168's split it is **chip-handled: held-out D1 17 -> 18 (17 chip-handled + 1 host-assisted)**: the
host never acts on a bit, but it must answer a byte before the next slot opens, about 30 us with the fastest master.
**Lesson:** none new (L7: sweep the path that runs once per byte).
**Inbox:** none open.
**Next:** R170, step 3: margins.

---

## R168 · 2026-12-22 21:14 · REVIEW · B9: model 7 closed, model 8 (the design as a 1-Wire device) written
**Hypothesis:** Nearly every held-out so far puts the design in charge of the bus or lets it only listen. If it can be
the *addressed device* of a bus with commands, "protocol emulator" covers emulating a chip and not only talking to one.
**Why a review now:** 168 is a multiple of 6.
**Did:** INBOX empty. CI: `test` and `docs` green on the finished runs of this session, gds runs still in progress, none
red. Read R162-R167. `bench/protocols/onewire_host.py` with 3 self-tests, its numbers read in a DS18B20 datasheet text.
FUNDAMENTALS item 1 has the parallel bus's result, item 9b names the device role as untested. DIRECTIONS: model 7
closed; model 8's split, steps, budget and exit. LESSONS unchanged: no candidate since
R162.
**Order of work, said plainly:** while R167's suite ran, a first program for the device was drafted and tried against the
draft model, before this review was committed. The try changed the model once: it flagged any pull during a reset, but
a device that owes a 0 pulls as soon as the line falls and cannot know yet that a reset has begun; the judge now allows
it for the length of a slot (60 us), with a self-test on both sides. The rule follows from the protocol and not from this
program (every device does it), and no other check was loosened. So the split and steps below were written with the
program's shape known, not before it.
**Decision: continue.** Model 7 closed as passed: 3 work steps of 4. Since R162: held-out 16 -> 17, the promotion
rehearsal repeated (143/143), one listing found on its limit (MDIO's H).
**Time against phases:** 9 days of Explore left; model 8 fits, then one or two more at one per review.
**Measured:** `bench/selftest` **99/99** (96 + 3); 8 of 8 mutations of the new model caught. `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty. The held-out count stays 17.
**Result:** done.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R169, model 8 step 1: the paper count.

---

## R167 · 2026-12-22 21:13 · WORK · B9: the older transmitters with their partner's clock 1 % off
**Hypothesis:** R160 and R163 each met a limit exactly on the same day, so an older program probably does too, unseen
because its bench ran both sides on one clock (L7).
**Why this step:** model 7's list was done and the next model needs a review (R168).
**Did:** INBOX empty. Paper audit of every fixed time in the 1-Wire, DMX512, PS/2, NEC, WS2812, I2C and MDIO programs
against its limit; the receivers had rate sweeps already. The WS2812, DMX, NEC and 1-Wire harness functions take the
bench's microsecond as a parameter (defaults unchanged). New tests: `test_partner_clock_off`, `test_onewire_clock_off`,
`test_mdio_period_margin` (all RTL). `programs/mdio.pio` has a comment on H; no program word changed.
**Measured:** WS2812, DMX512 and NEC decode with the design's clock 1 % fast and slow; DMX is refused at 8 % fast (break
under 88 us), so the check is live. 1-Wire passes at 1 % either way and is refused at 2 % fast: its reset low is 486 us
against 480, 1.25 % of margin. PS/2 on paper: 121 us against 100. **One program sits on its limit:** MDIO at H = 12
makes MDC's period 24 clocks, 400 ns, clause 22's minimum exactly; the bench checks MDC's high and low times, not its
period. H = 13 (433 ns) passes the same session. The default stays 12 (the tests and the listing's words are built on
it, and a crystal's error is tens of ppm); the listing says when to use 13. **Full suite 146/146** in 528 s (`loop/ptest.sh`: 143 +
3); `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: one zero margin found, none that a crystal clock would break in practice.
**Lesson:** none new (L7, applied backwards).
**Inbox:** none open.
**Next:** R168 review.

---

## R166 · 2026-12-22 21:01 · WORK · C0: the promotion rehearsal repeated with the whole suite
**Hypothesis:** The suite grew from 124 to 143 tests and the programs folder by two files since R148; the promotion copy
needs no change for them.
**Did:** INBOX empty. `tools/promote.sh --full` runs the suite with `loop/ptest.sh` (R157), so a full rehearsal takes 10
minutes instead of about 45. `loop/PROMOTION.md`: the new time, this result, the length of CI's `test` job after
promotion, and the gate-level candidate below.
**Measured:** in the promoted tree: D1's suite **143/143** (607 s, started while R165's suite was finishing), D0 3/3 in
`explore/d0`, 12524 cells and 2207 flip-flops (as R110), **`promote_ok=1`**. The quick mode still works (GL subset 14/14,
text and formal 4/4). The tree was R165's without its last datasheet sentence. `src/` 3/3; no RTL change.
**Result:** worked: promotion stays a mechanical copy. **Gap noted:** none of the 14 gate-level tests turns a parallel bus
round; `test_lcd_bus_times` would, but a gate-level run needs `gds_explore` and so `gh` (logged out), and an untried
test is not put in the subset.
**Lesson:** none.
**Inbox:** none open.
**Next:** R167: the older transmitters with their partner's clock 1 % off (L7's new sentence, applied backwards).

---

## R165 · 2026-12-22 20:56 · WORK · B9 model 7 (HD44780 controller), step 4: the listing and the datasheet
**Hypothesis:** as R154 and R161: words frozen before the text moves, so the listing cannot drift from what passed.
**Did:** INBOX empty; CI: `test` and `docs` green on the session's finished runs; its gds runs are still in progress,
none red. The 41 words went into `LCD_WORDS`, then the text into `explore/pio/programs/hd44780.pio`, with a header for
the registers, the two kinds of host word, the power-on script, the busy result and the bus times. The LCD tests load
the file; `test_program_files` checks it against the frozen words; the list joins the round trip in `test_asm_text`.
Datasheet draft: seventeen protocols, the display's row, 143 tests, and under External hardware the CEC pull-up and
the warning that a 5 V display needs a level shifter. README names the listing.
**Measured:** 41 words, equal to the frozen list. A planted delay (20 -> 17, the zero-margin E cycle of R163's first
try) in the file fails `test_program_files` at word 37. **D1's full suite 143/143** in 599 s (`loop/ptest.sh`, 14 workers); `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. Model 7's steps are done in 3 work steps against a budget of 4.
**Lesson:** none.
**Inbox:** none open.
**Next:** R166: repeat the promotion rehearsal with the whole suite (R148's predates the CEC and display programs).

---

## R164 · 2026-12-22 20:45 · WORK · B9 model 7 (HD44780 controller), step 3: margins
**Hypothesis:** If every bus time is a delay, the pins show the numbers written in the program, each clear of its
limit, and a slow or dead display only changes how often the program polls.
**Did:** INBOX empty. Three tests in `explore/pio/test/test.py`: `test_lcd_bus_times` (RTL), `test_lcd_margins_model`,
`test_lcd_from_reset` (RTL). No program change after R163's commit, no bench change, no RTL change.
**Measured:** on the pins, the smallest of each over writes, polls and reads, in 60 MHz clocks (limit): E high 29 (27), E
cycle 63 (60), RS and RW setup 6 (4) and hold 33 (2), write data setup 42 (12) and hold 21 (1). So the tightest are the
cycle, 5 %, and E high, 7 %; the test asserts all seven numbers exactly. Read data delay 1 and 24 clocks: read right
(the datasheet's maximum is 22); 30: wrong, as it should be. A display 3 times slower: same session, more than 1.5
times the polls. A display busy for 182400 clocks with 100 polls allowed: two accesses answer 0xFFFF and write nothing,
the third, allowed more polls, works. From reset with no host data: E, RS and RW driven low, D4-D7 never driven, over
20000 clocks. All 5 LCD tests and `test_program_files` pass (6/6); `src/` 3/3; `git diff c09d6df -- explore/pio/src`
empty. Not run: the rest of D1's suite (R165 runs it).
**Result:** worked. The first try's zero margin on the E cycle was fixed before R163's commit.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R165, step 4: the listing `programs/hd44780.pio` against frozen words, the datasheet rows, the full suite.

---

## R163 · 2026-12-22 20:44 · WORK · B9 model 7 (HD44780 on a 4-bit bus), steps 1 and 2: paper count and the program: passed
**Hypothesis:** If the four data pins are the OUT window, RW and E are the two side-set pins and RS is a SET pin, every
bus phase is one instruction with a delay, and a controller that polls the busy flag itself fits in about 42 words.
**Paper count (L18, before the first run):** about 42 words. The windows overlap on purpose: SET covers all seven pins
(directions, RS), OUT only D4-D7, and side-set wins over SET on RW and E. Y counts the polls the host allows (and the
power-on waits, in steps of 64 clocks); JMP PIN reads the busy flag on D7. The bus runs at CLKDIV 1, so the
datasheet's nanoseconds are delays in clocks. The host gives bytes with RS and RW, and the power-on script.
**Did:** INBOX empty; CI: `test`, `docs` green so far this session, gds runs in progress. In
`explore/pio/test/test.py` only: `LCD_TEXT`, `lcd_run` (engine or RTL), `test_lcd_heldout_model`, `test_lcd_heldout`.
README row.
**Measured:** **41 words**, right on the first run, model first (L21). Session: power-on by instruction (3, 3, 3, 2 with
40 ms, 4.1 ms, 100 us, 37 us), function set, display on, clear, entry mode, "Hello" and "chip" on two lines, a custom
character, three characters and the address counter read back. Model and RTL: right contents, right bytes, no bus
violation; 139 status polls, all by the program. Bus times are the real 60 MHz ones; the display's internal
microseconds run 10 times faster. Four preloaded accesses drive the pins exactly as the reference engine, clock for
clock. Planted faults caught, 4 of 4: busy flag ignored, bus not released for a read, data changed as E falls, the
40 ms wait halved. **One change before this commit:** the first version's E cycle was exactly the limit, 60 clocks
(1000 ns), found by measuring the pins for R164; delays widened to 63 clocks (L7's new sentence, met again the same
day). `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the rest of D1's suite (no shared code changed).
**Result:** worked. By the split fixed in R162 it is **chip-handled: held-out D1 16 -> 17 (16 chip-handled + 1
host-assisted).** The first parallel bus: seven pins, four of them turned round in the middle of an access.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R164, step 3: margins (each bus time asserted on the pins, read delay, a slow display, one that never gets
ready, from reset).

---

## R162 · 2026-12-22 20:40 · REVIEW · B9: model 6 closed, model 7 (HD44780 on a parallel bus) written
**Hypothesis:** If the next model tests the one kind of pin use no held-out has had, a parallel data bus turned round
for reads, its result says something about D1's OUT window, pin directions and side-set together.
**Why a review now:** 162 is a multiple of 6.
**Did:** INBOX empty. CI: `test` and `docs` green on every push of this session (f6437ac to ea91b78); all their gds runs
are still in progress, none red. Read R156-R161. `bench/protocols/hd44780.py` with 4 self-tests, from the Hitachi
datasheet itself (its text extracted from the PDF). LESSONS: candidate C42 merged into L7 beside R142's case.
FUNDAMENTALS: 11b (arbitrate) has its measured result; item 1 names the parallel bus as untested. PROTOCOL: names
`loop/ptest.sh` for large suites (logged there). DIRECTIONS: model 7's split, steps, budget and exit, fixed before its
paper count.
**Decision: continue.** Model 6 is closed as passed: 3 work steps of 4, one program fault found and fixed in margins.
Six steps since the last review: held-out 15 -> 16, D1's suite 38 -> 9 minutes, no RTL change.
**Time against phases:** 9 days of Explore left. Model 7 fits; the promotion rehearsal of R148 predates the CEC program
and `ptest.sh`, so it should be repeated once before 2027-01-01.
**Measured:** `bench/selftest` **96/96** (92 + 4; `loop/ptest.sh`, 47 s); 9 of 9 mutations of the new model caught. `src/`
3/3; `git diff c09d6df -- explore/pio/src` empty. The held-out count stays 16.
**Result:** done.
**Lesson:** none new (C42 into L7).
**Inbox:** none open.
**Next:** R163, model 7 step 1: the paper count, and the program if the count leaves no open question.

---

## R161 · 2026-12-22 20:35 · WORK · B9 model 6 (HDMI CEC initiator), step 4: the listing and the datasheet
**Hypothesis:** If the 43 passing words are written out before the text moves to a file, the CEC tests can load the
shipped file itself and the listing cannot drift from the program that passed (as R154).
**Did:** INBOX empty; CI: `test`, `docs` green on the last pushes, gds running. The words were assembled from R160's
text into `CEC_WORDS`, then the text moved to `explore/pio/programs/cec_initiator.pio`, whose header gives the
registers, the host's words, the result words, the host's deadline and the clock tolerance. `CEC_TEXT` reads the file;
`test_program_files` checks it against the frozen words; the list joins the disassembler round trip in `test_asm_text`.
Datasheet draft: sixteen protocols, the CEC row, 138 tests. README names the listing.
**Measured:** 43 words, equal to the frozen list. A planted `set x, 239` in the file fails `test_program_files` at word
4. **D1's full suite 138/138** (539 s, `loop/ptest.sh`, 14 workers: 132 + 6 CEC tests); `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. Model 6's steps are done in 3 work steps against a budget of 4.
**Lesson:** none.
**Inbox:** none open.
**Next:** R162 review: C42, the next held-out model (candidate: a parallel bus, the HD44780 display on 4 data pins).

---

## R160 · 2026-12-22 20:24 · WORK · B9 model 6 (HDMI CEC initiator), step 3: margins, and one fault fixed
**Hypothesis:** If every time in the program is a whole number of 10 us ticks at the middle of its band, the program
tolerates a clock several per cent off, a late host and a rival that starts first, unchanged.
**Did:** INBOX empty; CI: `test`, `docs` green on the last pushes, gds running. Four tests in
`explore/pio/test/test.py`: `test_cec_races_model`, `test_cec_margins_model`, `test_cec_clock_skew_model`,
`test_cec_long_and_idle` (RTL). **One program change, no RTL change:** the wait after another sender's frame was 240
polls, 5 bit periods exactly, so a design clock 1 % fast started too early (the bus model: 4.96 bits, needs 5). R159's
cases run both sides on one clock and could not show it. Now 256 polls (`set x, 255`): 5.33 periods. Still 43 words.
**Measured (model unless said):** a rival that starts 300 us before to 150 us after the design's start bit, winning and
losing: every frame arrives whole, nothing flagged. ACK 0 and 350 us after the edge: clean. Design clock 4 % fast or
slow: a frame is clean; 5 %: flagged (the start bit's total). Arbitration lost in the 1st address bit, then sent
again: clean at 4 % either way (R159's value fails at 1 %). Decided in the 4th bit with both starting together: clean
at 1 %, flagged at 2 %, won or lost, because two senders that do not follow each other's edges drift apart by about
0.2 ms over the start bit and three bits. Host: one block word every 10 bits + 34 ticks is clean, + 37 is flagged, so
the host owes a word within about 0.34 ms of the end of a block (or keeps the FIFO ahead). RTL: a 16-block frame
acknowledged, no violations; `uio_oe` 0 for 20000 clocks with no host data. All 6 CEC tests pass on the final
program, the RTL cases of R159 included; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** the hypothesis was wrong in one place, and the skew test found it. The held-out pass stands on the changed
program (rule 6 allows a program change). Not run: the rest of D1's suite.
**Lesson:** candidate C42: a minimum time programmed at exactly its limit passes every test that runs both ends on one
clock; run each program once with the partner's clock 1 % off either way. (R142's hunt delay is near it: a margin
found only off the nominal rate.)
**Inbox:** none open.
**Next:** R161, step 4: the listing `programs/cec_initiator.pio`, checked against frozen words, and the datasheet rows.

---

## R159 · 2026-12-22 20:21 · WORK · B9 model 6 (HDMI CEC initiator), steps 1 and 2: paper count and the program: passed
**Hypothesis:** If the chip reads the line back at 1.05 ms on every 1 it sends and jumps out when it is 0, arbitration
costs a branch and not a counter, so an initiator with arbitration, ACK check and free-time wait fits well under 64
words with no RTL change.
**Paper count (L18, before the first run):** about 44 words. A tick of 10 us (CLKDIV 600) makes every CEC time a whole
number of ticks inside one or two delays (0.6 ms = 60, 1.05 = 105, 1.5 = 150, 2.4 = 240, 3.7 = 370). X holds the bit
just sent, and after the 9th bit EOM; Y counts bits, then holds the broadcast flag for the ACK. Free time: a 5-tick
poll; a busy line reloads 5 bit periods, which is the rule after another sender's frame. **What the host does:** the
frame's bytes, EOM, the broadcast flag, n = 3, 5 or 7, and whether to retry. **What was expected to be hard:** words of
a stopped frame are still queued (L29), so the program drops them itself up to the block with EOM (8 words).
**Did:** INBOX empty; CI: `test`, `docs` green on 00a3d1a, gds running. Both steps in one, because the count left 20
words of room and no open question. In `explore/pio/test/test.py` only: `CEC_TEXT`, `cec_run` (engine or RTL, with a
rival), seven cases in `CEC_CASES`, `test_cec_heldout_model`, `test_cec_heldout`. README row.
**Measured:** **43 words.** Model first (L21), right on the first run; then the RTL in scaled time (4 clocks per tick,
a bit is 960 clocks; at 60 MHz the real rate is CLKDIV 600, 144000 clocks a bit, on paper only). All seven cases give
the right result words and frame log with no violations on both: a frame; a refused block (stopped there), its retry
after 3 bit periods, the next frame after 7, a broadcast, a poll nobody answers; a refused broadcast; arbitration
won and lost, in the 1st and in the 4th address bit, the winner's frame whole each time and the loser sent again. For
the single frame the RTL's drive equals the reference engine's clock for clock. Planted faults caught, 3 of 3: no read
back, a refusal ignored, no new wait when the line is taken. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
Not run: the rest of D1's suite (132/132 in R158; no shared harness code changed).
**Result:** worked. By the split fixed in R156 (withdrawal, ACK check with stop, free-time wait all on the chip) it is
**chip-handled: held-out D1 15 -> 16 (15 chip-handled + 1 host-assisted).** The program checks every data bit it sends
as a 1, not only the 4 address bits, so a line held low later in the frame is also reported as lost.
**Lesson:** none new; arbitration needed no new primitive (read back, L27, plus JMP PIN), as FUNDAMENTALS 11b supposed.
**Inbox:** none open.
**Next:** R160, step 3: margins (a rival that starts first from its own count, ACK 0 and 350 us, the clock's
tolerance, a late host, 16 blocks, from reset).

---

## R158 · 2026-12-22 20:18 · WORK · B9 model 5 (ISO 7816-3 T=0 reader): a card that answers late
**Hypothesis:** If the card's answer starts while the program is between two RECVs (about 10 instructions in which it
does not look at the line), the start edge is taken late by at most those instructions, far inside the 0.2 etu a
sample may be off, so a late card is read correctly with no program change. (R142's idle fault was the warning.)
**Did:** INBOX empty; CI on f6437ac and 00a3d1a running. In `explore/pio/test/test.py` only: the model runner takes a
`probe`, `IsoT0Host` takes `etu` and `gap` (defaults unchanged), and `iso_lag_probe` measures the clocks from the
line's fall to the instruction that starts the character's timing. Tests `test_iso7816_reader_late_card_model` (at 48
card clocks per etu, `YB` 22 and `YS` 10, about 8 times faster) and `test_iso7816_reader_late_card` (RTL, real etu).
Docs: the README row and the datasheet's test count (132).
**Measured:** RECV timeout swept in steps of one card clock across the answer's start edge: the edge is taken after 15
clocks when the program is polling, and after 31, 47 ... 127 clocks inside the hole, never more; every step reads the
answer with no violations. 127 clocks is 0.021 etu at 372 clocks per etu (limit 0.2). An answer after 1000 etu, over
more than 100 chained RECVs, works. RTL at the real etu with the edge where the model takes it 127 clocks late: RX
words = model, READ answered, no violations. Negative: a host that leaves 1 etu between RECVs loses the answer when the
edge falls in that hole (2 of 2 cases) and works when it does not. Not tested: the full 9600 etu waiting time (1000
is the longest run). Full suite with `loop/ptest.sh`: **132/132** (517 s, 14 workers); `src/` 3/3 (R156, unchanged);
`git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: no fault, no program change. The open check from the R156 review is closed; model 5 is finished.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R159, model 6 (HDMI CEC) step 1: the paper count.

---

## R157 · 2026-12-22 20:01 · WORK · B9: the parallel suite runner proven on D1
**Hypothesis:** If every test runs in its own simulation, 14 at a time, D1's suite gives the same result as
`loop/test.sh` in about the time of its slowest test (R155's hypothesis, which had no result).
**Did:** INBOX empty; CI green on e79ed2d. Ran `loop/ptest.sh explore/pio/test 14` on the committed e79ed2d tree
(started before the R156 edits; the runner copies the tree). Then, in a throwaway copy, two planted faults: a wrong
operand in `iso7816_reader.pio` and a test that kills the simulator without writing a result. No file of the project
changed in this step except the loop's notes.
**Measured:** **130/130**, `tests_total` equal to the 130 decorated tests in the file; wall 609 s against R153's 2297 s
for the same tests in one simulation (3.8 times faster), while the bench self-tests ran beside it for 3 minutes. Slowest:
`test_iso7816_reader_commands` 508 s, which bounds the wall time. Planted faults: both reported as FAIL, the untouched
third test passed (1/3).
**Result:** worked. The full D1 suite now fits beside another step. `loop/test.sh` stays the gate for `src/`.
**Lesson:** none.
**Inbox:** none open.
**Next:** R158 the ISO reader with a card that answers late.

---

## R156 · 2026-12-22 19:56 · REVIEW · B9: model 5 closed, model 6 (HDMI CEC arbitration) written
**Hypothesis:** If the next model is chosen by an untested primitive (a sender that checks its own output and withdraws
inside the bit), the coming work steps can add information and not only another row.
**Why a review now:** 156 is a multiple of 6.
**Did:** INBOX empty. CI (curl): `test`, `docs`, `gds` green on e79ed2d; its gds metrics are not recorded (`gh` is
logged out; `src/` is unchanged). Read R150-R155. Applied `loop/drafts/R156-bench.patch` unchanged and removed the
drafts folder: `bench/protocols/cec.py` with 4 self-tests, and `SmartCard(answer_etu=)` with 1. The draft's sources were
a Linux driver and Wikipedia; two ST reference manuals (RM0041, RM0390, on a mirror) now confirm the bit timings, the
1.05 ms sample point, the arbitration window and the 3 / 5 / 7 bit free time. They disagree on where the free time
starts (start of the last bit, or its end), and the draft's note that the model takes "the looser reading" was wrong:
it lies between the two. Logged in `bench/CHANGELOG.md`; the model is unchanged. LESSONS: C40 merged into C39 (one
program, one cause), C41 moved into L22 as evidence; none promoted. FUNDAMENTALS: item 11 has the measured result, new
item 11b (arbitrate). DIRECTIONS: model 6's split, steps, budget and exit are fixed before its paper count.
**Decision: continue.** Model 5 is closed as passed, with one check open: a card that answers late, now possible to
test. It runs before model 6 starts.
**Time against phases:** 9 days of Explore left; one or two more models fit before Converge on 2027-01-01.
**Measured:** `bench/selftest` 92/92 with `loop/test.sh` (87 + 5; R155's note said 91 because the draft had 4 new tests
when it was counted). `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. The mutation checks of `cec.py` were run
in R155's session and not repeated (same file). The held-out count stays 15: a model scores nothing.
**Result:** done. D1's full suite is running through `loop/ptest.sh` on the e79ed2d tree; its result is R157's.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R157 the parallel runner's result against R153's 130/130; R158 the late card on D1; then model 6, step 1.

---

## R155 · 2026-12-22 13:30 · WORK · B9 model 5: datasheet; a parallel suite runner (not yet proven)
**Hypothesis:** If every test runs in its own simulation, 14 at a time, then D1's 38-minute suite takes about as long
as its slowest test (R152: 448 s) with the same results.
**Did:** INBOX empty; CI (curl): 84394c3 `test`, `docs`, `gds` green. Datasheet draft (`explore/pio/docs/info.md`):
fifteen protocols, the smart card reader in the examples and the table, a "One thread" row in Known limits (the
clock that must never pause, the host's 3-etu deadline), 130 tests in about 40 minutes. New `loop/ptest.sh` and
`loop/ptest.py`: one simulation per test in private copies under /tmp, the test list read from the source, a test
without a result counted as failed. `loop/test.sh` is unchanged and stays the reference and the gate.
**Measured:** `test_info_md_examples` and `test_program_files` 2/2; `src/` 3/3; `git diff c09d6df --
explore/pio/src` empty. The runner on `bench/selftest`: 91/91 in 63 s with 6 workers (87 committed tests + the 4 of
the R156 draft). **On explore/pio it has no result:** the PC slept repeatedly, the last simulation had not finished after
8.5 minutes of awake time, and it was not waited for. No claim is made for D1's suite; the last full run is R153's.
**Result:** docs done; the runner works on the bench, unproven on D1. The session overran its 2 hours by the clock
(00:02 to 13:30) because the PC slept about four times. The R156 review's bench additions were started at 01:31, inside
the limit, but not finished: they are a patch in `loop/drafts/`, not merged, and count for nothing yet.
Tool notes: `$(...)` and `$i` inside `wsl.exe -- bash -lc '...'` are mangled; send a script on stdin instead
(`wsl.exe -d Ubuntu -- bash -s < file`). Copies of the tree need `PWD` set for the Makefiles (ptest.py does it).
**Lesson:** none.
**Inbox:** none open.
**Next:** R156 review: apply `loop/drafts/R156-bench.patch` (model 6, HDMI CEC arbitration; a late-answering card),
close model 5, decide C39-C41, correct FUNDAMENTALS item 11. Then run `ptest.sh explore/pio/test 14` and compare it with 130/130.

---

## R154 · 2026-12-22 00:12 · WORK · B9 model 5 (ISO 7816-3 T=0 reader), step 5: the listing
**Hypothesis:** If the 59 passing words are written out before the text moves to a file, then the ISO tests can load
the shipped file itself and the listing cannot drift from the program that passed.
**Did:** INBOX empty; CI (curl): `test`, `docs` and `gds` green on 8cb2674, 32ba2e5 and 5c205c7. The words were dumped
from the string in `test.py` at 5c205c7 into `ISO_READER_WORDS`, then the text moved to
`explore/pio/programs/iso7816_reader.pio` (`ISO_READER_TEXT` reads it, as the CAN receiver does). The file's header
gains the host's obligations from R153 (stall points, 3 etu to answer, CLKDIV 7-30). `test_program_files` checks the
file with its defaults and with `YB=153` (R151's planted short etu) against the frozen list, the expected words
patched in the list and not assembled from the file; the list joins the disassembler round trip in `test_asm_text`.
D1's README names the listing.
**Measured:** 59 words, equal to the frozen list. A planted `set x, 11` for `set x, 10` in the file fails
`test_program_files` at word 29; restored. `test_asm_text`, `test_program_files`, `test_info_md_examples` and the 3
ISO model tests 6/6 (469 s); `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not run: the RTL ISO tests and
the rest of the suite (the words loaded are identical to R153's, 130/130).
**Result:** worked. Every held-out program has a listing again (22 files).
Tool note: to run several tests by name use `COCOTB_TESTCASE=a,b,c`; a `COCOTB_TEST_FILTER` with `|` or `$` is
mangled by make and its shell and matches nothing (`tests_total=0`).
**Lesson:** none.
**Inbox:** none open.
**Next:** R155 the datasheet draft (`explore/pio/docs/info.md`: fifteen protocols, the reader's row, concurrency and
the host deadline, stale test counts), and a parallel runner for the 38-minute suite; R156 review.

---

## R153 · 2026-12-21 21:54 · WORK · B9 model 5 (ISO 7816-3 T=0 reader), step 4: margins and the full suite
**Hypothesis:** If the reader's timing is all in instructions, then ATR delays at both ends of 400-40000, any
CLKDIV that keeps CLK in 1-5 MHz, and a host slower than every clock all work unchanged, and the only limit is the
host's latency at the two instructions that can stall (expected about the 3-etu IDLE after a SEND, 17856 clocks).
**Did:** INBOX empty; CI (curl): 8cb2674 and 32ba2e5 `test` and `docs` green, their gds runs still in progress. In
`explore/pio/test/test.py` only: `iso_stall_points` (every reachable PULL / PUSH / WAIT), the model runner takes a
`cfg` override and `host_period` (the host serves the FIFOs only every N clocks). New tests
`test_iso7816_reader_margins_model`, `test_iso7816_reader_atr_delay_40000` (RTL). Docs: the README row and C40 no
longer say the static check covers every path; they name the two stall points and the measured host latency.
Not done, by rule 5: a card that answers late. `SmartCard` has no answer-delay option (`TURN_ETU` is a module
constant); adding one is a bench change, so it is listed for the R156 review (an answer delay up to WWT, 9600 etu
by default; reason: the host claims to cover a slow card by chaining 8-etu RECVs, with an unmeasured gap of about
10 instructions between them). Patching the constant from the test was rejected: it changes what the score measures.
**Measured:** stall points = exactly the dispatch PULL and the receive PUSH. ATR delay 400 and 40000: ATR, no
violations (model; 40000 also on the RTL = model word for word). CLKDIV 7 (4.29 MHz) and 30 (1.0001 MHz): ATR, no
violations; CLKDIV 6 (5.0002 MHz) and 31 (0.968 MHz): ATR read but the card flags the clock (its check is live).
Host latency, session ATR + READ 1 byte: a host polling every 4000, 12000, 17000 and 18500 clocks is clean; every
24000 stops CLK at a starved PULL (card: CLK 0.071 and 0.060 MHz, duty). The guaranteed bound is the 3-etu IDLE
(17856 clocks, 0.30 ms at 60 MHz); 18500 passed only by its phase. **D1's full suite 130/130** (2297 s, 38 min:
124 + 6 ISO tests); `src/` 3/3 (R152, `src/` unchanged); `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: margins as predicted, and the host bound is now a number (about 0.3 ms per answer).
Tool note: `$t` in a `for` loop inside `wsl.exe -- bash -lc '...'` reached WSL empty (seen twice this session: an
empty `COCOTB_TEST_FILTER` ran the whole suite under a 15-minute timeout). Use no shell variables in those strings.
**Lesson:** none new; C39 now has a measured host deadline (3 etu), C40 its correction (stall points listed).
**Inbox:** none open.
**Next:** R154 (model 5, step 5): the listing `programs/iso7816_reader.pio`; freeze the 59 passing words as a hex
list in `test.py` and check the file against that list in `test_program_files` (reading the file in both places
would check nothing). Then R155 README/datasheet rows, R156 review (bench: a late card; FUNDAMENTALS item 11).

---

## R152 · 2026-12-21 20:55 · WORK · B9 model 5 (ISO 7816-3 T=0 reader), step 3: SEND and commands: passed
**Hypothesis:** If SEND takes 11 pin directions from the host word (the 11th releases the line at 10 etu) and reads
the line at 11 etu, it fits the 15 free words, and a host that keeps (needed + 1) RECVs issued and waits for each
SEND's result runs whole T=0 commands with both error directions, with no card violations and no RTL change.
**Did:** INBOX empty; CI on 8cb2674: `test`, `docs` green, gds running. In `explore/pio/test/test.py` only: SEND
added in the dispatch's fall-through slot (code 3), 10 words: `set x, 10`, then per level `out pindirs, 1` and a
4 + 4 x 185 = 744-instruction wait, then `in pins, 1` at 11 etu and a jump into the receive exit (push): 0x80000000
taken, 0 the card's error signal. Program 49 -> 59 words, the static alternation check still empty. Runners take a
host object (`IsoListHost` keeps R151's fixed list; `IsoT0Host` runs `iso_t0_session`, a generator of act / recv /
send operations: ATR length from T0, the procedure byte, data either way, SW1 SW2). Host rules: RECV words kept at
(still needed + 1), so a repeated character is always listened for and the dispatch never starves; a spare RECV
serves the next receive phase or times out (8 etu), which is also the 12-etu turnaround before the reader sends;
each SEND is followed by IDLE 3 etu and the next SEND waits for its result (refused: sent again). New tests
`test_iso7816_reader_commands_model`, `test_iso7816_reader_commands`. R151's tests: the length assert 49 -> 59
(the same program, grown), and its YB 153 mutant now also fails on "no end" (before, the run stopped silently at
its clock limit and the decode judged it; same outcome, now explicit).
**Measured:** model: the session (ATR, READ BINARY 4, UPDATE BINARY 2, READ 3 across the update, unknown INS ->
6D 00) logs exactly, no violations, no error signals; with the card sending T0 and a READ data byte with bad
parity, refusing the reader's 7th character, and the host sending P1 with bad parity: (host signalled, card
repeats, card signalled, host repeats) = (2, 2, 2, 2), log exact. RTL: the same log, RX words = model word for
word, no violations; error run with the same counts. All 4 ISO tests pass (731 s; the RTL session test 448 s).
`src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. **Held-out D1 14 -> 15 (14 chip-handled + 1
host-assisted).** 59 of 64 words.
**Result:** worked, first run for both new tests: the first held-out protocol that needs concurrency (a clock that
never pauses while the line is timed in its units) passes on the frozen ISA. The cost of concurrency was paid in
the program (no delays, no WAIT, every path alternating) and in the host's obligations (keep the FIFO ahead; answer
within 3 etu), not in hardware. R145's paper estimate (about 60 words) was right: 59.
**Lesson:** C39 gains its first run (the reader works with the host keeping the FIFO ahead, no stalls). Candidate
C41: when a protocol's repetition depends on data the chip has already consumed, let the host hold the data and the
chip make the decision (NACK word), and pace the host by one outstanding character; that keeps the chip's program
small (SEND 10 words) at the cost of one host round trip per character inside 3 etu.
**Inbox:** none open.
**Next:** R153 (model 5, step 4): margins (an ATR delay of 400 and 40000, a card answering late, CLK checks from
reset, L25) and D1's full suite (about 30 minutes now with the ISO tests); R154 the listing `programs/iso7816_reader.pio`.

---

## R151 · 2026-12-21 20:32 · WORK · B9 model 5 (ISO 7816-3 T=0 reader), step 2: activation and ATR on D1
**Hypothesis:** If CLK is a side-set bit that every instruction flips (CLKDIV 8, no delays, no WAIT) and parity is
held in the program counter, the reader activates the bench card and reads its ATR chip-handled in about 50 words,
with zero card violations and the RTL equal to the model word for word, because every other timing is counted in
those same instructions (744 a bit).
**Did:** INBOX empty. CI on d847e68 green (gds, test, docs; read with curl: `gh` is still logged out). In
`explore/pio/test/test.py` (no RTL, bench or program-file change): the reader as program text `ISO_READER_TEXT`
(49 words; moves to `programs/` in the listing step), pins I/O 0 (open drain), CLK 1 (side-set), RST 2 (SET). Host
words `[1:0]` command, `[17:2]` n: IDLE (n + 1 card clocks), ACT (RST low, then IDLE, then RST high), RECV (one
character, or the timeout word 0xFFFF0000 after n + 1 idle card clocks), 3 reserved for SEND. Receive: a 2-word
poll (`jmp pin` / `jmp x--`, one poll per card clock, the timeout free in X), then 10 samples (start, 8 data,
parity) in two copies of a 12-word bit block (E: even 1s so far, O: odd); a 1 jumps across. One etu = 3 + 4 x 185
+ 1 = 744 instructions; the start-to-middle wait reuses E's loop (8 + 4 x 91 = 372). Ending in O at 10.5 etu pulls
I/O low, sets X 0 and runs 1 etu through E's loop, whose exit releases and pushes. The host drops a word whose
parity is wrong; the card repeats. Helpers: `iso_alternation_errors` (static: every reachable instruction has delay
0 and the opposite side of each successor), `iso_model_run` (the reference engine stepped on the design clock
against the cocotb card), `iso_rtl_run` (host over SPI: a TX word only when the status shows room). Tests:
`test_iso7816_reader_model`, `test_iso7816_reader_heldout`.
**Measured:** both new tests pass first time except one harness slip (the YB 153 mutant's malformed word raised in
the decoder; now counted as a failure). Model: ATR 3B 02 14 50 at ATR delay 1000, no violations (CLK 3.75 MHz,
50 % duty, RST low >= 400); T0 sent once with bad parity: signalled, `card.repeats` 1, ATR right; bit time 1/6
short (YB 153): ATR not read. RTL: words = model in both cases, no violations, `uio_oe` only {0, 6, 7} (0 from
reset). Times: model 99 s, RTL test 72 s. `test_program_files`, `test_asm_text` pass; `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty. 49 of 64 words used: 15 left for SEND (the paper count said about 14).
**Result:** worked for this step: activation and the ATR, both parity outcomes, chip-handled, no RTL change. Not
yet a held-out pass: the reader must also send (headers, data) and take the card's error signal (R152).
**Lesson:** candidate C40: a clock that must never pause can be checked statically: a 2-colouring of the program's
control-flow graph (every edge flips the side bit, no delays, no WAIT) proves it for every path, which no
simulation run does; here it caught nothing because each block was written to it, but it costs one function.
**Inbox:** none open.
**Next:** R152 (model 5, step 3): SEND in the 15 free words (out pindirs per etu from the host word, release at 10
etu, `jmp pin` at 11 etu, push an ACK/NACK word); a READ and an UPDATE command and both error directions, model
first; then the held-out count if it passes.

---

## R150 · 2026-12-21 17:28 · REVIEW · B9: model 5 continues; the program step made to fit one session
**Hypothesis:** If this review keeps model 5 (only its paper count is done) and shrinks the program step's
verification to the new tests plus the program-file check, the program finally runs in one session's first hour
instead of being put off a fourth time.
**Why a review now:** 150 is a multiple of 6.
**Did:** INBOX empty. CI: R149's rebuild (9d4750c) is green in every job: gds run 50797607694 (gds, gl_test,
precheck, viewer), `test`, `docs`; so `main` is green and the 8000566 failure was transient, as inferred. Metrics not
recorded: `loop/ci_metrics.py` downloads artifacts with `gh` (logged out); `src/` is unchanged since its last
recorded build. Read R145-R149. FUNDAMENTALS item 11 gains R145's paper result (stalling instructions forbidden on
the main path, the host keeps the FIFO ahead; about 60 of 64 words), marked paper only. LESSONS: C39 (written in
R145's journal, not yet in the file) added as a candidate; L23 gains R149's case, flagged as inferred. DIRECTIONS
B9: the decision and steps R151-R156. Housekeeping: R149's header says 16:15; it was committed at about 16:11.
**Decision: continue.** Model 5 has used 1 work step of 4 (R145); R146-R148 went to the spare list because the
program plus D1's 20-minute suite did not fit before the 1 h 45 min mark. From now on the program step runs the new
ISO tests and `test_program_files` (`TESTCASE=`) plus `src/` 3/3, and the full suite moves to the margins step.
No new model: model 5 is open. Exit as B8: not passed in R151-R152 means written up as tried.
**Time against phases:** 10 days of Explore left (to 12-31), about 6 steps per model, so model 5 and perhaps one
more model before Converge; promotion is rehearsed (`promote_ok=1`, R148).
**Measured:** nothing new on the chip. `src/` 3/3 (R149); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done.
**Lesson:** C39 added as a candidate (paper, one protocol); none promoted.
**Inbox:** none open.
**Next:** R151 (model 5, step 2): activation and ATR on D1, model first (L21): side-set CLK at CLKDIV 8, RST by SET
pins, start-bit poll, the two parity copies, against `SmartCard(clk_hz=...)` with no violations, then the RTL.

---

## R149 · 2026-12-21 16:15 · FIX · CI: gds red on main (8000566), most likely infrastructure
**Hypothesis:** If gds run 50790235722 (R148's commit 8000566) failed in the infrastructure, then `src/` still passes
locally and a push with `src/` unchanged rebuilds `main` green, because R148 changed only `loop/` files and the gds
runs of the commits before it (17d8d35, fbf5469, e9e217e, same `src/`) passed.
**Did:** INBOX empty. CI through curl: `test` and `docs` green for 8000566; `gds` red. The jobs API shows the gds job
stopping in "Build GDS" 2 min 7 s after it started (11:26 to 11:28 UTC), viewer, precheck and gl_test skipped; the two
annotations only say "exit code 1". The log itself needs `gh` (logged out; the logs endpoint answers 403 without a
token), so `loop/ci_failure.py` could not classify it. The shape (2 minutes into Build GDS, before any synthesis
could finish, unchanged `src/`) is the one R044 read in full: an IHP PDK download timeout. This push is the rebuild.
No RTL, test or bench change.
**Measured:** `src/` tests 3/3 locally (this step). `git diff 17d8d35 8000566 -- src test info.yaml` empty.
**Result:** partial: the cause is inferred, not read. Green is confirmed by this push's gds run, which a later step
reads; if it fails the same way, the log has to be read (needs `gh`).
**Lesson:** none new (L23's shape again; a fifth case, unconfirmed without the log).
**Inbox:** none open.
**Next:** read this push's gds run. If green: R150 review (150 is a multiple of 6), then model 5 step 2 (activation
and ATR on D1). If red again: write it under "Needs you" (the log is unreadable without `gh`).

---

## R148 · 2026-12-21 15:04 · WORK · B9 list (b): promotion rehearsal with the whole suite
**Hypothesis:** If `tools/promote.sh --full` builds the tree D1's promotion produces and runs D1's whole suite there
(not only the GL subset of R131), it passes 124/124 with D0's 3 tests in `explore/d0`, so promotion on 2027-01-01
is a copy, not a debugging session.
**Did:** INBOX empty. `bash tools/promote.sh /tmp/jsasic-promoted --full` in WSL (the tree outside the repo); no
repo change but this journal, STATUS, DIRECTIONS and SCORE.
**Measured:** promoted test/ 124/124 (20 min, including R142's HDLC idle and 256-octet tests and the `hdlc_rx.pio`
listing read through `../programs`); explore/d0 3/3; promoted src/ 12524 cells, 2207 flip-flops; `promote_ok=1`.
**Result:** worked: the promoted tree passes the whole suite, not just the GL subset.
**Lesson:** none.
**Inbox:** none open.
**Next:** R149 (model 5, step 2): the activation and ATR receive part on D1, model first (L21): side-set CLK at
CLKDIV 8, RST via SET pins, start-bit poll, the two parity copies, against `SmartCard` with `clk_hz` set (no
violations), then the RTL. R150 review (it may take model 5's next steps as they stand).

---

## R147 · 2026-12-21 15:01 · WORK · B9 list (c): every held-out row in D1's README names its listing
**Hypothesis:** If each held-out row of D1's README "Programs" table names its `.pio` file, a reader goes from a
claim to the exact program in one step (clarity), with no score change.
**Did:** INBOX empty. `explore/pio/README.md`: 15 rows gain "Listing `programs/<file>`" (SENT, Modbus, I2S, MDIO, CAN
TX, DMX512, JTAG, SWD, WS2812, Manchester TX, TX host-encoded and RX, PS/2, NEC, 1-Wire); the HDLC and CAN receiver
rows already named theirs. The file for each row is the one `test_program_files` already checks against that row's
builder; a script refused any row that already named a file or any file that does not exist. Docs only.
**Measured:** all 15 held-out rows, the host-encoded Manchester variant and the full CAN receiver point at a
listing (corrected the same session: first written as "17 of 17"). `src/` 3/3 (R144, unchanged
since); no code change.
**Result:** worked.
**Lesson:** none.
**Inbox:** none open.
**Next:** R148 (model 5, step 2): the activation and ATR receive part on D1, model first (L21), side-set CLK at
CLKDIV 8, against `SmartCard` with `clk_hz` set; then the RTL. R149 commands and both error directions; R150 review.

---

## R146 · 2026-12-21 14:47 · WORK · B9 list (d): the parked D2 still passes
**Hypothesis:** If explore/pru's suite is run unchanged, it passes 64/64 as when D2 was parked, because nothing it
uses (its RTL, its tests, `bench/protocols`) changed in a way that breaks it; R144 added a bench model but changed no
existing one.
**Did:** INBOX empty (rechecked). Chosen over model 5's step 2 because the program on D1 plus the full explore/pio
suite (20 min) could not be finished, tested and committed before this session's 1 h 45 min mark; list (d) is B9's
spare step that fits. `bash loop/test.sh explore/pru/test`, no code change.
**Measured:** explore/pru 64/64 in 10 min. No RTL, test or bench change in this step.
**Result:** worked: D2 parked and green.
**Lesson:** none.
**Inbox:** none open.
**Next:** R147 (model 5, step 2): the activation and ATR receive part on D1, model first (L21): side-set CLK at
CLKDIV 8, RST via SET pins, start-bit poll, the two parity copies, against `SmartCard` with `clk_hz` set (no
violations), then the RTL. Then R148-R149 commands, margins, the listing; R150 review.

---

## R145 · 2026-12-21 14:52 · WORK · B9 model 5 (ISO 7816-3 T=0 reader), step 1: paper count
**Hypothesis:** If CLK is made by side-set on every instruction (one instruction per half period, CLKDIV 8: 3.75
MHz at 60 MHz) and every other job is timed in those instructions, a T=0 reader fits D1's 64 words chip-handled with
zero RTL change; the cost of concurrency shows up as constraints on the program, not as missing hardware.
**Did:** INBOX empty (rechecked); CI: R143 `test`/`docs` green, R144's queued. Paper only, from D1's README (ISA
table, side-set and stall rules) and the R144 model. No code, RTL or bench change.
- *What keeps CLK running:* side-set changes only at instruction boundaries and holds while an instruction waits.
  So (1) every instruction on the main path alternates `side 1` / `side 0`; loops have an even number of words, and
  every jump target has the opposite side of the jump (both the taken and the fall-through path), which may cost a
  `nop` here and there; a delay must be matched in the other half (duty 40-60 %, each period 12-60 clocks at 60
  MHz). (2) **No `WAIT` at all, and no `PULL` or `PUSH` that can stall**: any stall stops CLK, and the card (no
  clock-stop indicator in its ATR) counts it as a violation. Start bits are found by a `jmp pin` poll in a 2-word
  loop (one poll per card clock: 1/372 etu of jitter, inside +-0.2 etu).
- *Counting an etu:* 372 card clocks = 744 instructions; SET loads only 0-255, so a bit time is two loops of 186
  card clocks (Y = 185 each, 2 words a loop), and the sample point (bit n at n + 0.5 etu, +-0.2 allowed) falls at
  the boundary between them.
- *The host handshake (the real cost of one engine):* D1 cannot test whether the TX FIFO holds a word without
  `PULL`, which stalls on empty. So the program may `PULL` only where the host is sure to have written: the host
  keeps the FIFO ahead with script words, each one of: activate (RST low 500 card clocks, then high), idle for N
  card clocks (from the word, up to 65535: 17 ms at 3.75 MHz), send one character (10 levels as pin-direction bits,
  parity computed by the host, plus a "more follow" bit), or receive characters until a silence of G etu (a timeout
  on X, which is free while polling). After a receive the host must queue the next word within the idle it
  scripted; a late host stops CLK. That is L26's rule with a deadline added: the host port bounds *latency* here,
  not only throughput.
- *Parity and the error signal on the chip:* receiving, parity is kept in the program counter (two copies of the
  bit loop, odd and even, as NRZI's level was in R140); at the parity bit the wrong copy drives I/O low (SET pindirs)
  at 10.5 etu for 1 etu. Sending, `jmp pin` at 11 etu reads the card's error signal and pushes a NACK word; the host
  sends the character again (it has it), at least 2 etu later: the decision is on the chip, the data from the host.
- *Count:* dispatch on the script word 5, activate 5, idle 3, send one character 14 (out pindirs, two half-etu
  loops, bit counter, release, the 11-etu check, NACK push), receive 28 (start poll with silence timeout 4, two
  parity copies of the bit loop about 7 each, the parity-bit check 4, error signal 4, push), alignment `nop`s about
  5: **about 60 words of 64.** Tight: if the alternation costs more `nop`s than estimated, the first thing to move to
  the host is the silence timeout (receive exactly the k characters the host scripts, since T=0's lengths follow from
  the header and the procedure byte).
- *An RTL alternative, not proposed now:* a JMP condition "TX FIFO not empty" (cond 6 or 7 are free, as for
  Wiegand's second pin) would let the program idle without host idle words. Listed for Converge, beside cond 6.
**Measured:** nothing on the chip (paper step); `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked on paper: chip-handled in about 60 of 64 words, with a host that keeps the FIFO ahead; the open
risk is the side-set alternation's `nop`s.
**Lesson:** candidate C39: on a single engine that must keep a pin moving, every instruction that can stall (WAIT,
PULL on empty, PUSH on full) becomes a forbidden instruction, so host handshakes must be pipelined (the host keeps
the FIFO ahead) and the host port bounds latency as well as throughput.
**Inbox:** none open.
**Next:** R146 (model 5, step 2): the activation and ATR receive part on D1, model first (L21): side-set CLK at
CLKDIV 8, RST via SET pins, start-bit poll, the two parity copies, against `SmartCard` with `clk_hz` set (no
violations), then the RTL.

---

## R144 · 2026-12-21 14:12 · REVIEW · B9: model 4 (HDLC) closed; model 5 (ISO 7816-3 T=0 reader) written
**Hypothesis:** If this review closes HDLC on its measurements and picks model 5 by a full tally of FUNDAMENTALS'
primitives (passed, known limit, untested), the next work steps test the one primitive no held-out has needed yet
instead of a combination of passed ones.
**Why a review now:** 144 is a multiple of 6.
**Did:** INBOX empty; CI through curl: `test` and `docs` green for 5381195 (R142) and 50f1448 (R143). Read
R139-R143. Advisor consulted: CI first; DALI must pass the test that rejected DCC (it does not: Manchester plus a
silence timer); update FUNDAMENTALS' stale lines; check C38 against L7; fix one overclaim in R143's datasheet row;
say that the HDLC program changed after its pass. Tally: every primitive is passed or a known limit (two lines,
division, XOR) except concurrency (item 11). **Model 5: ISO 7816-3 T=0, the design as the reader**: the card counts
the CLK the reader supplies, so CLK must run without a pause while the program times I/O in its units, and parity
errors are answered inside the character. A research subagent fetched ETSI TS 102 221 V17.1.0, Microchip AN1370, ST
AN2598 and RM0090, NXP AN13950 and the TDA8024 datasheet (ISO 7816-3 is sold; EMV Book 1 sits behind a terms page).
New `bench/protocols/iso7816.py` (`SmartCard`, `Reader`, `parity`, `char_bits`), 5 self-tests (with cocotb
timeouts), CHANGELOG entry with sections and URLs, bench README row. Two numbers I had first written from memory
were not in any fetched document: a 16-etu minimum at a change of direction and a limit of 3 repetitions. The
reader is now held to the sourced 12 etu; 16 etu (when the models answer) and 3 repetitions stay as stated model
choices. FUNDAMENTALS: items 9, 10, 11, the open question on stuffing and the NRZI paragraph updated from belief to
R140-R142 evidence; model 5 named. LESSONS: C38 merged into L7 (with R140-R141's hidden delay: two cases, one shape);
C37 written as a candidate. DIRECTIONS: the decision and model 5's steps. Datasheet draft: the host-port row said 32
bits per word is never port-bound; corrected to L26 (port-bound below 8 clocks per bit, I2S measured 10).
**HDLC closed:** passed R140 (39 words, chip-handled); R141-R142 changed the program with no RTL change (`d` 10 -> 12,
`dh` 13 -> 14, the second a fault fix), the full suite re-passed on the shipped program (124/124). 4 work steps
against a budget of 4.
**Measured:** bench self-tests 82/82 -> 87/87 (ISO tests 63 s: the 372-etu run is most of it). Mutations (restored
after): odd parity, MSB first, error signal at 9.5 etu, no repetition, 11-etu characters, the direction check
removed: each fails 1-5 tests (two first hung the simulation; with the timeouts they fail in 12 s). `src/` 3/3;
explore/pio 124/124 (R142); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done. HDLC closed; model 5 written, sourced and self-tested.
**Lesson:** C38 merged into L7; C37 kept a candidate (one program). None promoted.
**Inbox:** none open.
**Next:** R145 (model 5, paper count, L18): how D1 makes CLK (side-set on every instruction: then every WAIT and
every delay stops the card's time, so all timing becomes counted loops), parity in the program counter, the error
signal and the repetition, words against 64.

---

## R143 · 2026-12-21 14:10 · WORK · B9 list (a): the datasheet draft's limits section
**Hypothesis:** If D1's datasheet draft (`explore/pio/docs/info.md`, which becomes `docs/info.md` at promotion) gets
a "Known limits" section built only from measured cases (one pin-branch source, no division, no XOR, two counters,
the host port), a judge can see where the programmable design stops and why, which raises the clarity item without
changing any score above it.
**Did:** INBOX empty (rechecked); CI through curl: `test` and `docs` green for 7274c27, gds runs in progress, R142's
runs not listed yet. `explore/pio/docs/info.md`: new "Known limits" table, five rows, each with what it rules out and
the program that met it: one pin-branch source (Wiegand out of reach; the 18-word panel on the model with a
second-pin JMP condition, R128, said plainly to be model-only and not counted; the 2-line sampler not counted
either), no division (SENT host-assisted, 12 words; fixed thresholds stay on the chip), no XOR (CRCs on the host;
the CAN receiver ACKs before a CRC check; NRZI by the program counter), two counters and 64 words (CAN unrolled to
64 of 64; HDLC pushes run lengths, 39), the host port (256 clocks per word at best, about 408 with the bench host
polling; HDLC's one word per 0 bit at 640 clocks per bit, R142). Two stale facts fixed in the same file: the
program listing paragraph now names the HDLC receiver, and the suite is 124 tests, about 20 minutes (was 106, 17).
**Measured:** docs only. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty; explore/pio unchanged since R142
(124/124).
**Result:** worked: every limit in the draft points at a measured case.
**Lesson:** none.
**Inbox:** none open.
**Next:** R144 review (144 is a multiple of 6): close model 4 (HDLC) on its measurements, decide C38 and C37, choose
model 5 by its primitive; then B9 list (b)-(d).

---

## R142 · 2026-12-21 13:42 · WORK · B9 model 4 (HDLC on NRZI), step 4: idle, a long frame, the listing
**Hypothesis:** If the line goes idle (15+ 1s, RFC 1662 5.4) between frames, the receiver sends one abort word per
idle stretch, which the host ignores, and loses no frame across R141's rate range; a 256-octet frame ending in zero
octets (one RX word per bit, the host's heaviest load: a word per 640 clocks against about 408 to read one, L26)
equals the model; and `hdlc_rx.pio` assembles to the builder's words.
**Did:** Session start 13:38; INBOX empty; CI through curl (`gh` still logged out): `test` and `docs` green for
7274c27 and 8be41bd, gds runs in progress. `programs/hdlc_rx.pio` (39 words, defines `N`, `D`, `DH`) and three
`PROGRAM_FILE_CASES` rows (defaults, `-D D=1`, `-D DH=13`; `-D N=10` too). Tests: `hdlc_idle_bits` (frame groups
with `idle` 1s and `open_flags` flags after each), `test_hdlc_idle_between_frames_model`,
`test_hdlc_idle_between_frames` (RTL; bench `HdlcReceiver` watches the same line), `test_hdlc_256_octet_frame`.
`hdlc_line` and `hdlc_rx_run` take NRZI `levels` (the bench's `send_levels`; no bench change). README, DIRECTIONS.
**Found on the way:** my first idle test asserted one abort word per idle stretch at every rate and failed at 7 1s,
7 % fast (the seven 1s read as six and a flag: harmless outside a frame). Measuring every case then showed a real
fault: at 6 % slow the abort count rose (5-6) while frames still decoded, because the bench opens each group with
two flags; with **one** opening flag after idle (legal: RFC 1662 needs one) a 6 % slow sender lost frames (decoded
2 or 1 of 4). The cause is the hunt path's delay from the first edge to the bit center (`dh`), used only after an
abort or idle, so R141's sweep (no idle) never reached it. Sweep of `dh` 8-22, idle 7/15/16/40, one opening flag:
13: -7..+5 %; **14 and 15: -7..+6** (same at 0.2 % steps); 16+: the fast side shrinks. `dh` 13 -> 14 (the smaller
change). Program word 2 and 5 change (delay field only); still 39 words.
**Measured:** model: idle 15/16/40 with one or two opening flags at -7, -3, 0, +3, +6 %: four frames "ok", one
abort word per idle stretch (3); idle 7 from -7 to +6 %: "ok"; `dh` 13 planted: "ok" at +5 %, frames lost at +6 %.
RTL: idle 15 (exact) and 40 (sender 3 % slow) with one opening flag = model word for word, all "ok", bench
`HdlcReceiver` reports the same four frames. 256-octet frame (258 with FCS, 56 zero octets) then a short one: 1310 RX
words = model, both "ok" (24 s). Listing = builder for 4 parameter sets. Full explore/pio 124/124 (20 min), `src/`
3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked, and it fixed a fault: HDLC's receiver now takes -7..+6 % after an idle line as well as inside
frames; the host keeps up with one word per bit at 640 clocks per bit.
**Lesson:** candidate C38: a path run once per frame (here the hunt after idle) needs its own margin sweep with the
least the standard allows (one opening flag); bench defaults that are generous (two flags) give it a second chance
and hide its timing error. Related to L21 (the model sweep found it at once).
**Inbox:** none open.
**Next:** R143 (B9 list (a)): the datasheet draft's limits section (one pin-branch source, no division, no XOR, with
the R127-R128 numbers). R144 review (model 4 closed; model 5 chosen).

---

## R141 · 2026-12-21 13:16 · WORK · B9 model 4 (HDLC on NRZI), step 3: margins
**Hypothesis:** If the sender's rate is swept on the model, the receiver takes about +-6 %, because the bit clock is
re-timed on every edge and at most 7 bit times pass without one (R139's estimate); a wrong re-timing delay (planted
in R140, invisible at the exact rate) must narrow it; and on the RTL 3 % off gives the model's words, with no pin
driven from reset (L25).
**Did:** INBOX empty (rechecked). Model sweeps (scratch, then tests): `d` (re-timing delay) 7-12 against senders
-12..+12 %. `hdlc_rx_program` default `d` 10 -> 12. `hdlc_rx_run(oe_log=...)`. Tests `test_hdlc_rate_margin_model`
and `test_hdlc_rate_3pct_from_reset`. README row. No RTL or bench change. A harness bug on the way: a fractional
clock count after the sender (`ClockCycles` needs an int) failed the new RTL test before it ran; fixed.
**Measured:** model, four frames: d 10: -8..+5 %; d 9: -8..+5; d 11: -7..+5; **d 12: -7..+6** (chosen: centred,
same width); d 1: -12..+1. So the range is about 14 % wide whatever the delay, which only centres it: close to the
paper's +-6 %. The test asserts -7..+6 pass with 1 and 3 flags between frames and around an abort, -8 and +7 fail,
and d 1 fails at +2 %. RTL: 3 % fast and slow equal the model, all "ok", `uio_oe` only 0 (14 s). HDLC tests 4/4.
Full explore/pio run 121/121 (19 min). `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: the receiver takes senders 7 % fast to 6 % slow on the model and 3 % either way on the RTL.
**Lesson:** none new (L21: the delay error that the exact-rate test could not see showed up at once in a sweep).
**Inbox:** none open.
**Next:** R142 (B9 model 4, step 4): a long frame (256 octets, the host keeps up: L26), idle mark of 15+ 1s between
frames (RFC 1662 5.4), then `hdlc_rx.pio` checked word for word against the builder. R144 review.

---

## R140 · 2026-12-21 12:53 · WORK · B9 model 4 (HDLC on NRZI), step 2: the program on D1
**Hypothesis:** If R139's layout is written as a program (bit windows per line level, JMP PIN polls every 2 ticks
at 32 ticks a bit, a run counter in X, a run word per 0 and flag and abort words), it fits in about 34-40 words and,
run on the model first (L21), decodes the bench frames as `HdlcReceiver` reports them; then the RTL equals the model
word for word against the bench `HdlcSender`.
**Did:** INBOX empty (rechecked). `explore/pio/test/test.py`: `hdlc_rx_program(n, d, dh)` (39 words), `hdlc_line`
(the line as `HdlcSender` drives it), `hdlc_rx_model`, `hdlc_host_decode` (run words to bits, a flag word ends a
frame and drops its leading 0, statuses as `HdlcReceiver`), `hdlc_rx_run`, `test_hdlc_model`, `test_hdlc_heldout`;
`hdlc_rx` in `asm_builder_programs`. README row, datasheet (fourteen protocols, table row). No RTL or bench change.
Two layout choices made on the way: the edge path is written once per level (the new level is known, so no pin
dispatch and the same 11-tick delay from both windows), and the flag shares the 0's code (the word is X either way:
0xFFFF after a sixth 1).
**Measured:** 39 words (paper: about 34; the 5 more are the duplicated edge path and the per-level hunt). Model at
640 clocks per bit (CLKDIV 20): four frames "ok" with 1 or 3 flags between; bad FCS, abort, 3 extra bits, a 3-octet
frame reported "fcs", "abort", "align", "short". RTL: words equal to the model's for the four frames; an aborted
frame "abort" and the next "ok" (10 s). Planted faults: poll count 10 (window too short) fails the model test;
re-timing delay 1 instead of 10 still passes at the exact rate (expected: the rate is exact, so no drift; R141's
rate sweep must catch it); restored. Full explore/pio run 119/119 (19 min). `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: HDLC on an NRZI line is D1's 14th held-out protocol, chip-handled (13 chip-handled + 1
host-assisted).
**Lesson:** C37 (R139) held in code: pushing the run length the destuffer already counts removed the need for a
packing counter. Still one case.
**Inbox:** none open.
**Next:** R141 (B9 model 4, step 3): margins: sender rate sweep on the model (expect about +-6 %) with the re-timing
delay planted wrong as a check, +-3 % on the RTL, from reset `uio_oe` 0 (L25), a long frame (the host keeps up, L26),
idle mark of 15+ 1s between frames.

---

## R139 · 2026-12-21 12:56 · WORK · B9 model 4 (HDLC on NRZI), step 1: paper count
**Hypothesis:** If NRZI is decoded by the program counter (one bit window per line level, the level known from where
the program is) and the stuff/flag/abort decisions come from one run counter, an HDLC receiver fits D1 in about 30-40
words, chip-handled under R054, with zero RTL change.
**Did:** INBOX empty (rechecked). Paper only, no code. Counters first (L18): the obvious layout needs three (the
bit window's poll timer, the run of 1s, the bit count for octets), and D1 has two, as CAN did (R089). Unrolling the
run of 1s into the program (k ones seen, k = 0..6, per level) frees X for the bit count but costs about 100 words.
**Layout chosen: push run lengths, not bits.** Y times each bit window (center to center, a `jmp pin` poll every 2
ticks); X counts the run of 1s from 5 down. No edge in a window is a 1: `jmp x--` back to the same level's window
(nothing pushed). An edge is a 0: delay to the new bit's center, `in x, 16` and `push` (the word says how many 1s came
before this 0: X = 1..5 is 5 - X ones then a 0; X = 0 is five 1s and a stuffed 0, dropped), `set x, 5`, and `jmp pin`
picks the window for the new level. When `jmp x--` falls through (a sixth 1) the program enters a second window pair:
an edge is a flag (push X = 0xFFFF as 0xFFFF0000), no edge an abort (push 0xFF000000, then WAIT for the next edge at
either level). Count: start and level dispatch 3, window HIGH 5 (falling edge needs a `jmp pin` over a `jmp edge`,
since JMP tests pin = 1), window LOW 4, edge path 4, six-ones windows 8, flag 4, abort and hunt about 6: **about 34
words** of 64. Host: expands the run words into bits, drops the flag's leading 0 before each flag word, packs octets,
checks the bit count mod 8, the 4-octet minimum and the FCS (R054 allows the check; the decisions NRZI, clock,
destuffing, flag and abort are on the chip, so chip-handled). Host load: one word per 0 bit at most (all-zero data:
one per bit); with the bench host's 408 clocks per word (L26) about 146 kbit/s at 60 MHz, AX.25's 9600 baud is
6250 clocks per bit. Clock: re-timed on every edge, at most 7 bit times without one; at 32 ticks a bit and a poll
every 2, the margin is roughly (16 - 2) / (7 x 32), about 6 %. Asymmetry to settle on the model: the HIGH window's
edge exit is one tick later than the LOW one's. Start-up and idle mark: from reset the program waits in the hunt
(no word); idle after a closing flag gives one abort word, which the host ignores outside a frame.
**Measured:** nothing on the chip (paper step); `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked on paper: chip-handled in about 34 words; the third counter is avoided by pushing runs, not bits
or octets.
**Lesson:** candidate C37: when a receiver is one counter short, push what the counters already hold (here the run
length, which the destuffer needs anyway) and let the host expand it, instead of adding a counter for packing.
**Inbox:** none open.
**Next:** R140 (B9 model 4, step 2): `hdlc_rx_program` in explore/pio's tests at 32 ticks a bit, model first (L21)
against `hdlc.line_bits` / `nrzi`, the host decode (`hdlc_host_decode`: run words to octets), then the RTL against
`HdlcSender`.

---

## R138 · 2026-12-21 12:41 · REVIEW · B9: model 3 closed; model 4 (HDLC on NRZI) written
**Hypothesis:** If this review closes Modbus RTU on its measurements and writes a fourth model for a primitive no
held-out has tested (data in the change between samples, frames delimited by an in-stream pattern), the next work
steps can keep raising the top score item without reducing to a known failure.
**Why a review now:** 138 is a multiple of 6.
**Did:** INBOX empty (rechecked); CI through curl: `test` and `docs` green for 8e96135 and 8d0b21a, gds runs still
going. Read R133-R137. Advisor consulted: CI first, research in the background, check the candidate against B9's
rule (DCC had been rejected in R126 as Manchester RX's primitive), keep C36 a candidate (one program), re-sweep the
README's boundary claim on the final program, a fallback if the model was not checked in time (not needed). The
boundaries on the final program (early 3): inside gap flagged from 1.50 characters (1.48 not), frames split from
3.50 (3.48 merge), as R134's. A research subagent read RFC 1662 and AX.25 v2.2 (1998 and 2017 texts), RFC 1549. New
`bench/protocols/hdlc.py` (`HdlcSender`, `HdlcReceiver`, `fcs16`, `with_fcs`, `stuff`, `line_bits`, `nrzi`), 5
self-tests, CHANGELOG entry with sections, URLs and the choices where the sources disagree (FCS order: RFC 1662, not
AX.25's "bit 15 first"; NRZI's sense is convention, no document read defines it), bench README row. DIRECTIONS: B9
progress R135-R137, the review decision, model 4's steps. LESSONS: L25 and L26 gain R137; C36's second face
recorded, still one case. FUNDAMENTALS: the silence primitive is now evidence; NRZI with flags named as next.
**Measured:** bench self-tests 77/77 -> 82/82 (5 HDLC tests, 1 s). Mutations (restored after): no stuffing, NRZI
sense swapped, FCS not complemented, octets MSB first, receiver keeping stuffed 0s: each fails 2-4 tests. `src/` 3/3;
explore/pio 117/117 (R137); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done. Model 3 closed (5 work steps against 4: R135 lost to the PC stall, not a design cause); B9
continues with model 4.
**Lesson:** none promoted (C36 one case).
**Inbox:** none open.
**Next:** R139 (B9 model 4, paper count, L18): words for NRZI decode by PC state (two copies of the bit code), the
stuff/flag/abort run counter, edge re-timing with the longest level at 7 bits, and what the host gets (one RX word
per octet and an end word with the bit count mod 8, the FCS checked on the host).

---

## R137 · 2026-12-21 12:16 · WORK · B9 model 3 (Modbus RTU), step 4: 19200 baud, from reset, 256 bytes, listing
**Hypothesis:** If the Modbus program runs at the spec's own rate (19200 baud: 3125 clocks per bit, CLKDIV 125) and
on its longest frame (256 bytes), it gives the model's words unchanged, because the program counts ticks, not clocks,
and one RX word per character (6875 clocks at 625 per bit) is far slower than the host port's 256-clock limit (L26);
and since it only reads, `uio_oe` stays 0 from reset (L25). The text listing assembles to the builder's words.
**Did:** INBOX empty (rechecked); CI for 8e96135 queued, 4867cd6's gds still running. `explore/pio/programs/
modbus_rx.pio` (29 words; `.define N1 210`, `N2 182`, `EARLY 3`; `-D EARLY=0 -D N1=209` is R134's program), two
`PROGRAM_FILE_CASES` rows, both versions in `asm_builder_programs` (disassemble/assemble round trip).
`modbus_rx_run(oe_log=...)` records `uio_oe` on every clock from reset. Tests `test_modbus_rtu_19200_from_reset`
(three frames at CLKDIV 125, words equal to the model, all "ok", `uio_oe` only 0) and `test_modbus_rtu_256_byte_frame`
(a 256-byte frame and a short one, 266 words equal to the model, both "ok"). README row and program list, datasheet
program list. No RTL or bench change.
**Measured:** Modbus tests 6/6 (19200 baud 26 s, 256 bytes 30 s); `test_program_files`, `test_asm_text` pass.
Planted fault (`.define EARLY 2` in the listing): `test_program_files` fails at exactly words 2, 15 and 21; restored.
Full explore/pio run 117/117 (19 min); `test_info_md_examples` rerun after the datasheet edit: pass. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: B9 model 3 is complete: Modbus RTU receiver, chip-handled, 29 words, at the spec's rate, its
longest frame, -4..+3 % senders on the model and +-2 % on the RTL, with a listing; 20 `.pio` files.
**Lesson:** none new (L25 and L26 held as predicted; one more case each).
**Inbox:** none open.
**Next:** R138 review (138 = 6 x 23): close B9 model 3, choose model 4 from fundamentals, check B9's budget and the
Converge plan (promotion 2027-01-01).

---

## R136 · 2026-12-21 11:53 · WORK · B9 model 3 (Modbus RTU), step 3: baud margins
**Hypothesis:** If every sample point of the Modbus program moves 3 ticks earlier (R135's measurement on the model),
the fast-sender margin grows from -2 % to -4 % and the slow side stays at +3 %, with the t1.5 and t3.5 boundaries
unchanged; then 2 % fast and slow senders give the model's words on the RTL, because the drift that broke R134's
program at -3 % is the stop sample sitting too close to the next start.
**Did:** Preflight: no lock, tree clean, `main` CI green (gds for 4867cd6 still running), INBOX empty; `gh` still
logged out (CI read with curl). `explore/pio/test/test.py`: `modbus_rx_program(n1=210, n2=182, early=3)` (delays
`10 - early` at instruction 2 and `7 - early` at 15 and 21; still 29 words), `modbus_rx_run(send_cpb=...)`
(the sender's rate apart from CLKDIV), `MB_LONG` (a 32-byte frame), `test_modbus_rtu_baud_margin_model` (senders
-4..+3 % in 1 % steps, four frames, on the model) and `test_modbus_rtu_baud_2pct` (bench ModbusMaster at 0.98 and
1.02 x 625 clocks per bit on the RTL, words equal to the model's). README row updated. No RTL or bench change.
**Measured:** Modbus tests 4/4 (model 0.3 s; RTL +-2 % 19 s). Planted fault (R134's program: `early=0`, `n1=209`):
the margin test fails at -4 % (parity and framing errors in every frame); restored. Boundary test
(`test_modbus_rtu_model`: 1.4 / 1.6 and 3.4 / 3.6 characters) passes unchanged with early 3. `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty. Full explore/pio run: 115/115 (19 min; last full pass 111/111 at R130).
**Result:** worked: the receiver now takes senders from 4 % fast to 3 % slow on the model and the spec's +-2 % on the
RTL, 2 % to spare on the fast side instead of 1 %.
**Lesson:** none new (C36's second face, R135, is now measured on the RTL as well).
**Inbox:** none open.
**Next:** R137 (B9 step 4): 19200 baud at CLKDIV 125, `uio_oe` 0 from reset (L25), a 256-byte frame (the host keeps
up, L26), then `modbus_rx.pio` checked word for word against the builder. R138 review.

---

## R135 · 2026-12-21 05:23 · WORK · B9 model 3 (Modbus RTU), step 3: margins (partial; no code committed)
**Hypothesis:** If senders 2 % fast and slow (the spec's receive tolerance) are run against R134's program, it
passes, since sampling at the middle leaves about +-4.5 % over 10.5 bits.
**Did:** INBOX empty. Model-only sweeps (scripts outside the repo, reading `test.py`), while a full explore/pio run
of R134's tree went in the background. Then the PC stalled: at 05:42 the run was at test 89 of 113, and the next
reading was 07:32, past the session's 2-hour limit. Per GUARDRAILS rule 11 no step was finished: the background run
was stopped, the uncommitted change below reverted, and these notes committed instead.
**Measured (model only, 625 clocks per bit, 4 frames incl. a 32-byte one):** R134's program is lopsided: senders
-2 % to +4 % decode, -3 % fails (a fast sender's next start bit comes before the silence timer polls, the same
handover as R134's bug, smaller). Moving every sample point earlier (`early` ticks off the delays of instructions
2, 15 and 21; stage-1 count 209 -> 210): early 2: -3..+3 %; **early 3: -4..+3 %**, the t1.5 and t3.5 boundaries still
at 1.50 and 3.50 characters; early 4: -4..+2 %. Not run on the RTL. The full run of R134's tree did not finish
(88 of 113 passed before it was stopped; no failure seen).
**Result:** partial: the spec's +-2 % passes on the model with R134's program, but with only 1 % to spare on the fast
side; the fix is measured on the model and not committed.
**Lesson:** C36 gains a second face: the handover from the last sample to the silence poll sets the fast-sender
margin too.
**Inbox:** none open.
**Next:** redo R135 from the start: in `modbus_rx_program` add `early: int = 3` (delays `10 - early` at instruction 2
and `7 - early` at 15 and 21), `n1` 210; tests: +-2 % on the RTL (`ModbusMaster` at 1.02 and 0.98 x cpb), 19200 baud
at CLKDIV 125, `uio_oe` 0 from reset, a 256-byte frame, a model sweep (-4..+3 % pass); then a full explore/pio run.

---

## R134 · 2026-12-21 05:20 · WORK · B9 model 3 (Modbus RTU), step 2: the program on D1
**Hypothesis:** If R133's layout is written as a program (UART loop for 10 samples, a two-stage silence timer on
JMP PIN with its own entries into the character code, end and late marker words), it fits in about 22-29 words and,
run on the model first (L21), places the t1.5 and t3.5 boundaries within a few ticks of 1.5 and 3.5 characters;
then the RTL equals the model word for word against the bench `ModbusMaster`.
**Did:** INBOX empty (rechecked). `explore/pio/test/test.py`: `modbus_rx_program(n1, n2)` (29 words), `modbus_line`
(the line as `ModbusMaster` drives it), `modbus_rx_model`, `modbus_host_decode` (statuses as `ModbusReceiver`
reports them), `modbus_rx_run` (bench master on `uio_in[0]`, a reader draining the RX FIFO), `test_modbus_rtu_model`
and `test_modbus_rtu_heldout`. README row, datasheet (thirteen protocols, table row). No RTL or bench change.
First version failed on the model: two bytes per frame shifted by two bits. Traced on the model: the bit loop's
10-tick delay came after the last sample, so the silence timer began polling after the next start edge;
back-to-back characters were seen 5, 7, 9, 11 ticks late, growing by about 2 per character. Fix: the loop's delay
before the sample (`nop [22]`, `in`, `jmp x--` with none), so polling starts 6.5 ticks before the stop bit ends;
stage 1 count 203 -> 209.
**Measured:** 29 words (paper: 22-24; the extra 5 are the second poll entry and the late marker). On the model at 625
clocks per bit: three frames "ok"; a 0.02-character sweep puts the inside-gap flag at 1.50 characters (1.48 not)
and the frame split at 3.50 (3.48 merge); parity flip and bad CRC reported by the host. On the RTL: words equal the
model's for three frames; a 1.6-character gap gives "incomplete" (10 s). Planted fault (stage 1 count 180): the model
test fails; restored. `test_info_md_examples` passes; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: Modbus RTU is D1's 13th held-out protocol, chip-handled (12 chip-handled + 1 host-assisted).
**Lesson:** candidate C36: in a receiver that waits for the next start after each character, put the bit loop's
delay before the sample, not after it; a delay after the last sample hides the next start and the error grows per
character (R134, found on the model).
**Inbox:** none open.
**Next:** R135 (B9 step 3): margins: +-2 % baud on the RTL (the spec's receive tolerance), 19200 baud at CLKDIV
125, from reset no pin driven (L25), a 256-byte frame (the host keeps up, L26).

---

## R133 · 2026-12-21 05:19 · WORK · B9 model 3 (Modbus RTU), step 1: paper count
**Hypothesis:** If Modbus RTU reception is laid out on paper as D1's UART receive loop for 11-bit characters plus a
silence timer on JMP PIN after every character, it fits in about 20-26 words, chip-handled (the chip delimits
frames and applies t1.5 and t3.5; the host checks parity and the CRC-16, which R054 allows), because silence on
one line is a JMP PIN poll with a counter, the same primitive as the CAN receiver's idle wait (R106).
**Did:** INBOX empty (rechecked). Paper only; no code.
- *Rates:* CLKDIV 125 gives 25 ticks per bit at 19200 baud (60 MHz / 19200 = 3125 clocks = 125 x 25, exact).
  A character is 275 ticks, t1.5 412.5, t3.5 962.5. Other rates up to 19200 only change CLKDIV (9600: 250). Above
  19200 the spec fixes t1.5 = 750 us, t3.5 = 1750 us: then the counts change (`.define`s), not the structure.
- *Character (about 9 words, from `uart_rx.pio`):* `wait 0` for the start edge, a delay to the start bit's middle,
  `jmp pin` back if it was a glitch, `set x, 9`, a loop sampling 10 bits (8 data, parity, stop) 25 ticks apart with
  `in pins, 1`, `in null, 22` to right-justify, `push`. RX word: [7:0] data, [8] parity, [9] stop (0 = framing error).
- *Silence (about 8 words):* from the stop bit's middle, stage 1 polls `jmp pin` / `jmp y--` (2 ticks a poll, Y up
  to 206 = 412 ticks, less the half stop bit already gone): a start edge here continues the frame (jump into the
  character code past its `wait`). Stage 2 (3 ticks a poll with a delay, Y up to 183 = 550 ticks): a start edge
  here means a gap of more than t1.5 inside a frame: push a *late* marker word, then receive the character. Stage 2
  running out is t3.5: push an *end* word and go back to `wait`. Edge latency 2-3 ticks of 25 (8-12 % of a bit) only
  moves the sample point, which the start delay absorbs (sampling at the middle leaves +-50 %; the spec's +-2 % baud
  over 11 bits moves the stop-bit sample by 22 %).
- *Markers (about 4 words):* a character word never has a bit above 9 set, so the end word is 0xFFFFFFFF (`set x, 0`,
  `jmp x--` makes X = 0xFFFF; `in x, 16` twice) and the late word 0xFFFF0000 (`in x, 16`, `in null, 16`).
- *Total:* about 22-24 of 64 words; no Y needed during a character (X counts bits), no division, no XOR, one line.
  The host: collect character words until the end word; the frame is "incomplete" if a late word came, "framing"
  or "parity" from the bits, "crc" from CRC-16 over the data bytes.
- *Risk:* a frame of 256 characters is 256 RX words plus markers; the host must drain the 4-word RX FIFO within a
  character time (572 us at 19200 baud), far inside the host port's rate (L26).
**Measured:** nothing on a simulator (paper step). `src/` 3/3 (unchanged).
**Result:** chip-handled on paper, about 22-24 words.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R134: the program, run on the model first (L21) and then the RTL against `ModbusMaster`, with the frames,
parities and gaps of the self-tests.

---

## R132 · 2026-12-21 05:12 · REVIEW · B8 closed; B9 written; Modbus RTU model
**Hypothesis:** If this review closes B8 on its evidence, corrects the premise that only two reviews fall before
Converge, defines B9's steps so work runs cannot stall again, and writes a third model for an untested primitive
(silence-ended frames on one line), then the remaining Explore steps can keep raising the top score item.
**Why a review now:** R132 is a multiple of 6; B8's "done when" (two models tried) was met at R128.
**Did:** INBOX empty (rechecked); CI through curl: every finished run green, gds runs queued. Read R126-R131. Advisor
consulted: close B8, recount the reviews from the journal, define B9's in-between steps, pick model 3 by a primitive
that does not reduce to a known failure (two lines, division, XOR), cut STATUS to one screen. Recount: 11-16 steps a
day lately (3-44 overall), so the "two models before Converge" premise (R120) was wrong; corrected in B8's outcome
and the STATUS question. DIRECTIONS: B8 done with its outcome; **B9** written before the model (steps per model,
then a fixed list (a)-(d) for steps with no model work). Model: a research subagent read the Modbus serial-line
spec V1.02 and the application spec; new `bench/protocols/modbus.py` (`ModbusMaster`, `ModbusReceiver`, `crc16`,
`rtu_frame`, `char_bits`), 4 self-tests, CHANGELOG entry with sections and URLs, bench README row. My first rejects
test expected frames 3.4 characters apart to merge into a "crc" frame; the model said "incomplete", which is the
spec's behaviour (the inside gap is over t1.5): the test was wrong and was fixed. The spec has no worked CRC frame:
the check uses Simply Modbus's request (76 87). FUNDAMENTALS (last reviewed R132), LESSONS (C34, C35 stay
candidates), STATUS rewritten to one screen.
**Measured:** bench self-tests 73/73 -> 77/77 (4 Modbus tests, 2 s). Mutations (restored after): CRC init 0, parity
sense swapped, no t1.5 check, t3.5 at 2.5 characters, data MSB first: each fails a test. `src/` 3/3; explore/pio
111/111 (R130); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done. B8 closed; B9 starts with model 3 in place.
**Lesson:** none promoted.
**Inbox:** none open.
**Next:** R133 (B9): Modbus RTU on D1, paper count: an 11-bit UART receive loop plus a silence timer on JMP PIN that
pushes an end-of-frame word; decide on paper how the t1.5 rule is reported (a flag in the end word, or the host
from per-character timestamps).

---

## R131 · 2026-12-21 05:11 · WORK · B8 / C0 upkeep (promotion rehearsal after this session's changes)
**Hypothesis:** If `tools/promote.sh` is rerun now, the promoted tree still builds and passes (GL subset, the text and
formal tests, D0), because this session added only `.pio` files (which `promote.sh` copies with `programs/`),
test-only code in `test.py`, and a bench model the promoted tests import from the shared `bench/` (depth 1).
**Did:** INBOX empty (rechecked). `bash tools/promote.sh` in WSL (default: GL subset). No file changed except these
notes.
**Measured:** GL subset in the promoted `test/` 14/14; program text and formal tests 4/4 (so `test_program_files` over
all 19 promoted `.pio` files); D0 in `explore/d0` 3/3; promoted `src/` 12524 cells, 2207 flip-flops (same as R118);
`promote_ok=1`; about 30 s.
**Result:** worked: promotion is still rehearsed end to end after R123-R130.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R132 review: B8 has tried its two models (SENT passed host-assisted, Wiegand tried with the overflow
measured); judge C34 and C35; plan the last Explore days before Converge (2027-01-01).

---

## R130 · 2026-12-21 05:10 · WORK · B8 held-out round on D1 (spare: SWD and JTAG as text; every held-out listed)
**Hypothesis:** If the SWD and JTAG hosts (drafted in R129 outside the repo) are added as `.pio` files with their
numeric variants as `.define`s, each equals its builder at every half-period the tests use, so every held-out
program has a checked listing; and a full explore/pio run with nothing writing into the folder passes.
**Did:** INBOX empty (rechecked). New `explore/pio/programs/swd_host.pio` (29 words; `H`, `NO_RELEASE`) and
`jtag_host.pio` (26; `H`, `NO_EXIT`, `LT` derived). 8 new cases (SWD at h 3, 4, 8 and without release; JTAG at h 4,
5, 8 and without the exit TMS). The hold-bug variants reorder instructions: builder-only. README ("every held-out
program has a listing") and the datasheet's examples paragraph. No program, RTL, bench or test-logic change.
**Measured:** `test_program_files` passes on the first run: 19 files, 29/26 words = the builders, every variant.
Planted faults (SWD ACK push delay H-2 -> H-1, JTAG reset cycles 5 -> 4) each fail it; restored. Full explore/pio
run, nothing else writing into it: **111/111** (1081 s). `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: all 12 held-out programs (13 files with the Manchester encoded variant) and the 6 designed-protocol
examples are `.pio` files checked word for word against the builders the tests load.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R131: rehearse the promotion again (`tools/promote.sh`) now that `programs/` has 19 files and the bench has
a new model; R132 review.

---

## R129 · 2026-12-21 04:51 · WORK · B8 held-out round on D1 (spare: Manchester programs as text)
**Hypothesis:** If the Manchester receiver and both transmitters are written as `.pio` files, with the bit time as a
`.define` and the derived delays as expressions, each equals its builder at every bit time the tests use, with no
program change.
**Did:** INBOX empty (rechecked). New `explore/pio/programs/manchester_rx.pio` (14 words; `CPB`, `D = (3 * CPB) //
4 - 4`), `manchester_tx.pio` (29; `CPB`, `H`, `ZERO_EXTRA`; the builder's `min(255, 2 * cpb)` written as `2 * CPB`,
valid for CPB up to 126, said in the header), `manchester_tx_encoded.pio` (8; `CPB`, `HALF_EXTRA`). 7 new cases (RX
at 20, 28, 120 clocks per bit; TX at 40 and 36 with the extra; encoded at 40, 8 and 36 with the extra). The
compensated receiver (R039) changes the instruction list, so it stays builder-only. README and datasheet list them.
SWD and JTAG drafted in the scratchpad for R130. No program, RTL, bench or test-logic change.
**Measured:** the full explore/pio run started after R128 (1104 s): 110/111; the one failure is `test_program_files`,
because I wrote `manchester_rx.pio` into `programs/` while that run had R128's `test.py` (without the case) loaded:
my process error, not a code fault (lesson below). With the cases, `test_program_files` passes: 17 files, 14/29/8
words = the builders, every variant. One planted fault per file (RX poll count +1, TX 0-half -> H-7, encoded 32nd
half -> H-3) fails it; restored. `test_asm_text`, `test_info_md_examples` pass; `src/` 3/3; `git diff c09d6df --
explore/pio/src` empty. So explore/pio is 111 tests: 110 seen passing on R128's code, plus `test_program_files`
passing on R129's.
**Result:** worked. 10 of 12 held-out programs (11 files) have a checked listing; SWD and JTAG remain.
**Lesson:** none for LESSONS (tool habit: never write into a folder a running suite reads; draft elsewhere until it
ends).
**Inbox:** none open.
**Next:** R130 (B8 spare): `swd_host.pio` and `jtag_host.pio` (drafted), then a full explore/pio run; R132 review.

---

## R128 · 2026-12-21 04:31 · WORK · B8 held-out round on D1 (model 2, step 2: the overflow measured on the model)
**Hypothesis:** If the reference model gets R127's proposed JMP condition 6 ("pin JMPCFG + 1 is 1") in a test-only
subclass, then a Wiegand panel program of about 14-18 words reads H10301 frames exactly, so Yousef's question has
exact numbers; and on the frozen ISA (cond 6 never jumps) the same program fails, confirming the paper count.
**Did:** INBOX empty (rechecked). `explore/pio/test/test.py`: `Pin2Engine(pa.Engine)` executes a cond-6 JMP as cond 5
on pin JMPCFG + 1 (test only; `pioasm.py` and the RTL unchanged); `wiegand_panel_program()` (18 words: a sentinel 1
into the ISR, an idle poll of both lines, `in pins, 1` on a pulse since DATA0's level is the bit, `wait 1` on both
lines, a silence timer of 33 x 770 ticks = 25.4 ms at CLKDIV 60 that keeps polling both lines and restarts on every
pulse, then `push`); `wiegand_ticks` (the line at 1 tick per us, as `WiegandReader` drives it); and
`test_wiegand_pin2_model`. D1 README: "A known limit: two lines". No RTL, `pioasm.py` or bench change.
**Measured:** 18 words (inside R127's 14-18). On `Pin2Engine`: the five H10301 cards exact at 50 us / 1 ms, at
20 us / 200 us and at 100 us / 200 us; a frame with one 20 ms interval not split; a 25-bit frame returned as 25 bits;
no pin driven. On `pa.Engine` (the frozen ISA) the same program returns garbage. Planted fault (the second `wait` on
DATA0 instead of DATA1) fails the test; restored. Poll period 3 us against a 20 us shortest pulse. `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: the overflow is one JMP condition and 18 words. Still *tried*, not a pass (model only, no RTL).
**Lesson:** none new (C35 gains its measurement).
**Inbox:** none open.
**Next:** R129 (B8 spare): Manchester, SWD and JTAG programs as `.pio` files (the last 3 held-out listings); R132
review.

---

## R127 · 2026-12-21 04:30 · WORK · B8 held-out round on D1 (model 2, step 1: Wiegand paper count)
**Hypothesis:** If I list every way a D1 program can let a pin's level change what it does, then the paper count
settles whether Wiegand (a 0 is a pulse on DATA0, a 1 on DATA1, frame end by silence) is chip-handled,
host-assisted, or out of reach on the frozen ISA, before any code (L18), because the only pin-to-control paths
are JMP PIN and WAIT.
**Did:** INBOX empty (rechecked); CI through curl: R125's `test` and `docs` green, gds for R125/R126 in progress,
none red. Paper only, from D1's README and `project.v` (no code, no RTL or bench change).
- *Paths from a pin into control flow:* JMP cond 5 tests one pin, the JMPCFG register (fixed while running); WAIT
  blocks on any pin index, with no timeout; cond 6-7 never jump. IN moves pins into the ISR, which only goes to the
  RX FIFO: nothing reaches X, Y or the PC from a second pin. D1 has one engine (no second engine to watch DATA1).
- *What a chip-handled panel needs:* poll both lines without blocking until either pulses (a 20-100 us pulse every
  200 us-20 ms), record which, and end the frame after a silence. Useful fact: during any pulse DATA0's level *is*
  the bit (DATA0 low: 0; DATA1 low leaves DATA0 high: 1), so `in pins, 1` with in_base = DATA0 stores the bit once a
  pulse is detected. Detection is the gap: JMP PIN on DATA0 sees only 0s; testing DATA1 means `wait`, which hangs on
  a frame of 0s. Nothing else branches on DATA1. Mapping DATA1 to the JMP pin only moves the blind spot.
- *Result on paper:* **not chip-handled on the frozen ISA.** Overflow (park rule): one JMP condition on a second pin,
  e.g. cond 6 = "pin JMPCFG + 1 is 1" (a second 8:1 input mux and a decode term, roughly tens of cells; cond 6 and
  JMP operand bit 9 are free, so no existing program changes). With it, about 14-18 words: an idle poll of 3 words
  (`jmp pin` DATA0, `jmp pin+1` DATA1, back), `in pins, 1` on a pulse, `wait 1` on both lines, a timeout on X (and Y
  for 25 ms) restarted at each pulse, and at the timeout a push of the ISR plus the bit count. That is an RTL change,
  which needs a new freeze (rule 6): Yousef's call (STATUS question).
- *Host-assisted:* possible, about 5 words: `in pins, 2` every 10 us or so (2 samples per shortest pulse), 16 samples
  per RX word, pushed; the host finds pulses, bits and frame ends (162 words per 26 ms frame, far below the host
  port's rate, L26). But such a free-running sampler is the most generic engine there is: it would "pass" any slow
  protocol, so counting it as a held-out pass would empty the score of meaning. I do not count it unless Yousef
  says so (STATUS question); R054's host-assisted passes (SWD and JTAG bit engines, SENT) all do protocol timing on
  the chip.
**Measured:** nothing on a simulator (paper step). `src/` 3/3 (unchanged).
**Result:** partial: Wiegand is out of reach chip-handled on D1's frozen ISA; written up with its overflow and
counted as *tried* under B8's park rule, not as a pass. Held-out D1 stays 12.
**Lesson:** candidate C35: a design with one pin-branch source cannot watch two lines without blocking; a protocol
that signals on *which* wire moved (Wiegand; also quadrature encoders, two-wire handshakes) needs a branch on a
second pin or a path from pins into a register.
**Inbox:** none open.
**Next:** R128: measure the overflow on the reference model (a test-only engine with cond 6, no RTL change) to give
Yousef an exact word count and a passing Wiegand frame; or, if that is judged not worth a step, the spare listings
(Manchester, SWD, JTAG as `.pio` files).

---

## R126 · 2026-12-21 04:16 · REVIEW · B8 judged after SENT; SENT sensor align; Wiegand model
**Hypothesis:** If this review fixes the SENT sensor's first-edge timing as an opt-in addition, admits that B8's
work steps stalled after SENT, and writes a second model chosen for a primitive no held-out tests (two lines,
frame end by silence), then the remaining Explore steps can again raise the top score item, because rule 5 lets
models in only here.
**Why a review now:** R126 is a multiple of 6.
**Did:** INBOX empty (rechecked). Read R120-R125. Advisor consulted on the review's shape: make the sensor fix an
opt-in keyword (rule 5: additions only), choose the model by its primitive, say B8 stalled. Bench: `SentSensor.send`
gains `align=False`; with `align=True` the first level waits for a falling edge. New self-test
`test_sent_send_align`. D1's SENT harness uses `align=True` in place of its own falling-edge wait (not both: two
waits would shift the line). Model: a research subagent collected vendor sources (Suprema quoting SIA, Baltech, HID,
SimonsVoss, Keri, Telaeris, Tibbo; SIA's own text is paywalled); new `bench/protocols/wiegand.py` (`WiegandReader`,
`WiegandPanel`, `h10301_bits`, `h10301_decode`), 4 self-tests, CHANGELOG entry with URLs and disagreements, bench
README row. DCC was dropped as the second model: same primitive as Manchester RX (R037). DIRECTIONS: B8 judged
(continue; stalled stated, cause rule 5) and model 2's steps written before any program. FUNDAMENTALS: measuring
codes are host-assisted on D1 (no division, no XOR), fixed-threshold codes are Manchester's primitive, two-line
codes untested. LESSONS: C34 added as a candidate (one case, now measured).
**Measured:** align self-test: without `align` the first low pulse is 19 clocks and the sync gap 223 (for 20 and
224), with it every pulse and gap exact; fails with `align` a no-op. D1's harness without align: RTL and model differ
by one count (0xed41 vs 0xed40); with it the 4 SENT tests pass (26 s). Wiegand: Telaeris's example bits exact;
2000 random cards equal an independent version; 5 mutations (odd parity made even, no both-low check, no minimum
pulse, no minimum interval (its first attempt did not apply and was redone), lines swapped) each fail a test.
Bench self-tests 68/68 -> 73/73. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** done. B8 continues with model 2 (Wiegand).
**Lesson:** C34 (candidate). None promoted.
**Inbox:** none open.
**Next:** R127 (B8): Wiegand on D1, paper count first: can one JMP pin and one WAIT pin tell DATA0 from DATA1 on the
chip, or only by sampling both lines for the host?

---

## R125 · 2026-12-21 04:13 · WORK · B8 held-out round on D1 (spare: older held-out programs as text)
**Hypothesis:** If four older held-out programs (1-Wire master, NEC IR transmitter, PS/2 host, DMX512 transmitter)
are written as `.pio` files the same way as R124's, each equals its builder with no program change, because they use
only checked syntax (PS/2's `wait 0 pin 7` reaches CLK through in_base 1, as the builder's `wait(0, 7)` does).
**Did:** INBOX empty (rechecked). New `explore/pio/programs/onewire.pio` (21 words; `RELEASE`), `nec_tx.pio` (22),
`ps2_host.pio` (26; `RTS`), `dmx_tx.pio` (17; `BREAK_ITERS`, `STOP_DELAY`), headers from each builder's docstring and
its `load` config. 8 new cases in `PROGRAM_FILE_CASES` (defaults and every numeric variant the tests use: 1-Wire
release at 50 us, PS/2 request-to-send 45, DMX break 18 iterations and stop delay 0). PS/2's late-OUT variant
reorders instructions, so it stays builder-only. README and datasheet list the files. No program, RTL, bench or
test-logic change. Still without a listing: Manchester RX/TX, SWD, JTAG (and the bit engines), left for after R126.
**Measured:** `test_program_files` passes on the first run: 14 files, the new four 21/22/26/17 words = the builders,
every variant. One planted fault per new file (1-Wire sample width 1 -> 2, NEC 1-space 128 -> 127 ticks, PS/2
justify 21 -> 20, DMX data bit 239 -> 238 clocks) fails it; restored. `test_asm_text`, `test_info_md_examples` pass;
`src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked as expected. 9 of D1's 12 held-out programs now have a checked listing.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R126 review (a multiple of 6): judge B8 after SENT, fix the bench sensor's first-edge timing (rule 5,
review-only), choose and write the second model.

---

## R124 · 2026-12-21 04:11 · WORK · B8 held-out round on D1 (spare: held-out programs as text)
**Hypothesis:** If the three most recent held-out programs (CAN 2.0A transmit, MDIO station, I2S controller) are
written as `.pio` files, with each negative variant that only changes a number as a `.define`, then each assembles to
exactly its builder's words with no program change, so the write-up can list them and `test_program_files` guards
them, because they use only syntax the R111 assembler already checks on every builder (disassemble/reassemble).
**Did:** INBOX empty (rechecked). New `explore/pio/programs/can_tx.pio` (30 words; `GAP`), `mdio.pio` (26; `H`,
`PREAMBLE`, `RELEASE`), `i2s.pio` (17; `H`, `LJ`, with `WS_L`/`WS_R` defined from `LJ`); headers give pins,
registers (from `CAN_CFG`, `MDIO_CFG`, `I2S_CFG`) and the host's word formats. 10 new cases in `PROGRAM_FILE_CASES`
(defaults and every variant the tests use: CAN gap 54; MDIO preamble 31, h 8, no release; I2S h 3/4/20/256,
left-justified). CAN's no-stuffing variant changes an instruction's kind, so it stays builder-only. README and the
datasheet draft list the files. No program, RTL, bench or test-logic change.
**Measured:** first run refused `side WS_R + 1` (a side-set value cannot contain spaces: written `WS_R+1`); then
`test_program_files` passes: 10 files, 30/26/17 words = the builders, with every variant; a `.define` given by the
caller also reaches constants defined from it (`LJ` -> `WS_L`). One planted fault per new file (CAN delimiter 45 ->
44 ticks, MDIO read high phase H-1 -> H, I2S last high phase H-3 -> H-2) fails it; restored. `test_asm_text`,
`test_info_md_examples` pass; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked as expected.
**Lesson:** none new (the side-set spacing rule is a tool note, already the assembler's error message).
**Inbox:** none open.
**Next:** R125: the older held-out programs as text (1-Wire, NEC IR, PS/2 host, Manchester, SWD, JTAG, DMX512), so
every held-out program has a listing; R126 review.

---

## R123 · 2026-12-21 04:09 · WORK · B8 held-out round on D1 (spare step: SENT as an example program)
**Hypothesis:** If the SENT receiver is written as text in `programs/sent_rx.pio`, then it assembles to exactly the
12 words `sent_rx_program()` loads (no program change), and judges get a readable listing of D1's only measuring
program, because R112's `test_program_files` already checks every file there against its builder.
**Did:** Preflight: no lock, tree clean, up to date; INBOX empty; CI through curl (`gh` still logged out): `test`,
`docs` and `gds` green on R120-R122 (92d1b4e). New `explore/pio/programs/sent_rx.pio` (labels for the low and high
loops, header with registers, the host's word format and the decode steps); one case in `PROGRAM_FILE_CASES`; README
"Example programs" and the datasheet draft's examples paragraph name it. `promote.sh` already copies `programs/`.
No program, RTL, bench or test-logic change.
**Measured:** `test_program_files` passes with the new case (12 words = builder); planted fault (the high loop's
`[1]` delay dropped) fails it, restored after. `test_asm_text` and `test_info_md_examples` pass. Full explore/pio
suite not rerun (one table row added; 110/110 at R122). `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
Note: `COCOTB_TEST_FILTER` with a `|` breaks `make`'s shell line; run one test name per call.
**Result:** worked as expected; B8's first model is complete with a text listing.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R124/R125: more held-out programs as `.pio` files (CAN 2.0A transmit, MDIO, I2S) so the write-up can show
every held-out listing, each checked by `test_program_files`; R126 review: bench sensor's first-edge fix and the
second model.

---

## R122 · 2026-12-21 01:16 · WORK · B8 held-out round on D1 (step 2: SENT pause, from reset, shortest tick)
**Hypothesis:** If the harness adds a pause pulse, watches the pin drivers from reset, and sweeps the tick on the
model, then SENT on D1 needs no program change for any of it, because the program only timestamps falling edges
(a pause is one more interval, and it never touches a driver), and the measuring error (a few clocks) only matters
at ticks far shorter than SENT's 3 us.
**Did:** INBOX empty (rechecked). `explore/pio/test/test.py`: `sent_line`/`sent_rx_model` take a pause, the host
decode takes `pause=True` (10 intervals per frame, the pause checked to be 12-768 ticks), `sent_rx_run` passes the
pause to the bench sensor and can log `uio_oe` every clock; `test_sent_heldout_pause_and_reset` (3 frames with a
100-tick pause: RTL = model, decoded; `uio_oe` 0 on every clock; read without the pause flag they are refused as not
whole frames) and `test_sent_heldout_short_tick` (model sweep, constant `SENT_MIN_TICK = 10`). First version also
ran the RTL at the limit; dropped before running it on the suite, since at 8-10 clocks per tick a nibble is about
100 clocks and one host read costs a few hundred, so the port (L26) would fill the FIFO and the test would measure
the harness. README row and DIRECTIONS. No program, RTL or bench change.
**Measured:** pause frames: RTL = model word for word, decoded exactly; `uio_oe` = {0}. Model sweep with the exact,
+20 % and -20 % sensors: exact at 10-40 clocks per tick, fails at 7, 8, 9 (at 9 the fast sensor's 3rd frame decodes
to a bad CRC). The 4 SENT tests take 26 s. explore/pio 108/108 -> 110/110 (full run); `src/` 3/3; `git diff c09d6df --
explore/pio/src` empty.
**Result:** worked; the hypothesis held (no program change).
**Lesson:** none new.
**Inbox:** none open.
**Next:** R123 (B8 spare) or the next session's first step; R126 review: the bench sensor's first-edge fix and the
second model.

---

## R121 · 2026-12-21 00:58 · WORK · B8 held-out round on D1 (step 1: SENT receiver)
**Hypothesis:** If D1 timestamps every falling edge (X counting down at one rate through the low and high parts of
each pulse, pushed per edge), then SENT decodes on the host from 12 words with zero RTL change, accurate to a few
clocks against a 180-clock tick, so nominal and +-20 % sensors decode exactly; and because D1 cannot divide, the
pass is host-assisted under R054's rule (decided on paper before code).
**Did:** INBOX empty (rechecked). Paper count first (L18): 12 words: SET X 0 and JMP X-- to make X 0xFFFF; WAIT 1,
WAIT 0 for the first edge; IN X 16, PUSH; a low loop (JMP X-- next, JMP PIN, JMP back: 3 clocks) and a high loop (JMP
X-- next [1], JMP PIN: 3 clocks), then JMP to the push. Both X-- jumps target the next instruction, so the fall-through
when X passes 0 is harmless (a first draft had the low loop's X-- jump backward, which at X = 0 would have fallen
into the high loop and timestamped a false edge). In `explore/pio/test/test.py`: `sent_rx_program`, `sent_line` (the
line as `SentSensor` drives it), `sent_rx_model` (cycle-exact `pa.Engine`), `sent_host_decode` (differences mod 2^16,
tick per sync, nibbles, CRC-4 and 1/64 checks), `sent_rx_run` (bench `SentSensor` on `uio_in[0]`, a reader task
draining the RX FIFO), `test_sent_heldout`, `test_sent_heldout_negative`. README program row, datasheet (protocol
table, "twelve protocols", SENT named as host-decoded). First RTL run: words off by one count from the model in some
places; cause: `SentSensor` sets its first level at once and later levels at falling clock edges, so started just
after a rising edge its first segment is one clock short for a design sampling on rising edges. The harness now
starts it on a falling edge; the bench fix (start `send` on a falling edge) is a benchmark change, left for the R126
review (rule 5), noted in STATUS.
**Measured:** 12 words, as counted. RTL timestamps equal the model's word for word (6 frames, 54 intervals, nominal
tick 180 clocks); sensors at 216 and 144 clocks per tick (+-20 %) decode exactly; refused: a wrong CRC nibble, a 3 %
per-frame clock drift (1/64 rule), a frame cut short; accepted: 1 % drift. The two tests take 22 s. explore/pio
106/106 -> 108/108 (full run below); `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: SENT is D1's 12th held-out protocol, host-assisted (11 chip-handled + 1 host-assisted).
**Lesson:** candidate C34: a bench sender that sets its first level at once and later ones on clock edges makes its
first interval a clock short for one kind of sampler; start every timed sender on the edge it uses for the rest.
**Inbox:** none open.
**Next:** R122 (B8): SENT from reset (L25: never drives the pin), the shortest tick that still decodes (the measuring
error against the tick), and a pause pulse (needs the host to know the frame length: 10 intervals).

---

## R120 · 2026-12-21 00:53 · REVIEW · V2 closed (done); B8 held-out round on D1 chosen; SENT model
**Hypothesis:** If this review closes V2 on its evidence, fixes what it overstated, and starts a held-out round on
D1 with a model chosen for an untested primitive (measuring pulse lengths), then the remaining Explore reviews raise
the top score item while the write-up stays exact, because V2 met its done-when at R117 and rule 5 allows models
only in reviews.
**Why a review now:** R120 is a multiple of 6, and V2's budget (4 + spare) is used.
**Did:** Read R115-R119; INBOX empty (rechecked); CI through curl: R117's `test` and `docs` green, gds runs in
progress, none red. Advisor consulted on the review's shape. Checked R118's open risk: `.github/workflows/test.yaml`
runs `pip install -r test/requirements.txt`, so the promoted requirement brings yosys to CI with no workflow change
(PROMOTION.md row). Corrected R119's datasheet section: it said every kind of checking was seen to fail on planted
faults, but the gate-level run never was (V1's 7 faults were in the random tests), and it labelled the suite's 106
tests "directed". DIRECTIONS: **V2 done** with its outcome; **B8** (held-out round on D1, one model per review; R120
and R126 are the only reviews before Converge, so at most two models: put in the STATUS question to Yousef) written
before the model. FUNDAMENTALS (last reviewed R120): formal bullet and the serial-port limit. LESSONS: **L30** from C32
and C33 (prove on the smallest block with free inputs; past a serial port only by induction); C30 and C31 dropped as
tool notes (they live in D1's README and `run.sh`). Model: research by a subagent from vendor sources (TI, NXP, ST,
Renesas, Microchip, Infineon; URLs in `bench/CHANGELOG.md`); new `bench/protocols/sent.py` (`SentSensor`,
`SentReceiver`, `crc4`, `frame_ticks`), 4 self-tests in `bench/selftest/test_models.py`, bench README row,
CHANGELOG entry (rule 5). The first wire test had CRC 8 written by hand for data 1-6; polynomial division gives 2,
and the test was corrected before it was ever committed. `test_models.py`'s working copy had CRLF endings (the index
is LF); written back as LF, content otherwise unchanged except the additions.
**Measured:** bench self-tests 64/64 -> 68/68 (41 s). ST's worked example (data F5A280) -> CRC 9 (legacy 6). Mutations
(restored after): seed 0 fails 2 of 4 SENT tests, no zero-nibble step 3, nibbles 11 + n 3, no 1/64 check 1, no low
check 1. `src/` 3/3; explore/pio 106/106 (R118); `git diff c09d6df -- explore/pio/src` empty.
**Result:** done. V2 closes; B8 starts with its first model in place.
**Lesson:** L30 (promoted). None else new.
**Inbox:** none open.
**Next:** R121 (B8): SENT on D1, paper count first: a count-down loop on X per pulse, pushed per nibble; decide on paper
whether the host's lengths-to-values step keeps it chip-handled under R054's rule before writing code.

---

## R119 · 2026-12-21 00:45 · WORK · V2 formal checks (spare step: verification in the datasheet)
**Hypothesis:** If D1's datasheet draft gets a short "How it is verified" section (the four kinds of checking, what
each covers, their sizes and the planted-fault evidence), then the write-up shows scoring item 4 at a glance on the
page judges read first, because today the datasheet says only "checked in simulation" and the evidence sits in the
README and journal.
**Did:** INBOX empty (rechecked); CI: R117's `test` and `docs` green, R116-R118's gds runs queued or in progress,
none red. `explore/pio/docs/info.md`: "### How it is verified" after the protocol table: a table (directed: 106
tests, about 17 min; random: 2000 programs and 3000 host frames without mismatch, 40 and 300 per run; formal: the
three property groups, about 4 s, run with the tests; gate level: 14 of 14 on the IHP netlist) and the planted-fault
count (17: V1's 7 with one equivalent, V2's 10), plus the R117 fetch finding as advice (load programs with the
engine stopped, as its How to test does). README intro: one line pointing at "Formal checks". Every number is from
the journal (R099-R101, R115-R118). No RTL, test or bench change.
**Measured:** `test_info_md_examples` passes; `promote.sh`: the section reaches the promoted `docs/info.md`, GL subset
14/14, text and formal 4/4, D0 3/3, `promote_ok=1`. `src/` 3/3. Not checked: the TT docs action on the draft (it runs
on `docs/` only, after promotion).
**Result:** worked: the datasheet now states D1's verification depth with numbers.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R120 review (a multiple of 6): close V2 (4 steps + spare used), judge candidates C30-C33, add a held-out
model, choose the last Explore steps before Converge on 2027-01-01.

---

## R118 · 2026-12-21 00:41 · WORK · V2 formal checks (step 4: the proofs run with the suite)
**Hypothesis:** If a cocotb test runs `formal/run.sh` and requires every `*_props.sv` to be proven, then the three
proofs guard every later change (the promotion included) for about 4 s of suite time, because `make` in the test
folder is what the loop and, after promotion, CI's `test` workflow run; and a planted RTL fault then fails the suite.
**Did:** INBOX empty (rechecked). `run.sh` takes its design from its own path (`$(dirname $0)/..`: `explore/pio` now,
`.` after promotion) for the default `src/` and property files, and sources the WSL venv only if it exists (in CI
yosys comes from `requirements.txt`). New `test_formal_proofs` in `explore/pio/test/test.py`: finds the repo root
(first folder above with `.github/`), runs `bash <design>/formal/run.sh` there (the WebAssembly yosys sees only its
working directory), asserts `formal_ok=1` and a "proven" line for each of at least 3 property files; no skip when
yosys is missing. `tools/promote.sh`: copies `formal/`, appends `yowasp-yosys==0.71.0.0.post1285` (the version the
loop proves with) to the promoted `test/requirements.txt`, and runs `test_formal_proofs` with the text tests (now
4). `loop/PROMOTION.md` row; README notes. Throwaway: `loop/.build/pio/`, a copy of explore/pio with the stalled-
instruction fault from R117. Not in the GL subset (no simulation in it). No RTL or bench change; no test loosened.
**Measured:** `test_formal_proofs` passes (3.7 s); on the faulty copy it fails (`engine_props.sv FAILED`, the other two
proven). explore/pio 105/105 -> 106/106 (1047 s). `promote.sh`: GL subset 14/14, text and formal tests 4/4 (the proofs
run from the `/tmp` tree, since it is their working directory), D0 3/3, promoted `src/` 12524 cells, `promote_ok=1`.
`src/` 3/3; `git diff c09d6df -- explore/pio/src` empty. Not checked: the CI `test` workflow installing
`yowasp-yosys` (it only happens after promotion; the workflow is Yousef's and unchanged).
**Result:** worked. V2's four steps are done: three property groups proven on the unchanged RTL, each with planted
faults, and the proofs now run with the suite and survive promotion.
**Lesson:** none new (C31-C33 stay candidates for the R120 review).
**Inbox:** none open.
**Next:** R119 (spare in V2's budget): the best use is a verification-depth summary for the write-up (directed,
random, formal, gate-level: what each covers) in D1's README/datasheet draft, or start the R120 review early if
nothing is worth a step; R120 review adds a held-out model.

---

## R117 · 2026-12-21 00:21 · WORK · V2 formal checks (step 3: the engine)
**Hypothesis:** If `pio_engine` is proven on its own with every input free (configuration, FIFO flags and data, pins,
program writes, `run`), comparing each clock with the one before, then the stall, stop and "only an executed
instruction changes state" rules and the FIFO handshakes prove at induction length 1, because each is a one-clock
consequence of how `exec`, `stall` and `pc_next` gate the registers; and, with free inputs, false assertions and
planted faults give real counterexamples from reset within a few clocks (unlike R116, where the host port made FIFO
events about 85 clocks deep).
**Did:** INBOX empty (rechecked); CI: R116 just pushed, runs queued. `run.sh`: optional `// top:` line (default the
chip's top). New `explore/pio/formal/engine_props.sv` (12 assertions; the 64 program words exposed as `imem[0]`..
`imem[63]`; yosys selection patterns take `[0123456789]`, not `[0-9]`, found by a missing-port error). PC "stays in
0-63" from V2's plan was dropped as a property: the PC is 6 bits, so it says nothing; replaced by the fetch property.
README row and a paragraph: the fetch property corrects the engine's header comment ("`instr` always holds
`imem[pc]`"): after a host write to the word being fetched, `instr` keeps the old word until the PC moves (one clock
when stopped). Programs are loaded with the engine stopped, so no test meets it; the RTL comment is left as is (any
edit under `src/` would end the freeze, rule 6). Throwaway in `loop/.build/r117/`: 4 planted faults, 4 false
variants. No RTL, test or bench change. Slip: one command ran a read-only `git status` inside WSL (output discarded),
against GUARDRAILS rule 10; no effect, not repeated.
**Measured:** `engine_props.sv` proven at induction length 1 (base 114k, step 111k variables, ~1.6 s); all three files
3.8 s. Planted faults (stalled instruction still executes; pins updated while stopped; PULL pops an empty FIFO;
fetch reads `imem[pc]` instead of `imem[pc_next]`) and false variants (no stall ever, no fetch-address hit ever, run
never low, pins never move in a stall): each "model found for base case", at depth 2-3. `src/` 3/3; explore/pio not
re-run (105/105 at R113, no change under its `src/` or `test/`); `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked. Three property groups (FIFO bounds and status, FIFO order, engine stall/stop/fetch) are proven on
the unchanged RTL, each broken by planted faults: V2's "done when" is met at step 3 of 4.
**Lesson:** candidate C33: prove a block on its own with free inputs where the property allows it: it is a stronger
statement than through the top, and non-vacuity comes for free as short counterexamples.
**Inbox:** none open.
**Next:** R118 (V2): run the proofs with the suite (a cocotb test or `loop/test.sh` hook that calls `run.sh`, so a
future RTL change that breaks a property fails the suite), then R119 spare and the R120 review.

---

## R116 · 2026-12-21 00:17 · WORK · V2 formal checks (step 2: FIFO order)
**Hypothesis:** If a wrapper follows one word chosen by a free input through each FIFO (its value and how many words
are ahead of it) and asserts that the pop taking it comes when none are ahead and delivers its value, then induction
proves first-in-first-out order and integrity for every word in about a second, because the memory words, pointers
and level are all exposed and the invariant "the followed word sits at read pointer + ahead, unchanged" is
inductive; and planted faults that R115's proof cannot see (data and read-index faults) break it.
**Did:** INBOX empty; CI through curl: R115's `test`, `docs` and `gds` green, none red; `gh` still logged out.
New `explore/pio/formal/order_props.sv` (TX: host push `txf_push`/`fifo_wdata`, engine pop `tx_pop`, checked
against `u_eng0.tx_data`, the word the engine is actually given; RX: engine push `rx_push`/`rx_data`, host pop
`rxf_pop`, checked against `rxf_head`; 4 supporting invariants + 3 per FIFO). `run.sh`: flatten and map memories
before `expose` (memory words become wires `txf[0]`..; selection pattern `txf?[0123]?`, `set -f` against shell
globbing), `memory -nordff` and `setattr keep` on the exposed wires (both found by failed runs: in two planted faults
the read pointer feeds only itself, so `memory_dff`/`opt_clean` removed it and the wrapper's port went missing),
and `--bmc N` for bounded checks. README "Formal checks": row and a Limits paragraph. Throwaway in `loop/.build/r116/`
(gitignored): 3 new planted faults, R115's 3 faults redone against the changed script, 3 deliberately false
variants. No RTL, test or bench change.
**Measured:** `order_props.sv` proven at induction length 1 (128640 variables, ~1 s); `fifo_props.sv` still proven.
New faults (TX memory written on a host write while full; host reads RX word at the write pointer; engine given TX
word at the write pointer): `order_props.sv` fails (induction step fails to length 8) and `fifo_props.sv` still
proves in all three, so the new file catches what R115's could not. R115's faults (push while full, RX pop while
empty, status swap) still break `fifo_props.sv`. False variants (`assert(!tx_trk)`, `assert(!rx_trk)`, the checked
pop one position late): induction fails. Bounded check from reset of `assert(!tx_trk)`: 60 steps no counterexample
(49 s; a host FIFO frame is about 85 clocks), 100 steps: out of WebAssembly memory. `src/` 3/3; explore/pio not
re-run (no change under its `src/` or `test/`; 105/105 at R113); `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: order and integrity of both FIFOs proven on the unchanged RTL. Partial on non-vacuity: shown by
simulation (every UART TX test pushes and pops words; the pick input is free) and by false variants failing
induction, not by a reachable counterexample.
**Lesson:** candidate C31: in yosys, expose internal signals only after marking them `keep`, or a planted fault that
leaves a register feeding only itself turns into a missing-port error instead of a failed proof. Candidate C32: on
a design driven through a serial host port, bounded checks from reset cannot reach datapath events (tens of clocks
per frame), so prove datapath properties by induction and show reachability by simulation.
**Inbox:** none open.
**Next:** R117 (V2): engine properties: the PC stays in 0-63, a stalled PULL/PUSH/WAIT changes no state but the
side-set pins, and CTRL 0 freezes every engine register.

---

## R115 · 2026-12-20 21:17 · WORK · V2 formal checks (step 1: FIFO bounds and the status byte)
**Hypothesis:** If a wrapper around the unchanged top module asserts that each FIFO holds 0-4 words, that its write
pointer equals its read pointer plus its level, and that the status byte's bits 0-6 equal what they claim, then
yosys's built-in SAT proves all of it by induction in seconds, because pushes and pops are gated by full and empty
and the status byte is combinational from the levels; and planted faults in a copy of the RTL break the proof.
**Did:** INBOX empty; CI through curl: R112's `test`/`docs` green, gds runs in progress, none red. New
`explore/pio/formal/fifo_props.sv` (module `formal_top`: instantiates the top, 9 assertions while rst_n is high) and
`explore/pio/formal/run.sh` (reads the RTL, `expose`s the signals on the file's `// expose:` line, reads the
wrapper, `prep; flatten; memory; chformal -lower`, then `sat -tempinduct -prove-asserts -set-init-zero -set-at 1
rst_n 0 -seq 1 -maxsteps 8`; `--src DIR` for another RTL copy; prints `formal_ok`). Four obstacles, each found by a
failed run: `bind` is a syntax error in this yosys (Yosys 0.71 WebAssembly), so a wrapper plus `expose`;
`$mem_v2` has no SAT model until `memory`; with `-set-init-undef` the induction step failed up to length 8 (undefined
values admit impossible states), with `-set-init-zero` it proves at length 1; the WebAssembly yosys cannot open
`/tmp`, so planted copies live in `loop/.build/` (gitignored). README section "Formal checks". Throwaway: three
planted faults in copies (`txf_push = fifo_we`, `rxf_pop = rx_pop_host`, status TX full and empty swapped). No RTL,
test or bench change.
**Measured:** `fifo_props.sv` proven: base case and induction step at length 1, 84700 variables, about 1 s. Planted
faults: push while full and RX pop while empty: induction fails at every length to 8 (no proof); status swap: a
counterexample in the base case at step 1. `src/` 3/3; explore/pio not re-run (no change under `test/` or `src/`;
105/105 at R113); `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: the first formal proof on D1, on the real RTL, with the tool already installed.
**Lesson:** candidate C30: when an induction proof fails with undefined-value modelling on, rerun with defined
initial values before strengthening invariants; the failure may be states with x that cannot occur.
**Inbox:** none open.
**Next:** R116 (V2): FIFO order: a scoreboard in the wrapper (an arbitrary chosen word index, its data on push and on
pop) proving every word leaves the TX and RX FIFOs unchanged and in order.

---

## R114 · 2026-12-20 21:16 · REVIEW · C0 closed (done); V2 formal checks chosen
**Hypothesis:** If this review closes C0 on its evidence and picks formal checking as the work between reviews, then
the remaining Explore steps raise verification depth (scoring item 4, the one kind of checking D1 lacks) while
held-out models keep coming one per review, because rule 5 allows models only in reviews and C0 left promotion a
rehearsed copy.
**Why a review now:** R114 is a multiple of 6, and C0 used its budget (4 of 4).
**Did:** Read R109-R113; INBOX empty (rechecked); CI through curl: R112's `test` and `docs` green, R111-R113's gds
runs in progress, none red. DIRECTIONS: **C0 done** with its outcome (dry run, assembler, program files, datasheet,
all rehearsed in the promoted tree; left for the day: the commit, README's top paragraph, the docs action on the
new `docs/info.md`). Feasibility probe for formal checking: a toy counter property proved by induction with
`yowasp-yosys` (`read_verilog -formal; prep; chformal -lower; sat -tempinduct -prove-asserts`; without `chformal
-lower` the `$check` cells have no SAT model). **V2** written before starting: hypothesis (FIFO bounds and status
agreement, FIFO order, PC range and stalls, CTRL freeze, each proven by induction on the unchanged RTL with a planted
fault), steps R115-R118, done when, budget 4 (+1 spare), exit rule (bounded depth if induction will not close; no
RTL change). FUNDAMENTALS (last reviewed R114): clarity evidence from C0 and the formal-checking gap. LESSONS: C29
stays a candidate (one case); nothing else new from R110-R113. STATUS. No held-out model this review: it began 67
minutes into the session, and a model with self-tests and mutation checks is a full step; the R120 review adds one.
No code, bench or test change.
**Measured:** nothing new (a review). C0 in numbers: explore/pio 102 -> 105 tests (three text and datasheet tests),
promoted tree GL subset 14/14 + text tests 3/3 + D0 3/3, six `.pio` files, zero RTL change since `c09d6df`.
**Result:** done. C0 closes; V2 starts at R115.
**Lesson:** none new (C29 stays a candidate).
**Inbox:** none open.
**Next:** R115 (V2): `explore/pio/formal/` harness and `run.sh` proving the TX/RX FIFO bounds and that the status
byte agrees with them, with one planted fault that the proof catches.

---

## R113 · 2026-12-20 20:55 · WORK · C0 promotion readiness (step 4: D1's datasheet draft)
**Hypothesis:** If D1's `docs/info.md` is drafted now from the README tables, with a "How to test" written as exact
host bytes and a test that checks its listing and frames against the UART tests, then promotion installs a datasheet
that is correct on the day and cannot drift later, because every number a reader would type comes from the code.
**Did:** INBOX empty; CI through curl: R112's runs queued, R111's `test` and `docs` green, gds in progress, none
red. New `explore/pio/docs/info.md` (kept outside `docs/`, which describes `src/` until promotion): How it works
(the engine, the 11 held-out protocols, real build numbers from R099: 60 MHz with +3.6 ns, 15765 cells, 23 %, GL
subset), pins, host commands, status byte, registers, the ISA with each instruction's text form, programs as text
with the 13-word UART listing, the protocol table with instruction counts; How to test (stop, load, registers,
start, send "Hi", check the status byte), each frame as bytes; External hardware. `test.py`:
`test_info_md_examples` (the three datasheet headings; the listing assembles to `uart_tx_program()`; the five frames
equal `write_reg`/`write_imem`/`write_fifo` of the UART test's program and registers). `tools/promote.sh` writes it
to `docs/info.md` without the draft note and runs the three text tests in the promoted `test/`. `loop/PROMOTION.md`
row. Throwaway: a planted fault (SHIFTCFG 03 -> 01 in the doc's register frame). No RTL, builder or bench change.
**Measured:** `test_info_md_examples` passes; the planted fault fails it. explore/pio 104/104 -> 105/105 (1066 s);
`src/` 3/3; promote.sh: GL subset 14/14, text tests 3/3, D0 3/3, `promote_ok=1`, `docs/info.md` without the note;
`git diff c09d6df -- explore/pio/src` empty. Not checked: the TT docs action on the draft (it runs on `docs/` only,
after promotion).
**Result:** worked: C0's four steps are done (dry run, assembler, program files, datasheet), all rehearsed in the
promoted tree.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R114 review (a multiple of 6; C0's budget is used): score C0 against its exit criteria, judge C29, pick the
last Explore steps before 2027-01-01 (candidates: a held-out model, the README top paragraph, docs for the write-up).

---

## R112 · 2026-12-20 20:34 · WORK · C0 promotion readiness (step 3: example programs as text files)
**Hypothesis:** If the main example programs live as `.pio` files whose `.define` lines are their parameters, then
each file assembles, with its defaults and with every parameter set the other tests use, to exactly the words of the
builder those tests load, and the promoted tree finds them as `../programs` from `test/`, because R111 showed every
builder word has a text form.
**Did:** INBOX empty; CI through curl: R111's runs in progress, none red. New `explore/pio/programs/`:
`uart_tx.pio` (CPB, with A, B, REST derived), `uart_rx.pio`, `spi_master.pio` (MODE, HALF; CPOL, CPHA and the
side levels derived with `//` and `%`, since there is no XOR), `i2c_master.pio` (HALF), `ws2812.pio` (T1-T3) and
`can_rx_full.pio` (moved from R111's string; `CANRX_FULL_TEXT` now reads the file). Each header gives the register
settings the tests use and the host's word format. `pioasm.assemble_text`: a value in `defines` now replaces the
text's `.define` of that name (a file's `.define` lines are its defaults); a name defined twice in the text is still
refused. `test.py`: `PROGRAMS_DIR` (`../programs` from `test.py`), `PROGRAM_FILE_CASES` (23 cases),
`test_program_files` (also fails if a `.pio` file has no case). `tools/promote.sh` copies the folder to `programs/`
and, in the default mode, also runs `test_asm_text` and `test_program_files` in the promoted `test/`.
`loop/PROMOTION.md` row; README ("Example programs as text"). Throwaway: two planted faults (a stray `extra.pio`;
`[HALF - 2]` -> `[HALF - 1]` in `spi_master.pio`). No RTL, builder or bench change.
**Measured:** 23 of 23 cases equal (UART TX at 521 and 600 clocks per bit; UART RX; SPI modes 0-3 x HALF 3, 4, 9
and the default; I2C HALF 2, 4, 150 and the default; WS2812 24/24/26 and 36/12/26; the 64-word CAN receiver).
Sizes 13, 10, 11, 23, 9, 64 words. Both planted faults caught (the stray file by the coverage check, the delay at
word 7). explore/pio 103/103 -> 104/104 (1045 s); `src/` 3/3; promote.sh: GL subset 14/14, text tests 2/2, D0 3/3,
`promote_ok=1`; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: D1's designed protocols, one held-out protocol and the CAN receiver are readable text files
that are proven to be the programs the tests run.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R113 (C0): draft D1's `docs/info.md` (pins, host commands, ISA, program text, loading a program, the
example programs) as a file outside `docs/` (e.g. `explore/pio/docs_info_draft.md`) so `docs/` keeps describing
`src/` until promotion; `promote.sh` puts it in place.

---

## R111 · 2026-12-20 20:10 · WORK · C0 promotion readiness (step 2: the text assembler)
**Hypothesis:** If `pioasm.py` gains a PIO-like text assembler (labels, `side`, `[delay]`, constants and expressions)
and a disassembler that decodes the bits itself, then the canonical 64-word CAN receiver written as text assembles
to exactly the builder's words, and disassemble -> assemble is exact on every builder program and on random words,
with no RTL or builder change, because every D1 field has a name or a `.word` fallback.
**Did:** Preflight: no lock, clean tree, up to date; INBOX empty; `gh` still logged out, CI read with curl (R110's
`test`, `docs` and `gds` green). Advisor consulted: put the parser in `pioasm.py` (promote.sh copies only `test.py`,
`pioasm.py` and `tb.v`), make the round trip non-tautological with a disassembler and V1's random programs, keep
the CAN text in `test.py` this step (files on disk are R112's). `explore/pio/test/pioasm.py`: `assemble_text(src,
defines)` -> (words, labels), `AsmError` with line numbers, `disassemble_word`/`disassemble` (`.word` for any field
with no name: JMP cond 6-7, OUT dest 5-7, IN source 4-7, opcodes 7-14, nonzero unused bits). `test.py`:
`CANRX_FULL_TEXT`, `asm_builder_programs()` (44 programs with the tests' parameters), `test_asm_text` (not in
`GL_TESTS`). New `tools/d1asm.py` (thin CLI: hex words, `--frame` for the WRITE_IMEM bytes, `-d`, `-D`). README
section "Program text" with every difference from RP2040 PIO assembly. Found while trying the CLI: `//` as an inline
comment broke `[CPB // 256]`; comments are now `;` (or `//` at the start of a line). Throwaway, not committed: three
planted faults (a delay typo in the CAN text, `!x`/`x--` swapped in the name table, the disassembler printing 32 as
31). No RTL, builder or bench change.
**Measured:** CAN receiver text: 64 words, equal to `canrx_full_program(420, err_drain=True, delim_check=True)`,
labels past 31 (DRAIN at 61). Round trip exact: 44 builder programs (952 words, none needing `.word`), 2000 random
64-word programs (99745 of 128000 words in named forms; V1 draws unnamed fields on purpose, about 22 %), 50000
random 24-bit words. Planted faults: all three caught; the swapped names only by the CAN text (the round trip
reads the same table). `test_asm_text` 1.3 s. explore/pio 102/102 -> 103/103 (1078 s); `src/` 3/3; promote.sh
rehearsal: GL subset 14/14, D0 3/3, `promote_ok=1`, and `tools/d1asm.py` finds `test/pioasm.py` in the promoted
tree; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: every D1 program the suite builds has an exact text form, and the text tool and the tests share
one implementation.
**Lesson:** candidate C29: a round trip through one shared table cannot catch an error in that table; pair it with
an independently written source.
**Inbox:** none open.
**Next:** R112 (C0): example programs as `.pio` files (UART TX and RX, SPI master, I2C master, the CAN receiver)
that the tests load and compare word for word with the builders; `promote.sh` copies them.

---

## R110 · 2026-12-20 18:25 · WORK · C0 promotion readiness (step 1: checklist and dry run)
**Hypothesis:** If a script builds the tree the promotion produces in a scratch folder (D1 in `src/` and `test/`, D0
kept under `explore/d0/`, `info.yaml` updated) and runs the suites there, then every file promotion touches is known
and tested before 2027-01-01, and the only edits D1's harness needs are the Makefile's header and `PYTHONPATH`,
because `tb.v` and the top module are already the same as `src/`'s.
**Did:** INBOX empty; CI through curl: R108's `test` and `docs` green, gds runs in progress, none red. New
`tools/promote.sh [out_dir] [--full]` (WSL; refuses any folder outside `/tmp`; copies the working tree without
`.git` or build output; moves D0 to `explore/d0/` and rewrites its Makefile's `PYTHONPATH`; copies D1's RTL, tests,
`pioasm.py` and Makefile (header and `PYTHONPATH` for depth 1); rewrites `info.yaml`'s `source_files` and pinout;
runs D1's GL subset (or `--full` the whole suite), D0's tests and `loop/synth.sh`; ends `promote_ok=1`). New
`loop/PROMOTION.md`: what changes and why, what CI then runs (workflows unchanged: `test.yaml` runs D1's whole suite,
the GL job takes `GL_TESTS`), the day's steps (including `git diff c09d6df:explore/pio/src HEAD:src`), and two open
points for Converge (what to do with `explore/pio/` afterwards; rule 6's RTL directory becomes `src/`). DIRECTIONS
(C0 progress), STATUS. Nothing under `src/`, `test/` or `explore/pio/` changed.
**Measured:** rehearsal: promoted `test/` GL subset 14/14 in 16 s wall; full suite 102/102 (1057 s); `explore/d0/test` 3/3;
`info.yaml` diff as intended (3 source files; HOST_SCK/MOSI/CS_N, HOST_MISO, ENGINE_PIN0-7). Local area of the
promoted `src/` 12524 cells, 2207 flip-flops; the byte-identical files in `explore/pio/src` give 12553 (checked in the
same tree: the source path alone moves generic-gate synthesis by 29 cells, 0.2 %). `src/` 3/3 (unchanged).
**Result:** worked: promotion is a known, scripted set of moves and two Makefile lines; D1's suite needs no other
change to run as `test/`.
**Lesson:** none new; L3 and L11 gain a detail (compare local counts only from the same folder), noted in
PROMOTION.md.
**Inbox:** none open.
**Next:** R111 (C0): a text assembler in `tools/` (labels, `side`, `[delay]`) with a round-trip test: every program
builder's words equal its assembled text, starting with the 64-word CAN receiver.

---

## R109 · 2026-12-20 18:00 · WORK · P1 full CAN receiver on D1 (extra step: the CRC delimiter checked before the ACK)
**Hypothesis:** If DRAIN's last JMP gives way to the 63 -> 0 wrap and the freed word checks on the Z path that the CRC
delimiter is recessive before the ACK, then a dominant delimiter (a form error) is no longer ACKed, every R107 check
still passes, and some of the early ACKs at +6 % go away, because a frame misread past the rate limit ends its list
on an arbitrary bit.
**Did:** INBOX empty. `explore/pio/test/test.py`: `canrx_full_program(..., delim_check)` (Z path's ACK jump goes to
ACKZ: `JMP ACK PIN`, falling through into ERR on a dominant delimiter; DRAIN loses `JMP START`; the builder asserts
64 words and DRAIN's last word at 63). Test `test_canrx_full_delim_check`: model at 0, +-3.2 %; RTL R107's three
unstuffed frames at 0 and +-3.2 %; `CANFULL_FORM_FRAMES` (0x2A5 [0x7E, 0x55] with `crc_delim=0` among the 8, its
delimiter after a 0); and frame 0x7FF with `crc_delim=0` (its delimiter after a 1). Throwaway, not committed: the
planted fault (the test on R107's program), the after-1 case on both programs, a rate sweep. My first version built
the expected bits without each frame's `rtr` keyword (frame 7 is an RTR frame): a test bug, fixed before measuring.
README row, DIRECTIONS (P1 R109), STATUS. No RTL or bench change.
**Measured:** 64 of 64 words. R107's checks: unchanged (3 error words, good frames exact and ACKed, no pull outside).
Dominant delimiter after a 0: frame read to its end, not ACKed, the error word right after its last chunk, the next
6 frames exact and ACKed; R107's program ACKs it (the planted fault, fails the test). After a 1: that frame and the
next lost and not ACKed (the engine takes the ACK slot as a chunk, then the EOF as a stuff error), the rest exact, no
pull outside a slot, the same on R107's program. Model: 0, +-3.2, +3.5, -4.5 % received; +4, -5 % lost (as before).
RTL +5.5 % and +6.5 %: no pull outside; +6 %: the same two early pulses as R107; +7 %: one. explore/pio 101/101 -> 102/102 (1054 s);
`src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** partial, as expected for one word: the form error after a 0 is now refused (a real CAN rule R107 broke),
at no cost in tolerance. The early ACKs past the rate limit are not touched: they follow a recessive sample, so only
a CRC check (no XOR on D1) would stop them. P1 is closed; the memory is full.
**Lesson:** none new (L18 again: the last word of a full memory buys one check, not a class of them).
**Inbox:** none open.
**Next:** R110 (C0): the promotion checklist and a dry run that builds the promoted tree in a scratch folder and
runs D1's suite there, `src/` untouched.

---

## R108 · 2026-12-20 17:55 · REVIEW · P1 closed (done); C0 promotion readiness chosen
**Hypothesis:** If this review closes P1 on its evidence, merges the recovery candidates into one lesson and picks
promotion readiness as the next direction, then the 11 Explore days left go to making the 2027-01-01 promotion a
mechanical copy with readable program sources, the one remaining prep Converge cannot afford to do slowly.
**Why a review now:** R108 is a multiple of 6, and P1 used its budget (6 of 6).
**Did:** Read R103-R107; INBOX empty (rechecked); CI read with curl (`gh` still logged out): R107's runs queued or in
progress, every finished run green (gds of R105 `fa2a9ca` green). explore/pru 64/64 re-run with R107's suite (no
change there). DIRECTIONS: **P1 done** with its outcome (all three of destuff, resync and ACK in 53 words; 64 with
fail-safe recovery, the canonical listing; limits: no CRC, early ACK past +6 %), plus one extra step (R109: the spare
word as a recessive-delimiter check before the ACK, since it is the one hazard left and costs one step). **C0**
written before starting: hypothesis, steps (R110 checklist and dry run without touching `src/`, R111 text assembler
with a round-trip test, R112 example programs as text, R113 `docs/info.md` for D1), done when, budget 4, exit rule
(no RTL change). LESSONS: C27 and C28 merged into **L29** with R106 (three failure modes of one program, each seen to
fail); C25 and C26 stay candidates. FUNDAMENTALS (last reviewed R108): the summary's "needs a third counter" marked
superseded; the full-receiver question answered (yes; on D1 a counter can be traded for words; the remaining limits
are the full memory and no XOR). STATUS. No code, bench or test change.
**Measured:** nothing new (a review with no code). P1 in numbers: 53 / 57 / 64-word receivers, explore/pio 93 -> 101
tests, tolerance +3.5 / -4.5 % on the RTL, zero RTL change since `c09d6df`.
**Result:** done. P1 closes with R109; C0 starts at R110.
**Lesson:** L29 (promoted from C27 and C28).
**Inbox:** none open.
**Next:** R109 (P1, extra step): DRAIN's last JMP replaced by the 63 -> 0 wrap, the freed word checks the CRC delimiter
is recessive before the ACK (Z path); measure +6 % and keep every R107 test passing.

---

## R107 · 2026-12-20 17:15 · WORK · P1 full CAN receiver on D1 (step 5: the error path fails safe)
**Hypothesis:** If both error exits push a word the host can tell from any chunk (chunks capped at 31 bits, so a
chunk word has bit 0 = 0, and the error word is 1) and then drain the TX FIFO themselves up to the 0 that ends the
frame's list, then a broken frame costs only itself: no stale chunk length for the next frame and no pull outside an
ACK slot, at +5 % and with injected stuff errors, for 7 words (57 -> 64) and no RTL change.
**Did:** Preflight: no lock, clean tree, up to date; INBOX empty; `gh` still logged out, CI read with curl (R106's
`test` and `docs` green, gds in progress). Read the RTL first: a CTRL restart resets only the PC and the delay
counter, not the FIFOs, so R106's stop-and-restart cannot clear stale words. Advisor consulted: drain to the list's
own 0 in the program (no host restart), keep every default byte-identical (opt-in `err_drain` and `cap`), inject
errors with `stuffing=False`, plant the old jumps back to show the test fails. `explore/pio/test/test.py`:
`canrx_full_program(idle_ticks, err_drain)` (ERR: `SET Y 1; IN Y 32; PUSH`; DRAIN: `PULL; OUT X 32; JMP X-- DRAIN;
JMP START`; the SF and NE exits go to ERR), `cap` (default 32) through `canfull_chunks`, `_decode`, `_ok`,
`_model_run`, `_chunks_from_word`, `_frame_bits`, `canfull_session` (the safe host: on the error word it drops the
frame and queues 0 and 7 only if it never had the frame's chunk 1) and `canfull_check_safe(frames=)`. Tests
`test_canrx_full_error_drain` (model at 0, +-3.2 %; RTL at 0, +-3.2 % with `CANFULL_ERR_FRAMES`: the 8 frames plus
ident 0x000 unstuffed (dominant-stuff exit in chunk 1, before any list), 0x555 [0x0F, 0xC1] (6-recessive exit in
chunk 3) and 0x2A5 [0x7E, 0x55] (in chunk 2)) and `test_canrx_full_error_rate_limit` (+5 %). Throwaway, not
committed: two planted faults, a sweep and a diagnostic. README row, DIRECTIONS (P1 R107), LESSONS (candidate C28),
STATUS. No RTL or bench change.
**Measured:** 64 of 64 words. RTL with 3 broken frames among 8 good ones, at 0 and +-3.2 %: 3 error words, the
broken frames not ACKed, every good frame exact and ACKed, no pull outside a slot (62 s). +5 %: 3 error words, 5
frames out, every pull inside a slot (R106's 57 words: stale words, one pull outside). Planted faults: error exits
back to START -> 0 error words, fails; error word but no drain -> 8 error words (stale lengths cascade), fails.
Model sweep of the 64-word program with 31-bit chunks: received at 0, +-1.6, +-3.2, +3.5, -4.0, -4.5 %; lost at +4.0,
+4.5, +-5 % (R103's points). Late host (R106's safe host) by 2600 and 12000 clocks: one frame lost, 7 exact and
ACKed, no pull outside. RTL -5 % and -6 %: 8 ACKs inside their slots, but at -5 % the last frame is decoded wrong
(ACKed while corrupt). RTL +6 %: 5 error words and 2 pulls outside a slot, 5 and 11 bits before the real slot: a
misread frame that hits no error exit ends its list early and is ACKed. explore/pio 99/99 -> 101/101 (961 s); `src/` 3/3;
explore/pru not touched; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked for the error exits: a stuff error now costs one frame and leaves nothing stale, at the nominal
rate, at +-3.2 % and at +5 %. Not fully safe past the rate limit: at +6 % a frame misread without a stuff error is
ACKed early, because the receiver checks neither the CRC (no XOR on D1) nor the frame's form. That is outside the
+-3.2 % two CAN nodes may differ by, so it is a documented limit, not a P1 failure.
**Lesson:** candidate C28: before a recovery relies on a restart, check which state the restart clears (D1's leaves
both FIFOs, ISR, OSR, X and Y as they were).
**Inbox:** none open.
**Next:** R108 review (a multiple of 6): close P1, choose the canonical CAN program (53 words, or 64 with idle wait
and error drain), and decide whether the one spare word (DRAIN's last JMP replaced by the 63 -> 0 wrap) buys a
recessive-delimiter check before the ACK.

---

## R106 · 2026-12-20 16:45 · WORK · P1 full CAN receiver on D1 (step 4: a late host fails safe)
**Hypothesis:** If the host, once it knows it is past its deadline, stops and restarts the engine instead of writing
(the engine is then waiting at PULL with side-set 0, so stopping it cannot leave the bus pulled), and START first
waits for a recessive run longer than stuffing allows inside a frame, then a late host costs exactly one frame: the
next frames exact and ACKed and no pull outside an ACK slot, for about 4 more words and no RTL change.
**Did:** Advisor consulted first: keep the wait off the ACK path (only 11 recessive bits between frames); choose the
threshold from frame structure; check the program's own error paths for the same hazard first; keep R103's program
and every existing assertion as they are (a variant); order stop, restart, then the 7; sweep the boundary. Error
paths checked first with R105's pull log on R103's program (throwaway): +4 %, +4.5 %, -5 %, -6 % no pull outside a
slot; +5 % two (the 6-equal-bits path to START mid-frame). `explore/pio/test/test.py`: `canrx_full_program
(idle_ticks)` (default 0 = R103's 53 words, unchanged; 420 = 57 words: SET X 139, a 3-tick poll loop that restarts on
a dominant level, then FRAME, where the ACK now jumps; with 0 FRAME is START, so the encoding is identical),
`canfull_model_run(program=)`, `canfull_chunks_from_word` and `canfull_frame_bits` (the host works from chunk 1's
RTR and DLC alone), `canfull_session(program, late, give_up)` with the safe host, `canfull_check_safe`, and tests
`test_canrx_full_idle_start` (model at 6 rates; RTL 0, +-3.2 %) and `test_canrx_full_safe_host` (late on frame 2
by 2400, 2600, 3400, 12000). README row, DIRECTIONS (P1 R106 and R107), STATUS. No RTL or bench change.
**Measured:** 57 of 64 words. Model: the variant passes and fails at the same rates as R103's (0, +-3.2, +3.5, -4.5 %
ok; +4, +5 % lost). RTL, safe host giving up at 2400 clocks, late on frame 2 by 2600-3600 (steps of 200), 4000 and
12000 clocks: aborted 1, frames 0, 1, 3-7 exact, ACKs all but frame 2, no pull outside a slot (R105's host at 3400:
0 frames right, 5 of 7 pulls outside). Error path with the variant: +4 % one frame lost and no pull outside; +5 %
two frames right, then stale chunk words, one pull outside a slot. New tests 45 s and 63 s. explore/pio 97/97 ->
99/99; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked for the late host: one late answer now costs one frame and never touches other frames. Partial
overall: the program's own error path still leaves the host's queue stale (only seen past the rate limit, +5 %).
**Lesson:** C27 gains its remedy: a host-fed program needs a recovery the host can run without the engine's
cooperation (stop, restart, a START that resynchronises on its own), and the harness must log every drive of a
shared line against where it is allowed, not only the final words.
**Inbox:** none open.
**Next:** R107 (P1): make the error path fail safe too: it tells the host (for example by pushing a word that
cannot be a chunk: an n-bit chunk has 0 below its n bits, but a 32-bit chunk can be any word, so cap chunks at 31
bits or find another signal; count the words first), and the host restarts as for a late host; test at +5 % and with an injected error frame: no pull outside a slot. Then R108 review.

---

## R105 · 2026-12-20 16:20 · WORK · P1 full CAN receiver on D1 (step 3: start-up and the host deadline)
**Hypothesis:** If the full receiver starts from reset with no host, it stores frame 1's chunk 1 and then waits at
PULL without ever driving the bus (every instruction before the ACK has side-set 0); and a host later than the
chunk-2 deadline (8 bit times, 3840 clocks, less its read time) loses frames, because the engine waits at PULL past
the bits it should have sampled. What a late host does after that (one frame lost, or more) is the open question.
**Did:** INBOX empty (rechecked). `canfull_session` gains `host_delay` (clocks between reading a frame's chunk 1
and queuing its chunk words), `with_host=False` (no TX word at all) and `log` (every clock the design pulls the line,
and each frame's ACK slot); `canfull_pull_runs` turns the pulls into pulses, each marked inside or outside its slot
(+-700 clocks). New tests: `test_canrx_full_no_host` and `test_canrx_full_host_deadline` (3000 clocks late: all 8
exact and ACKed, every pulse inside a slot; 4000 late: frames lost). Found on the way and fixed before measuring: my
first no-host run had a host after all, because the parameter `host` was overwritten by `host = await reset(dut)`
(renamed `with_host`); that wrong run is the proof the no-host check can fail (with a host, 8 ACK pulses). Measured
with a throwaway sweep of the delay (2000, 3000, 3400, 4000, 6000, 12000 clocks). README row, DIRECTIONS (P1 R105
and the R106 plan), LESSONS (candidate C27), STATUS. No RTL or bench change.
**Measured:** no host: 1 RX word (frame 1's SOF..DLC, exact), no pull, no ACK across 8 frames. Host delay 2000 and
3000 clocks: 8/8 exact and ACKed, 8 pulses all in slot. 3400: 0 of 7 decoded frames right, 1 of 8 ACKed, 7 pulses
of which 5 outside a slot (frame 1's ACK one bit late). 4000: 0 ACKed, 7 pulses all outside a slot; 6000 and 12000
the same pattern. New tests 11 s and 29 s. explore/pio 95/95 -> 97/97; `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty.
**Result:** partial: start-up is safe, but a late host is not just a lost frame: the engine resumes a bit late and
out of step with the host's chunk queue, every later frame is lost and the receiver pulls the bus for a whole bit in
the middle of other frames. On a real bus that is a bit error that destroys other nodes' frames, so it needs a fix
before the receiver is shown as a working node.
**Lesson:** candidate C27: a program that blocks on the host mid-transfer turns a late host into wrong output; give
every host-fed program a deadline test with a late host (the from-reset check, L25, cannot see it).
**Inbox:** none open.
**Next:** R106 (P1): make a late host fail safe with no RTL change: the host knows when it read chunk 1, so past its
budget it stops and restarts the engine instead of writing (the engine is then waiting at PULL, side-set 0), and
START waits for 11 recessive bits so a restart mid-frame cannot take a data edge as SOF; test with 4000 and 12000
clocks late: the late frame lost, the next frames exact and ACKed, no pulse outside a slot.

---

## R104 · 2026-12-20 16:05 · WORK · P1 full CAN receiver on D1 (step 2: the program on the RTL)
**Hypothesis:** If R103's 53-word program runs on the RTL with the bench's `CanSender` and the design's pin 0 sharing
one open-drain bus, the 8 frames come out exact and ACKed at 0 and +-3.2 % and the rate limit falls where the model
put it (+4 % lost, -4.5 % kept), because the model already matches the RTL clock for clock on every instruction
(R100) and the only new parts are the testbench's bus and host.
**Did:** Preflight: no lock, clean tree, up to date; INBOX empty; `gh` still logged out (HTTP 401), so CI was read
with curl: R103's `test` and `docs` green, its gds in progress; every earlier run green. `explore/pio/test/test.py`:
`canfull_session` (bench `OpenDrainLine` with `design_puller` on pin 0, observed on pin 1; `CanSender` pulls the same
line and reads the ACK slot from it; host polls status back to back, reads every RX word, queues a frame's chunk
words plus the next frame's 7 once it has read chunk 1, one word whenever the TX FIFO is not full; any pin other than
pin 0's direction driven fails), `test_canrx_full` (0, +3.2, -3.2 %) and `test_canrx_full_limit` (5 % slow must be
lost). Throwaway checks, not committed: a sweep of 8 rates on RTL and model side by side; the ACK side-set planted
out (side=0), which fails `test_canrx_full` with all 8 ACKs missing. README program row, DIRECTIONS (P1: done-when
met), STATUS. No RTL or bench change.
**Measured:** RTL, R071's 7 frames + the 10-bit-gap frame back to back: all 8 exact SOF..CRC delimiter, no stray
word, all ACKed at 0, +-1.6, +-3.2, +3.5, -4.0, -4.5 %; lost at +4.0, +4.5, -5.0, +5.0 % (frames good/ACKed 7/7 or
7/8). The model gives the same pass/fail at every point. New tests 46 s and 13 s of wall time. explore/pio 93/93 ->
95/95; `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: P1's done-when is met. D1 destuffs, resynchronises and ACKs a CAN 2.0A frame in 53 of 64 words
with zero RTL change since the freeze, tolerance +3.5 / -4.5 % (two CAN nodes may differ by about 3.2 %). Caveat
kept: no CRC check (D1 has no XOR), so it ACKs a corrupt frame; not a full CAN node, and not a held-out pass (CAN is
listed as a transmitter).
**Lesson:** none new; L21 held again (a program checked on the model first passed on the RTL on its first run, and
the rate limit landed at the same points).
**Inbox:** none open.
**Next:** R105 (P1): start-up and host margins (L24, L25): from reset with no chunk word queued, and a host slower
than the chunk-2 deadline (8 bit times): what the receiver does, and that it recovers on the next frame.

---

## R103 · 2026-12-19 16:55 · WORK · P1 full CAN receiver on D1 (step 1: the listing, counted and run on the model)
**Hypothesis:** If the resync timeout counter R089 said D1 lacks is replaced by an unrolled chain of polls (two words
each, since JMP tests only pin = 1) shared by every path after a recessive sample, then R089's ACK row (host-fed
chunks in X, the run in Y, the last bit in the PC) plus resync fits in about 50-60 of 64 words and keeps a relative
rate offset of at least 3.2 %, because 8-tick polls (64 clocks) cost under 0.07 bit of phase against the 0.5 bit a
10-bit edge gap leaves.
**Did:** Advisor consulted first: write the listing as code (`len()` is exact, hand counts run high, L18) and check
it on the pure-Python model only; one shared chain; fixed chunks by SET X; the ACK loopback in `explore/pio/test`,
not the bench; state the no-CRC caveat. `explore/pio/test/test.py`: a label assembler (`assemble`),
`canrx_full_program` (53 words, every instruction's tick written beside it), host helpers (`canfull_chunks`,
`canfull_decode`, `canfull_expected`), `canfull_model_run` (sender at a fractional rate ANDed with the chip's
side-set drive through a 3-clock loop delay; host reading one word per 400 clocks, answering 2000 clocks after a
frame's chunk 1, TX FIFO capped at 4) and `test_canrx_full_model`. Two harness bugs found on the way, neither in the
program: the ACK slot is `len(wire_bits) - 9`, not 10, and the model's RX list is the 4-deep FIFO, so the host must
drain it. README program row, DIRECTIONS (P1 progress), STATUS (the stale GL-subset and host-assisted questions
removed: answered by R099 and moot since D1 was chosen). No RTL change.
**Measured:** 53 of 64 words (hand count before coding: 53). Model, R071's 7 frames + the 10-bit-gap frame back to
back: every bit SOF..CRC delimiter exact and all 8 ACKed at 0, +-1.6 %, +-3.2 %, -4.0 %, -4.5 %; +4.0 % and +5.0 %
lost (asymmetric: a slow sender's edge comes after the last useful poll). Sample points 0.43-0.50 bit into each
bit at 0 % (the poll estimate puts resynced samples up to 32 clocks early). explore/pio 92/92 -> 93/93; `src/` 3/3;
`git diff c09d6df -- explore/pio/src` empty (full suite 826 s). Session note: the PC slept twice during this step's
final suite run (about 2.5 h, then about 20 h), so it is committed 2026-12-20 15:58, far past the 2-hour mark in wall
time; no further step was started.
**Result:** worked on the model: D1 does destuff, resync and ACK together with no third counter, 11 words to spare.
The RTL run (R104) decides it.
**Lesson:** candidate: a timeout counter can be traded for words when the wait is short and bounded: unroll the polls,
share one chain between every context, and keep the context in a counter that is already there (Y == 0 here).
**Inbox:** none open.
**Next:** R104 (P1): the program on the RTL with the bench `CanSender`, the design's pin 0 looped into the bus; the
8 frames exact and ACKed at 0 and +-3.2 %, and a failing limit kept as a test.

---

## R102 · 2026-12-19 16:52 · REVIEW · V1 closed; P1 (full CAN receiver on D1, frozen ISA) chosen
**Hypothesis:** If this review closes V1 on its evidence and picks the full CAN receiver on D1 with a paper count
first, the remaining Explore days go to the one protocol class D1 has not done, without an RTL change unless a
count shows none can fit, which then goes to Yousef.
**Why a review now:** R102 is a multiple of 6, and V1's "done when" was met at R100.
**Did:** Read R097-R101; INBOX empty (rechecked); CI read with curl (`gh` still logged out): R101's runs were queued,
none red. DIRECTIONS: **V1 done** with its outcome (three kinds of checking beyond directed tests, each seen to
fail; not done: formal, D2, random tests at gate level); **P1** written before starting (hypothesis: an unrolled
edge search, two words per poll because JMP tests only pin = 1, stands in for R089's missing timeout counter, about
50-60 of 64 words with at least 3.2 % tolerance; steps, inherits, done when, budget 6, exit rule that hands the RTL
question to Yousef). LESSONS: R100's and R101's candidates merged into L7 (coverage gate; a mutant behind a guard
needs a timing sweep); C25 and C26 stay candidates. FUNDAMENTALS (last reviewed R102): the verification evidence and
P1's open question. STATUS. No code, bench or test change.
**Measured:** nothing new (a review with no code). V1 in numbers: GL 14/14 on the real netlist; 2000 random programs
and 3000 random host frames with 0 mismatches; 6 of 7 planted faults caught, 1 equivalent; explore/pio 88 -> 92.
**Result:** done. P1 starts at R103.
**Lesson:** L7 widened (R100, R101).
**Inbox:** none open.
**Next:** R103 (P1): the paper count of the full receiver, word by word, with every path's timing.

---

## R101 · 2026-12-19 16:24 · WORK · V1 verification depth (step 4: D1's random host-port test)
**Hypothesis:** If random host frame sequences (TX writes while full, RX reads while empty, frames cut mid-word,
stop and restart, clock divider, program-memory writes while running, unknown commands, SCK at clk/8 to clk/12) run
against a transaction-level model of the port, the FIFOs and an echo program, every status byte, MISO byte and RX
word matches, because the directed tests cover each case once; a mismatch would be a real port fault.
**Did:** Preflight: no lock, clean tree, up to date; INBOX empty; `gh` still logged out (STATUS "Needs you"), so CI
was read through the public API with curl: `test` and `docs` green for R100 and its follow-up, gds in progress.
`explore/pio/test/test.py`: `test_random_host_frames` (300 frames, seed 101; `PIO_HOST_FRAMES`, `PIO_HOST_SEED`)
with `HostPortModel` (TX FIFO -> echo engine holding at most one word at its stalled PUSH -> RX FIFO, a queue of up
to 9 words; settled between frames, 100-160 idle clocks; stop drops the word at PUSH, since a restart begins with
PULL) and a coverage gate (drop while full, read while empty, both cut-short kinds, stop with a word at PUSH,
restart, register and imem writes while running, unknown command, status with both FIFOs full). The echo uses two
16-bit OUT/IN halves, since X is 16 bits. Mutation check in throwaway copies (`/tmp`): TX push ignores full -> fails
at frame 20; status bit 0 = level bit 1 -> frame 5; `bytecnt` not reset at CS high -> passes, equivalent (every
command byte resets it); RX pop asserted when empty -> passes, hidden by `rxf_pop = rx_pop_host & ~rxf_empty`
except when a PUSH lands between the host's load of an empty word and its first SCK edge. Added
`test_read_empty_push_race`: a PUSH swept one clock at a time over 160 start delays; the word must come out exactly
once across two reads, and both orders must be seen (the sweep crosses the load point). It catches that mutant
(word lost at a delay of 74). No RTL change. README, DIRECTIONS (V1 progress), STATUS.
**Measured:** explore/pio 90/90 -> 92/92 (new tests 12 s and 10-16 s; whole suite 1126 s); 3000 frames with seed
1: 0 mismatches, coverage complete (115 s); `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked: no port fault found, and 3 of the 4 planted faults are caught (the fourth is equivalent).
**Lesson:** candidate: a random test with settled timing cannot see races; when a mutant survives behind a guard,
look for the timing window where the guard does not cover it and sweep across it clock by clock.
**Inbox:** none open.
**Next:** R102 review (a multiple of 6): close V1 (done when met), then the full CAN receiver on D1.

---

## R100 · 2026-12-18 11:48 (committed 2026-12-19 16:25) · WORK · V1 verification depth (step 3: D1's random-program differential test)
**Hypothesis:** If random legal 64-word programs (every opcode, reserved ones included, random delays, side-set,
pin windows, clock divider, TX FIFO words) run on the RTL with random input pins, the pins equal the model clock
for clock and the RX FIFO holds what the model pushed, in a few thousand programs, because the directed suite
already checks every instruction against the model; a mismatch would be a real fault the directed tests missed.
**Did:** `explore/pio/test/test.py`: `test_random_programs_differential` (40 programs by default, seed 100;
`PIO_RANDOM_PROGRAMS` and `PIO_RANDOM_SEED` choose others). Each program from a fresh reset; word 0 is a SET of every
SET pin's direction so the first pin change aligns RTL and model; `uio_in` takes a random value held 1-24 clocks,
and the model sees the value written at capture falling edge i 3 clocks later (R010's loopback latency). The RX FIFO
is read after a stop; its first words must equal the model's pushes. `CoverEngine` tallies what ran, and the test
fails unless the programs covered every opcode, every JMP condition taken and not taken (6 and 7 never taken), the
PULL, PUSH and WAIT stalls, words 32-63 and the wrap from 63 to 0. Not in the GL subset (one program is about
16k clocks of host-port loading). Mutation check in a throwaway copy (`/tmp`, not the repo): stimulus one clock late
-> 21 of 40 programs differ; RTL OUT-to-Y dropped -> 3 of 40; RTL PUSH keeps the ISR -> 5 of 40; all three fail.
No RTL change (`git diff c09d6df -- explore/pio/src` empty). README, DIRECTIONS (V1 progress), STATUS.
**Measured:** explore/pio 89/89 -> 90/90 (the new test about 21 s); 2000 programs with seed 1: **0 mismatches**,
coverage complete (1024 s of simulation); the GL subset 14/14 at RTL; `src/` 3/3. Session note: the PC slept for
about 27 hours during this step (from 2026-12-18 about 12:00 to 2026-12-19 15:33), so it is committed late and this
session ends with it, well past the 2-hour mark in wall time.
**Result:** worked: no fault found in 2000 random programs, and the mutations show the test would see one.
**Lesson:** candidate: a random differential test needs a coverage gate as well as a mutation check; without the
gate, programs that stall at once on PULL or WAIT would pass trivially.
**Inbox:** none open.
**Next:** R101 (V1): a random test of the host port as well (random frame sequences: FIFO writes while full, reads
while empty, imem writes while running), or close V1 at the R102 review and start the full CAN receiver on D1.

---

## R099 · 2026-12-18 11:50 · WORK · V1 verification depth (step 2: D1's real 64-word build and GL subset)
**Hypothesis:** If the gds_explore build of the 64-word D1 (`c09d6df`, gl_test) finished, it meets 60 MHz with
setup slack a little below R046's +4.40 ns (bigger memory, longer fetch mux), about 15-16k cells, and the GL job
runs only the 14-test subset from `explore/pio/test/Makefile` and passes, because the RTL equals the model clock for
clock and the subset ran 14/14 at RTL.
**Did:** Preflight: no lock, clean tree, up to date; INBOX empty. CI: `test`, `docs`, `gds` green for R098 and its
follow-up (`src/` unchanged since R056, so main's gds numbers are R090's). Read gds_explore run 50164838288 with
`loop/ci_metrics.py` and recorded it (SCORE.csv R099). DIRECTIONS: D1's real-build line for the 64-word RTL; V1
revised to D1 only (Yousef's 2026-12-18 note parks D2, so its GL and random steps are dropped) and its progress.
README measurement row, STATUS. No RTL, test or bench change.
**Measured:** R046 (32 words, `e1c89ef`) -> R099 (64 words, `c09d6df`): P&R cells 10995 -> 15765, utilisation
16.0 % -> 23.2 %, synthesised 8346 -> 11980, flip-flops 1436 -> 2206, setup slack +4.40 -> +3.63 ns, hold +0.056 ->
+0.112 ns, precheck 10/10, **GL 14/14** (first gate-level run of any explore design). Build took 2 h 14 min, queued
behind main's gds runs. `src/` 3/3; `git diff c09d6df -- explore/pio/src` empty.
**Result:** worked as predicted. Yousef's stop rule (negative slack) does not fire; the GL job honours the Makefile
subset, so V1's exit rule does not fire either and no workflow input is needed.
**Lesson:** none new (R097's Makefile choice confirmed: the GL job takes `COCOTB_TESTCASE` from the design's Makefile).
**Inbox:** none open.
**Next:** R100 (V1): D1's random-program differential test at RTL (random legal programs and pin stimulus, RTL
against `pioasm.Engine` every clock).

---

## R098 · 2026-12-18 01:31 · INBOX · D1 chosen; D1's program memory to 64 words (a new ISA freeze)
**Hypothesis:** If D1's program-memory address grows from 5 to 6 bits (engine, host port, top) and JMP takes the
extra target bit from operand bit 8 (unused so far), every existing program keeps its exact encoding and timing, so
all 88 tests and every held-out program re-pass unchanged, and the area grows by about 3.3k cells (R017: about 103
per word), as Yousef asked.
**Did:** INBOX (Yousef, 2026-12-18): D1 is the Converge design, D2 parked, D1 gets 64 words as one step. RTL
(`explore/pio/src`): `pio_engine.v` AW = 6, `jmp_target = {arg[8], arg[4:0]}`, header comment; `host_spi.v` and
`project.v` AW = 6. Model and assembler (`pioasm.py`): AW = 6, `jmp()` puts target bit 5 in operand bit 8, the model
decodes it and masks JMP's condition to [7:5] (my first model change forgot that, so a jump past 31 was read as
condition 8, never taken; the new test caught it on the first run, against the RTL). New test `test_imem_64_words`
(64 words written in one frame, a jump to 40 and 50, traps in every word that must not run, the wrap from 63 to 0,
pins equal the model clock for clock). README (freeze note, ISA table, program memory, measurement row), DIRECTIONS
(D1: the Converge design; D2: parked), FUNDAMENTALS (decision noted above the Converge summary), STATUS (Needs you
cleared, the program-memory question answered), INBOX moved to Addressed with the answer.
**Measured:** explore/pio 88/88 -> 89/89 (every earlier test unchanged); `src/` 3/3. Local synthesis: 9173 -> 12553
cells (+3380), 1437 -> 2207 flip-flops (+770: 32 x 24 memory bits and two address bits). Real area and slack: from
the gds_explore build started after the push (with gl_test, running the R097 subset).
**Result:** worked as predicted (+3380 against about 3300). New ISA freeze: **`c09d6df`** (the R098 commit; recorded
by R098's follow-up commit). The build: gds_explore run 50164838288 (explore/pio, gl_test=true), started after the push. Held-out credit carries over (every held-out program re-passed on this RTL).
**Lesson:** none new (the binary-compatible encoding made "every test unchanged" a real check of the RTL change).
**Inbox:** Yousef's 2026-12-18 item answered and moved to Addressed.
**Next:** read the explore/pio build (area, slack, GL subset); then V1 on D1 (random differential test).

---

## R097 · 2026-12-18 01:19 · WORK · V1 verification depth (step 1 of 5: D1's gate-level subset)
**Hypothesis:** If D1's test Makefile selects a short subset only when GATES=yes, the `gds_explore` GL job runs one
model-exact test per program class on the real netlist in well under an hour, adding gate-level checking to D1 with
no workflow change and no change to the RTL runs.
**Did:** `explore/pio/test/Makefile`: `GL_TESTS`, 14 tests (square wave, input latency, UART TX, UART RX, SPI master
modes, SPI slave modes, I2C NACK, WS2812, Manchester TX encoded, JTAG, DMX512 exact, CAN TX exact, MDIO exact, I2S
exact), given to `COCOTB_TESTCASE` when GATES=yes (unless set) or GL_SUBSET=yes. First try used a regex in
`COCOTB_TEST_FILTER`: the run broke because cocotb's make rules put the value on the shell command line unquoted, so
`|` became a pipe; a comma-separated list in `COCOTB_TESTCASE` (deprecated in cocotb 2, still honoured by 2.1, which
`test/requirements.txt` pins) works. README (how the GL run is chosen), DIRECTIONS (V1 progress), STATUS. Not
triggered: the GL build. Before committing I found a new INBOX item (Yousef: D1 is the Converge design and gets a
64-word program memory, as one step before dependent D1 work, followed by one gds_explore build); building the
32-word RTL now would be stale within a step, so the GL subset rides on that build instead.
**Measured:** `make GL_SUBSET=yes` at RTL: 14/14 in 7.8 s (the full suite takes about 630 s). Full suite unchanged:
explore/pio 88/88; `src/` 3/3; `git diff e1c89ef -- explore/pio/src` empty. GL result: pending (with the 64-word build).
**Result:** partial until the build reports: the subset is in place and selects what it should at RTL; whether the
GL action honours it is the open part (the exit rule covers it if not).
**Lesson:** none yet (if the build ignores the subset, that is the lesson).
**Inbox:** one new item arrived during this step (D1 chosen; 64 words); handled from R098 (INBOX runs first).
**Next:** R098 (INBOX): D1's program memory to 64 words, a new freeze, then the gds_explore build with the GL subset.

---

## R096 · 2026-12-18 01:18 · REVIEW · B7 closed; V1 verification depth chosen
**Hypothesis:** If this review closes B7 with its limits stated plainly and picks a direction that adds kinds of
checking (scoring item 4) to both designs, the remaining Explore days improve the entry whichever design Yousef
chooses, without adding features the Converge choice might discard.
**Why a review now:** R096 is a multiple of 6, and B7's "done when" was met at R095.
**Did:** Read R094-R095. CI: `test` and `docs` green through R095; gds for R088-R095 queued or running, none red,
none finished since R087's (recorded at R090). DIRECTIONS: **B7 done**, with three caveats written into its outcome
(USB low speed covered for bit time only; D2's limit from 20 clocks per bit includes the bench host; D1's sustained
host bound is arithmetic). FUNDAMENTALS (last reviewed R096): the USB qualifier. LESSONS: R095's candidate merged
into L26 (receive beside R079's transmit), not a new candidate; C26 stays a candidate. Checked before choosing:
`gds_explore.yaml` runs the GL test through the design's own `test/Makefile` (TT's gl_test action with
`test-dir`, which uses GATES=yes), a file the loop may edit, and neither suite has a random test (grep). **V1**
written before starting (hypothesis, steps, inherits, done when, budget 6, exit rule). STATUS rewritten; the GL
question to Yousef reworded (a Makefile subset may make the workflow input unnecessary). No code, bench or test
change.
**Measured:** nothing new (a review with no code). B7 in numbers: D1 3.2 % down to 20 clocks per bit (exact to 12),
D2 to 30 (timing alone about 20); explore/pio 87 -> 88, explore/pru 63 -> 64.
**Result:** done. V1 starts at R097.
**Lesson:** L26 widened to receive (R095).
**Inbox:** none open (checked at the start of this step).
**Next:** R097 (V1): D1's gate-level subset in its test Makefile, then one gds_explore GL build.

---

## R095 · 2026-12-18 01:05 · WORK · B7 receive rate ceiling (step 2 of 2: D2)
**Hypothesis:** If R091's receiver runs at T clocks per bit (one instruction per clock), it keeps 3.2 % down to about
20 clocks per bit like D1, but the host port binds first, because D2 pushes a 16-bit word every 16 bits (one read
per 320 clocks at 20, where a read costs about 400).
**Did:** `explore/pru/test/test.py`: `canrx_resync_session` takes `T`, `poll` and `stats` (defaults keep R091's
tests unchanged); `canrx_ceiling_run`, `CANRS_SHORT` (a DLC-0 frame of 38 wire bits with one 10-bit edge gap, the
most any DLC-0 frame has; found by a search; my first pick, 0x0F8, had none, caught by checking before use) and
`test_canrx_resync_rate_ceiling`: R088's two frames at T in 60, 40, 30, 20, 16, 12, 10, offsets +-3.2 % and 0, then
the short frame at 20-10 to see the timing with the host out of the way. Measured with logging first, then asserted.
README (program row, measurement row), DIRECTIONS (B7, R095), FUNDAMENTALS, STATUS.
**Measured:** two frames: all pass at 60, 40, 30; at 20, 16, 12, 10 every run fails with the RX FIFO seen full.
Short frame (FIFO never full): at 20 the exact rate and -3.2 % pass, +3.2 % is lost; at 16 and below all lost.
explore/pru 63/63 -> 64/64; `src/` 3/3; `git diff 11653de -- explore/pru/src` empty.
**Result:** partly as predicted: the host port binds first (from 20), but D2's timing alone is also worse than
D1's (3.2 % lost at 20 and the exact rate at 16, where D1 loses them at 16 and 10), from its 10 unwatched clocks a bit and polls no
finer than D1's at CLKDIV 1. Both designs cover CAN at 1 Mbit/s (60 clocks per bit) and USB low speed's bit time
(40) with the R088 scheme, so for rate no clock-recovery assist is needed; B6's finding (an assist or 64 words for
destuffing and the ACK beside resync) stands. B7's "done when" is met.
**Lesson:** candidate for the review: the RX word width sets a receiver's host-bound rate (bits per word x clocks
per bit against about 400 clocks per read); D2's 16-bit words halve it (R095; L26 was about TX streams).
**Inbox:** none open (checked at the start of this step).
**Next:** R096 review: close B7, choose the last Explore work.

---

## R094 · 2026-12-18 00:53 · WORK · B7 receive rate ceiling (step 1 of 2: D1)
**Hypothesis:** If R088's receiver runs at CLKDIV 1 with T clocks per bit, it keeps a 3.2 % relative offset down to
about 20 clocks per bit and fails somewhere around 12-16, because the unwatched 8 ticks of each recessive bit and the
2-clock input synchroniser grow against the bit as T shrinks; the host port should not bind on two frames.
**Did:** `explore/pio/test/test.py`: `canrx_session` takes `poll` (clocks between host status reads; default 100,
R071/R088 unchanged) and `stats` (records the RX-full status bit); `canrx_ceiling_run` and
`test_canrx_resync_rate_ceiling` (R088's two frames, T in 60, 40, 30, 20, 16, 12, 10, offsets +-3.2 % and 0, the
host polling with no wait). Measured first with logging only, then asserted what was measured. README (program
row note, measurement row), DIRECTIONS (B7 progress), FUNDAMENTALS (open question), STATUS.
**Measured:** +-3.2 %: pass at 60, 40, 30, 20; at 16 the slow sender (+3.2 %) is lost, the fast one passes; 12 and
10 lost both ways. Exact rate: pass down to 12, lost at 10 (the program's smallest T: one poll per bit). RX FIFO
never seen full. explore/pio 87/87 -> 88/88; `src/` 3/3; `git diff e1c89ef -- explore/pio/src` empty.
**Result:** as predicted (3.2 % holds to 20, the limit is 12-16, timing-bound). CAN at 1 Mbit/s (60 clocks per bit
at 60 MHz) and USB low speed's bit time (40) are inside with room, so a clock-recovery assist is not needed for
rate on D1 at these speeds; what an assist would buy is destuffing and the ACK beside resync (B6). Not measured:
sustained host bandwidth (about 400 clocks per RX word read, one word per 32 bits: about 13 clocks per bit on a busy
bus, arithmetic only).
**Lesson:** none new.
**Inbox:** none open (checked at the start of this step).
**Next:** R095 (B7): D2's receiver, the same sweep.

---

## R093 · 2026-12-18 00:52 · REVIEW · B6 closed; B7 receive rate ceiling chosen
**Hypothesis:** If this review closes B6 (its "done when" met at R092) and picks the next direction from
FUNDAMENTALS' open questions, the last Explore days go to the receive question B6 left open (clock recovery at real
bit rates), whose answer (assist or not) matters for the Converge design either way.
**Why a review now:** B6's "done when" was met at R092; ending a direction and choosing the next is a review's job
(PROTOCOL section 4).
**Did:** Read R091-R092. CI: `test` and `docs` green through R091; gds runs for R088-R092 queued or running (none
red). DIRECTIONS: **B6 done** (outcome: both designs resynchronise at 4.5 %, neither does all three jobs in 32
words; what was not checked: SJW-limited resync, error frames, other bit rates); **B7** written before starting
(hypothesis, steps, inherits, done when, budget 3, exit rule): B6's receivers at real rates down to their minimum
clocks per bit, no bench change. FUNDAMENTALS (last reviewed R093): the open question on clock-recovering receivers
names D2's result and B7. LESSONS: C26 stays a candidate (D2 did not test it independently). STATUS rewritten.
No code, bench or test change.
**Measured:** nothing new (a review with no code). B6 in numbers: D1 resync receiver 20 words, D2 30, both 4.5 %
relative offset (R071's hard sync 0.5 %); explore/pio 85 -> 87, explore/pru 61 -> 63; two paper counts (R089, R092).
**Result:** done. B7 starts at R094.
**Lesson:** none new.
**Inbox:** none open (checked at the start of this step).
**Next:** R094 (B7): D1's resync receiver at CLKDIV 1, 60 down to 10 clocks per bit.

---

## R092 · 2026-12-18 00:51 · WORK · B6 receive with clock recovery (step 4 of 5: D2 destuffing or ACK, paper count)
**Hypothesis:** If destuffing and the ACK are counted on paper against R091's 30-word listing (L18), neither fits
the 2 words left, so the step writes up how many words each needs instead of a failed build, closing B6's "done
when" for D2.
**Did:** Paper count only, in DIRECTIONS (B6, R092): what each addition needs on D2 (registers are free: r4, r5,
r7; words are not), as a table with word totals; what the ACK asks of the host (a count it can know only once the CRC
field is known, about 15-20 bits before the slot, through 16-bit RX words); the verdict. STATUS (the question on a
full CAN receiver now covers both designs). No code or test change.
**Measured (paper):** destuffing and frame end beside resync about 50 words; the ACK about 43; a full node about 63
(R070's listen-only destuffer without resync was 32-36). So D2 needs the 64-word memory for either addition and
fills it for a full node; D1 needs a third counter and about 40-45 words (R089).
**Result:** as expected. B6's "done when" is met: both designs resynchronise (4.5 %, measured), and the ACK and
destuffing beside resync are written up with what would make them fit. R093 reviews and closes B6.
**Lesson:** none new (L18; "D1's limit is counters, D2's is words" holds for the receiver too).
**Inbox:** none open (checked at the start of this step).
**Next:** R093 review: close B6, choose the last Explore-phase work.

---

## R091 · 2026-12-18 00:37 · WORK · B6 receive with clock recovery (step 3 of 5: D2 resync)
**Hypothesis:** If D2 runs R088's scheme (store every wire bit, re-centre on each falling edge, the host destuffs),
it reaches D1's 4.5 % with registers to spare but more words (about 29, counted on paper first), because D2 has no
delay field: every padding and every path-balancing step is an instruction.
**Did:** Paper count 29 words (r1 bits, r2 bits per word, r3 the edge search, r6 = 0x8000). Model first (L21):
the first listing failed to assemble (LDI stops at 16383), so r6 is built by LDI 0x2000 and two ADDs: 30 words.
`explore/pru/test/test.py`: `canrx_resync_program`, `canrx_resync_decode` (16 bits per word), `canrx_resync_session`
(CanSender drives RX, nothing driven), D1's frames and gap-10 frame, tests `test_canrx_resync_frames` and
`test_canrx_resync_rate_tolerance`; `CanSender` imported. README (program and measurement rows), FUNDAMENTALS (CAN
receive row), DIRECTIONS (B6, R091), STATUS.
**Measured:** 30 of 32 instructions. RTL equals the model: exact SOF..CRC on the 8 frames; relative offset +-3.2 %
and +-4.5 % pass on the 10-bit-gap frame and 8 x 0x55; +5 % (slow sender) and +-6 % fail, -5 % passes (logged).
explore/pru 61/61 -> 63/63; `src/` 3/3; `git diff 11653de -- explore/pru/src` empty (from Git Bash).
**Result:** worked as predicted: the same tolerance as D1 (D2 polls every 2 clocks against D1's 32, which buys
nothing measurable: the ceiling is the 10-bit gap), at 1.5x D1's words (30 against 20), in line with D1's programs
being about 0.6x D2's (FUNDAMENTALS). D2 has registers free (r4, r5, r7) but 2 words.
**Lesson:** none new (L18's word limit on D2 again; C26's continuous poll carried over and held on D2 with no trap).
**Inbox:** none open (checked at the start of this step).
**Next:** R092 (B6): D2, destuffing or the ACK beside resync, a paper count first.

---

## R090 · 2026-12-18 00:36 · REVIEW · B6 receive with clock recovery (continue, on D2)
**Hypothesis:** If this review judges D1's two B6 steps against B6's "done when" and folds R088-R089 into
FUNDAMENTALS, B6's remaining steps go to D2, the design not yet tried, and the Converge summary names the one
class where D1's counters, not its words, are the limit.
**Why a review now:** R090 is a multiple of 6.
**Did:** Read R088-R089. CI: `test` and `docs` green through R089; gds for R086 and R087 green (R087's recorded for
`src/`: 278 cells, 0.339 %, slack 11.379 ns, precheck and GL pass; `src/` unchanged since R056); R088 and R089
building. FUNDAMENTALS (last reviewed R090): the CAN receive row says what D1 can do (any two of destuff, resync,
ACK) with R088's measurement and R089's count; R071's 0.5 % restated as a relative offset against the 3.2 % two
nodes may differ by; the open question on clock-recovering receivers answered for D1; the Converge summary's
headroom item notes that D1 also needs an assist and 64 words for a full CAN node. DIRECTIONS: B6 verdict continue,
D1 done, D2 steps R091-R093. LESSONS: C26 stays a candidate (one case). STATUS: the third counter added under
"Questions for you" beside the program-memory question. No code, bench or test change.
**Measured:** nothing new (a review with no code). B6 so far: D1 receiver with resync, 20 words, 4.5 % relative
offset (R071: 0.5 %); explore/pio 85 -> 87.
**Result:** done. B6 continues on D2 at R091.
**Lesson:** none new; C26 stays a candidate.
**Inbox:** none open (checked at the start of this step).
**Next:** R091 (B6): D2's resynchronising receiver, words counted on paper first.

---

## R089 · 2026-12-18 00:34 · WORK · B6 receive with clock recovery (step 2 of 5: D1's ACK, paper count)
**Hypothesis:** If the ACK slot is counted on paper on top of the two D1 receivers (L18) before any code, the count
shows whether a third CAN job fits D1's counters and 32 words; expected: it does not, since R088 already traded
destuffing for resync.
**Did:** Paper count only, written in DIRECTIONS (B6, R089) as a table of which job each counter does in each
program: R071 (destuff, no resync), R088 (resync, no destuff), and an ACK variant on R071 where the host feeds a
chunk length per word (X = 0 means the ACK slot is next), counted against R071's listing; the assist that would close
the gap; the verdict under B6's exit rule. STATUS. No code or test change.
**Measured (paper):** a full node needs four jobs (last bit, run, edge search, ACK place) plus a bit count for
packing; D1 has the PC and two counters. ACK variant: about 37 words (31 + 2 + 3 + 3 - 2), over 32, and no resync;
its host must answer within 8 bit times (about 10 us of SPI at clk/8, so under 500 kbit/s). All three need a third
counter (a JMP condition is free: codes 6 and 7) and about 40-45 words (the 64-word memory, about 3.3k cells, R017);
the counter's own cost is not measured.
**Result:** as expected: D1's receiver does not fit after 2 steps (R088, R089), so by B6's exit rule it is written
up and B6 moves to D2 after the R090 review. Not built: the ACK variant (over 32 words; it would only show the chunk
scheme works, at 0.5 % offset).
**Lesson:** none new (L18 applied; supports R070's "on D1 the limit is counters").
**Inbox:** none open (checked at the start of this step).
**Next:** R090 review (a multiple of 6).

---

## R088 · 2026-12-18 00:09 · WORK · B6 receive with clock recovery (step 1 of 5: D1 resync)
**Hypothesis:** If D1's CAN receiver spends a counter on a timed search for recessive-to-dominant edges and
re-centres the sample on each, it takes a rate offset near the 5 % a mid-bit sample allows over CAN's 10-bit edge gap
(R071's hard sync: 0.5 %), because the drift then never runs longer than one edge gap. R071 already uses all three of
D1's counters (PC last bit, Y run, X bits per word), so the paper count (L18) said one job must go.
**Did:** Paper count first: an edge search needs a timeout; per-run unrolling of the recessive state (to keep the run
in the PC) costs about 9-12 words a copy, so it does not fit. Chose to give up destuffing and the end-of-frame check
(the host destuffs, as it already checks the CRC) and spend Y on the search. Developed on `pioasm.Engine` first (L21),
which found two faults before any RTL run: deciding by JMP PIN 3 ticks after the sample and polling from tick 6 left a
dead window, and a poll that stopped before the end of the bit let a slow sender's phase drift, over a long idle, to
where no later edge was seen (the receiver locked at the bit's start and failed at +2 % on 7 frames back to back).
Fixed by deciding 1 tick after the sample and making the recessive state one continuous poll: a timeout stores a 1
by `IN Y` (Y is 0xFFFF after it) and polls on, so only 8 ticks of each 60-tick bit are unwatched.
`explore/pio/test/test.py`: `canrx_resync_program` (20 instructions, CLKDIV 8), `canrx_resync_decode` (host destuff,
frame length from the DLC), `can_edge_gaps`, `CANRS_GAP10` (a frame with six 10-bit gaps between falling edges, found
by a search; the test asserts it), tests `test_canrx_resync_frames` and `test_canrx_resync_rate_tolerance`;
`canrx_session` takes optional program, cfg and tail (defaults are R071's, so its tests are unchanged). Checked
CAN's tolerance at the source (Bosch, "The Configuration of the CAN Bit Timing"): 1.58 % is the per-node df, and the
conditions carry 2 df (two nodes drift apart), so the bench's sweep (exact receiver, off-rate sender) measures 2 df:
about 3.2 % is needed. README (program row, measurement row), FUNDAMENTALS (two CAN rows, with the unit note),
DIRECTIONS (B6 progress), STATUS. gds of R085 recorded for `src/`.
**Measured:** 20 of 32 instructions. RTL equals the model on every point: exact SOF..CRC for R071's 7 frames plus the
gap-10 frame back to back; relative offset +-3.2 % and +-4.5 % pass on the gap-10 frame and 8 x 0x55; +-5 % fails
on the gap-10 frame (the limit seen to bite, L7). explore/pio 85/85 -> 87/87; `src/` 3/3; `git diff e1c89ef --
explore/pio/src` empty. gds of R085 (8cb0615): 278 cells, 0.339 %, setup slack 11.379 ns, precheck and GL pass.
**Result:** worked as a trade. D1 can recover the clock (past CAN's 3.2 %, near the 5 % ceiling) or destuff and find
the frame end on the chip (R071), not both in one program: the edge search and the run need a counter each, and D1
has two plus the PC. **Correction:** R071, FUNDAMENTALS and STATUS compared 0.5 % with 1.58 %; the fair comparison
is with about 3.2 %. Slip of mine: I ran one read-only `git diff` from WSL inside the test command (GUARDRAILS rule
10 says git from Windows); I re-ran it from Git Bash (same result) and will keep git out of WSL commands.
**Lesson:** candidate C26: a polled search that does not cover the whole bit lets a slowly drifting phase settle
where it never sees an edge; make the recessive wait one continuous poll (R088, one case).
**Inbox:** none open (checked at the start of this step).
**Next:** R089 (B6): D1's ACK slot, a paper count first: which counter places it with Y on the search.

---

## R087 · 2026-12-17 23:03 · REVIEW · B5 closed; B6 receive with clock recovery chosen
**Hypothesis:** If this review closes B5 (its budget used at R086) against its "done when" and picks the next
direction from FUNDAMENTALS' open questions, the remaining Explore days go to the one receive class no program has
done yet, and its answer (assist or no assist) is a Converge-time decision that matters whichever design is chosen.
**Why a review now:** B5's budget (5 steps) was used up by R086 (PROTOCOL section 3).
**Did:** Read R082-R086. CI: `test` and `docs` green through R085; gds: every finished run through R082 green,
R082's recorded for `src/` (278 cells, 0.339 %, slack 11.379 ns, precheck and GL pass; `src/` unchanged since
R056); R083-R086 still building. DIRECTIONS: **B5 done** (outcome, and what R085 did not check: the master's
START/STOP setup and hold and bus free time); **B6** written before starting (hypothesis, steps, inherits, done
when, budget 6, exit rule): a CAN receiver with edge resync and ACK on both designs, against `CanSender` off-rate,
no bench change. Fixed two slips of mine: DIRECTIONS said B5 used "4 of 5" while its own budget line makes R086 the
fifth (5 of 5); FUNDAMENTALS said a PS/2 host must wait "unboundedly" for the first clock, but the spec bounds it
(10 ms poll, 15 ms from the first CLK-low edge). FUNDAMENTALS' I2C row now says what R085 checked and what it did
not. STATUS rewritten. No code, bench or test change.
**Measured:** nothing new (a review with no code). B5 in numbers: 6 new corner tests (1-Wire, PS/2 rate, PS/2 late
answer on both designs; I2C on D1), every corner passing with no program change; explore/pio 82 -> 85, explore/pru
59 -> 61; self-tests 62 -> 64.
**Result:** done. B6 starts at R088.
**Lesson:** none new. C25 stays a candidate (one case).
**Inbox:** none open (checked at the start of this step).
**Next:** R088 (B6): D1's CAN receiver with resynchronisation, rate tolerance swept.

---

## R086 · 2026-12-17 22:38 · WORK · B5 spec corners (step 4 of 5: the late PS/2 keyboard)
**Hypothesis:** If both designs' PS/2 programs run the whole held-out session against a keyboard that polls for a
request-to-send only every 10 ms (R084's `answer_us=10_000`, the spec's longest interval), both pass with no
program change and the session takes about 30 ms longer (three commands), because after releasing CLK each program
holds DATA low and waits on CLK's falling edge with no timeout.
**Did:** Both test files: `ps2_corner_session` takes `answer_us`; new `test_ps2_heldout_late_answer`. READMEs (test
list, measurement rows), FUNDAMENTALS (PS/2 row), DIRECTIONS (B5 progress), STATUS.
**Measured:** both pass. Session length answered at once / with a 10 ms poll: D1 9502 / 39528 us, D2 9426 / 39452
us: 30.0 ms longer on each, as predicted; the bench checked throughout each wait that DATA stayed low with CLK
released. The model refuses a poll over 10 ms, so there is no corner just outside (L7); the slowdown check shows the
corner took effect. explore/pio 84/84 -> 85/85, explore/pru 60/60 -> 61/61; `src/` 3/3; no RTL change.
**Result:** worked as predicted. B5's planned corners are all done: 1-Wire (both), PS/2 rate and late answer
(both), I2C at real timing (D1, the only design with I2C), every one passing with no program change.
**Lesson:** none new (edge-following programs with no timeouts are indifferent to device latency, FUNDAMENTALS 9b).
**Inbox:** none open (checked at the start of this step).
**Next:** R087 review: close B5 (its budget is used) and choose the last Explore-phase work.

---

## R085 · 2026-12-17 22:25 · WORK · B5 spec corners (step 3 of 5: I2C on D1)
**Hypothesis:** If D1's I2C master program runs at real bus timing set by CLKDIV alone (standard mode, 1 us ticks;
fast mode, 0.25 us ticks) against a slave whose data appears only at the spec's longest data valid time (R084's
`valid_delay`: 3.45 us = 207 clocks, 0.9 us = 54), the whole write + repeated-START read passes with and without
stretching and the bus meets t_LOW and t_HIGH, because the program changes SDA early in SCL low, waits on SCL for
stretching, and its SCL low phase (about half + 1 ticks) exceeds t_VD;DAT.
**Did:** `explore/pio/test/test.py`: `i2c_spec_run` (i2c_run's session with CLKDIV and slave options, a 3 M-clock
timeout, and the shortest SCL low and high phases measured on the bus) and new `test_i2c_master_spec_timing`.
README (test list, measurement row), FUNDAMENTALS (I2C timing row), DIRECTIONS, STATUS.
**Measured:** standard (CLKDIV 60, half 5): shortest SCL low 360 clocks = 6.00 us, high 7.00 us; fast (CLKDIV 15,
half 6): 1.75 us and 2.00 us. All 4 runs (2 modes x stretch 0 / 10 us) exact: bus log, 8 ACKs, data DE AD BE. Margin
over t_VD;DAT: 2.55 us standard, 0.85 us fast. A slave one clock slower than the shortest SCL low is rejected by the
bench ("before the slave's data was valid") in both modes, so the limit is seen to bite (L7). One harness slip on the
way: the first version stopped polling when the slave saw the last STOP, before reading the last RX word (fast mode
got 10 of 11 words, with the bus log exact); the loop now drains every word. My note in DIRECTIONS that the delay
field is 5 bits was wrong: it is 8, so the corner needed no program change. explore/pio 83/83 -> 84/84; `src/` 3/3;
no RTL change.
**Result:** worked as predicted. D2 has no I2C program, so the I2C corner is done.
**Lesson:** none new (L24: the margin is now measured; L7: the limit seen to bite).
**Inbox:** none open (checked at the start of this step).
**Next:** R086 (B5): the late PS/2 keyboard (a 10 ms poll) on both designs.

---

## R084 · 2026-12-17 22:05 · REVIEW · B5 spec corners (continue; two bench options)
**Hypothesis:** If the bench gains the two device behaviours B5 still needs, a PS/2 keyboard that answers a
request-to-send late and an I2C slave whose data appears late after SCL falls, both off by default, then the
remaining B5 steps can judge the programs at the slowest answers the specs allow, with no change to what any
existing test checks.
**Why a review now:** R084 is a multiple of 6.
**Did:** Read R082-R083. CI: `test` and `docs` green through R083; gds runs for R078-R083 still queued or running
(none red; R077 and earlier green). Checked the PS/2 bound at the source (Chapweske's page, via a mirror): a device
polls for the request-to-send at least every 10 ms, and must start clocking within 15 ms of the host's *first*
CLK-low edge. **Correction to R083:** its "may wait up to 10 ms" is the polling interval; for a host that inhibits
between transactions (both designs' programs) the 15 ms from the first CLK-low edge is long gone, so the poll is the
bound that binds. Bench (rule 5, review run): `Ps2Device(answer_us=0-10,000)`, the first clock that long after the
request-to-send state appears, with the host checked to hold the state meanwhile; `I2cSlave(valid_delay=clocks)`,
the slave's SDA changes after a falling SCL edge applied that much later (t_VD;DAT: at most 3.45 us standard mode,
0.9 us fast mode), and SCL rising while one is pending raises (t_LOW must cover it). Self-tests
`test_ps2_late_answer`, `test_i2c_slave_valid_delay`; `bench/CHANGELOG.md`. FUNDAMENTALS (last reviewed R084; I2C
and PS/2 timing rows). DIRECTIONS (B5 verdict, revised steps). LESSONS (C25 kept as a candidate: still one case).
STATUS.
**Measured:** self-tests 62/62 -> 64/64: a 10 ms poll at 2 clocks/us puts the first clock 20,000 clocks after the
release and the command still goes through; a host releasing DATA during the wait is caught by name; 10,001 us is
refused; an 8-clock data valid time with a 12-clock half period gives an exact write and read, the ACK on the
slave's own pull exactly 8 clocks after its SCL fall; a 5-clock half period is rejected by name. My first version of
that ACK check measured the line, and found the master's own data change (0 clocks): measuring the slave's pull
fixed it. Every design suite unchanged with the defaults: `src/` 3/3, explore/pio 83/83, explore/pru 60/60.
**Result:** done. B5: continue. R085 I2C on D1 at real bus timing with the longest data valid time; R086 the late
PS/2 keyboard on both designs; then B5's budget is used.
**Lesson:** none new. C25 stays a candidate.
**Inbox:** none open (checked at the start of this step).
**Next:** R085 (B5): I2C on D1 at standard and fast mode timing against a slave at the longest data valid time.

---

## R083 · 2026-12-17 21:47 · WORK · B5 spec corners (step 2 of 5: PS/2)
**Hypothesis:** If both designs' PS/2 host programs run the whole held-out session (three scan codes, set LEDs, echo)
against keyboards at both ends of the spec's clock rate (half periods 30 and 50 us; the default is 40), both pass
with no program change, because each follows the device's clock with WAIT on its edges and has no fixed sample
point tied to the rate.
**Did:** Both test files: `ps2_corner_session` (the held-out session at a given `half_us`, with the same checks as
`test_ps2_heldout`, returning its length) and new `test_ps2_heldout_corners`. READMEs (measurement rows, PS/2 test
list), FUNDAMENTALS (PS/2 timing row), DIRECTIONS (B5 progress), STATUS.
**Measured:** both corners pass on both designs. Session length: D1 7557 us at 30 us, 11363 us at 50 us; D2 7481
and 11372 (1.5x: the frames dominate, so the corner took effect; the test asserts > 1.3x). The model refuses a half
period outside 30-50 us, so there is no corner just outside to see fail (L7); the slowdown check stands in for it.
explore/pio 82/82 -> 83/83, explore/pru 59/59 -> 60/60; `src/` 3/3; no RTL change.
**Result:** worked as predicted. Not done, and noted for the review: the second half of the planned step, a device
that answers a request-to-send at the latest moment the spec allows (a keyboard may wait up to 10 ms before it
starts clocking). `Ps2Device` starts at once and has no option for it, and a bench change now belongs to a review
(GUARDRAILS rule 5), so it goes to R084 with the I2C slave's hold time.
**Lesson:** none new (an edge-following program is rate-independent; already in FUNDAMENTALS 9b).
**Inbox:** none open (checked at the start of this step).
**Next:** R084 review (a multiple of 6): bench additions for B5 (`Ps2Device` response latency, the I2C slave's data
hold time), C25, B5 so far.

---

## R082 · 2026-12-17 21:19 · WORK · B5 spec corners (step 1 of 5: 1-Wire)
**Hypothesis:** If both designs' 1-Wire programs run Read ROM against slaves at every corner of the bench model's
ranges (presence start 15/60 us, length 60/240 us, read-0 hold 1/15 us), all 8 pass with no program change, because
the masters sample presence and read slots inside the windows the spec guarantees.
**Did:** Both test files: `onewire_run` takes `slave_kw` for the slave's timings; `ow_read_rom_ok`; new
`test_onewire_heldout_corners`. READMEs (measurement rows), DIRECTIONS, FUNDAMENTALS (1-Wire timing row), STATUS.
**Measured:** presence corners: 4 of 4 pass on both designs. The hold dimension was wrong in my hypothesis: the
model's `hold_us` is how long the slave holds a 0 after the master's edge (the master must release before it), and
real slaves guarantee about 15 us, the model's maximum; below 15 is outside the spec, not a corner. So it became a
margin measurement (L24), swept 15 down: 10 us passes, 9 reads every 0 as 1, on both designs (they sample 9-10 us
into the slot). The test asserts the 4 corners and the measured pair. One harness slip on the way: D2's first sweep
used D1's word helpers (D2 sends a reset as 0x8000 and bytes as they are). explore/pio 81/81 -> 82/82, explore/pru
58/58 -> 59/59; `src/` 3/3; no RTL change.
**Result:** worked: no corner fails, and both read points sit 5 us inside the spec.
**Lesson:** none new (L24 applied: the margin measured, its limit seen to bite).
**Inbox:** none open (checked at the start of this step).
**Next:** R083 (B5): PS/2 at 30 and 50 us clock half periods on both designs.

---

## R081 · 2026-12-17 21:18 · REVIEW · B4 closed; B5 spec corners chosen
**Hypothesis:** If this review scores B4 (its budget used up at R080) against its exit criteria, closes it, and picks
the next direction from what pays off for either design, the remaining Explore days go to work that counts whichever
design Yousef promotes; and a one-page summary of the D1/D2 evidence makes his Converge choice (due 2027-01-01)
quicker.
**Why a review now:** B4's budget (11 steps after R076's extension) was used up by R080 (PROTOCOL section 3).
**Did:** Read R077-R080. CI: `test` and `docs` green through R079 (R080's running); gds rebuilds the unchanged `src/`.
DIRECTIONS: **B4 done** (outcome written: held-out D1 8 -> 11, D2 8 -> 11, zero RTL change); **B5 spec corners**
written before starting (hypothesis, steps, budget 5, done when, exit rule, what it inherits). It needs no bench
change to start: `OneWireSlave` and `Ps2Device` already take their spec ranges as parameters. FUNDAMENTALS: last
reviewed R081; a "For the Converge choice" section in PROTOCOL.md's scoring order. LESSONS: L26 gains R077 and R079
(the host-to-engine word width sets a stream's rate); C25 stays a candidate (one case). STATUS rewritten. No code,
bench or test change.
**Measured:** nothing new (a review with no code). Counts checked against SCORE.csv and the READMEs: held-out D1 11
(all chip-handled), D2 11 (9 + 2); designed D1 5, D2 4.
**Result:** done. B4 met its "done when"; B5 starts at R082.
**Lesson:** none new.
**Inbox:** none open.
**Next:** R082 (B5): 1-Wire on both designs at the slave's spec corners.

---

## R080 · 2026-12-17 21:05 · WORK · B4 held-out breadth (step 11 of 11, the spare: I2S from an empty FIFO)
**Hypothesis:** If the I2S programs are started before the host writes any data (the from-reset rule of L25, applied
to a stream), both fail: each runs its lead bit clocks before its first PULL, so the receiver locks and then sees the
clock stop. D1 can pull the first frame before any SCK edge for about 3 more words; D2 probably cannot within 32.
**Did:** Measured both (a `preload` option on both sessions; 0 = start empty). D1: `i2s_program` pulls the first
frame first, then an explicit 2-bit-clock lead (17 instructions); new `test_i2s_heldout_start_empty`; I2S (SCK idle
low) added to `test_startup_idle_levels_b4`. D2: paper count of the same fix (below); new
`test_i2s_heldout_start_needs_preload` (started empty it fails, seen; with one frame preloaded it streams). Model
first for D1's new program (L21). READMEs, FUNDAMENTALS, DIRECTIONS, STATUS.
**Measured:** before: started empty, both rejected with 0 frames (D1 locked at a 383-clock period, D2 at 706). After:
D1 streams all 20 frames from an empty start with a 40-clock period; its other I2S tests, host-rate limits included,
unchanged. D2's fix on paper: setup 4, the frame-end path reused at the start with a flag (8), an explicit lead (8),
the loop (10), and the branch the DJNZ fall-through then needs: about 33 words. explore/pio 80/80 -> 81/81 (270 s),
explore/pru 57/57 -> 58/58 (236 s); `src/` 3/3; no RTL change on either.
**Result:** worked as predicted on both. D1's I2S is now robust to the host's start order; D2's needs the host to
preload, the fifth time D2 meets its 32-word ceiling (L18), here as a robustness fix that does not fit.
**Lesson:** none new; L25 extends to streams ("from reset with no host data" means the clock waits too).
**Inbox:** none open (checked at the start of this step).
**Next:** R081 review (B4's budget is used up): close B4 or extend it, output-delay options for the 1-Wire, PS/2 and
I2C devices, C25, and a D1/D2 evidence summary for the Converge choice (due 2027-01-01).

---

## R079 · 2026-12-17 20:58 · WORK · B4 held-out breadth (step 10 of 11: I2S controller on D2)
**Hypothesis:** If one bit loop shifts the data out of r1:r5 and WS out of a second 32-bit register r3:r4 holding
the frame's WS pattern (0x0001FFFE), both WS changes share the data path and the frame's end (two PULLs, the pattern
reloaded by two ADDIs, the count) fits one high phase: about 25 instructions, every bit clock exactly 2h with
h >= 9, chip-handled. With two 16-bit host words per frame the host port should stop D2 at about twice D1's slowest
gap-free bit clock. Held-out D2 10 -> 11, no RTL change.
**Did:** `explore/pru/test/test.py`: `i2s2_program` (25 instructions), `i2s2_session` (two words per frame, 4
preloaded, topped up whenever the TX FIFO has room, up to `batch` per WRITE_FIFO frame), and D1's 4 tests on D1's
frames: streamed and judged with 0 jitter; exact (pins = model for 2 frames, every phase 20, 68 rises, WS and SD
change only while SCK is low); negatives; host rate. Ran the program on the model first (L21): 100 rises, every
phase exactly h at h = 20 and 9, words decoded. README rows, FUNDAMENTALS, DIRECTIONS, STATUS.
**Measured:** 25 instructions (paper listing 25). RTL: heldout and exact passed on the first run. The left-justified
negative did not decode wrong as on D1 but raised "WS did not change after 16" (the lead's WS change locks the
receiver one bit clock before a left-justified frame's MSB): a wire error is still the check failing, so the test
asserts that reason. Host rate, swept h = 9-14 over 40 frames: one word per WRITE_FIFO frame, h = 13 passes and 12
stalls; batched, h = 11 passes and 10 stalls (D1: 6 / 5 and 5 / 4): about 2.2x. explore/pru 53/53 -> 57/57; `src/`
3/3; `git diff 11653de -- explore/pru/src` empty.
**Result:** worked. Held-out D2 10 -> 11 (9 chip-handled + 2 host-assisted); D1 11. B4 has now tried 3 new models
on both designs, its "done when".
**Lesson:** none new; L21 (model first, passed at once, against R077's skipped model), L26 measured on both designs:
for a stream, the host-to-engine word width matters as much as the engine.
**Inbox:** none open (checked at the start of this step).
**Next:** R080, B4's last spare step, then the R084 review (B4's close, output-delay options, C25).

---

## R078 · 2026-12-17 20:47 · REVIEW · B4 held-out breadth (continue; open-drain check into the bench)
**Hypothesis:** If the open-drain check that both designs' harnesses add as a local wrapper (R064) moves into the
bench's `design_puller`, every future design and the Converge entry inherit it from the benchmark itself, with no
change in what the current suites check.
**Why a review now:** R078 is a multiple of 6. The R076 review split its agenda: B4's verdict was there, the bench
items here.
**Did:** Read R076-R077. CI: `test` and `docs` green for R075-R077; gds rebuilds the unchanged `src/`. Bench:
`i2c.design_puller` raises on a driver on with value 1 (the wrappers' message); reading `OpenDrainLine.level()` for
that showed it returned "low" as soon as a device pulled **without calling the design's puller**, so the check never
ran in the fight it exists for, in the bench or in the R064 wrappers. `level()` now asks every puller every time.
Both test files import the bench's `design_puller` in place of their wrappers. New self-test
`test_design_puller_open_drain`. `bench/CHANGELOG.md`; LESSONS: candidate C25, L21 gains R074 and R077; FUNDAMENTALS
primitive 2; DIRECTIONS (B4 continues: R079 I2S on D2, R080 spare; output-delay options deferred to R084); STATUS.
**Measured:** bench self-tests 61/61 -> 62/62; mutations (not committed): the old `level()` and a puller with no
raise each fail the new self-test. explore/pio 80/80 and explore/pru 53/53 in full with the stricter line (no program
fights a device); `src/` 3/3; no RTL change.
**Result:** worked; and a hole found in a check that had been "seen to fail" (R064) only in the easy case (the
design driving high on an idle line), not the case it exists for.
**Lesson:** candidate C25 (a check inside a short-circuiting expression runs only when it cannot matter).
**Inbox:** none open.
**Next:** R079 (B4): I2S controller on D2, paper count first.

---

## R077 · 2026-12-17 20:39 · WORK · B4 held-out breadth (step 9 of 11: I2S controller on D1)
**Hypothesis:** If SCK and WS ride on side-set (2 pins) and SD on OUT, an I2S controller is a 2-instruction loop per
word plus an LSB pair with WS changed, about 14 instructions with one 32-bit TX word per stereo frame, and every bit
clock is exactly 2h as long as the host keeps the FIFO from running dry; the host port, not the engine, sets the
fastest gap-free rate (L26: 8 clocks per bit clock at best). Held-out D1 10 -> 11, no RTL change.
**Did:** `explore/pio/test/test.py`: `i2s_program` (14 instructions), `i2s_word`, `i2s_session` (the bench
`I2sReceiver` on the pins; 4 words preloaded, then topped up whenever the TX FIFO has room, up to `batch` words per
WRITE_FIFO frame), and 4 tests: 20 frames streamed and judged with 0 clocks of jitter allowed; exact (pins = model
for 3 frames, every SCK phase 20 clocks, 98 rises, WS changing only as SCK falls); negatives (left-justified variant
decodes wrong with no wire error; a host that cannot keep up is rejected as a stalled stream); host rate. README
rows, FUNDAMENTALS (table, count, the gap-free question), DIRECTIONS, STATUS.
**Measured:** 14 instructions (paper count 14). First RTL run: 2 of 3 failed. I had skipped the model run (L21);
the model then showed 97 rises for 98: PULL was in the last bit's low phase, so when the stream ends the last
frame's LSB is never clocked. PULL moved to that bit's high phase (after the rise; h >= 3): 3/3. Host rate, swept
h = 3-8 over 40 frames: one word per WRITE_FIFO frame with a status poll, h = 6 (384 clocks per frame) passes and 5
(320) stalls; up to 4 words per frame, h = 5 passes and 4 (256) stalls; the test asserts both pairs.
explore/pio 76/76 -> 80/80 (267 s); `src/` 3/3; `git diff e1c89ef -- explore/pio/src` empty.
**Result:** worked after one fix. Held-out D1 10 -> 11, all chip-handled. Fastest gap-free stream with the bench
host: 10 clocks per bit clock (6 MHz, 187.5 kHz 16-bit stereo), above the port's 8 because of polls, and well above
the program's own 6.
**Lesson:** none new; L21 confirmed the hard way (the model would have shown the missing rise before the RTL run),
and L26 measured on a protocol that cannot pause.
**Inbox:** none open (checked at the start of this step).
**Next:** R078 review (a multiple of 6), then R079 I2S on D2.

---

## R076 · 2026-12-17 20:33 · REVIEW · B4 held-out breadth (budget used up; third model: I2S)
**Hypothesis:** If this review scores B4 against its exit criteria and, if it extends, writes the I2S model with
self-tests that each fail under a matching mutation, B4's next work steps can run I2S on both designs, and the first
protocol with no idle state tests whether a 32-word program keeps a stream gap-free.
**Why a review now:** B4's budget (8 steps) was used up by R075 (PROTOCOL section 3). R078 stays a review too (a
multiple of 6), so its items are split off: the `design_puller` open-drain check and output-delay options go there.
**Did:** Read R073-R075. CI: `test` and `docs` green for R074 and R075; gds rebuilds the unchanged `src/` (nothing new
to record). Corrected R075's claim, which said each case was seen to fail but had mutated only D2's: ran the same two
mutations on D1 now (CAN driver before value: dominant from clock 197; MDC side-set 1: high at clock 198), both
caught; not committed. `LESSONS.md`: L18 gains R068 and R074 (paper counts 1-2 words high, exact fits leave no
headroom; confidence medium-high), L25 gains R075; no candidates. `FUNDAMENTALS.md`: last reviewed R076; MDIO and I2S
timing rows; four D2 programs at 32 of 32; the gap-free stream question with the host-port arithmetic.
`DIRECTIONS.md`: B4 verdict **extend by 3 steps** (R077 I2S on D1, R078 review, R079 I2S on D2, R080 spare), reasons
there. New `bench/protocols/i2s.py` (`I2sReceiver`, `I2sSender`), 3 self-tests, bench README row,
`bench/CHANGELOG.md` (rule 5, review run). STATUS rewritten.
**Measured:** bench self-tests 58/58 -> 61/61; `src/` 3/3. Mutations (not committed): no one-bit delay fails 3/3; no
period check and no setup check each fail the broken-sender test; LSB first failed only 1/3 at first, because the
hand-checked frame (0x8001, 0x4002) is made of bit palindromes; with (0x8003, 0x4006) it fails 2/3. One self-test
case fault on the way: a 1-clock SCK phase tripped the hold check before the phase minimum (a true wire error, the
wrong case), now 2-clock phases against a minimum of 3.
**Result:** worked. B4 continues with its third model.
**Lesson:** none new. Candidate-worthy but small: a hand-checked word that is a bit palindrome cannot catch a bit
order error (recorded here; it is a test-writing habit, not a design lesson).
**Inbox:** none open.
**Next:** R077 (B4): I2S controller on D1, paper count first.

---

## R075 · 2026-12-17 20:22 · WORK · B4 held-out breadth (step 8 of 8, the spare: start-up check of the B4 programs)
**Hypothesis:** If R059's from-reset start-up check (L25) is run on the four B4 programs (CAN transmit and MDIO on
both designs), which were written after it and are in no `STARTUP_CASES` list, it confirms CAN TX is recessive and
MDC low from the first clock each is driven; both programs set the value before the driver by design, so I expect
4 passes, each case seen to fail under a mutation.
**Did:** `test_startup_idle_levels_b4` in both test files (after the programs it needs, so the R059 list is left as
it is), reusing each file's `startup_levels`: CAN TX idle 1, MDC idle 0. MDIO is not listed: with no host data it is
never driven. Mutations on D2, run once and not committed: CAN with the driver turned on before the value, and MDC
driven high. READMEs (measurement rows), DIRECTIONS, STATUS.
**Measured:** 4 of 4 cases pass. Mutations caught: CAN, a 1-clock dominant pulse (clock 197, the first driven
clock); MDC, driven high from clock 198. explore/pio 75/75 -> 76/76 (270 s), explore/pru 52/52 -> 53/53 (229 s);
`src/` 3/3; `git diff e1c89ef -- explore/pio/src` and `git diff 11653de -- explore/pru/src` empty.
**Result:** worked as expected; the start-up check now covers every program with an idle level on both designs.
**Lesson:** none new (L25 applied).
**Inbox:** none open (checked at the start of this step).
**Next:** R076 review: B4's budget is used up (8 of 8).

---

## R074 · 2026-12-17 20:10 · WORK · B4 held-out breadth (step 7 of 8: MDIO station on D2)
**Hypothesis:** If one bit loop serves everything after the preamble (r1:r3 shifted out as one 32-bit register MSB
first, the line sampled into r7 on every bit), the read/write decision is taken from what is left of the header
word after 14 bits (TA's slot: 1 0 for a write, 0 0 for a read) and a phase counter picks the loop's exit, a clause
22 station fits D2 chip-handled in 32 words (paper listing: 32, against the R073 sketch's 32-34), with TA's second
bit returned in a second RX word; held-out D2 9 -> 10 with no RTL change.
**Did:** `explore/pru/test/test.py`: `mdio2_program` (32 of 32), `mdio2_words` (two 16-bit TX words per frame, both
pulled before the preamble), `mdio2_result` (RX r7 and r5: bit 16 = TA's second bit, as D1's word), `mdio2_session`
(D1's PHY on `MdioLine`, each TX word sent when the FIFO has room, RX drained meanwhile, L28), and 4 tests with D1's
frames and checks: judged by the PHY (plus: every write reads its own data back from the line with TA's 0); exact
write frame (pins = model clock for clock, 64 MDC rises, highs exactly 12, lows at least 12, MDIO = the frame's bits
at every rise); negatives (31-cycle preamble, 8-clock phases, no release for a read: each caught with its reason);
read margin. README rows, FUNDAMENTALS table and count, DIRECTIONS, STATUS. Ran the program on the reference model
first (L21): 64 rises, highs 12, lows 12-15.
**Measured:** explore/pru 48/48 -> 52/52 (236 s); `src/` 3/3; `git diff 11653de -- explore/pru/src` empty. 32 of 32
instructions (paper listing 32). Read margin, swept 17-24 clocks of PHY output delay: 20 passes, 21 reads wrong (D1:
21 / 22; D2 samples one clock before the rise, D1 on the rise's own instruction). No new gds numbers: `src/` is
unchanged and every gds run since R065 rebuilds it.
**Result:** worked; all 3 first tests passed on the first RTL run. Held-out D2 9 -> 10 (8 chip-handled + 2
host-assisted); D1 10 (all chip-handled). MDIO is done on both designs.
**Lesson:** none new; supports L18 (the structural fixes: one shared loop over a two-register shift, a counter at
the exit) and L27 (the decision read from the data that is already there, not stored).
**Inbox:** none open (checked at the start of this step).
**Next:** R075, B4's spare (8 of 8), then R076 is a review (budget used up), not R078 as R073's STATUS had it.

---

## R073 · 2026-12-17 18:25 · WORK · B4 held-out breadth (step 6 of 8: MDIO station on D1)
**Hypothesis:** If MDC rides on side-set and MDIO is driven by OUT, released by SET PINDIRS and read by IN on the
instruction that raises MDC, a clause 22 station fits D1 in about 26 instructions (paper count) with one TX word per
frame (14 header bits, a read/write bit that doubles as TA's first 1, then 17 bits) and one RX word back per frame
(L28); held-out D1 9 -> 10 with no RTL change.
**Did:** `explore/pio/test/test.py`: `mdio_program` (26 instructions), `mdio_word`, `mdio_session` (the bench PHY on
`MdioLine` with the design's MDIO pin; the PHY's wire errors returned from its task so negatives can catch them),
4 tests: frames judged by the PHY (writes, read-backs, read-only ID, unknown register, absent address 0xFFFF with TA
at the pull-up); exact write frame (pins = model clock for clock, 64 MDC rises, every high phase 12 clocks, lows at
least 12); negatives (31-cycle preamble, 8-clock MDC phases, no release for a read: each caught with its reason);
read margin. README row and measurement row, FUNDAMENTALS table, DIRECTIONS, STATUS.
**Measured:** explore/pio 71/71 -> 75/75; `src/` 3/3; `git diff e1c89ef -- explore/pio/src` empty. 26 instructions
(paper count 26). Read margin: my hand figure (20 clocks) was 1 short; the sweep measured 21 clocks pass, 22 fail
(350 ns, above 802.3's 300 ns), and the test asserts the measured pair. One harness fault on the way, not in the
program: the PHY's error was raised in its own task, out of the negative test's reach (now returned, as the bench
self-test does).
**Result:** worked; MDIO passed on the first run. Held-out D1 9 -> 10, all chip-handled.
**Lesson:** none new (L18 held exactly; L24 applied: the margin is measured and its limit seen to bite).
**Inbox:** none open (checked at the start of this step).
**Next:** R074: MDIO station on D2, paper count first.

---

## R072 · 2026-12-17 18:24 · REVIEW · B4 held-out breadth (second model: MDIO)
**Hypothesis:** If this review writes the MDIO model with self-tests that each fail under a matching mutation, and
settles what R070-R071 mean for the benchmark, B4's next two work steps can run MDIO on both designs, and the CAN
receive question is closed on evidence rather than left open.
**Why a review now:** R072 is a multiple of 6.
**Did:** Read R066-R071. CI: `test` and `docs` green for R066-R070, R071's running at the time; gds runs all
rebuild the unchanged `src/` (nothing new to record). `LESSONS.md`: C24 -> **L27** (keep line-visible state out of
storage; evidence R067, R068, R071), C23 -> **L28** (harness "done" from the program's own word; drain the RX FIFO).
`FUNDAMENTALS.md`: where 32-word programs stop (a full CAN node: counters on D1, words on D2; D4's case).
`DIRECTIONS.md`: B4 continues; **CAN receive is not made a benchmark role** (a listen-only receiver is not a CAN node,
a full node does not fit D1; one protocol counts once, as Manchester); plan R073-R074 MDIO, 1 spare; I2S needs a budget
extension decided at R078. New `bench/protocols/mdio.py` (`MdioPhy`, `MdioStation`; the line is `swd.SwdLine`), 4
self-tests, bench README row, `bench/CHANGELOG.md` (rule 5, review run). STATUS rewritten.
**Measured:** bench self-tests 54/54 -> 58/58. Mutations (not committed): data LSB first fails 3/4; no preamble check
and no contention check each fail the broken-station test; TA's 0 one bit early fails 3/4. One self-test fault on the
way, in the test, not the model: the first wire recorder sampled the line in the MDC rise's own clock, where the PHY
may already have changed it; it now samples the clock before, as the station does. (A first try of the last
mutation was malformed, an indentation error, and was redone.)
**Result:** worked. B4 has its second model one review after the first, so the rule-5 pacing question in STATUS still
stands but costs nothing yet.
**Lesson:** L27, L28 promoted; none new.
**Inbox:** none open.
**Next:** R073 (B4): MDIO station on D1, paper count first.

---

## R071 · 2026-12-17 18:13 · WORK · B4 held-out breadth (step 5 of 8: CAN listen-only receiver on D1, a measurement)
**Hypothesis:** If D1 receives CAN with the transmitter's structure (the last bit in the program counter, Y the
run, X packing the ISR) and ends a frame on 6 recessive bits instead of a length, a listen-only receiver that
destuffs on the chip fits 32 words; with hard sync on SOF only, its rate tolerance is about 0.3 % (R070's paper
guess). This replaces R070's estimate for D1 with a listing and a measured number.
**Did:** `explore/pio/test/test.py`: `canrx_program` (31 instructions), `canrx_session` (the bench's `CanSender`
drives RX; a reader drains the RX FIFO every 100 clocks and records that no pin is driven), `canrx_frames` (host
unpacking: full words, then the partial word and X), and two tests: R067's 7 frames back to back stored exactly as
SOF..CRC plus 1-5 recessive bits with no extra words; and a rate sweep on a 98-bit frame (8 bytes, SOF..CRC). Not counted as a held-out
pass: the benchmark lists CAN in the transmitter role only, and adding a role is a review decision (rule 5). DIRECTIONS
(R070 reworded from "conclusion" to "estimate"; R071 result), FUNDAMENTALS, README rows (R069 rows added to both
READMEs, missing since R069), STATUS.
**Measured:** 31 of 32 instructions. Frames: exact on the first data run (one assembler-call bug first: IN's count is
1-32, not 0 for 32). Rate tolerance, hard sync only: +-0.5 % pass, +-0.7 % and +-1 % fail (R070 guessed 0.3 %; CAN
allows 1.58 %). explore/pio 69/69 -> 71/71; `src/` 3/3; `git diff e1c89ef -- explore/pio/src` empty.
**Result:** worked as a measurement. A destuffing receiver fits D1; what does not fit is everything that needs a
third counter or an XOR: resync on recessive-to-dominant edges (for CAN's 1.58 %), the ACK at the right bit (the
frame length), and the CRC check before it.
**Lesson:** none new; supports C24 (the receiver also keeps the last bit in the program counter).
**Inbox:** none open (checked at the start of this step).
**Next:** R072 review (a multiple of 6): whether CAN receive becomes a benchmark role and what counts; D4 and the
64-word question in the light of R070-R071; the MDIO model.

---

## R070 · 2026-12-17 18:10 · WORK · B4 held-out breadth (step 4 of 8: CAN receive, paper count only)
**Hypothesis:** If CAN receive with an on-time ACK is counted on paper first (L18), it shows whether a second CAN
step on the frozen designs can pass, or whether it is the case that marks the limit of 32-word programs; expected:
D1 short of counters, D2 borderline.
**Did:** Paper count for both designs, written in DIRECTIONS (B4, step 4) with the reasoning; STATUS. No code.
What a receiver needs at once: a run counter (destuffing), the bits left to the end of the CRC (the ACK's place;
host-supplied from the DLC, about 1.4 bits of host time), a resync timeout (falling edges come only on some bits),
and a bits-per-word counter or one RX word per bit.
**Measured (paper):** D1 about 28-32 words only without resync (hard sync on SOF; senders within about 0.3 %, where
CAN allows 1.58 %), over 32 with resync: it has 2 counters for 3-4 jobs. D2 about 32-36 words. Neither checks the CRC
before the ACK (D1 has no XOR; D2 about 9 more words), so either would ACK a bad frame.
**Result:** partial, as expected: no CAN receiver is started this session. The finding is that a full CAN node is
past what either instruction set does in 32 words, which bears on D4 (assists) and the 64-word question, both for
the review and Yousef. A listen-only receiver probably fits both and is the cheap next try if the review wants it.
**Lesson:** none new (L18 applied: the count saved a failed build). For the review: counters, not instructions, are
D1's limit here, as for SWD's split on D2 it was words.
**Inbox:** none open (checked at the start of this step).
**Next:** R071: listen-only CAN receive, or leave it to the R072 review to decide with D4 in view.

---

## R069 · 2026-12-17 18:00 · WORK · B4 held-out breadth (step 3 of 8: CAN's spare, the end-of-CRC stuff bit exact)
**Hypothesis:** If the exact (clock-for-clock) CAN test is run on ID 0x009, whose CRC ends in 5 dominant bits, the
stuff bit after the last CRC bit and the path from it into the CRC delimiter are on the 480-clock grid on both
designs, as the paper timing says; until now only the receiver's 2 % grid judged that path (in `test_can_heldout`).
**Did:** Both test files: the exact test's body became `can_exact(dut, ident, data)`; new
`test_can_heldout_exact_stuff_after_crc` runs it on ID 0x009, DLC 0 and asserts the encoder's last 6 stuffed bits
are 5 dominant CRC bits and the recessive stuff bit. READMEs, DIRECTIONS, STATUS.
**Measured:** both new tests pass on the first run: pins equal the reference model clock for clock, the bus equals
the encoder's bits with every bit exactly 480 clocks, ACK reported. explore/pio 68/68 -> 69/69, explore/pru 47/47 ->
48/48; `src/` 3/3; no RTL change (`git diff e1c89ef`, `git diff 11653de` empty). No mutation specific to this path
was tried: every instruction on it is also on the paths of the existing exact test, so a timing mutation there
fails both.
**Result:** worked as expected; the one CAN path that was only judged within tolerance is now exact on both designs.
**Lesson:** none new.
**Inbox:** none open (checked at the start of this step).
**Next:** CAN receive on D1 (destuffing and clock recovery, judged by the bench's `CanSender`), paper count first.

---

## R068 · 2026-12-17 17:50 · WORK · B4 held-out breadth (step 2 of 8: CAN 2.0A transmit on D2)
**Hypothesis:** If D2 reads the last bit back from the bus (RX still shows it before the new bit is driven) instead
of keeping it in a register or in the program counter, a two-level branch on (C, RX) decides "same" or "changed",
and with one-clock pads every path can be made exactly 480 clocks; paper count 32 with the end-of-program wrap
(31 -> 0) standing in for the jump back. Expected: fits exactly, held-out D2 8 -> 9 with no RTL change. DIRECTIONS
predicted stuffing would be the model most likely to overflow D2's 32 words.
**Did:** `explore/pru/test/test.py`: `can_program` (32 instructions), `can_words` (15 bits per word with a marker
above, as D2's SWD program; a 0 word ends the frame), `CanCore` (model with RX fed back), `can_session` (streams
words while the TX FIFO has room and drains ACK words meanwhile: C23 applied from the start), and D1's three tests
(exact on ID 0x000 / 0xFF, whose 3 words and the 0 word fit the FIFO preloaded; 7 frames back to back; negatives).
README rows, FUNDAMENTALS (table, held-out count, open question), DIRECTIONS, C24.
**Measured:** explore/pru 44/44 -> 47/47 (229 s), passing on the first run; `src/` 3/3; `git diff 11653de --
explore/pru/src` empty. Program 32 of 32 (paper count 32). Every bit exactly 480 clocks on the exact frame (stuff
bits of both values, 3 word boundaries); pins equal the model clock for clock. Held-out D2 8 -> 9 (7 chip-handled
+ 2 host-assisted); D1 9 (all chip-handled).
**Result:** worked; the overflow prediction was wrong. D2's program is 2 words longer than D1's (no delay field: the
four branch leaves need two 1-clock pads, and every hold is its own DELAY) and leaves no room: anything more (a
retransmit on a missing ACK, arbitration-loss detection) would not fit. D1 has 2 words spare.
**Lesson:** candidate C24 (keep out of storage any state the line already shows: D1 used the program counter, D2
the bus read-back).
**Inbox:** none open (checked at the start of this step).
**Next:** a small B4 step (the stuff-after-CRC case clock for clock on both designs), or wait for the R072 review's
next model (MDIO).

---

## R067 · 2026-12-17 17:22 · WORK · B4 held-out breadth (step 1 of 8: CAN 2.0A transmit on D1)
**Hypothesis:** If D1 keeps the last bit's value in the program counter (two copies of the bit code) and Y counts
the run, bit stuffing fits on the chip with the CRC on the host, in about 29-31 instructions (paper count), with
every bit exact at 480 clocks under CLKDIV = 16 (30 ticks per bit), and the bench receiver accepts and ACKs every
frame; held-out D1 8 -> 9 with no RTL change.
**Did:** `explore/pio/test/test.py`: `can_program` (30 instructions), `can_words` (host side: CRC-15 and SOF..CRC
packed 26 bits per word with a count and a last-word flag; a frame is at most 4 words, so it fits the TX FIFO),
`CanEngine` (the reference model with RX fed back from TX), `can_session`, and 3 tests: exact (pins equal the model
clock for clock; the bus equals the bench encoder's wire bits, every run a whole number of 480-clock bits, ACK pushed),
7 frames back to back (DLC 0-8, all-0 and all-1 data, a remote frame, ID 0x009 with the stuff bit after the last CRC
bit), negatives (a never-stuffing variant caught as "stuff bit missing"; the next SOF one bit early caught in the 3rd
intermission bit; a wrong host CRC rejected, not ACKed, and reported by the program as no ACK; a receiver with ACK
off reported as no ACK). README program row and measurement row; FUNDAMENTALS table and open question; DIRECTIONS.
The timing is solved on paper first: every edge-to-edge path is 30 ticks (stuff paths carry a 6-tick hold where the
normal path spends it on the word counter; a 4-tick PAD matches the word-refill path; a 3-tick NOP puts the CRC
delimiter on the grid; 84 ticks of gap make the next SOF come exactly after 3 intermission bits).
**Measured:** explore/pio 65/65 -> 68/68 (254 s); `src/` 3/3; `git diff e1c89ef -- explore/pio/src` empty. Program
30 of 32 instructions (paper count 29-31). Every bit exactly 480 clocks on the exact frame (two words, stuff bits of
both values). Held-out D1 8 -> 9, all chip-handled.
**Result:** worked. Two harness faults on the way, none in the program: the session waited for "TX FIFO empty" as
the end of a frame (it comes when the last word is pulled, up to about 50 bits early), and read the ACK words only
at the end, so the 4-deep RX FIFO filled and PUSH stalled the program after 4 frames (the first run hung for 14
minutes before I killed it). Fixed by waiting for one ACK word per frame and draining the RX FIFO while waiting.
**Lesson:** candidate C23 (take "done" from the program's result word and drain the RX FIFO while waiting). Design
point for FUNDAMENTALS: holding a bit of state in the program counter (two copies of the code) frees a counter; it
is what lets bit stuffing fit with one counter.
**Inbox:** none open (checked at the start of this step).
**Next:** R068 (B4): CAN transmit on D2, paper count first; D2's 32 words were already full for NEC IR and PS/2.

---

## R066 · 2026-12-17 17:14 · REVIEW · B4 held-out breadth, second round (model 1: CAN 2.0A transmit)
**Hypothesis:** If this review writes the CAN 2.0A transmit model with self-tests that each fail under a matching
mutation, B4's first two work steps can run CAN on D1 and D2 with a model that is known to catch a wrong
transmitter, and the held-out count can rise by one on each design.
**Why a review now:** R066 is a multiple of 6. R065 was a review and no work step has run since, so the review part
is light on purpose: no journal entries to distil, no lessons to promote, FUNDAMENTALS unchanged (its open question
on bit stuffing is what this model tests). The direction (B4) continues as written; its first model is this step.
**Did:** New session (preflight clean: no lock, tree clean, inbox empty). CI: all `test`, `docs` and `gds` runs on
`main` green through R065; recorded R065's gds (e84fa6b: 278 cells, 0.339 %, slack 11.379 ns, precheck 10/10, GL 3/3;
`src/` unchanged since R056). New `bench/protocols/can.py`: `CanReceiver` (the benchmark model; online decode because
the ACK must be driven during the frame, after a correct CRC; wired-AND bus passed to the design's RX) and
`CanSender` (partner, with broken-transmitter options). Six self-tests in `bench/selftest/test_models.py`; README
held-out table (CAN moved out of "Stretch"); `bench/CHANGELOG.md` (rule 5, review run); DIRECTIONS (B4 status).
Choices: base frames only (IDE recessive is an error), DLC 9-15 = 8 bytes, sample at mid-bit, resync on every
recessive-to-dominant edge with a 2 % grid like DMX, bus integration of 11 recessive bits before the first SOF
(dominant levels before that are ignored, as a real node does), default 480 clocks per bit (125 kbit/s), self-tests
at 48 to stay fast.
**Measured:** bench self-tests 48/48 -> 54/54. Independence (the trap the selftest header warns about): the model's
shift-register CRC equals plain polynomial division on 300 random frames, and a hand-checked wire (ID 0, DLC 0: CRC 0,
34 dominant bits stuffed as 6 x (5,1) + 4) at 480 clocks per bit. The stuff-after-last-CRC-bit edge case is hit by
ID 0x009 (CRC 0x7C20). Mutations (not committed): no destuffing fails 5/6, ACK one bit late 4/6, wrong polynomial in
the model only 2/6 (the two-ways test catches what a loopback cannot), no grid check 1/6 (the rate test).
**Result:** worked. One limit found while writing the tests and written down rather than hidden: a transmitter that
drops only the stuff bit after the last CRC bit is one bit short and looks like a good frame to any receiver (the
ACK lands in its ACK delimiter); only the transmitter can see it, so the design harnesses must assert that the
program itself read the ACK.
**Lesson:** none new (L7 and L8 applied; the two-ways CRC is L7's "a check that can fail" for a shared helper).
**Inbox:** none open.
**Next:** R067 (B4): CAN transmit on D1, paper count first (L18): bit timing at 480 clocks, stuffing and CRC-15 in
the program or the host, ACK read back and reported; the harness asserts the frames and that the program saw the ACK.

---

## R065 · 2026-12-17 09:28 · REVIEW · B3 margins and start-up campaign (close) -> B4
**Hypothesis:** If this review closes B3 against its exit criteria, promotes C16 and writes a next direction that
pays off under either Converge choice, the last two weeks of Explore go to the top score item (held-out protocols)
without waiting on Yousef's D1/D2 decision.
**Why a review now:** B3 used its whole budget (R058, R059, R061-R064), which triggers a review (PROTOCOL 3.3). This
review changes no bench or test code (no time left this session for full suite runs); the benchmark work goes to
R066, which is a review anyway (a multiple of 6).
**Did:** Read R061-R064. CI: every `test` and `docs` run of R057-R064 green; their gds runs are still queued or
building (the oldest, R057's, at 67 min with 8 queued behind it), so nothing new to record. `LESSONS.md`: C16 ->
**L26** (the host port bounds every sustained rate: 256 clocks per word; the 332 and 408 figures labelled as bench-host
numbers, since they include the bench host's 12-clock frame gap); no candidates left. `DIRECTIONS.md`: B3 closed with
its outcome; **B4 held-out breadth, second round** written (why, hypothesis, candidate models CAN 2.0A transmit, MDIO,
I2S, budget 8, exit rule) before any work on it. `FUNDAMENTALS.md`: the open questions (bit stuffing untested; B3's
point that a passing suite is not robustness). STATUS trimmed to one screen; the rule-5 question about held-out
models in work runs is back (it was dropped in R057 as moot and is live again with B4).
**Measured:** nothing new (documentation only). B3's totals: 7 hidden faults (2 zero-margin rates, 5 start-up pulses)
fixed or re-quoted; explore/pio 54 -> 65 tests, explore/pru 36 -> 44, bench 45 -> 48 this session; no RTL change on
either design (`git diff` against `e1c89ef` and `11653de` empty after every step).
**Result:** B3 done; B4 next. B4 needs a model before its first work step, and models are written in reviews, so
R066 (review) writes the CAN 2.0A transmit model; R067-R068 run it on D1 and D2.
**Lesson:** L26 promoted; none new.
**Inbox:** none open.
**Next:** R066 review: CAN 2.0A transmit model (bit stuffing, CRC-15, ACK slot) with self-tests and mutations; the
open-drain check moved into the bench's `design_puller`; output-delay options for the 1-Wire, PS/2 and I2C models.

---

## R064 · 2026-12-17 09:18 · WORK · B3 margins and start-up campaign (step 6 of 6, open-drain discipline)
**Hypothesis:** The bench's `design_puller` treats a design pin as pulling low only when its driver is on with
value 0 and says outright that driving it high "is not modelled". If the I2C, 1-Wire and PS/2 harnesses of both
designs fail whenever an open-drain pin's driver is on with value 1, either a program shows a hidden high drive
(contention with a device holding the line low) or the suites pass and the property becomes a checked one. Expected:
they pass, because every one of those programs moves the line by its direction (side-set directions or PIN
direction) with the value left at 0, and R059's survey saw no open-drain pin driven at start.
**Did:** Both test files import the bench puller as `_bench_design_puller` and define `design_puller` with the same
result plus an AssertionError when the driver is on with value 1, so every existing I2C (D1), 1-Wire and PS/2 (both)
test runs with the check, with no change to the bench (a review-only area, rule 5). New test on both,
`test_open_drain_check_catches_high_drive`: the R063 word-pulse program on an open-drain line, the check reports
"driven high" (L7). READMEs, DIRECTIONS, STATUS.
**Measured:** explore/pio 64/64 -> 65/65, explore/pru 43/43 -> 44/44: no program drives an open-drain pin high in any
test; the catch test fails the line as expected. `git diff e1c89ef -- explore/pio/src`, `git diff 11653de --
explore/pru/src`: empty.
**Result:** worked as expected: a property that was assumed is now checked in every open-drain test. B3's 6 steps are
used: R058 margins (SWD, JTAG), R059 start-up pulses fixed in 5 programs, R061 SPI master margins, R062 SPI slave MISO
until selected, R063 host-port rate measured, R064 open-drain checked. No RTL change on either design.
**Lesson:** none new. For the review: the bench's `design_puller` should carry this check itself (a benchmark
change), so new designs get it without a test-file wrapper.
**Inbox:** none open (checked at the start of this step).
**Next:** R065 review (B3's budget is used up): close B3; promote C16 (measured R063); move the open-drain check
into the bench and add output-delay options to the 1-Wire, PS/2 and I2C models; plan the last two weeks of Explore
and the run-up to Converge, which still waits on Yousef's D1/D2 choice.

---

## R063 · 2026-12-17 09:08 · WORK · B3 margins and start-up campaign (step 5 of 6, host-port rate, C16)
**Hypothesis:** C16 (R043) says, from arithmetic only, that the host port delivers at best one 32-bit word per 256
clocks (SCK = clk/8, 32 bits x 8 clocks), so it, not the engine, bounds every sustained transmit rate. If a program
that only marks each word it pulls runs with the host streaming words, the marks should be exactly 256 clocks apart,
and one word per frame should cost a 5-byte frame plus the gap between frames.
**Did:** First attempt (D1, not kept): a 32-byte Manchester frame streamed in one WRITE_FIFO frame with 1 word
preloaded, at several rates in both word formats: every case failed, also where the host should keep up (the first
streamed word lands about 320 clocks after the frame begins, after the preloaded word has run out; and with no flow
control a 4-word FIFO absorbs only a few words of rate mismatch). That tests the harness, not the port, so it was
replaced by a direct measurement on the pins: `word_pulse_program` (6 instructions: pin low, drive, then per word
PULL, pin high, pin low) and `test_host_port_word_rate` on both designs (12 words: one frame; one word per frame;
one word per frame after a status poll), asserting the spacings exactly. FUNDAMENTALS (primitive 10 now measured),
LESSONS (C16 measured), DIRECTIONS, STATUS, READMEs.
**Measured:** both designs, identical (one host port RTL): 256 clocks per word in one frame (11 of 11 spacings), 332
one word per frame (5 x 64 + a 12-clock frame gap of the bench host), 408 with a status poll per word (+ 64 + 12).
explore/pio 63/63 -> 64/64, explore/pru 42/42 -> 43/43. `git diff e1c89ef -- explore/pio/src`, `git diff 11653de --
explore/pru/src`: empty.
**Result:** worked; C16's number is now a measurement. Consequences in numbers: an endless stream needs bit times per
word x clocks per bit >= 256 (D1's host-encoded Manchester 16 bit times per word: 16 clocks per bit sustained; one
byte per word: 32); with one word per frame (332) or polling (408) it is 1.3x or 1.6x worse, so a host should batch
words and poll rarely. D2 takes 16 bits per pull, so its words carry half as many bit times at best.
**Lesson:** C16 measured (for the next review to promote). Process note: a pass/fail sweep of a whole protocol mixed
three effects (start-up latency, overrun, underrun); measuring the one quantity directly on a pin settled it in one
run.
**Inbox:** none open (checked at the start of this step).
**Next:** R064 (B3, last step): open-drain discipline: on both designs, check through the existing I2C, 1-Wire and
PS/2 harnesses that a program never drives an open-drain pin high (the bench's `design_puller` does not model it).

---

## R062 · 2026-12-17 08:59 · WORK · B3 margins and start-up campaign (step 4 of 6, SPI slave MISO)
**Hypothesis:** R059's model survey showed both SPI slave programs driving MISO from the first clock whatever CS_N is.
If the programs wait for CS_N before setting MISO's direction, MISO stays free until first selected with no size or
speed cost; releasing it between frames as well needs the program to see CS_N rise while it follows SCK, which on
paper does not fit cheaply on D1 (WAIT and JMP PIN see one pin each).
**Did:** Paper count first. Full release (between frames too) needs the host to mark each frame's last byte: D1 CPHA 1
11 -> about 15 words, CPHA 0 14 -> about 20 with the next byte's first bit 2 clocks later (minimum half period about
9 instead of 7); not done, written as a limit. Done: reorder only. D1 CPHA 0: PULL, WAIT CS_N low, SET PINDIRS (the
reply is queued before the frame anyway: CPHA 0 needs its first bit before the first edge), so the first bit is as
early as before; D1 CPHA 1 and D2 both modes: WAIT CS_N low, then the direction. New test on both designs,
`test_spi_slave_miso_released_until_selected` (CS_N high and a reply queued: MISO undriven for 2000 clocks in every
mode, driven within 20 clocks of CS_N falling). Seen to fail: run against HEAD's programs it fails on both designs
("mode 0: MISO driven while CS_N was high"); the old programs were restored from the working copy afterwards. READMEs
(also a missing full stop from R059), DIRECTIONS, STATUS.
**Measured:** explore/pio 62/62 -> 63/63, explore/pru 41/41 -> 42/42, `src/` 3/3; the existing minimum-half-period
tests (D1 7 / 6, D2 10 / 6, each failing 1 clock below) still pass, so no speed was lost. Sizes unchanged (D1 14 / 11,
D2 12). `git diff e1c89ef -- explore/pio/src`, `git diff 11653de -- explore/pru/src`: empty.
**Result:** partial, as planned: free until first selected, at no cost; still driven between frames, which matters
only with a second slave on the bus. The cost of full release is on paper only.
**Lesson:** none new (L25's family: a pin's driver is part of the protocol from reset). Candidate for the review: a
WAIT that sees one pin cannot also watch a frame boundary; protocols with an asynchronous end (CS_N rising, a bus
reset) need either a host-supplied length or a two-pin condition.
**Inbox:** none open (checked at the start of this step).
**Next:** R063 (B3): C16, the host port's sustained rate, measured once per design with the SPI master streaming
bytes the host keeps queued (the protocol that should be host-bound first).

---

## R061 · 2026-12-17 08:50 · WORK · B3 margins and start-up campaign (step 3 of 6, SPI master margins)
**Hypothesis:** D1's SPI master reads MISO with IN on the sampling edge's instruction, the same placement as its SWD
and JTAG reads (R058), so with the slave's MISO late its margin should be half - 3 clocks: none at the quoted minimum
half period 3. D2 shifts MISO in on the instruction after the edge, so it should keep a few clocks at its minimum 5.
**Did:** `spi_run` on both designs takes `out_delay` for the bench slave (default 0). A throwaway matrix test per
design (removed before commit) over mode, half period and delay. Then `test_spi_master_margin` on both: D1, all 4
modes: half 4 passes with the slave 1 clock late, fails with 2, and half 3 fails with 1; D2, all 4 modes: half 5
passes 3 late, fails 4. READMEs, FUNDAMENTALS and STATUS rows re-quoted with their margin; DIRECTIONS progress.
**Measured:** matrix, D1 (every mode the same): half 3 / 0 late pass, 3 / 1 wrong, 4 / 1 pass, 4 / 2 wrong, 5 / 2
pass, 5 / 3 wrong: margin half - 3. D2 (every mode the same): half 5 / 0-3 pass, 5 / 4 wrong, 6 / 1 pass. Suites:
explore/pio 61/61 -> 62/62, explore/pru 40/40 -> 41/41. `git diff e1c89ef -- explore/pio/src`, `git diff 11653de --
explore/pru/src`: empty. No program change.
**Result:** worked as predicted. With 1 clock of margin the SPI master runs at half period 4 on D1 (7.5 MHz SCK) and
5 on D2 (6 MHz, with 3 clocks to spare): the table's 3 vs 5 becomes 4 vs 5. Margins matter for designed protocols
too, so the R066 review should give the 1-Wire, PS/2 and I2C slave models a delay option.
**Lesson:** evidence for L24 (a third D1 program with margin h - 3; a third D2 program that reads later and keeps
margin at its fastest). A D1 program could buy margin back at the same rate only by sampling on a later instruction,
which needs a free instruction in the half period: a trade-off for the Converge write-up, not a new lesson yet.
**Inbox:** none open (checked at the start of this step).
**Next:** R062 (B3): both SPI slave programs drive MISO from reset whatever CS is; release it while CS is high, if
it fits (paper count first), with a test that a second slave on the bus would see no contention.

---

## R060 · 2026-12-17 08:42 · REVIEW · B3 margins and start-up campaign (after step 2)
**Hypothesis:** If this review promotes the two candidates B3 has now measured and gives the SPI slave model the same
output-delay option, the remaining B3 steps can check the designed protocols (SPI master first) the way R058 checked
the held-out ones.
**Did:** Read R057-R059. `LESSONS.md`: C21 -> **L24** (device 1 clock late; quote rates with margin; R053, R058),
C22 -> **L25** (value before driver; check every program from reset; the harness that waits for idle hid it, which
refines L13); C16 stays a candidate (B3 step R063 measures it). `FUNDAMENTALS.md`: two consequences (output delay
eats into every read; start-up is part of the protocol). `DIRECTIONS.md`: B3 verdict and the plan for its last 4
steps. Benchmark (review run, rule 5): `SpiSlave` takes `out_delay`; self-test `test_spi_slave_output_delay`;
`bench/CHANGELOG.md`. STATUS.
**Measured:** bench self-tests 47/47 -> 48/48 (the new test passed on its first run: MISO changes exactly 1 clock
later at out_delay = 1 in all 4 modes, both bytes still read; a whole SCK period of delay reads wrong). Default path:
explore/pio 61/61, explore/pru 40/40, `src/` 3/3 rerun after the change. CI: gds runs of R057 and R058 building
(R056's recorded in R057); nothing new to record.
**Result:** B3 continues: both work steps found faults the existing tests hid (R058: two quoted rates with zero
margin; R059: start-up pulses in 5 programs), each fixed or re-quoted with no RTL change. Not stalled; budget
unchanged (4 steps left, R061-R064).
**Lesson:** L24 and L25 promoted; none new.
**Inbox:** none open.
**Next:** R061 (B3): SPI master margins on both designs with `SpiSlave(out_delay=1)`, each with its failing limit;
re-quote the minimum half periods (D1 3, D2 5 clocks at zero delay).

---

## R059 · 2026-12-17 08:31 · WORK · B3 margins and start-up campaign (step 2 of 6, start-up levels, C22)
**Hypothesis:** If every program that drives a line with a defined idle level is started from reset with no host
data and its pins are checked whenever driven, 1-3 programs older than C22 will show R055's start-up pulse (direction
before value), each fixable by reordering with no size change; idle-low lines (WS2812, NEC, SWCLK, TCK) will be
clean because a pin's reset value is 0.
**Did:** Model survey first (scratch script over every program on `pa.Engine` and `pruasm.Core`: first driven value
of each pin from reset). Then RTL tests on both designs: `startup_levels` (reset, load, start, record 3000 clocks;
faults are a listed pin driven away from idle, or never driven), `test_startup_idle_levels` (D1 10 programs: UART TX,
UART TX with divider, SPI master modes 0-3, WS2812, NEC IR, JTAG, JTAG bit engine, DMX512; D2 9: UART TX, SPI master
modes 0-3, WS2812, NEC IR, SWD, JTAG, DMX512) and `test_startup_check_catches_pulse` (UART TX with the old order:
exactly one fault, pin 0 low). Ran them on the unfixed programs, then fixed: D1 `uart_tx_program`,
`uart_tx_program_div`, `spi_master_program` (value first; the frame's final JMP goes to the CS-high instruction, 0);
D2 `uart_tx_program`, `spi_master_program` (SCK idle, then directions of SCK and MOSI, CS high, CS direction; BRA 3).
UART TX tests' run-length slices follow the trace's new first run (D1 now also asserts the idle run is 4 clocks and
the pin undriven on the first). READMEs, LESSONS (C22 evidence), DIRECTIONS, STATUS.
**Measured:** before the fix, D1: UART TX pin 0 low at 1 clock, the divider version for 130+, SPI CS low 1 clock in
all 4 modes; D2: UART TX 1 clock, SPI CS low 2 clocks in modes 0-1, and in modes 2-3 SCK driven low then raised at
clock 3 while CS was low. The catch test passed (exactly one fault). After: explore/pio 59/59 -> 61/61, explore/pru
38/38 -> 40/40 (every existing UART and SPI test still passes, RTL = model). Sizes unchanged (D1 13, 9, 11; D2 14, 20).
SPI frames: CS high 1 clock longer between frames. Not drive-at-start: D1 SWD (nothing driven until host data), both
I2C, 1-Wire and PS/2 (open-drain). `git diff e1c89ef -- explore/pio/src`, `git diff 11653de -- explore/pru/src`: empty.
**Result:** worked, more than predicted: 4 program families (5 programs) had the pulse, all passing their tests
because each harness waits for the idle level before its bench model listens (L13), which is exactly what hid it.
The idle-low lines were clean, as predicted. Side finding from the survey: both SPI slave programs drive MISO from
reset whatever CS is (on a shared bus, contention with another slave).
**Lesson:** C22 now has 5 cases on both designs; for the R060 review: promote, with the cheap from-reset check as the
rule. Candidate refinement of L13: a harness that waits for the idle level must also check what happened before it.
**Inbox:** none open (checked at the start of this step).
**Next:** R060 review: judge C21 (R053, R058), promote C22, decide the rest of B3 (SPI slave MISO release, other
device-driven reads with a delay, C16's sustained rate).

---

## R058 · 2026-12-17 08:22 · WORK · B3 margins and start-up campaign (step 1 of 6, SWD/JTAG margins)
**Hypothesis:** If the SWD and JTAG programs on both designs run against targets whose output is 1 clock late
(`out_delay`, R057), D1's programs will show a margin of exactly h - 3 clocks (each reads on the instruction that
raises the clock, R053), so R052's SWD bit engine at 6 clocks per cycle fails at 1 clock late, while D2's bit
engines, which read later in the cycle, keep at least 1 clock at their fastest rates.
**Did:** Plumbed `out_delay` through the SWD and JTAG harnesses of both designs (default 0) and turned R052's two
bit-engine tests into session helpers with the tests calling them (`swd_bit_session`, `jtag_bit_session`). First a
throwaway matrix test per design (scratch, removed before commit) over h and delay. Then new tests, each with its
failing limit (L7): D1 `test_swd_heldout_margin` (h 4: 1 late passes, 2 fails), `test_swd_heldout_margin_limit` (h 3:
1 late fails), `test_jtag_heldout_margin` (h 4: 1 passes, 2 fails), `test_swd_bit_engine_margin` (h 4 passes 1; h 3
fails 1, contention), `test_jtag_bit_engine_margin` (h 4: 1 passes, 2 fails); D2 `test_swd_heldout_margin` (SWCLK
high 1: 2 late passes, 3 fails by contention), `test_jtag_heldout_margin` (TCK high 2: 5 passes, 6 fails). READMEs of
both designs, FUNDAMENTALS (the margins), DIRECTIONS (progress), STATUS.
**Measured:** matrix, D1: SWD h 4 / 1 late pass, h 3 / 1 fail, h 4 / 2 fail, h 5 / 2 pass; JTAG h 4 / 1 pass, h 4 / 2
fail, h 5 / 2 pass, h 5 / 3 fail; SWD bit engine h 3 / 1 fail, h 4 / 1 pass, h 4 / 2 fail; JTAG bit engine h 4 / 1
pass, h 4 / 2 fail, h 5 / 2 pass: margin h - 3 in all 4 programs. D2: SWD high 1 / 1 and 2 pass, 3 fail; JTAG high
2 / 1-5 pass, 6 and 7 fail. Suites: explore/pio 54/54 -> 59/59, explore/pru 36/36 -> 38/38, `src/` 3/3. `git diff
e1c89ef -- explore/pio/src` and `git diff 11653de -- explore/pru/src`: empty.
**Result:** worked as predicted, and no program needed a fix: R053 had already moved D1's JTAG read; the one rate
quoted with no margin was R052's D1 SWD bit engine at 6 clocks per cycle (now quoted 8 with 1 clock). With at least
1 clock of margin: SWD 8 clocks per cycle on D1, 6 on D2; JTAG 8 on D1, 9 on D2. D2's bit-engine split costs host
round trips but leaves its reads later in the cycle; the table now says so.
**Lesson:** evidence for C21 (a second program family measured: the R052 SWD bit engine had the same zero margin
R053 found in R047's SWD). Candidate refinement: on a design that samples on the clock-raising instruction, the
margin is h - 3 by construction, so the fastest rate with margin is one clock per half period slower.
**Inbox:** none open (checked at the start of this step).
**Next:** R059 (B3): C22 start-up check of every program that drives an idle-high pin, both designs, model first.

---

## R057 · 2026-12-17 08:09 · REVIEW · B2 held-out breadth campaign (close) -> B3
**Hypothesis:** If this review closes B2, adds an output-delay option to the SWD and JTAG targets (C21) and picks a
next direction that pays off under either Converge choice, the remaining Explore steps measure robustness on both
frozen designs instead of waiting on Yousef's D1/D2 decision.
**Why a review now:** R057 is not a multiple of 6 and nothing stalled, but DIRECTIONS said B2 ends after R056, so a
work run had no direction, and choosing the next one is a review decision. R060 is still a review (multiple of 6).
**Did:** Preflight clean; CI green: every gds run for R047-R056 passed (49-71 min), recorded R056's (13f094a: 278
cells, slack 11.379 ns, precheck 10/10, GL 3/3). Read R055-R056. Benchmark (review run, rule 5): `SwdTarget` and
`JtagTarget` take `out_delay` (default 0; drive and release of SWDIO, and TDO, applied that many clocks after the
edge the target saw); self-tests `test_swd_output_delay`, `test_jtag_output_delay`; `bench/CHANGELOG.md`.
`FUNDAMENTALS.md`: B2's outcome under the D1/D2 table, JTAG row 27 -> 26, the open question on data-dependent
decisions answered by SWD, the delay option noted. `DIRECTIONS.md`: B2 closed with its outcome; **B3 margins and
start-up campaign** written (hypothesis, plan, budget 6, exit rule) before any work on it. `LESSONS.md`: C16, C21,
C22 kept as candidates (no second case yet). STATUS rewritten: the Converge choice moved to "Needs you" with its
2027-01-01 date; the stale rule-5 question removed; counts corrected to 8 and 6 + 2.
**Measured:** bench self-tests 45/45 -> 47/47. The SWD test's first version asserted that a 5-clock delay breaks the
partner host; it does not (the host reads just before its next rise, 8 clocks after the target saw the last one), so
the test now shows 5 passing and 8 (a whole cycle) failing; JTAG fails at 4 (the low phase). At out_delay = 1 the
target's changes land exactly 1 clock later than at 0 and DPIDR / IDCODE still read right. Default path unchanged:
explore/pio 54/54, explore/pru 36/36, `src/` 3/3.
**Result:** B2 done in 14 of 15 steps: held-out D1 4 -> 8 (all chip-handled), D2 4 -> 8 (6 + 2 host-assisted), no RTL
change. Next direction B3 chosen because the D1/D2 choice is Yousef's (rule 14): it works on both frozen designs
and improves the numbers the write-up will quote. D3-D5 not started: each would need a base design or more time than
Explore has left.
**Lesson:** none new; C21's tooling now exists, so B3 can judge it.
**Inbox:** none open.
**Next:** R058 (B3): SWD and JTAG RTL tests at `out_delay = 1` on D1 and D2, as new tests beside the old ones;
re-quote the fastest rates with their margin.

---

## R056 · 2026-12-17 05:22 · WORK · B2 held-out breadth campaign (step 14 of 15, DMX512 on D2)
**Hypothesis:** D2's 14-bit DELAY makes the break and the mark after break one instruction each, and a data bit is 4
one-clock instructions plus a DELAY, so a chip-handled DMX512 transmitter with D1's word format fits in about 20
words (D1: 17), the first held-out protocol since SWD on which D2 needs no host help.
**Did:** State read: R046's gds run finished (b447a32: 278 cells, slack 11.379 ns, precheck and GL pass, unchanged;
66 minutes with 9 gds runs queued), recorded; R047-R055's still building. `explore/pru/test/test.py`: `dmx_program`
(20 words), `dmx_words`, `dmx_run`, `test_dmx_heldout_exact` (RTL = model; break 5633, mark 768, slot runs from the
slot format with 2 clocks of mark between slots), `test_dmx_heldout`, `test_dmx_heldout_negative` (77 us break, short
stop bits). Model first: the program on `pruasm.Core`, its line decoded by `DmxMonitor`; the pin's value is set
before its direction from the start (C22). README, FUNDAMENTALS, DIRECTIONS, STATUS. No RTL change.
**Measured:** model: both packets decoded, both mutants caught, runs as planned. RTL: the three tests passed on the
first run; explore/pru 33/33 -> 36/36; `src/` 3/3. `git diff 11653de -- explore/pru/src`: 0 lines. 20 words against
D1's 17 (1.18x, the smallest D1/D2 gap of any transmitter: long fixed waits favour D2's wide DELAY).
**Result:** worked. D2 held-out 7 -> 8 (6 chip-handled + 2 host-assisted). Every held-out model in the benchmark now
passes on both frozen designs with no RTL change since each freeze. B2's goal is met with 1 budget step left.
**Lesson:** evidence for L17's shape: the D1/D2 size gap is widest for fast pin-moving protocols (WS2812 9 vs 22,
SPI 11 vs 20) and narrowest for slow fixed-timing ones (DMX512 17 vs 20, UART TX 13 vs 14).
**Inbox:** none open (checked at the start of this step).
**Next:** a review (R057): close B2, output-delay option for the bench targets (C21), check idle-high programs for
C22's start-up glitch, record the gds runs, plan the run-up to Converge on 2027-01-01.

---

## R055 · 2026-12-17 05:17 · WORK · B2 held-out breadth campaign (step 13 of 15, DMX512 on D1)
**Hypothesis:** D1's 8-bit delay field reaches DMX512's 240-clock bit in one instruction, so a transmitter with
framing on the chip (start bit, data, two stop bits, break and mark after break) fits in about 15-17 words with one
TX word per slot, and needs no clock divider.
**Did:** `explore/pio/test/test.py`: `dmx_program` (17 instructions), `DMX_CFG`, `dmx_words` (bit 0 = break first,
[8:1] the value), `dmx_run` (one TX word at a time while the FIFO has room; the line reads high when undriven, the
RS-485 idle bias), `test_dmx_heldout_exact` (RTL = model clock for clock; break 5634, mark 768, slot runs derived
from the slot format alone), `test_dmx_heldout` (two packets, 25 and 6 slots), `test_dmx_heldout_negative` (77 us
break, stop bits of about one bit). Model first: the program on `pa.Engine`, its line decoded by `DmxMonitor`.
README, FUNDAMENTALS, DIRECTIONS, STATUS. No RTL change.
**Measured:** the model check failed first: the program drove the pin (SET PINDIRS) before setting its value, so the
line was low for 1 clock at start and the monitor rejected it ("slot before the first break"); swapping the two
instructions fixed it (a real start-up glitch a DMX receiver would see). Then the model decoded both packets and
caught both mutants. RTL: the exact test first failed on my hand-written run list (slot 0x0F's four low data bits are
960 clocks, I wrote 1200) while RTL = model held; the list is now derived from the slot format. explore/pio 51/51 ->
54/54, `src/` 3/3. `git diff e1c89ef -- explore/pio/src`: 0 lines. 17 words; break 93.9 us, mark after break 12.8 us.
**Result:** worked. D1 held-out 7 -> 8, all chip-handled: D1 has now passed every held-out model in the benchmark with
no RTL change since the freeze.
**Lesson:** candidate C22: set an output pin's value before enabling its driver; at start-up the other order puts a
1-clock pulse on the line, which a receiver of an idle-high line (UART, DMX) takes as a start bit (R055; check other
programs that drive an idle-high pin, e.g. UART TX).
**Inbox:** none open (checked at the start of this step).
**Next:** R056: DMX512 on D2 (paper plan: 20 words; break and mark after break as single DELAYs).

---

## R054 · 2026-12-17 05:11 · REVIEW · B2 held-out breadth campaign (after step 12)
**Hypothesis:** If the review fixes how host-assisted passes are counted, sets B2's budget for the last model, and
adds the DMX512 model, then the last two B2 steps finish the held-out list on both designs and the D1/D2 table
compares like with like.
**Did:** Read R049-R053. `LESSONS.md`: C20 merged into **L21** (share the host encoding between model check and RTL
test; R049 failed without it, R051 passed with it); C16 and C21 stay candidates (C21 until the bench targets have an
output-delay option). `FUNDAMENTALS.md`: DMX512 row from the model; a note that every fastest rate was measured with
zero-delay targets (R053). `DIRECTIONS.md`: B2 R054 verdict, the counting rule (chip-handled vs host-assisted held-out
passes), budget 13 -> 15, the output-delay option deferred to R060. Benchmark (review run, rule 5):
`bench/protocols/dmx.py` (`DmxMonitor`, `DmxSender`), 4 self-tests, README and CHANGELOG. STATUS: both counts, a
question on weighing host-assisted passes, next steps.
**Measured:** bench self-tests 41/41 -> 45/45. The rate test failed on its first run: a 3.5 %-slow sender's 0x00
slot was rejected by the low-length check (9 low bits too long), not by the grid check the test expected; both are
right, so the off-rate test now uses slots without 9 low bits. Mutations (not committed): no grid check lets the
off-rate senders pass; no mark-after-break check lets the 6 us mark pass. `src/` 3/3. gds runs of R046-R053 all
still building at 05:08 (R046's started 04:11), so none recorded; the next session reads them.
**Result:** B2 continues to R056. Raw held-out counts are 7 and 7, but D2's SWD and JTAG are host-assisted bit
engines: D1 7 chip-handled, D2 5 + 2. Not stalled: R049-R053 added 3 held-out passes, L21's extension and C21.
Paper estimate for DMX512: D1 about 12-15 words (UART 8N2 with CLKDIV 60 for 1 us ticks, the break and mark after
break as SET with long delays, one host word per packet header and one per slot); D2 about 18-22 (D2's UART TX is
14; the break needs delay loops).
**Lesson:** L21 extended; none new.
**Inbox:** none open.
**Next:** R055: DMX512 transmitter on D1 (paper count first; model check against `DmxMonitor`, with the line high when
undriven).

---

## R053 · 2026-12-17 05:07 · WORK · B2 held-out breadth campaign (step 12 of 13, sample margins: D1 JTAG fix)
**Hypothesis:** R050's JTAG program reads TDO exactly 3 clocks after TCK falls at every h (the OUT that drops TCK has
delay 2), the synchroniser minimum with no margin; it passes only because `JtagTarget` changes TDO with no output
delay. If the target is 1 clock slower, every scan should read wrong; reading TDO on the instruction that raises TCK
(TDO changes only after a fall) should give h - 3 clocks of margin with no more instructions.
**Did:** Scratchpad model runs with the target's output 1 and 2 clocks late (`pins_in` from `L[t - 3 - lag]`), for
R050's program, D1's SWD (R047) and D2's SWD (R049). `explore/pio/test/test.py`: `jtag_program` loop is now OUT
(TCK falls) [h - 1], IN with the rise [h - 2], JMP Y-- ; the last bit is OUT [h - 1] then IN with the rise, so the
separate rise NOP goes: 26 instructions (27). README, FUNDAMENTALS (JTAG row; SWD timing row now says the margin),
STATUS (rates quoted with their margin; R054 review agenda). No RTL change.
**Measured:** R050's program with a 1-clock-late target: every scan wrong (IDCODE read as 0x974008ef). The new
program passes with 0- and 1-clock-late targets at h = 4, 5, 9; both mutants still caught. D1's SWD (R047) with a
1-clock-late target fails at h = 3 (the quoted 6 clocks per cycle; a write parity error) and passes at h = 4; D2's
SWD passes at every speed (it samples 5 or more clocks after the rise). RTL: explore/pio 51/51, `src/` 3/3.
`git diff e1c89ef -- explore/pio/src`: 0 lines.
**Result:** worked: a timing bug in a passing program, found by asking what the bench model leaves out (output
delay). The fix is a program change only, and smaller. The quoted fastest rates were each at zero margin: D1 SWD 6
clocks per cycle (1 clock of margin at 8), JTAG now 8 with 1 clock. R052's D1 SWD bit engine at h = 3 has the same
zero margin (not re-run; for the review). Housekeeping: the header times of R050-R052 were written a few minutes
after their commits (estimates); from here they come from `date`.
**Lesson:** candidate C21: a bench model with zero output delay hides sample points at the synchroniser minimum;
check every read of a target-driven pin with the model's output 1 clock late (a model option, review R054), and quote
the fastest rate with its margin.
**Inbox:** none open (checked at the start of this step).
**Next:** R054 review: record the gds runs of R046-R053; DMX512 model; output-delay option for `SwdTarget` and
`JtagTarget` (re-quote the rates); a counting rule for host-assisted held-out passes (D2's SWD and JTAG); B2 budget.

---

## R052 · 2026-12-17 05:00 · WORK · B2 held-out breadth campaign (step 11 of 13, the spare: D1 under D2's split)
**Hypothesis:** If D1 runs the same bit-engine split D2 needed for SWD and JTAG (R049, R051: the host decides), its
programs are about 0.6x D2's (the L17 ratio: about 13 vs 20 and 7-8 vs 14 words), so the D1/D2 gap on these
protocols in the table (29 vs 20, 27 vs 14) is the split D2 is forced into, not D2 being better at them (L22).
**Did:** `explore/pio/test/test.py`: `swd_bit_program(h)` (13 instructions), `swdb_write_words`, `swdb_read_word`,
`SwdBitProbe` (D2's host logic over D1's word widths), `swd_check` gets a `no_reply` parameter, `test_swd_bit_engine`
(h = 3); `jtag_bit_program(h)` (8 instructions: 16 cycles of (TMS, TDI) pairs per word by `OUT PINS, 2`, TDO read at
the rise), `JTAG_BIT_CFG`, `jtag_cycles` (the host's TAP walk, as D2's), `test_jtag_bit_engine` (h = 4). Model first
in the scratchpad (both pass at 3 speeds each). README, FUNDAMENTALS, DIRECTIONS, STATUS (plus a question on
gate-level tests of explore designs). No RTL change.
**Measured:** SWD bit engine 13 instructions, 6 clocks per SWCLK cycle (D2: 20, 6); JTAG bit engine 8, 8 clocks per
TCK cycle (D2: 14, 9); both pass D1's scripts with the same target logs, results and hand-counted rises (633 SWD,
272 JTAG with 16-cycle words padded by TMS 0 idle cycles). explore/pio 49/49 -> 51/51 (RTL passed at once).
`git diff e1c89ef -- explore/pio/src`: 0 lines. No new negative tests: these use the bench checks already seen to fail
in R047 and R050.
**Result:** worked, as predicted: under one split D1 is 0.65x (SWD) and 0.57x (JTAG) D2's size, so L17 holds for the
host-deciding split too. The table's D2-shorter cells for SWD and JTAG compare different splits; with the split D1
can afford (the chip deciding) D1 makes one host round trip per transaction or scan, D2 4-6. Not counted as new
held-out protocols (the same two).
**Lesson:** evidence for L22 and L17 (same split, same ratio); none new.
**Inbox:** none open (checked at the start of this step).
**Next:** R053: record the gds runs of R046-R052 when they finish (expect `src/` unchanged numbers); R054 review:
DMX512 model.

---

## R051 · 2026-12-17 04:53 · WORK · B2 held-out breadth campaign (step 10 of 13, JTAG host on D2)
**Hypothesis:** If the host walks the TAP and D2 only clocks (TMS, TDI) pairs and returns TDO, a JTAG host fits D2 in
about 14 words, where walking the TAP on the chip (D1's split, R050) would need about 49; TDO can be read in TCK's
high phase because the target changes it only after a fall.
**Did:** `explore/pru/test/test.py`: `jtag2_program(high)` (14 words; 15 with a DELAY), pure host functions shared by
the RTL test and the model check (C20): `jtag2_cycles` (the TMS/TDI cycles of a reset or a scan), `jtag2_words`
(7 pairs per 16-bit word with an end marker), `jtag2_tdo`; `JTAG2_SCRIPT` (D1's script), `jtag2_check`,
`jtag2_session`, `test_jtag_heldout` (TCK high 4 clocks) and `test_jtag_heldout_fast_and_negative` (high 2 clocks;
mutant hold_bug). Model first in the scratchpad (`pruasm.Core` against `JtagTarget`'s TAP logic). README,
FUNDAMENTALS, DIRECTIONS, STATUS. No RTL change.
**Measured:** model: passes with TCK high 2, 3, 4, 8 clocks (low 7), 189 rises = hand count; mutant caught (hold).
RTL: both new tests passed on the first run; explore/pru 31/31 -> 33/33. `git diff 11653de -- explore/pru/src`:
0 lines. 14 words; fastest TCK 9 clocks per cycle (D1: 8); one host round trip per 7 TCK cycles (6 per 32-bit DR
scan, against D1's 1).
**Result:** worked. D2 held-out 6 -> 7; both designs now pass all 7 written held-out models with no RTL change, but on
SWD and JTAG only because D2 hands the protocol logic to the host. Sharing the host encoding between the model check
and the RTL test (C20) worked: the RTL passed at once, unlike R049.
**Lesson:** evidence for C20 (shared host driver, RTL passed first time) and L22 (D2's two newest held-out passes
are bit engines).
**Inbox:** none open (checked at the start of this step).
**Next:** spare step: measure L22's split on D1 too (D1 as the same SWD/JTAG bit engines, about 13 and 7 words on
paper), so the D1/D2 comparison has both splits; or record the gds runs of R046-R051 when they finish.

---

## R050 · 2026-12-17 04:50 · WORK · B2 held-out breadth campaign (step 9 of 13, JTAG host on D1)
**Hypothesis:** If TCK and TMS are both side-set pins, D1 can walk the TAP itself (every TMS path is a side value in
the instruction that also times the phase), so a JTAG host with one command word and one TDI word per scan fits in
about 25-27 of 32 words and runs at 8 clocks per TCK cycle (TDO read 3 clocks after TCK falls).
**Did:** `explore/pio/test/test.py`: `jtag_program(h)` (27 instructions), `JTAG_CFG`, `jtag_scan_word`,
`JtagProbe` (hand count of TCK rises: 6 per reset, n + 5 per DR scan, n + 6 per IR scan), `jtag_setup`,
`jtag_session`, `jtag_check`, `test_jtag_heldout` (h = 5) and `test_jtag_heldout_fast_and_negative` (h = 4; mutants
hold_bug and no_exit_tms). Model first (L21): a scratchpad co-simulation of `pa.Engine` against `JtagTarget`'s TAP
logic and wire checks. README, FUNDAMENTALS (program table, primitive 6 evidence, D1 vs D2 rows), DIRECTIONS,
STATUS. No RTL change.
**Measured:** model: passes at h = 4, 5, 9 (189 TCK rises = hand count); both mutants caught (hold; the no-TMS-exit
program's scans return 0xF / 0xFFFFFFFF and its log differs). RTL: both new tests passed on the first run (this time
the RTL probe's read was written once per scan, C20); explore/pio 47/47 -> 49/49. `git diff e1c89ef --
explore/pio/src`: 0 lines. 27 of 32 words; fastest TCK 8 clocks per cycle (7.5 MHz).
**Result:** worked. D1 held-out 6 -> 7. The split: the chip walks the TAP and puts TMS 1 on the last bit (a copy of
the 3-instruction loop body with TMS 1 in its side-set), the host sends one command and one TDI word per scan and
gets one TDO word: 1 round trip per scan. Paper count for D2 (next step): walking the TAP itself is about 49 words
(every TMS step is 3 one-clock instructions, 16-bit data words need re-arming), so D2 will need the bit-engine split
again (host sends (TMS, TDI) pairs, about 14 words); D1 under that split would be about 7.
**Lesson:** none new (L12 again: side-set on two pins made the TMS paths free; L22 for the split).
**Inbox:** none open (checked at the start of this step).
**Next:** R051: JTAG host on D2 as a bit engine of (TMS, TDI) pairs, TDO read in the high phase.

---

## R049 · 2026-12-17 04:40 · WORK · B2 held-out breadth campaign (step 8 of 13, SWD host on D2)
**Hypothesis:** If D2 uses D1's split (R047: the chip clocks in an OK read's data phase itself), the program overflows
32 words, because PULL and PUSH move 16 bits and every SWCLK edge is its own instruction; the structural fix (L18,
L22) is a generic bit engine with every SWD decision on the host, which should fit in about 20 words at the cost of
host round trips.
**Did:** Paper count of D1's split on D2: about 33-36 words (ACK test 3, read-flag test 2, three re-armed 16-bit read
loops with pushes, turnaround and tail on top of a 19-word core), so not written. `explore/pru/test/test.py`:
`swd2_program(high)` (20 words; 22 with a DELAY in each loop), word helpers (`swd2_write_words`, `swd2_read_word`: a
marker bit above the data ends each loop, shift right until 0, no counter), `Swd2Probe` (the host does request,
turnaround and ACK, then data or a turnaround, with a hand count of SWCLK rises), `swd2_setup`, `swd2_session`,
`swd2_check` (D1's script and checks, except that ACK 0b111 now gets only a turnaround), `test_swd_heldout`
(SWCLK high 4 clocks), `test_swd_heldout_fast_and_negative` (high 1 clock; mutants no_release and hold_bug), and a
local `status` helper. Model first (L21) with a scratchpad co-simulation of `pruasm.Core` against
`SwdTarget._protocol()`. README, FUNDAMENTALS, DIRECTIONS, STATUS. No RTL change.
**Measured:** model: passes with SWCLK high 1, 2, 4 and 7 clocks, low 5, rises = hand count (633); both mutants
caught. RTL: first run failed both tests with "timeout waiting for an RX word". A temporary RTL-vs-model trace test
(removed) showed RTL = model and the ACK word pushed, so the fault was my RTL probe: a list comprehension awaited one
RX word per bit; the model script had its own probe written correctly. Fixed, then both pass; explore/pru 29/29 ->
31/31. `git diff 11653de -- explore/pru/src`: 0 lines. Fastest SWCLK 6 clocks per cycle, the same as D1.
**Result:** worked, with a cost: D2's held-out count 5 -> 6, but its SWD host is a bit engine, and the host makes
every protocol decision, with 4-5 SPI round trips per transaction against D1's 1-2. D1 under this same split would be
about 13 words on paper (not run), so L17's ratio holds (about 1.5x) and the 20 vs 29 is a split difference, not an
ISA one (L22). Whether a bit-engine pass should weigh less than an autonomous one is a judging question for Yousef's
Converge choice; it is noted in the STATUS table.
**Lesson:** candidate C20: when a model check re-implements the host driver, it does not cover the RTL test's driver;
share one host driver between model and RTL runs, or check the driver against the model trace first (R049 lost one
RTL run to a driver bug the model could not see). Evidence for L22: R049 (overflow fixed by moving decisions to the
host, at the cost of round trips).
**Inbox:** none open (checked at the start of this step).
**Next:** R050: JTAG host on D1's frozen ISA against `JtagTarget` (paper count first; TCK and TMS on side-set, TDI by
OUT, TDO by IN; note the split).

---

## R048 · 2026-12-17 04:31 · REVIEW · B2 held-out breadth campaign (after step 7)
**Hypothesis:** If the review folds R043-R047 into the shared knowledge (real timing, the host/engine split, the CI
lesson) and adds the held-out model that tests the most new primitives, the remaining B2 steps measure something new
on both designs before Converge.
**Did:** Read R043-R047. `LESSONS.md`: C15 + C19 -> **L22** (fix the host/engine split before comparing programs or
ISAs); C17 -> **L23** (classify a red gds log first); C18 merged into **L11** (depth ranks designs, ns good to about
+-1.5 ns; three real points); **L4** gets the real areas (D1 16.0 %, D2 13.1 %; three D1 engines about 42 %); L17's
exception rephrased under L22; C16 stays a candidate (unmeasured). `FUNDAMENTALS.md`: real area and timing in the
constraints, gds_explore, SWD row measured (6 clocks per cycle on D1), JTAG timing row, primitive 6 (branch on one
time-critical outcome; a last bit with a second signal). `DIRECTIONS.md`: B2 review verdict and plan. Benchmark
(review run, rule 5): `bench/protocols/jtag.py` (`JtagTarget`, `JtagHost`), 4 self-tests, README and CHANGELOG.
**Measured:** bench self-tests 37/37 -> 41/41. One self-test failed on its first run: my hand index for the shifting
rises was one early (the host's own read was right), fixed in the test. Mutations (not committed): no shift on the
Shift -> Exit1 edge fails 3 of 4 JTAG tests; TDO changed on rises fails only the wire test; no setup check lets the
setup host pass. `src/` 3/3 unchanged; CI for R046/R047 still building.
**Result:** B2 continues: 7 of 13 steps, D1 6 held-out protocols, D2 5; not stalled (R047 added a protocol and,
with R043, lesson L22). Why JTAG before DMX512: JTAG tests a state machine driven by a second output whose value on
the last bit of a loop differs (TMS = 1 with the last TDI bit), registers of 1, 4 and 32 bits, and TDO read through
the synchroniser after falling edges; DMX512 is UART TX plus a timed break, which both designs already do. Paper
estimate for JTAG on D1: TCK and TMS on side-set, TDI by OUT, TDO by IN; one host word per scan with its length and
the TMS path, about 15-20 instructions. Time check: 14 days of Explore left, 6 B2 steps planned. The Converge choice
(D1 or D2) stays Yousef's; with real timing in, D1 leads on held-out count (6 vs 5), program headroom and speed, D2
on area (80 % of D1's placed cells).
**Lesson:** L22, L23 (promoted); L11, L4 rewritten with real builds.
**Inbox:** none open.
**Next:** R049: SWD host on D2's frozen ISA (paper count first; record an overflow as a result, L18).

---

## R047 · 2026-12-17 04:26 · WORK · B2 held-out breadth campaign (step 7 of 13, SWD host on D1)
**Hypothesis:** If the host builds each request byte and its parity, and D1 only clocks bits, releases SWDIO for the
turnarounds and decides on the first ACK bit with JMP PIN, then an SWD host fits D1's frozen 32 words (paper estimate
20-26) and runs at 6-8 clocks per SWCLK cycle, because side-set moves SWCLK in every instruction and the
synchroniser needs only 3 clocks before a target bit can be read.
**Did:** `explore/pio/test/test.py`: `swd_program(h)` (29 instructions), host helpers (`swd_header`,
`swd_raw_words`, `swd_data_bits`, `SwdProbe` with WAIT retry and a hand count of SWCLK rises), `swd_setup`,
`swd_session`, `swd_check`, `test_swd_heldout` (h = 4) and `test_swd_heldout_fast_and_negative` (h = 3, plus two
mutant programs). Before any RTL run (L21) a pure-Python co-simulation in the session scratchpad (not committed)
stepped `pa.Engine` against `SwdTarget._protocol()` with the input 3 clocks late and the target's contention and
hold checks. README, FUNDAMENTALS (program table, D1 vs D2 rows incl. real timing), DIRECTIONS (B2 progress),
STATUS. No RTL change; no benchmark change.
**Measured:** model: passes at h = 3, 4, 7, SWCLK rises = hand count (666 per session), minimum low and high phase =
h; both mutants caught (contention, hold). RTL: the two new tests passed on the first run; explore/pio 45/45 ->
47/47. `git diff e1c89ef -- explore/pio/src`: 0 lines. Program 29 of 32 words (paper estimate 20-26: the three
unrolled ACK bits and the read tail cost more than planned). Fastest SWCLK 6 clocks per cycle (10 MHz at 60 MHz).
**Result:** worked. D1's held-out count 5 -> 6 (the SWD model was written in R042, the program after the freeze).
The design choice that kept it inside 32 words: the program decides only what cannot wait (a read answered OK must be
read at once); a write's data is sent by the host after it has seen OK, so nothing queued has to be discarded after
WAIT or FAULT. Cost: one host round trip per write, with SWCLK held low (legal in SWD). As R018 asked: JMP PIN was
added in R014 after the held-out list (which names SWD) was known; this is the first held-out program that branches
on it. ACK 0b111 (no target) passes JMP PIN like OK; the host sees ACK 7 (tested before the line reset).
**Lesson:** candidate C19: when a protocol has a decision point, let the engine decide only what is time-critical on
the wire and leave the rest to the host after it reads a status word; it cost D1 no instructions to add WAIT/FAULT
handling this way.
**Inbox:** none open (checked at the start of this step).
**Next:** R048 review (id multiple of 6): judge B2 after 7 steps, C18 and C19, pick JTAG or DMX512; then SWD on D2.

---

## R046 · 2026-12-17 04:15 · INBOX · real IHP build of the frozen D1 (closes the gds_explore item)
**Hypothesis:** If the frozen D1 (46 local levels) is read from its finished real build, its slack settles D1's
park rule and tests C18; C18 predicted a path of about 10.7 ns, slack about +5.9 ns.
**Did:** Read gds_explore run 49819884046 (attempt 2, `explore/pio` at 3451f46) and `main`'s R045 gds run
49909368590 with `loop/ci_metrics.py`; checked `git diff e1c89ef 3451f46 -- explore/pio/src` is empty (frozen RTL).
Recorded both with `loop/record.py`. DIRECTIONS (D1 real build, park rule settled, R012 depth guard lifted),
LESSONS (C18 tested), STATUS (table row, CI row, question), INBOX item moved to Addressed. No RTL change.
**Measured:** D1 real: setup slack **+4.40 ns** (path about 12.2 ns at 16.6 ns), hold +0.056 ns, 10995 cells after
P&R (8346 synth; local cmos2 9177, so 1.20x; D2 was 1.24x), 1436 flip-flops, 15.98 % of the 8x4 core, precheck
10/10, no violations; no GL test (not requested). `main` (51018a8): 278 cells, slack 11.379 ns, precheck 10/10,
GL 3/3, unchanged. `src/` tests 3/3 locally.
**Result:** D1 meets 60 MHz with more margin than D2 (+4.40 vs +2.79 ns), so D1's park rule does not fire and no
pipelining is needed. D2 is 80 % of D1's placed cells (local estimate 78 %). C18's prediction missed by 1.5 ns
(slower than predicted): a three-point fit gives about 3.8 ns + 0.16 ns per level with residuals up to 1 ns, so
depth ranks designs but cannot settle margins under about 3 ns. Both explore designs now have real timing, so timing
is no longer a reason to pick either for Converge.
**Lesson:** C18 revised (depth ranks, ns figure good to about +-1.5 ns; use a real build when the margin is under
about 3 ns).
**Inbox:** the gds_explore item: closed (both designs read). The `gds.yaml` path filter stays Yousef's.
**Next:** B2 step 7: SWD host on D1's frozen ISA against `SwdTarget` (plan on paper first, model check before RTL).

---

## R045 · 2026-12-17 01:30 · INBOX · real IHP builds of the explore designs (D2 read, D1 pending)
**Hypothesis:** If the frozen D2 is built with the real IHP flow, its setup slack at 60 MHz settles whether its
66-level local depth (which D0's single calibration point extrapolates to about 31 ns) is a real timing problem; I
expected a small negative or small positive slack, because the local depth proxy (L11) is known to be rough.
**Did:** Read gds_explore run 49819895941 (`explore/pru` at 3451f46) with `loop/ci_metrics.py`; it has no gate-level
artifact (gl_test was not requested) and still reads correctly. Checked the workflow keeps `src/config.json`
(16.6 ns), and that `git diff 11653de 3451f46 -- explore/pru/src` is empty, so this is the frozen D2. Read R044's
`main` rebuild (49895595708). Recorded both with `loop/record.py`. STATUS (D1 vs D2 table row "Real (IHP) build",
CI row, question closed), DIRECTIONS (D2 real build), LESSONS candidate C18, INBOX item answered in part.
**Measured:** `main` (490ab40): gds green, 278 cells, slack 11.379 ns, hold 0.151 ns, precheck 10/10, GL 3/3, same as
9d90ba4, so R044's diagnosis holds. D2 real: setup slack **+2.79 ns** (critical path about 13.8 ns), hold +0.115 ns,
8835 cells after P&R (6693 synth; local cmos2 estimate 7120), 1241 flip-flops, 13.07 % of the 8x4 core, precheck
10/10, no setup/hold/DRC/LVS violations. D1 (`explore/pio`, run 49819884046 attempt 2) still building at 01:30.
**Result:** D2 meets 60 MHz on the real flow with margin; the R026 timing worry is closed and no adder register is
needed. The per-level extrapolation was about 2x pessimistic: a two-point fit (D0 11 levels 5.2 ns, D2 66 levels
13.8 ns) gives about 3.5 ns fixed plus 0.16 ns per level. Placed-and-routed cells were 24 % above the local cmos2
estimate (8835 vs 7120), including P&R buffers.
**Lesson:** candidate C18 (depth extrapolated from one small design over-predicts; with a fixed term D1's 46 levels
predict about 10.7 ns, slack about +5.9 ns: a falsifiable check for D1's build).
**Inbox:** the gds_explore item: answered for D2, kept open until D1's build is read.
**Next:** when run 49819884046 finishes: record D1, test C18's prediction, settle D1's park rule (DIRECTIONS R012
guard on depth 46), complete the D1 vs D2 table and close the INBOX item; then B2 step 7 (SWD host on D1).

---

## R044 · 2026-12-17 00:18 · FIX · CI: gds red on main (PDK download timeout)
**Hypothesis:** If the two red gds runs on `main` (49819755351 for R043, 49819863378 for Yousef's notes commit) failed
in the infrastructure, then `src/` still passes locally and a push with `src/` unchanged rebuilds `main` green, because
`src/` has not changed since 9d90ba4, which built green many times.
**Did:** Read the failed logs: both stop in "Build GDS" after about 2 minutes, at librelane's PDK fetch
(`ciel fetch` of IHP PDK e73adb4, "not found locally"), with `httpx2.ReadTimeout: The read operation timed out`, then
"harden failed"; the lint step only fails because the harden step left no log. Both started within 30 s of each other
(14:27 UTC). New `loop/ci_failure.py <run-id>`: classifies a failed run as infrastructure (PDK/network timeouts,
Pages deploys, runner disk or shutdown) or design (`%Error`, DRC/LVS, timing, precheck). LESSONS candidate C17.
This push is the rebuild. No RTL change.
**Measured:** `src/` tests 3/3 locally. Classifier: both new failures -> infrastructure (exit 0); the two older gds
failures (R022 49692284490, R026 49692991518), which I checked by hand, were GitHub Pages deploy timeouts in the viewer
job -> infrastructure after adding that signature; synthetic logs with `%Error` -> design, with nothing -> unknown.
gds_explore: `explore/pru` built (gds and precheck pass, run 49819895941, metrics not read yet: CI is red, so rule 3
holds them for the next step); `explore/pio` is on attempt 2 (re-run at 20:17 UTC, not by this session).
**Result:** root cause is a transient PDK download timeout, not the design; the fix is this push's rebuild. Green is
confirmed by the next step, which reads this push's gds run.
**Lesson:** candidate C17 (check the failed log before touching `src/`; every gds failure so far was infrastructure).
**Inbox:** one open item (gds_explore is ready: use real slack for D1 and D2). Held by GUARDRAILS rule 3 until `main`
is green; handled in the next step.
**Next:** when this push's gds run passes: INBOX step: read `explore/pru` (and `explore/pio` when done) with
`loop/ci_metrics.py`, record them, put real timing in the D1 vs D2 table.

---

## R043 · 2026-12-16 16:39 · WORK · B2 held-out breadth campaign (step 6 of 13, compact D1 Manchester transmitter)
**Hypothesis:** If the host sends every Manchester bit as two half bits (not-bit, bit) and D1 only serialises them
(one `OUT PINS, 1` with its delay per half bit), then the transmitter shrinks from 29 to about 9 instructions and
goes faster than 18 clocks per bit, which shows R041's 22 vs 29 depends on who encodes, not only on the ISA.
**Did:** `explore/pio/test/test.py`: `man_encoded_words` (host encoding: 32 half bits per word, each frame padded
with idle low to a whole word), `manchester_tx_encoded_program(cpb)` (8 instructions), `manchester_tx_run` takes
`words`, `test_manchester_tx_encoded` (R040's frames at 40 clocks per bit) and
`test_manchester_tx_encoded_fast_and_negative` (two frames over 4 words at 8 clocks per bit; half bits 9 clocks too
long at 36 rejected). README, FUNDAMENTALS (primitive 10, program table, comparison), LESSONS (C15 verdict, C16),
STATUS. No RTL change.
**Measured:** explore/pio tests 43/43 -> 45/45; RTL = model; every run a half or a whole bit at 40 and at 8 clocks per
bit (7.5 Mbit/s); the stretched half bits are rejected ("missing mid-bit edge"). `git diff e1c89ef --
explore/pio/src`: 0 lines. The model check (L21) found two bugs of mine before any RTL simulation: the loop counted
16 half bits per 32-bit word, and the last `SET X` was meant to fall back into the loop but the PC runs on (it needs a
JMP, which costs the 4th clock at the word boundary, so the limit is 8 clocks per bit, not the 6 I first planned).
**Result:** worked: 8 instructions (planned 9) and 8 clocks per bit, against 29 and 18 with one byte per word, and
D2's 22 and 18. So C15 holds only when the chip does the coding; host encoding moved program size more than either
ISA did. 10BASE-T (6) stays out of reach by the word boundary, and for sustained streams the host port binds first
(one word per 256 clocks at SCK <= clk/8: candidate C16, arithmetic only). Session note: the PC was suspended during
this step's RTL run (a 7-minute wait took 1 h 39 min of wall time), so the session ended at about 2 h 15 min instead
of 2 h; the step itself was started at 0 h 25 min and only its verification and write-up ran past the 2-hour mark.
**Lesson:** candidate C16; C15 revised.
**Inbox:** none open (checked at the start of this step).
**Next:** R044 (B2 step 7): SWD host on D1's frozen ISA against `SwdTarget` (plan on paper first: side-set SWCLK,
OUT/IN on SWDIO, a JMP on the ACK; expect 20-26 instructions), then R045 on D2.

---

## R042 · 2026-12-16 16:27 · REVIEW · B2 held-out breadth campaign (after step 5)
**Hypothesis:** If the review fixes what R037-R041 changed in the shared knowledge (a counterexample to L17, a stale
line-coding primitive, B2's budget) and adds the held-out model that tests the most new primitives, then the next
steps measure something new on both designs instead of repeating UART-like work.
**Did:** Read R037-R041. `LESSONS.md`: C14 -> L21 (model first, wall-clock timeout); L17 gets R041 as a
counterexample (a transmitter shorter on D2); C15 stays a candidate until D1's best Manchester program exists.
`FUNDAMENTALS.md`: primitive 10 rewritten (Manchester done in software; the transmitter at 18 clocks per bit, not
the receiver at 10, is what keeps 10BASE-T out of reach, so a transmit assist matters more for D4); SWD timing row;
caveat on the D2-shorter cell; last reviewed R042. `DIRECTIONS.md`: B2 continues, budget 8 -> 13 steps with the plan.
Benchmark (review run, rule 5): `bench/protocols/swd.py` (`SwdLine`, `SwdTarget`, `SwdHost`), 5 self-tests, README
and CHANGELOG. CI metrics for 581777c recorded (missed last session). STATUS caveat on the D2-shorter cell.
**Measured:** bench self-tests 32/32 -> 37/37, the SWD tests passing on the first run, so per L7 two mutations (not
committed): ACK bits MSB first fails 4 of the 5; removing the contention check still fails the no-turnaround case, but
through the hold check (the target's ACK changes the line the host still drives). Hand check: a DPIDR read request is
0xA5 on the wire, as in the Arm documentation. CI: test, docs and gds green through 581777c (278 cells, slack
11.379 ns, precheck and GL pass, unchanged); R041's gds still running. `src/` 3/3.
**Result:** B2 continues. Why SWD before JTAG and DMX512: it is the only one of the three with something no model has
tested (one pin driven by both sides in turn, a three-way ACK with retry and a sticky error, data phases of 33 bits
through D2's 16-bit registers) and the likeliest to overflow D2's 32 words; DMX512 is UART TX plus a break, JTAG SPI
plus TMS. Paper estimate for the next steps: D1 about 20-26 instructions (side-set SWCLK, OUT/IN on SWDIO, JMP on the
ACK), D2 likely at or over 32. One modelling choice to note: the hold check (SWDIO steady for 1 clock after SWCLK
rises) is stricter than a real target's few nanoseconds, in the same spirit as L6; a design meets it by changing
SWDIO while SWCLK is low, which is the SWD convention anyway.
**Lesson:** L21 new; L17 revised.
**Inbox:** none open (checked this step).
**Next:** R043: a compact D1 Manchester transmitter with host-encoded half bits (OUT PINS 1 per half bit), to settle
whether R041's gap is the ISA or the program; then R044-R045 SWD on D1 and D2.

---

## R041 · 2026-12-16 16:14 · WORK · B2 held-out breadth campaign (step 5 of 8, Manchester transmitter on D2)
**Hypothesis:** If D2 puts each bit in C with SHIFT and drives the first half with PIN = not C and the second with
PIN = C, then 0s and 1s share one branch-free code path and the transmitter fits in about 22 instructions (D1: 29,
which needs a copy per bit value), with every half bit exact and the same 18 clocks per bit minimum as D1, no RTL
change. (STATUS had predicted a tight fit in 32; planning on paper, L18, showed it would not be.)
**Did:** `explore/pru/test/test.py`: `manchester_tx_program(cpb)` (22 instructions; D1's word format: [7:0] byte,
bit 8 = last byte; the start bit is the bit code entered with C = 1, set by one SHIFT of r2 = 19, which also leaves
the bit count 9; the byte boundary has its own DELAY, h - 9), `manchester_tx_run` (sink in a guarded task,
`run_and_compare` against the model), `test_manchester_tx_heldout` and `test_manchester_tx_fast_and_negative`
(D1's tests). README, FUNDAMENTALS table. No RTL change.
**Measured:** explore/pru tests 27/27 -> 29/29. Before any RTL simulation (C14) the program ran on the Python model:
frames at 40, 18 and 20 clocks per bit decoded and every run was a half or a whole bit. RTL: both frames decode at 40
clocks per bit, every run 20 or 40 clocks plus one idle gap, RTL = model; 18 clocks per bit passes with every run 9 or
18. Negative: first halves 9 clocks too long at 36 rejected by the sink ("missing mid-bit edge"). Mutation on the model
(not kept): the boundary DELAY one clock long gives a 21-clock run, which the run-length check rejects.
`git diff 11653de -- explore/pru/src`: 0 lines. `src/` tests 3/3.
**Result:** worked on the first RTL run, as predicted. The first protocol where D2's program is shorter than D1's
(22 vs 29): "pin = carry" and "pin = not carry" encode a complementary line code without branching, while D1's
transmitter branches on the bit. D1 might close the gap with host-side encoding (two bits per data bit through OUT
PINS), not tried. Not a new held-out protocol (Manchester counts from the receivers), but both directions now run on
both designs.
**Lesson:** candidate C15: a pin mode that copies a flag or its inverse makes complementary line codes (Manchester,
differential pairs) branch-free; without it each bit value needs its own code path. One instance.
**Inbox:** none open (checked this step).
**Next:** R042 is a REVIEW (multiple of 6): judge C14 and C15, decide the next held-out model (DMX512, SWD or JTAG)
and write it into the benchmark.

---

## R040 · 2026-12-16 09:43 · WORK · B2 held-out breadth campaign (step 4 of 8, Manchester transmitter on D1)
**Hypothesis:** If every pin move of a Manchester transmitter on D1 carries a delay that absorbs the instructions up
to the next pin move (OUT, the branch on the bit, the loop jump), with a separate copy of the 8th bit whose delays
also absorb the byte boundary (flag test, PULL, SET Y), then every half bit is exactly cpb/2 clocks, the bench
`ManchesterSink` decodes the frames, and the pins equal the model clock for clock, with no RTL change.
**Did:** `explore/pio/test/test.py`: `manchester_tx_program(cpb)` (29 instructions; one TX word per byte, bit 8 =
last byte), `manchester_tx_run` (sink in a guarded task, `run_and_compare` against the model),
`test_manchester_tx_heldout` (frames of 3 and 1 bytes at 40 clocks per bit; every run a half or a whole bit) and
`test_manchester_tx_fast_and_negative` (18 clocks per bit; a 0 bit with a first half a quarter bit long is rejected).
README, tables. No RTL change.
**Measured:** explore/pio tests 41/41 -> 43/43. Both frames decode; every run on the wire is 20 or 40 clocks, plus one
103-clock idle between frames; RTL = model. 18 clocks per bit (3.3 Mbit/s, the shortest the program encodes) passes.
Negative: the stretched half bit is rejected ("missing mid-bit edge"). Mutation (reverted): a 1's second half one
clock long (which the sink tolerates) fails the run-length check. `git diff e1c89ef -- explore/pio/src`: 0 lines.
`src/` tests 3/3.
**Result:** worked after three bugs in my program and harness, all found by the model or the tests: (1) the 7-bit
loop's JMP Y-- fell through into the 0-bit code instead of the 8th bit's copy, so the program sent zeros forever; the
first simulation therefore never ended (the sink decodes until the line idles) and was stopped after 10 minutes;
running the program on the Python model first would have shown it in a second. (2) Frames ran into each other (a gap
of h + 3 clocks); the frame end now idles 2 bits. (3) The sink's error escaped its task (cocotb 2), as in R034. The
transmitter is not a new held-out protocol (Manchester already counts from the receiver), but it covers the other
direction of the same model.
**Lesson:** candidate C14: run a new program on the reference model for a few frames before the first RTL
simulation, and give every simulation a wall-clock timeout: a program that never idles makes an idle-terminated bench
model wait forever.
**Inbox:** none open (checked this step).
**Next:** R041 (B2 step 5): the Manchester transmitter on D2 (expect a tight fit in 32 instructions: no delay field,
so every half bit is a pin move plus a DELAY).

---

## R039 · 2026-12-16 09:26 · WORK · B2 held-out breadth campaign (step 3 of 8, D1 Manchester at full rate)
**Hypothesis:** If D1's Manchester receiver gives its byte boundary its own delay, 3 shorter, and jumps straight to
the sample (as D2's does), then D1 decodes down to about 10 clocks per bit like D2, showing that R037's limit of 28
was the program and not the ISA.
**Did:** `explore/pio/test/test.py`: `manchester_rx_program(cpb, compensate=False)`; with `compensate=True` the tail
is IN zeros, PUSH, SET X 7 with delay d - 3, JMP to the sample (15 instructions). The default program and R037's two
tests are unchanged (their simulated times are identical to R037's). New `test_manchester_rx_compensated`. README,
FUNDAMENTALS and comparison tables. No RTL change.
**Measured:** explore/pio tests 40/40 -> 41/41. Compensated: 120 clocks per bit equal to the model; 20 and 10 clocks
per bit (model and RTL) with senders exact, 3 % slow and 3 % fast; senders 40 % slow or 30 % fast still fail (L7).
Mutation (reverted): the boundary delay back to 4 clocks late fails at 10 clocks per bit (the last byte of a frame
decodes 0x00 for 0x01). `git diff e1c89ef -- explore/pio/src`: 0 lines. `src/` tests 3/3.
**Result:** worked as predicted: D1 and D2 both reach 6 Mbit/s Manchester from software, so on receiving with clock
recovery the two ISAs are equal in speed and nearly equal in size (15 and 15; D1 right-justifies the byte, D2's host
shifts it). The comparison table now records ISAs, not my first drafts.
**Lesson:** none new (the boundary path of a per-byte loop is the one most easily left uncompensated; noted in the
README rather than as a lesson, one instance).
**Inbox:** none open (checked this step).
**Next:** R040 (B2 step 4): a Manchester transmitter on D1 against `ManchesterSink` (D1: side-set or SET per half bit,
OUT for the data bit), then R041 on D2.

---

## R038 · 2026-12-16 09:21 · WORK · B2 held-out breadth campaign (step 2 of 8, Manchester receiver on D2)
**Hypothesis:** If I port D1's Manchester method to D2 (WAIT / BRA-on-pin poll for the mid-bit edge, DELAY to the
3/4-bit point, SHIFT from the pin), then D1's tests pass with no RTL change in about 15 instructions; I expected a
lower top rate than D1's 28 clocks per bit.
**Did:** `explore/pru/test/test.py`: `manchester_rx_program(cpb)` (15 instructions), a model run, `manchester_rx_run`,
`test_manchester_rx_heldout` (D1's frames and senders) and `test_manchester_rx_heldout_limits_and_negative`. Two
temporary sweeps (removed). Right-justifying the byte (8 more shifts) would not fit the 3/4-bit window at a byte
boundary, so the byte is pushed in r1[15:8] and the host shifts; the boundary path got its own DELAY, 3 shorter, so
its sample lands where the others do. README, tables. No RTL change.
**Measured:** explore/pru tests 25/25 -> 27/27. The three frames decode exactly at 120 clocks per bit, equal to the
model; 3 % senders pass. Sweeps (exact / 3 % slow / 3 % fast): every rate from 60 down to 10 clocks per bit passes
(10 is the shortest the program encodes). Negatives (L7): senders 40 % slow or 30 % fast fail. Mutation (reverted): a
cpb/16 poll timeout makes the model decode [0, 0]. `git diff 11653de -- explore/pru/src`: 0 lines. `src/` tests 3/3.
**Result:** worked on the first run: **D2's fifth held-out protocol**; both designs again pass the same held-out set
(5). The prediction was wrong in an instructive way: D2 reaches 10 clocks per bit (6 Mbit/s) and D1 only 28, but the
difference is my D1 program, whose byte boundary adds 4 clocks it does not compensate, not the ISAs (both poll in 2
clocks and both have long delays). Correction to R037's result: 10BASE-T at 6 clocks per bit is close to what
software reaches here, not far beyond it, so D4's case for a Manchester assist is weaker than assumed.
**Lesson:** none new (an instance of L11's spirit: measure before believing a limit; the limit was the program).
**Inbox:** none open (checked this step).
**Next:** R039 (B2 step 3): give D1's Manchester program a compensated byte boundary (expected: about 10-12 clocks
per bit) so the table compares ISAs, not programs; or a Manchester transmitter on both designs against `ManchesterSink`.

---

## R037 · 2026-12-16 09:16 · WORK · B2 held-out breadth campaign (step 1 of 8, Manchester receiver on D1)
**Hypothesis:** If D1 decodes Manchester by sampling each bit's first half at 3/4 bit after the last mid-bit edge and
then waiting for the next mid-bit edge (WAIT for a 0's fall; for a 1's rise, a JMP PIN poll with a timeout that also
detects the end of the frame), then it decodes frames from the bench `ManchesterSource` with no RTL change in about
14 instructions, and re-timing on every edge makes it tolerate senders a few percent off rate.
**Did:** `explore/pio/test/test.py`: `manchester_rx_program(cpb)` (14 instructions), a model run, `manchester_rx_run`,
`test_manchester_rx_heldout` (three frames at 120 clocks per bit, RTL = model, senders 3 % slow and fast) and
`test_manchester_rx_heldout_limits_and_negative`. A temporary sweep (removed) measured the fastest rate. README,
program and comparison tables. No RTL change.
**Measured:** explore/pio tests 38/38 -> 40/40. All three frames (7 bytes, runs of equal bits, 3-bit idle gaps between
frames) decode exactly, equal to the model. Sweep (exact / 3 % slow / 3 % fast): 60, 40, 32 and 28 clocks per bit all
pass; 24 fails the fast sender; 20 and 16 fail. Negatives (L7): 20 clocks per bit, and senders 40 % slow or 30 % fast
at 120, give wrong words. Mutation (reverted): a poll timeout of cpb/16 misses an on-time rise and the model decodes
only [0, 0]. `git diff e1c89ef -- explore/pio/src`: 0 lines. `src/` tests 3/3.
**Result:** worked on the first run: **D1's fifth held-out protocol**, and the first that recovers its clock from an
edge in every bit (FUNDAMENTALS primitive 9's open half). Fastest rate 28 clocks per bit (2.1 Mbit/s) with 3 %
senders: the 3/4-bit point must sit between the next boundary and the next mid-bit edge after the instruction overhead
(about 5 clocks) and the synchroniser. 10BASE-T (6 clocks per bit) stays out of reach of software, as D4 assumed.
Limit worth stating: frame ends are not reported to the host (bytes only).
**Lesson:** none new (re-timing on every edge is the standard Manchester method; the measured rate limit is recorded
in FUNDAMENTALS).
**Inbox:** none open (checked this step).
**Next:** R038 (B2 step 2): the Manchester receiver on D2's frozen ISA, same tests (expect a lower top rate, since D2
has no JMP-on-pin loop with a delay field, and more instructions).

---

## R036 · 2026-12-16 09:10 · REVIEW · B1 comparison campaign (done) -> B2 held-out breadth campaign
**Hypothesis:** If I close B1 on its evidence and point the rest of Explore at held-out breadth, then the next 15
days raise the top score item on both designs and test where each design's ceiling is, which is what the Converge
choice needs; the next model should be Manchester, the untested half of clock recovery.
**Did:** Read R031-R035 (R027-R030 were read in R030). `DIRECTIONS.md`: B1 done with its outcome; new B2 (held-out
breadth on both frozen designs, 8 steps, to 2026-12-31). `LESSONS.md`: C11 merged into L15 (set the divider to the
protocol's unit), C12 into L18 (D2's memory is its ceiling; plan sizes on paper, compress structurally), C13 -> L20
(after releasing a line at one instruction per clock, wait a fixed number of clocks). `FUNDAMENTALS.md`: primitives
9 and 9b, the D1/D2 pattern after B1. Benchmark addition (review run, rule 5): `bench/protocols/manchester.py`
(`ManchesterSink`, `ManchesterSource`) with 3 self-tests; README and CHANGELOG. `STATUS.md`: B2 plan; a strategy note
for Yousef on program memory size for Converge.
**Measured:** bench self-tests 29/29 -> 32/32. Manchester checks seen to fail (L7): five broken senders each caught
with the right reason; mutations (reverted): a quarter-bit window misses the early edge, and no re-timing fails the
3 % slow sender. Two of my own expectations in the first self-test draft were wrong and the model right (a 1 then a 0
has no boundary edge; an edge later than its window is first seen as a missing edge). `src/` 3/3. CI: test and docs
green for every push this session; the 9 gds builds (R027-R035) were all still running together, because every
push rebuilds the unchanged `src/` (the path-filter question in STATUS).
**Result:** B1 met its goal: 8 steps, receive side and two held-out protocols on both designs, no RTL change, held-out
count 2 -> 4 on each. The Converge evidence is sharper: equal coverage, D1 with headroom, D2 at its 32-word ceiling
twice and about 78 % of D1's area; real timing is still unknown for both. B2 continues the same method on new
protocols. No new architecture direction: D3-D5 remain candidates, and Converge starts 2027-01-01 with Yousef's choice.
**Lesson:** L20 new; L15 and L18 extended.
**Inbox:** none open (checked this step).
**Next:** R037 (B2 step 1): a Manchester receiver on D1's frozen ISA (sync on the start bit's mid-bit edge, sample
each half bit or re-time on mid-bit edges), against `ManchesterSource`, including senders 3 % off rate.

---

## R035 · 2026-12-16 09:06 · WORK · B1 comparison campaign (step 8 of 8, held-out PS/2 host on D2)
**Hypothesis:** If I port D1's PS/2 host transactions to D2 (one DELAY for the 120 us request-to-send, SHIFT and
PIN direction = not C to send data as is, SHIFT from the DATA pin to receive), then D2 passes D1's three PS/2 tests
with no RTL change, in about 30 instructions.
**Did:** `explore/pru/test/test.py`: `ps2_program` (32 instructions), `ps2_lines`, `ps2_session`, `test_ps2_heldout`,
`test_ps2_heldout_inhibit`, `test_ps2_heldout_negative` (same sessions and negatives as D1). README, comparison
tables. No RTL change.
**Measured:** explore/pru tests 22/22 -> 25/25: the same session as D1 (0x1C 0xF0 0x1C read; 0xED, 0x02, 0xEE sent and
acknowledged; 0xFA 0xFA 0xEE answers; `leds` = 0x02; nothing aborted), the inhibit test, and both negatives rejected
with the right reasons. `git diff 11653de -- explore/pru/src`: 0 lines. `src/` tests 3/3.
**Result:** worked after two program bugs, both from running one instruction per clock. (1) After releasing CLK, the
2-clock input synchroniser still shows the old low level, so the first WAIT for a falling edge passed at once and
every received frame came one bit early (0xA9 for the frame of 0x2A). D1 never meets this: at CLKDIV = 60 each of its
instructions lasts 60 clocks. (2) Waiting to see CLK high instead failed on sending: the keyboard model starts
clocking 1 clock after the release, too short a high to reach the synchroniser, so the program ran one bit late (the
keyboard read 0xDA for 0xED and reported a parity error). A fixed 5-clock DELAY after each release works for any
device response time. With the two waits D2's program fills all 32 instructions (D1: 26). **D2's fourth held-out
protocol**: both designs now pass the same four held-out protocols. B1 is complete: 8 steps, every receive-side and
held-out goal passed on both designs, no RTL change to either.
**Lesson:** candidate C13: at one instruction per clock, a line the program has just released reads its old level
for the synchroniser's depth; after releasing a line, wait a fixed number of clocks rather than for a level, because
the other side may answer within one clock.
**Inbox:** none open (checked this step).
**Next:** R036 is a review (multiple of 6): close B1, judge C11-C13, decide what the rest of Explore (to 2026-12-31)
is for, and add the next held-out model.

---

## R034 · 2026-12-16 08:59 · WORK · B1 comparison campaign (step 7 of 8, held-out PS/2 host on D1)
**Hypothesis:** If D1 runs the PS/2 host as host-driven transactions (one TX word each: receive a byte, or send a
command byte) and holds CLK low between them, then it reads scan codes and sends acknowledged commands to the bench
keyboard (`Ps2Device`, R030) with no RTL change, in about 26 instructions: WAIT on the device's CLK edges follows the
foreign clock (FUNDAMENTALS 9b), and the inhibit replaces the "is the TX FIFO empty?" test D1 does not have.
**Did:** `explore/pio/test/test.py`: `ps2_program` (26 instructions; CLKDIV = 60; CLK = pin 0, DATA = pin 1, open
drain by direction; sends inverted data with host-computed parity; pushes 11 received bits right-justified, or the
acknowledge bit), `ps2_session`, `test_ps2_heldout`, `test_ps2_heldout_inhibit`, `test_ps2_heldout_negative`.
README, program and comparison tables. No RTL change.
**Measured:** explore/pio tests 35/35 -> 38/38. Read 0x1C 0xF0 0x1C; sent 0xED and 0x02 (both acknowledged, keyboard
answered 0xFA each, `leds` = 0x02) and 0xEE (answered 0xEE); no byte aborted. With nothing queued the program holds CLK
low and the keyboard sends nothing for 2 ms, then sends its byte when asked. Negatives (L7): a program changing DATA
after CLK rises is rejected ("changed DATA while CLK was high"), and one holding CLK only about 50 us before sending
is rejected ("request-to-send"). `git diff e1c89ef -- explore/pio/src`: 0 lines. `src/` tests 3/3.
**Result:** worked: **D1's fourth held-out protocol**, and the first in which the chip follows a clock it does not
make in both directions. One harness fix on the way: in cocotb 2 an exception left in a background task fails the
test before the test can inspect it, so the keyboard runs inside a wrapper that returns its error. Host-side costs,
stated as for 1-Wire: the host computes parity and inverts the bits it sends.
**Lesson:** none new (follows FUNDAMENTALS 9b and L19: WAIT on the foreign clock's edges; a 40 us half period leaves
ample room).
**Inbox:** none open (checked this step).
**Next:** R035 (B1 step 8, the last): PS/2 host on D2's frozen ISA, same tests; D2 has no divider, so its 100 us
request-to-send is a DELAY loop, and parity could be computed on the chip with its ALU (L18: only if it fits).

---

## R033 · 2026-12-16 08:52 · WORK · B1 comparison campaign (step 6 of 8, held-out NEC IR on D2)
**Hypothesis:** If I write NEC IR for D2's frozen ISA with wait loops of the longest DELAY (16385 clocks per
iteration, 2 per NEC unit), then the same frame and repeat as D1's test pass the bench receiver with no RTL change,
but at about 30 instructions, close to D2's 32, because without a divider every wait is a 3-instruction loop and the
32 data bits arrive as two 16-bit PULLs.
**Did:** First draft on paper: 41 instructions (a loop per wait, an outer loop over the two 16-bit halves, separate
stop and repeat code), so it was compressed before writing: r3:r2 shift right as one 32-bit register (SHIFT r3, then
SHIFT r2 taking r3's bit through C: one counter for 32 bits), the frame and repeat spaces share one wait loop (the
repeat path sets 0 bits and 8 iterations), and the stop mark is the bit-mark code reached with no bits left.
`explore/pru/test/test.py`: `nec_program` (32 instructions), `nec_run`, `test_nec_heldout`, `test_nec_heldout_negative`.
README, comparison tables. No RTL change.
**Measured:** explore/pru tests 20/20 -> 22/22. Receiver log: frame [0x04, 0xFB, 0x08, 0xF7], then repeat. Leader mark
524322 clocks (8739 us), frame space 4369 us, repeat space 2185 us, bit mark 546 us, 0 space 546 us, 1 space 1639 us
(the unit is 2.9 % short, inside every band); every run equals its hand-counted clocks and the model's. Negative: 1
spaces of 1092 us rejected as "ambiguous" (L7). Mutation (reverted): the bit-mark DELAY 1 shorter (a mark 2 clocks
short, which the receiver accepts) fails the hand count (32770 for 32772). `git diff 11653de -- explore/pru/src`:
0 lines. `src/` tests 3/3.
**Result:** worked on the first run: **D2's third held-out protocol**; both designs now pass the same three held-out
protocols. The cost is the clearest instance of L17/L18 so far: D2 needs all 32 instructions where D1 needs 22, and
fitting took three tricks found only by planning on paper first. NEC is the first protocol whose waits dwarf a
single delay on both designs; D1's divider turned them into single instructions (C11), D2's 14-bit DELAY into loops.
A protocol a few instructions longer than NEC would not fit D2 at all.
**Lesson:** candidate C12: count a held-out program's size before writing it; when it overflows, the cheap fixes are
structural (one counter over a multi-register shift, shared wait loops, reusing a code path with a counter at 0), not
instruction-level.
**Inbox:** none open (checked this step).
**Next:** R034 (B1 step 7): PS/2 host (held-out, model R030) on D1's frozen ISA: receive scan codes by WAIT on the
device's CLK falling edges, and send a command (request-to-send, then DATA changed while CLK is low).

---

## R032 · 2026-12-16 08:44 · WORK · B1 comparison campaign (step 5 of 8, held-out NEC IR on D1)
**Hypothesis:** If I set D1's clock divider so the NEC unit (562.5 us) is a whole number of ticks (CLKDIV = 527: 64
ticks of 8.78 us), then every NEC mark and space is one instruction's delay (the 9 ms leader four), Y is free to count
the 32 bits, and a frame plus a repeat code pass the bench `NecReceiver` (model since R018, never run against a
design) with no RTL change, in about 22 instructions.
**Did:** `explore/pio/test/test.py`: `nec_program` (22 instructions: control word with a repeat flag, leader, frame or
repeat space, 32 bits LSB first, stop mark), `nec_run`, `test_nec_heldout` (frame 0x04/0x08 and a repeat at 60 MHz;
every run checked against hand-computed ticks and against the reference model clock for clock),
`test_nec_heldout_negative` (1 spaces of 125 ticks = 1098 us). README, program and comparison tables.
**Measured:** explore/pio tests 33/33 -> 35/35. Receiver log: frame [0x04, 0xFB, 0x08, 0xF7], then repeat. Leader mark
1024 ticks (8994 us), frame space 512 (4497 us), repeat space 258 (2266 us), bit mark and 0 space 64 (562 us), 1 space
192 (1686 us), all exact. Negative: the 1098 us space is rejected as "ambiguous" (L7). Mutation (reverted): a 63-tick
bit mark, which the receiver's band still accepts, fails the hand-tick check (33201 clocks for 33728).
`git diff e1c89ef -- explore/pio/src`: 0 lines. `src/` tests 3/3. The NEC test takes 88 s of simulation at 60 MHz.
**Result:** worked: **D1's third held-out protocol**, on a frozen ISA, from a program and a model that existed before
any design tried it. Writing it took one design decision that the divider made possible: pick a tick that divides the
protocol's own unit, and the program becomes a list of durations. A first harness bug (my model run was 1 tick too
short to compare) was in the test, not the design.
**Lesson:** candidate C11: a programmable clock divider is worth most when set to the protocol's own time unit (NEC
562.5 us, 1-Wire 1 us): waits become single delays and counters are freed for data.
**Inbox:** none open (checked this step).
**Next:** R033 (B1 step 6): NEC IR on D2's frozen ISA. D2 has no divider, so the 9 ms leader and 4.5 ms space need
nested loops (DELAY's 14-bit immediate reaches 16384 clocks = 273 us); expect about 30 instructions, near D2's limit.

---

## R031 · 2026-12-16 08:33 · WORK · B1 comparison campaign (step 4 of 8)
**Hypothesis:** If I write the SPI slave for D2's frozen ISA (WAIT on SCK levels, SHIFT from the MOSI pin, MISO by
SHIFT of the reply register into C and PIN = C), then it passes D1's tests in all four modes with no RTL change, but
with a longer minimum half period for CPHA 0 than D1's 7 clocks, because between bytes D2 runs one action per clock
where D1 combines them (L19 says the reply path sets the limit).
**Did:** `explore/pru/test/test.py`: `spi_slave_program(mode)` (12 instructions in every mode), `spi_slave_run`,
`test_spi_slave_modes` (same frames and replies as D1, at half period 10), `test_spi_slave_min_half_and_negative`
(minimum per mode, one below fails, the same mode mismatches as D1). A temporary sweep (removed) found the minimums.
README, comparison tables. No RTL change.
**Measured:** explore/pru tests 18/18 -> 20/20. Minimum half period: CPHA 0 10 clocks (D1 7), CPHA 1 6 (D1 6);
receiving alone works from 5 (CPHA 0) and 4 (CPHA 1), as on D1. At half period 8 the CPHA 0 program reads the first
MISO bit of a frame's second byte late (0x8F for 0x0F), which is what showed the limit. Mismatch negatives fail as on
D1 (tested). `git diff 11653de -- explore/pru/src`: 0 lines. `src/` tests 3/3.
**Result:** worked as predicted. D2's program is shorter than D1's CPHA 0 program (12 vs 14: D1 spends 3 instructions
putting the next byte's first bit out early, D2 cannot gain from that), but its CPHA 0 SCK limit is 3 MHz against
D1's 4.3: 7 one-clock instructions sit between a byte's last trailing edge and the next MISO bit (DJNZ, PUSH, BRA,
PULL, LDI, SHIFT, PIN). An unrolled first bit would save one clock at the cost of 5 instructions; not worth it for
the comparison. CPHA 1 is the same on both (6 clocks), because there the reply bit moves after the leading edge.
B1's receive-side half is now complete: UART RX and SPI slave pass on both designs, with no RTL change.
Correction to R029 and R030's headers: their times were estimates; the commits were at 08:24 and 08:30.
**Lesson:** none new (L19 confirmed on a second design: the reply path, not sampling, sets the slave's speed).
**Inbox:** none open (checked this step).
**Next:** R032 (B1 step 5): NEC IR transmitter as a held-out protocol on D1's frozen ISA (CLKDIV = 60 for 1 us ticks,
leader 9 ms / 4.5 ms, 32 bits from one TX word, repeat code), against `bench.protocols.nec.NecReceiver`.

---

## R030 · 2026-12-16 08:45 · REVIEW · B1 comparison campaign (3 of 8 steps used)
**Hypothesis:** If I judge R027-R029 against B1's goal and add the next held-out model, then B1's remaining steps can
be ordered by score value: held-out protocols count most, and one held-out model (NEC IR) has sat untried since R018.
**Did:** Read R027-R029 and FUNDAMENTALS. `FUNDAMENTALS.md`: clock recovery (primitive 9) now has evidence for
one-edge-per-frame streams; new 9b "follow a foreign clock" (R029's limits); NEC and PS/2 rows in the timing table;
open questions updated. `LESSONS.md`: C10 -> L19 (a slave that follows a foreign clock samples late, and its speed
limit is the reply path); L17 gains R027/R028 (the D1/D2 program-size gap is a transmit-side effect). `DIRECTIONS.md`:
B1 judgement and reordered steps. Benchmark addition (review run, GUARDRAILS rule 5): `bench/protocols/ps2.py`
(`Ps2Device`, a keyboard model where the design is the host; partner `Ps2Host`) with 4 self-tests; `bench/README.md`
and `bench/CHANGELOG.md`. CI: R026's one red gds run was only the `viewer` job (gds, precheck and gl_test passed),
most likely two pushes 12 seconds apart racing on the page deploy; not a design failure.
**Measured:** bench self-tests 25/25 -> 29/29. PS/2 checks seen to fail (L7): five broken hosts (request-to-send
60 us, DATA changed while CLK high, parity error, stop bit 0, DATA low outside a frame) each caught with the right
reason; mutations (reverted): a 120 us request-to-send minimum fails the transfer test, removing the DATA-hold check
fails the broken-host test. While writing the model, the partner host started its request-to-send inside the device's
last clock low and the device under-counted it (55 us); fixed by counting from the device's release of CLK, which is
what the wire can show (L8), and by making the partner wait for the frame's end. No RTL change; `src/` 3/3.
**Result:** B1 continues (not stalled; every step produced a measurement, and R029 a lesson). Remaining order: R031
SPI slave on D2; R032-R033 NEC IR on D1 and D2; R034-R035 PS/2 host on D1 and D2; R036 review. The model makes the
design the PS/2 host (the README had said "device side"): following a foreign clock is the primitive no model covered,
and the change is logged in the bench changelog.
**Lesson:** C10 promoted to L19; L17 refined.
**Inbox:** none open (checked this step).
**Next:** R031 (B1 step 4): the SPI slave on D2's frozen ISA, against D1's two tests.

---

## R029 · 2026-12-16 08:25 · WORK · B1 comparison campaign (step 3 of 8)
**Hypothesis:** If I write an SPI slave for D1's frozen ISA (WAIT for CS_N, then per bit WAIT on the SCK level, IN for
MOSI, OUT for MISO; the mode is only the WAIT levels and where the OUT sits), then all four modes pass against the
bench `SpiMaster` with no RTL change; the 2-clock input synchroniser should set the speed limit, at a half period of
about 6 clocks (SCK about 5 MHz), because MISO can only move a few clocks after the slave sees an edge.
**Did:** `explore/pio/test/test.py`: `spi_slave_program(mode)` (14 instructions for CPHA 0, 11 for CPHA 1),
`spi_slave_run`, `test_spi_slave_modes` (4 modes, half period 8, frames of 2, 3 and 1 bytes), and
`test_spi_slave_min_half_and_negative`. A temporary sweep (removed) found the minimum half periods. README, program
table in FUNDAMENTALS, comparison tables. No RTL change.
**Measured:** explore/pio tests 31/31 -> 33/33. All modes pass at half period 8: every MOSI byte reaches the RX FIFO
and the master reads every queued reply. Minimum half period 7 clocks for CPHA 0 (SCK 4.3 MHz) and 6 for CPHA 1
(5 MHz); receiving alone works down to 5 / 4; one clock below the minimum the master reads wrong MISO data (tested).
Mode mismatches: a mode 1 program against a mode 0 master and a mode 0 program against a mode 2 master both fail
(tested). `git diff e1c89ef -- explore/pio/src`: 0 lines. `src/` tests 3/3.
**Result:** worked after two program bugs, both caught by the test: the second byte of a frame needs X = 7 too (its
first sample comes through the jump), and PUSH must come before PULL, or an empty TX FIFO holds back a frame's last
byte until the host queues more replies. A surprise: a mode 0 program also works against a mode 1 master, because it
samples MOSI a few clocks after the leading edge (where a mode 1 master has just changed it), and its MISO holds to
the trailing edge. That pairing is tolerance, not a check, so the negatives use pairings that do fail. Limits worth
stating: the host must queue one reply byte per byte it expects (no reply = the program waits in PULL); CS_N is
waited for only once, so a frame cut mid-byte desynchronises it until reset.
**Lesson:** candidate C10: a slave that follows another device's clock through a synchroniser samples late, so it
tolerates one direction of edge mismatch; choose mode-mismatch negatives that can fail, and expect the speed limit to
come from the reply path (here MISO, 7 clocks) rather than from sampling (5).
**Inbox:** none open (checked this step).
**Next:** R030 is a review (multiple of 6): read R027-R029, judge B1 so far, add one held-out model; then R031: the
SPI slave on D2.

---

## R028 · 2026-12-16 08:20 · WORK · B1 comparison campaign (step 2 of 8)
**Hypothesis:** If I write the same 8N1 receiver for D2's frozen ISA (WAIT, DELAY to the start bit's middle, BRA on
the pin for glitches, then DELAY / SHIFT from the pin / DJNZ per bit), then it passes D1's three UART RX tests
unchanged with no RTL change, at 2-3 more instructions than D1's 10: D2 has no delay field, but one DELAY per bit
covers the whole 521 clocks (14-bit immediate), so the gap should be smaller than on transmit-side programs.
**Did:** `explore/pru/test/test.py`: `uart_rx_program` (12 instructions), `SampleCore` (model recording where each
pin SHIFT samples), the same three tests as D1 (`test_uart_rx_exact`, `test_uart_rx_baud_tolerance`,
`test_uart_rx_negative`) with the same RX word (data [7:0], stop bit [8]). README, comparison tables in FUNDAMENTALS
and STATUS. No RTL change.
**Measured:** explore/pru tests 15/15 -> 18/18. Model: all 72 samples within 1 clock of mid-bit (the first at 781
clocks after the edge, the glitch check at 260); RTL words equal the model's; 3 % slow and fast senders pass;
negatives (glitch, 0 stop bit, 8 % slow) behave as on D1. Mutations (reverted): glitch BRA replaced by a NOP -> glitch
test fails; per-bit DELAY 518 -> 520 -> 1-clock sample check fails. `git diff 11653de -- explore/pru/src`: 0 lines.
`src/` tests 3/3.
**Result:** worked on the first run. Both designs receive UART from a program alone with the same sampling accuracy;
D2 needs 12 instructions against D1's 10, of which 3 only right-justify its 16-bit register (D1's IN from zeros does
it in one). As predicted, receiving narrows the gap that transmitting showed (UART TX 14 vs 13, SPI 20 vs 11,
WS2812 22 vs 9): a long DELAY per bit costs D2 nothing when there is no pin to move alongside it.
**Lesson:** none new (consistent with L17: D1's advantage comes from moving pins and timing in the same instruction,
which receiving needs less of).
**Inbox:** none open (checked this step).
**Next:** R029 (B1 step 3): SPI slave mode 0 on D1 (WAIT on SCK edges with CS, IN on MOSI, OUT on MISO), against the
bench `SpiMaster`, including the fastest SCK the 2-clock synchroniser allows.

---

## R027 · 2026-12-16 08:10 · WORK · B1 comparison campaign (step 1 of 8)
**Hypothesis:** If I write an 8N1 UART receiver for D1's frozen ISA (WAIT for the start edge, a delay to the start
bit's middle, JMP PIN back to WAIT if the line is high again, then IN once per bit 521 clocks apart, PUSH), then it
receives back-to-back bytes at 115200 from the bench `UartSource` with no RTL change, in about 10 instructions,
because WAIT plus the delay field already give clock-exact sampling after one edge (FUNDAMENTALS primitive 9).
**Did:** `explore/pio/test/test.py`: `uart_rx_program` (10 instructions; RX word = data in [7:0], sampled stop bit in
[8]), a model run (`SampleEngine`) that records where every sample falls, `test_uart_rx_exact`,
`test_uart_rx_baud_tolerance`, `test_uart_rx_negative`. README, program table in FUNDAMENTALS, comparison table in
FUNDAMENTALS and STATUS. No RTL change. Preflight: no lock, clean tree; CI on `main` green (the R026 review commit's
gds run failed, the next commit's passed, so `main` was green and this was not a FIX run).
**Measured:** explore/pio tests 28/28 -> 31/31. Model: all 72 samples of 8 back-to-back bytes within 1 clock of their
bit's middle; RTL words equal the model's. Senders 3 % slow (537 clocks per bit) and 3 % fast (505) pass. Negatives
(L7): a 100-clock glitch gives no word; a 0 stop bit is reported (bit 8 clear); an 8 % slow sender (563) is received
wrongly. Mutations (reverted): glitch JMP replaced by a NOP -> the glitch test fails; bit period 523 -> the 1-clock
sample check fails. `git diff e1c89ef -- explore/pio/src`: 0 lines. `src/` tests 3/3.
**Result:** worked on the first run. D1 receives UART from a program alone: clock recovery from one edge per frame
is within reach of the frozen ISA, with glitch and framing checks, in 10 of 32 instructions. Not counted as a
held-out protocol: UART RX is a designed protocol on the benchmark list.
**Lesson:** none new (WAIT + a delay field are enough for edge-aligned sampling, as FUNDAMENTALS predicted).
**Inbox:** none open (checked this step).
**Next:** R028 (B1 step 2): the same UART RX on D2's frozen ISA (`11653de`), against the same tests.

---

## R026 · 2026-12-16 05:28 · REVIEW · D2 pru (budget used) -> B1 comparison campaign
**Hypothesis:** If I judge D2 against the exit criteria written in R018, then both directions are closed on evidence
and the rest of Explore (15 days) can go to the biggest gap in the D1/D2 table instead of a third architecture.
**Did:** Read R019-R025. `DIRECTIONS.md`: D2 status "explored: exit criteria met, kept as a Converge candidate" with
the R026 judgement; new B1 comparison campaign (receive-side protocols and new held-out models on both frozen designs,
no RTL change, 8 steps, done by 2026-12-31). `LESSONS.md`: C9 -> L18. `STATUS.md`: plan. No RTL or benchmark change
(the held-out model for this review is deferred to the next one, to keep this session's last step small).
**Measured:** nothing new; R019-R025's numbers (comparison table in FUNDAMENTALS and STATUS).
**Result:** both directions met their exit criteria and stay candidates; D1 leads on program size, edge speed and
held-out count per instruction, D2 on area; neither has real timing. Why B1 and not D3/D4: the table cannot yet say
anything about receiving (clock recovery, an external clock), and the bench already has those models; D3 (timing
table) is weaker at decisions than both by its own hypothesis, D4 (assists) needs a promoted base first, and D5 is a
long shot. Which design to promote stays Yousef's choice (rule 14), with Converge starting 2027-01-01.
**Lesson:** C9 promoted to L18.
**Inbox:** none open (checked this step).
**Next:** R027 (B1 step 1): UART RX at 115200 from a program on D1's frozen ISA (WAIT for the start edge, delay to
mid-bit, IN per bit, PUSH), against `bench.protocols.uart.UartSource`, then the same on D2.

---

## R025 · 2026-12-16 05:26 · WORK · D2 pru (step 6 of 6, second D2 held-out)
**Hypothesis:** If I write a 1-Wire master for the frozen D2 ISA with CRC-8 checked on the chip, then D2 shows the
advantage its hypothesis claims (data-dependent work on the chip that D1 leaves to the host). Planning the program
first: the 1-Wire master alone takes 28 of the 32 instructions (no divider, so every wait is a DELAY; dispatch on a
reset flag; two-instruction reads of the line), and CRC-8 per bit needs about 9 more (two conditional XORs, a shift,
constants, clearing and reporting). So the step became the plain 1-Wire master, with the CRC on the host as in D1.
**Did:** `explore/pru/test/test.py`: `onewire_program` (28 instructions), `onewire_run`, `test_onewire_heldout`,
`test_onewire_heldout_negative`. README, comparison table in FUNDAMENTALS and STATUS. No RTL change.
**Measured:** explore/pru tests 13/13 -> 15/15; presence after every reset, Read ROM with CRC-8 = 0, scratchpad write
and read back with its CRC; slots 4259 clocks (71 us), write-0 low 65 us, read/write-1 low 3 us, sample at 10 us.
`git diff 11653de -- explore/pru/src`: 0 lines. Negatives (L7): empty line has no presence; write-0 released at 50 us
is rejected as "ambiguous". `src/` tests 3/3.
**Result:** worked on the first run: **D2's second held-out protocol** (D2 now 2, like D1). D2's claimed advantage
did not materialise within the same 32-instruction memory: the general ALU can compute CRC-8, but not inside a
program that also speaks the protocol, because D2 spends its memory on separate pin and delay instructions (L17).
One small D2 advantage did show: PIN = not C on a direction drives open drain with data as is, where D1's host
inverts (I2C, 1-Wire). D2's 6-step budget is now used.
**Lesson:** candidate C9: with a fixed program memory, a general ALU only adds flexibility if the protocol leaves room
for it; measure "instructions left over" next to "instructions used" when comparing instruction sets.
**Inbox:** none open (checked this step).
**Next:** the next review (due at R030 at the latest, or earlier since D2's budget is used): close D2's comparison
(optional: a standalone CRC-8 program to show the ALU works, and D2 with a 64-word memory as a what-if), and hand
the D1/D2 table to Yousef for the Converge choice.

---

## R024 · 2026-12-16 05:25 · REVIEW · D2 pru (step 5 of 6)
**Hypothesis:** If I put D1's and D2's numbers side by side now (the multiple-of-6 rule makes this a review before D2's
last step), the comparison Yousef needs on 2027-01-01 takes shape and shows what D2's step 6 must settle.
**Did:** Read R019-R023. `FUNDAMENTALS.md`: a D1 vs D2 table (area, depth, instructions per protocol, held-out passes,
real timing unknown for both) and the pattern it shows. `DIRECTIONS.md`: D2 judgement at step 5 (continue to step 6;
not stalled). `LESSONS.md`: L17 (a delay field and side-set on every instruction roughly halve programs against a
plain core; evidence from five runs). `STATUS.md`: the table in a section for Yousef. No RTL or benchmark change.
**Measured:** nothing new; numbers judged are R007-R023's.
**Result:** D2 continues to its last step. On what is measured, D1 leads on program size (1.1-2.4x shorter), edge
speed (SPI half period 3 vs 5) and held-out count (2 vs 1); D2 leads on area (about 78 %) and has a general ALU whose
value (CRC on the chip) is untested. Both lack real timing; D2's generic depth is 20 levels worse, due to its adder.
The architecture choice stays Yousef's (GUARDRAILS rule 14); the loop's job is to make the table complete.
**Lesson:** L17 promoted.
**Inbox:** none open (checked this step).
**Next:** R025, D2 step 6: 1-Wire master with CRC-8 checked on the chip (Read ROM, program verifies the CRC and
pushes pass/fail), on the frozen D2 ISA.

---

## R023 · 2026-12-16 05:23 · WORK · D2 pru (step 5 of 6, first D2 held-out)
**Hypothesis:** If I write a WS2812 program for the frozen D2 ISA (per bit: PIN high, SHIFT the bit into C, DELAY,
PIN = C at clock 24, DELAY, PIN low at clock 48, DELAY, DJNZ), then two frames to an 8-LED chain pass the bench
`Ws2812Chain` with `git diff 11653de -- explore/pru/src` empty, because one instruction per clock gives exact edges;
the cost should show in program size, since PULL loads only 16 bits.
**Did:** Freeze recorded first (commit 7367886: hash `11653de` in DIRECTIONS and the D2 README). `test/test.py`:
`ws2812_program` (22 instructions: two copies of an 8-instruction bit loop, for the 16-bit and 8-bit halves of an
LED), `ws2812_run`, `test_ws2812_heldout`, `test_ws2812_heldout_negative`. README. No RTL change.
**Measured:** explore/pru tests 11/11 -> 13/13; both frames latched exactly; 75 clocks per bit (77-78 at a word or
LED boundary), 0 = 24 high, 1 = 48 high. `git diff 11653de -- explore/pru/src`: 0 lines. Negative (L7): a 0 held high
36 clocks (600 ns) is rejected as "ambiguous". Program 22 instructions against D1's 9. `src/` tests 3/3.
**Result:** worked on the first run: **D2's first held-out protocol** from a program alone. The comparison on
WS2812: both meet the bands at full speed; D2 needs 2.4x the instructions (no delay field, no OUT of a pin from the
shift register, 16-bit PULL), and the host sends two words per LED instead of one. D2's claimed advantage (work done
on the chip) is the last open question of the comparison.
**Lesson:** none new.
**Inbox:** none open (checked this step).
**Next:** D2 step 6: 1-Wire master with CRC-8 checked on the chip (the program verifies a Read ROM's CRC and reports
pass or fail), the test of D2's general ALU against D1's host-side CRC; then the review that compares D1 and D2 for
Yousef's Converge choice.

---

## R022 · 2026-12-16 05:20 · WORK · D2 pru (step 4 of 6)
**Hypothesis:** If I implement the rest of D2's planned ISA (ALU add/sub/and/or/xor/mov, PINW, WAIT, BRA on a pin),
then every opcode in the header is real and tested, ready for a freeze, at about +1k local cells; depth may grow
with the two-register adder, the one structure D1 does not have.
**Did:** `explore/pru/src/pru_core.v`: ALU (op 1), PINW (op 5), BRA conditions 5-6 (pin high / low), WAIT (op 8).
`test/pruasm.py`: encoders and model. `test/test.py`: `test_alu_ops` (all six operations plus a wrapping SUB, via PUSH
and the host read, and against the model), `test_pinw_wait_bra_pin` (loopback, model clock for clock). README.
**Measured:** explore/pru tests 9/9 -> 11/11. Mutation check (L7, reverted): SUB computing ADD -> ALU test fails;
WAIT polarity inverted, BRA pin inverted, PINW directions ignored -> pin test fails each (4/4). Local: top 7120 cmos2
/ 3847 MUX-aware cells (D1: 9177 / 4877), core 5871 / 3102 (D1's engine 7340 / 3759), 1257 flip-flops. Depth 48 ->
66 (D1: 46): register read of r[b], one 16-bit adder shared by ADD, SUB and ADDI, result mux. Re-synthesizing with
yosys's Kogge-Stone adder map changed neither design's depth (66 and 46); the map probably applies to cells that
only exist later in synthesis, so that experiment is inconclusive and not pursued (L11). `src/` tests 3/3.
**Result:** worked for function; the ISA in the header is now fully implemented. The comparison sharpened: D2 is
about 78-79 % of D1's area (it was 67-69 % before the ALU), and its local depth is 20 levels above D1's because of
the two-register adder. Whether that matters is the same open question as D1's 46 levels: only the IHP flow can say,
and a 16-bit adder maps far better onto real cells than onto 2-input generic gates. If real timing fails, the remedy
is known (register the adder's result one clock later, which would change instruction timing, so it must be
decided before the freeze is used).
**Lesson:** none new (an instance of L11).
**Inbox:** none open (checked this step).
**Next:** freeze the D2 ISA at this commit (hash in DIRECTIONS and the D2 README), then D2 step 5: WS2812 from a
program on the frozen D2 ISA (can a one-action-per-instruction core place 24- and 48-clock highs inside a 75-clock
bit while fetching data?).

---

## R021 · 2026-12-16 05:18 · WORK · D2 pru (step 3 of 6)
**Hypothesis:** If I write an SPI master program for D2 (SCK and CS by PIN set/clear, MOSI by SHIFT into C and
PIN = C, MISO by SHIFT with a pin as the bit in), then all four modes pass `SpiSlave` with no RTL change, but at a
larger program and a longer minimum half period than D1 (11 instructions, 3 clocks), because every pin move and
every delay is its own instruction.
**Did:** `explore/pru/test/test.py`: `spi_master_program(mode, half)` (20 instructions; mode = instruction order
and edge levels), `spi_run`, `test_spi_master_modes` (4 modes, half period 6, exact active SCK levels),
`test_spi_master_min_half_and_negative` (half period 5 in modes 0 and 3; a mode 0 program against a mode 1 slave).
README programs table. No RTL change.
**Measured:** explore/pru tests 7/7 -> 9/9. In every mode the slave receives A5 3C FF 00 and the host reads back
5A C3 00 FF; all 32 active SCK levels last exactly 6 clocks; half period 5 works. The mode mismatch is rejected by
wrong data rather than by the slave's hold check: D2 changes MOSI two clocks after the trailing edge, so a mode 1
slave sees no hold violation, only bytes shifted by one bit. Program: 20 instructions (D1: 11); minimum half period 5
clocks (D1: 3). Local area and depth unchanged (6144 / 3374 cells, depth 48). `src/` tests 3/3.
**Result:** worked, as predicted including the costs. Comparison so far (D2 vs D1): area about 2/3; depth 48 vs 46;
UART TX 14 vs 13 (9); SPI 20 vs 11 instructions and 5 vs 3 clocks minimum half period. D1's side-set and delay field
buy shorter programs and faster edges; D2 pays in instructions for its simpler hardware. D2's possible gain, work
that D1 leaves to the host (CRC, parity, search decisions), is still untested.
**Lesson:** none new.
**Inbox:** none open (checked this step).
**Next:** D2 step 4: finish the planned ISA (ALU ops, BRA on a pin, WAIT, PINW) with tests, then freeze it; step 5
WS2812 (does a one-instruction-per-action core meet the 18-clock bands at full speed?); step 6 1-Wire with CRC-8
computed on the chip, the test of D2's claimed advantage.

---

## R020 · 2026-12-16 05:16 · WORK · D2 pru (step 2 of 6)
**Hypothesis:** If I add SHIFT by 1 through a carry (bit in: 0, C or a pin), PIN = C / not C, BRA on C, and PULL /
PUSH on D1's FIFOs, then UART TX runs from a program with exact 521-clock bits, decoded by `UartSink`, in about 14
instructions, and D2's area becomes comparable with D1's (the FIFOs are now used), at roughly 70 % of it.
**Did:** `explore/pru/src/pru_core.v`: carry flag, SHIFT (op 3), PIN modes = C and = not C, BRA conditions 3-4,
PULL (op 9, stalls when empty), PUSH (op 10, stalls when full). `test/pruasm.py`: encoders, model with carry, FIFO,
RX list and input pins. `test/test.py`: `test_shift_carry_push` and `uart_tx_program` (14 instructions) with
`test_uart_tx_exact`. README instruction table, programs table, measurements.
**Measured:** explore/pru tests 5/5 -> 7/7; UART TX: 4 bytes match the model on every clock, every bit run is a
multiple of 521 clocks, `UartSink` decodes them. Mutation check (L7, reverted): carry taken from the wrong end ->
at first caught only by the UART test, because the unit test's word (0x8001) had the same bit at both ends; with
0x8002 the unit test catches it too; PIN = C inverted -> 2 fail; PULL never stalling -> UART fails; carry-in ignored
-> unit test fails (4/4). Local: top 6144 cmos2 / 3374 MUX-aware cells, 1257 flip-flops (D1: 9177 / 4877 / 1437);
core 4844 / 2611 (D1's engine 7340 / 3759). Depth 48 (D1: 46). `src/` tests 3/3.
**Result:** worked. First comparable numbers: D2 is about 67-69 % of D1's area, 2 levels deeper (the 16-bit ripple
add in the register file), and UART TX takes 14 instructions against D1's 13 (9 with D1's divider). So far D2 trades
a little program size and depth for a third less area; its claimed advantage (data-dependent work such as CRC on the
chip) is not tested yet. Test-data lesson re-confirmed: a unit test whose data is symmetric hides a mirrored bug
(L7's "make the feature larger than the stimulus' slack" applies to data patterns too).
**Lesson:** none new (an instance of L7).
**Inbox:** none open (checked this step).
**Next:** D2 step 3: SPI master (all 4 modes) from a program against `SpiSlave`; it needs moving SCK and MOSI in
separate instructions, so record the minimum half period and instruction count next to D1's 11 and 3 clocks.

---

## R019 · 2026-12-16 05:10 · WORK · D2 pru (step 1 of 6)
**Hypothesis:** If I build a minimal one-clock-per-instruction core (registers, LDI, ADDI, single-pin set/clear,
BRA on a single-register test, DJNZ, DELAY) behind D1's unchanged host port, FIFOs and registers, then it passes
the same five baseline tests as D1's first step, matches a Python model clock for clock, and costs less core logic
than D1's engine, because it has no side-set, pin windows or 32-bit shifters; branch conditions are kept to single
registers so depth stays at or under D1's 46.
**Did:** First corrected R018's D1 judgement in `DIRECTIONS.md`: WAIT is used only by I2C and JMP PIN by no program
yet; the revise rule still does not fire, because both are general primitives, and if PS/2 or Manchester later
passes with JMP PIN the write-up must say it was added with them in view. Then `explore/pru/`: `src/host_spi.v` and
`src/project.v` copied from D1 (only the engine's module name changes), `src/pru_core.v` (whole 16-opcode encoding
written first, per L12, with the R019 subset implemented; same 32 x 24-bit memory and registered fetch as D1),
`test/pruasm.py` (encoder and model `Core`), `test/test.py` (5 tests mirroring R007, helpers copied since D1's files are
frozen), `test/Makefile`, `test/tb.v`, `area_sweep.sh` (copied from D1), `README.md`. D1's files are untouched.
**Measured:** explore/pru tests 5/5 (idle, 10/10-clock square wave with a reserved op as no-op, DJNZ 5 pulses plus
BRA zero / non-zero and a negative ADDI, a 3000-clock high time from one DELAY, stop / reload / restart), every
program matching the model on every clock. Mutation check (L7, reverted): DELAY one clock short -> 3 tests fail;
DJNZ testing before the decrement -> loop test fails; ADDI without sign extension -> loop test fails; restart keeping
the PC -> restart test fails (4/4). Local: top 5157 cmos2 / 2834 MUX-aware cells, 1045 flip-flops; core alone
4595 / 2512 (D1's engine: 7340 / 3759). Depth 46 (D1: 46). `explore/pio` tests untouched; `src/` tests 3/3.
**Result:** worked, with two caveats. The area numbers are not yet comparable with D1: D2 has no PULL/PUSH yet, so
synthesis removes most of the unused FIFO logic from the top; the core-only figures are fairer but still compare a
subset with a full ISA. Depth already equals D1's: the deepest path is register read -> 16-bit ripple add (ADDI,
DJNZ) -> register, which in generic gates is about 2 levels per bit (L11 applies). The branch path in front of the
memory read is not the longest, as intended. The 3000-clock wait is one DELAY here (D1 needed nested loops before its
divider); the square wave needs 6 instructions here against D1's 4, the first sign of D2's cost: timing and pin
moves are separate instructions.
**Lesson:** none new.
**Inbox:** none open (checked this step).
**Next:** D2 step 2: SHIFT, PIN = C, PULL and PUSH (FIFO logic then stays in the top, making area comparable), and
UART TX from a program against `UartSink` with exact bit widths and instruction count next to D1's 13 / 9.

---

## R018 · 2026-12-16 05:05 · REVIEW · D1 pio (budget used) -> D2 pru
**Hypothesis:** If I judge D1 against the exit criteria written in R006 and revised in R012, with R013-R017's numbers,
then the review can close D1's exploration on evidence and define D2 before it starts, because D1's budget is used
and Explore has 15 days left.
**Did:** Read R012-R017. `DIRECTIONS.md`: D1 status "explored: exit criteria met, kept as a Converge candidate", with
an R018 judgement (continue rule met, revise rule not fired, park rule still open for lack of real slack, area,
what D1 does not cover); D2 active from R019 with hypothesis, reuse list, measures, exit criteria and a 6-step budget.
`LESSONS.md`: L4 rewritten again with R017's MUX-aware numbers (the R012 "flip-flops dominate" version was wrong:
the read multiplexer dominates); C6 -> L14 (stall side effects), C7 -> L15 (opt-in divider), C8 -> L16 (cmos2
overstates multiplexers). `FUNDAMENTALS.md`: area as 16-20 %, the D1 program-size table, the open question on slow
protocols answered for the five tried. Benchmark (review-only rule): third held-out model, `bench/protocols/nec.py`
(`NecReceiver`, `NecSender`) with 3 self-tests, logged in `bench/CHANGELOG.md` and `bench/README.md`.
**Measured:** bench self-tests 22/22 -> 25/25; NEC mutation check (reverted): 1-space minimum 1350 -> 1400 us, bit-mark
maximum 675 -> 650 us and leader minimum 8100 -> 8200 us each make the hand-waveform test fail (3/3). D1 numbers
judged: 28/28 tests, 3 designed + 2 held-out protocols from programs, depth 46, top 9177 cmos2 / 4877 MUX-aware cells.
**Result:** D1's exploration is closed with its exit criteria met; it stays a candidate for Converge, and which
architecture goes to `src/` remains Yousef's choice. Its one open risk is timing (46 levels of local depth, no real
slack). D2 starts next as a timeboxed comparison reusing D1's host port and FIFOs, so only the core differs. Held-out
models: 3 of 8 ready (1-Wire, WS2812, NEC). The NEC model passed its self-tests on the first run, so per L7 the
limits were mutated and each change was caught.
**Lesson:** L4 rewritten, L14-L16 promoted; no new candidate.
**Inbox:** none open.
**Next:** R019, D2 step 1: a minimal core in `explore/pru/` (copied host port and FIFOs; registers, load immediate,
pin write and direction, branch on a register, delay or cycle counter), a Python reference model compared clock for
clock as in D1, and a square-wave test, with local area and depth recorded next to D1's.

---

## R017 · 2026-12-16 05:00 · WORK · D1 pio (step 10 of 10)
**Hypothesis:** If I break D1's area into engine logic, program memory (storage and read port), FIFOs and host port,
and price a second engine with private and with shared program memory, then the memory decision can be made on
numbers; I expect sharing to save most of the memory cost, because R007 found the memory flip-flops to be most of
the engine's flip-flops.
**Did:** `explore/pio/area_sweep.sh`: synthesizes the top, the engine at program depths 8, 16, 32 and 64, the host
port, and a bare 32 x 24 register memory with 1 and 2 read ports; then repeats the main ones with a gate set that has
MUX/AOI/OAI cells, since generic cmos2 gates (NAND/NOR/NOT) make multiplexers look expensive. README area table.
No RTL change (the freeze at `e1c89ef` stands; held-out tests still pass).
**Measured:** cmos2: top 9177 cells / 1437 flip-flops; engine 4870 / 5696 / 7340 / 10672 cells at 8 / 16 / 32 / 64
instructions, about 103 cells per instruction word throughout, so about 4040 cells of engine logic; host port 653;
memory 3206 cells with one read port, +2361 for a second. With MUX cells: top 4877, engine 3759, memory 1654, second
read port +833, D0 102. A first attempt to find an IHP liberty file by searching the whole WSL filesystem took over
5 minutes and was stopped (no install; GUARDRAILS rule 9).
**Result:** the hypothesis was wrong. The memory's cost is mostly its read multiplexer, not its flip-flops, and a
second engine needs its own read port even with a shared memory, so sharing saves only about 7-11 % of a second
engine. Decision for D1: keep private program memories; do not add a second engine before a real area figure
exists. With the MUX-aware count the whole design is about 16 % of the core by D0's ratio (20 % with cmos2), so two
engines would land near 32-40 %, inside the routing band but with little room. Both estimates rest on one CI
calibration point, which makes real IHP numbers (STATUS question) the deciding input again.
**Lesson:** candidate C8: generic cmos2 gate counts overstate multiplexers about 2-3x against flip-flops (a 32 x 24
read port: 2361 vs 833 cells), so memory-heavy designs look larger than they are; compare such designs with a
MUX-aware gate set, and treat "flip-flops dominate" claims from cmos2 counts with care (R007's C1 rested on them).
**Inbox:** none open.
**Next:** R018 REVIEW (multiple of 6, and D1's budget is used): judge D1 against its exit criteria, correct L4 with the
MUX-aware numbers, plan the D2 comparison, and add one held-out bench model if time allows.

---

## R016 · 2026-12-16 04:55 · WORK · D1 pio (step 9 of 10, second held-out)
**Hypothesis:** If I write a 1-Wire master program for the frozen ISA (CLKDIV = 60 so delays are in microseconds;
open drain through the pin direction; one loop for both writes and reads, since a read slot is a write-1 slot that
samples at 10 us; a reset flag in the TX word), then Read ROM, Write Scratchpad and Read Scratchpad pass the bench
`OneWireSlave` (slot widths, forbidden bands, presence window, recovery), with `git diff e1c89ef -- explore/pio/src`
still empty, because 1-Wire needs only timed pin directions, a sample and a shift.
**Did:** `test/test.py`: `onewire_program` (21 instructions), `ow_byte`, `onewire_run` (OpenDrainLine with
`design_puller`, host feeds words and reads one RX word per reset or byte), `test_onewire_heldout`,
`test_onewire_heldout_negative`. README programs table. No RTL change.
**Measured:** explore/pio tests 26/26 -> 28/28. Presence seen after every reset; Read ROM returns the 8 ROM bytes with
CRC-8 = 0 over them; the scratchpad reads back the 8 written bytes plus their CRC; the device log has Read ROM,
Write Scratchpad and Read Scratchpad. Timing: reset low 486 us, presence sampled 70 us after release, line left alone
487 us; slots 71 us with 3 us low (write 1 / read), 65 us low (write 0), sample at 10 us, 6 us recovery.
`git diff e1c89ef -- explore/pio/src`: 0 lines. Negative tests (L7): an empty line reads no presence; a program
ending write-0 slots at 50 us is rejected by the device as "ambiguous". The 1-Wire tests take about 47 s of the
suite's 56 s (millions of clocks at 60 per microsecond). `src/` tests 3/3.
**Result:** worked on the first run: **second held-out protocol from a program alone** (D1 flexibility score 2).
D1's continue rule is now fully met (UART TX and SPI from programs, plus a held-out protocol) at step 9 of 10. Two
notes for the write-up: the divider made 1-Wire readable (delays are microseconds); and the host inverts data bits
for both open-drain protocols (I2C, 1-Wire), a small cost of driving open drain through pin directions without an
invert option.
**Lesson:** candidate C7: a slow protocol's whole time scale fits one 8-bit delay field once a divider sets the tick
(1 us for 1-Wire), so programs stay short and readable; resolution only matters for protocols that need it
(WS2812 at full speed).
**Inbox:** none open.
**Next:** D1 step 10: the memory decision (shared program memory between two engines vs private, FIFO depth), sized
in flip-flops with local synthesis, any RTL change re-freezing the ISA and re-running both held-out tests; then the
R018 review judges D1 against its exit criteria.

---

## R015 · 2026-12-16 04:53 · WORK · D1 pio (step 8 of 10, first held-out)
**Hypothesis:** If I write a WS2812 program for the frozen ISA (high for 24 clocks, OUT the bit for 24, low for the
rest; one TX word per LED), then two frames to an 8-LED chain pass the bench `Ws2812Chain` (datasheet bands, bit
period, low time, reset latch, pixel boundary) with `git diff e1c89ef -- explore/pio/src` empty, because WS2812 is
only timed pin levels and a shift, which D1 had before WS2812 was ever considered in its design.
**Did:** Freeze recorded first (separate commit fbfb185: hash `e1c89ef` in DIRECTIONS and README). `test/test.py`:
`ws2812_program` (9 instructions), `ws2812_run` (host feeds one word per LED with flow control, waits for the FIFO to
empty and then 60 us of low line between frames), `test_ws2812_heldout`, `test_ws2812_heldout_negative`.
README programs table. No RTL change.
**Measured:** explore/pio tests 24/24 -> 26/26. Both frames latched exactly (8 LEDs each, including 000000 and FFFFFF
pixels). Timing: 0 = 24 clocks high (400 ns) and 51 low; 1 = 48 high (800 ns) and 27 low (450 ns); 75 clocks
(1.25 us) per bit, 79 at a pixel boundary. `git diff e1c89ef -- explore/pio/src`: 0 lines. Negative test (L7): a
0 bit held high for 36 clocks (600 ns) is rejected by the model as "ambiguous". `src/` tests 3/3.
**Result:** worked: **first held-out protocol from a program alone** (flexibility score 0 -> 1 for D1). The program
was right on its first run; the two first-run failures were harness timing (a fixed wait between frames shorter than
draining 5 queued pixels plus the 50 us reset, which the model reported as a 44.78 us gap) and the background-task
exception pattern again (the negative test must receive the model's error as a value; L13-like pattern for every
bench model wrapper). One caution for the write-up: the host must keep the FIFO fed, since a gap of 2-50 us inside a
frame is a protocol error; at 1800 clocks per LED and about 400 clocks per host word there is a wide margin.
**Lesson:** none new.
**Inbox:** none open.
**Next:** D1 step 9: 1-Wire master (reset/presence, write and read slots, ROM read) from a program for the frozen
ISA against `bench.protocols.onewire.OneWireSlave`, with the RTL diff still empty.

---

## R014 · 2026-12-16 04:49 · WORK · D1 pio (step 7 of 10)
**Hypothesis:** If I add an opt-in 16-bit clock divider (0/1 = full speed, so WS2812 keeps 1-clock resolution) with a
registered tick, and a JMP condition on a pin, then UART TX shrinks from 13 to about 9 instructions, every program can
wait with a timeout, and local depth stays at or under 46, because the tick is a flip-flop gating exec and the pin
condition reuses the IN rotation. Checking the held-out list against the ISA first: PS/2 inhibit detection,
Manchester resync, 1-Wire presence and any timeout need a branch on a pin, which the ISA lacked.
**Did:** `explore/pio/src/pio_engine.v`: JMP cond 5 (pin `in_base + jmp_pin`); divider (`divcnt`, registered `tick`;
exec, delay countdown and pc advance only on ticks; first tick on the first running clock). `src/project.v`: JMPCFG
(reg 6), CLKDIV_LO/HI (regs 7-8). `test/pioasm.py`: `PIN` condition, model ticks every Nth clock. `test/test.py`:
`load` writes the new registers; 3 tests (divider exact at N = 0, 1, 7, 300 against the model; UART TX with
CLKDIV = 130 in 9 instructions; JMP PIN by loopback, both outcomes plus a poll loop that times out after exactly
1 + 21 x 3 + 1 clocks). README: registers, JMP cond 5, the divided UART program, measurements.
**Measured:** explore/pio tests 21/21 -> 24/24. UART with the divider: 9 instructions (was 13), every bit run a
multiple of 520 clocks, decoded by `UartSink`. Mutation check (L7, reverted): divider tick one clock early -> 2 tests
fail; JMP pin ignoring JMPCFG -> JMP test fails; delay counting every clock instead of every tick -> 2 fail (3/3).
Local synth 8708 -> 9173 cells, 1400 -> 1437 flip-flops; depth 46 (at the guard). `src/` tests 3/3.
**Result:** worked. The only first-run failure was my own hand count in the timeout test (I dropped one clock); the
RTL and the model agreed. The ISA now has what the held-out list needs as far as I can see from fundamentals: pins
(SET, OUT, side-set, open drain by directions), waits (delay, divider, WAIT, JMP PIN with timeout), shifts (OUT, IN),
host data (FIFOs). Not added on purpose: an OUT invert bit (the I2C host inverts its data instead), arithmetic beyond
decrement (1-Wire CRC and parity stay on the host), and a WAIT timeout field (JMP PIN loops do it).
**Lesson:** none new; supports L12 (list the control-flow needs of the target protocols before freezing an ISA).
**Inbox:** none open.
**Next:** freeze the D1 ISA at this commit (record the hash in DIRECTIONS.md and the README), then D1 step 8: WS2812
from a program alone against `bench.protocols.ws2812.Ws2812Chain`, with `git diff <freeze> -- explore/pio/src` empty.

---

## R013 · 2026-12-16 04:40 · WORK · D1 pio (step 6 of 10)
**Hypothesis:** If I add WAIT (stall until a synchronised pin, indexed from the IN base, reaches a level) and let
side-set act while an instruction stalls, then an I2C master with START, repeated START, STOP, ACK/NACK and clock
stretching runs from a program against the bench `I2cSlave`, with local depth staying at or under the R012 guard of
46, because open drain is just pin directions with values held at 0, and "release SCL, wait for it" is one WAIT with
side-set.
**Did:** `explore/pio/src/pio_engine.v`: WAIT (opcode 6); side-set applies while stalled (needed: with side-set
only at completion, "release SCL and wait for SCL high" deadlocks). First synthesis gave depth 49, above the guard,
on a path that did not involve WAIT. Two behaviour-preserving changes brought it back: every OUT/IN shift is now
by n itself (`{32'b0, OSR} << n` for OUT left, `{in_bits, ISR} >> n` for IN right), with no `32 - n` subtract in
front of a shifter; and the pin update no longer depends on stall, since the stalling instructions (PULL, PUSH,
WAIT) only write pins by side-set. The WAIT pin is taken from the IN rotation (no adder). A third try (masks without
a subtract) gave 48 and was reverted. `test/pioasm.py`: `wait`, model stalls with side-set. `test/test.py`:
`test_wait_pin` (loopback, model clock for clock, IN base 1, side pin high while stalled),
`i2c_master_program(half)` (23 instructions), `i2c_word`, `i2c_run` (OpenDrainLine with `design_puller` on SDA
and SCL), `test_i2c_master_write_and_read` (half 5, half 5 with stretch 9, half 3), `test_i2c_master_nack`.
README updated.
**Measured:** explore/pio tests 18/18 -> 21/21; the I2C slave's event log matches exactly (write with pointer;
pointer + repeated START + 3 reads with ACK, ACK, NACK) in all three timings, and a wrong address is NACKed with
ack = 1 in the host's RX word. Mutation check (L7, reverted): no side-set while stalled -> WAIT and both I2C tests
fail (I2C hangs until its timeout); WAIT ignoring the IN base -> WAIT test fails; WAIT polarity inverted -> 3 fail;
the stall-gated pin update re-checked after the restructuring -> 3 fail. Local synth 8729 -> 8708 cells, flip-flops
1400; depth 46 (49 before the fix). `src/` tests 3/3.
**Result:** worked. Designed protocols from programs alone: 3 (UART TX, SPI master modes 0-3, I2C master with
stretching). `design_puller` now has its first real test (R002 debt closed). The I2C program passed on its first
run; the only first-run failure was an off-by-one in my own WAIT test (the stall starts the clock after the SET
that drove the pin). Program size is the new pressure: I2C takes 23 of 32 instructions, so these programs cannot
share an engine's memory, which feeds the shared-memory decision (L4). The host sending inverted data for SDA is a
small wart; an invert bit in OUTCFG would remove it, but it is not needed for function.
**Lesson:** candidate C6: when a stall exists, decide where its side effects go before writing the pipeline: the
side-set-at-completion rule deadlocked I2C, and keeping stall out of the pin-update logic both fixed the semantics and
removed 3 levels of depth.
**Inbox:** none open.
**Next:** D1 step 7: decide the clock divider (measure UART program size with an opt-in per-engine divider, depth
must stay <= 46), then freeze the ISA by recording the commit hash in DIRECTIONS.md; held-out WS2812 and 1-Wire
after the freeze.

---

## R012 · 2026-12-16 04:37 · REVIEW · D1 pio (mid-point)
**Hypothesis:** If I judge D1 against the criteria R006 wrote, with the numbers from R007-R011 and not the ones I
hoped for, then the review either confirms D1's plan or changes it on evidence, because by now there are two
working protocols, four area points and a growing depth figure.
**Did:** Read R006-R011. `LESSONS.md`: L4 rewritten (storage is expensive: one engine is about 57x D0, about 19 % of
the core by D0's ratio, so only about 2 engines fit; the R006 version said area was free to spend); new L10 (wide
variable shifters set the depth, merged or not; from C2 and half of C4), L11 (generic-gate depth finds big paths but
cannot judge the last levels; C3), L12 (plan side-set before encoding; the other half of C4), L13 (undriven pins
read 0, an active level; C5). `FUNDAMENTALS.md`: storage estimate, CI only sees `src/`, the 3-clock input latency
with evidence, side-set as part of "drive a pin", a program-size section, open questions updated. `DIRECTIONS.md`: D1
mid-point review (results, park rule, guard, area criterion, ordered next steps, freeze by commit hash); D2's
comparison budget and measures. `STATUS.md`: a question on real timing for explore designs and on the path filter.
No RTL or benchmark change.
**Measured:** nothing new; the numbers judged are R007-R011's (tests 18/18; local cells 4600 -> 7022 -> 6555 -> 8729;
depth 26 -> 54 -> 37 -> 46; 2 designed protocols from programs). CI: test and docs green for every push this
session; six gds builds of the unchanged `src/` (R006-R011) were running when this was written.
**Result:** D1 continues, with conditions. (1) My R006 claim that area does not bind was wrong for a design with
memories in flip-flops, and the R007 note of "about 10 %" was for a half-built engine; with FIFOs and the host
port it is about 19 %. Engine count is a live criterion again, and memory sizing comes before a second engine.
(2) On its face D1's park rule fires (46 levels extrapolate to about 22 ns by D0's one calibration point). It is
not applied, because the rule's own condition is "needs pipelining that breaks deterministic timing", and R009 showed
the opposite: a registered fetch cut 17 levels and programs cannot see it. The guard: no step above 46 levels until
a real slack figure exists, which needs Yousef (no approved way to build an `explore/` design on CI). (3) Held-out
order: WAIT and I2C first, then freeze the ISA by commit hash (a pushed tag is not covered by the approval), then
WS2812 and 1-Wire, so the first held-out pass is not made stale by WAIT. (4) No held-out model this review: D1's
held-out targets already have models, and the "one per review" plan stands for later reviews.
**Lesson:** L4 rewritten, L10-L13 promoted (see LESSONS); no new candidate.
**Inbox:** none open.
**Next:** R013, D1 step 6: WAIT on a pin level (from the IN pin base), then an I2C master with clock stretching and
ACK/NACK from a program, open drain through side-set directions, against `bench.protocols.i2c.I2cSlave`; first use
of `design_puller`.

---

## R011 · 2026-12-16 04:33 · WORK · D1 pio (step 5 of 10)
**Hypothesis:** If I write one SPI master program (SCK on side-set, MOSI by OUT, CS by SET, MISO by IN) whose mode is
only its side-set values, then all four modes pass the bench `SpiSlave` with zero RTL change, at a half period as
low as 3 clocks (the input latency measured in R010), in about 11 instructions, because R010 added exactly the
primitives SPI was missing.
**Did:** `explore/pio/test/test.py`: `spi_master_program(mode, half)` (11 instructions; pins 0 SCK, 1 MOSI, 2 CS,
3 MISO; SET window over pins 0-2 so SET also sets their directions while side-set overrides SCK), `spi_run` helper
(host writes bytes, `SpiSlave` serves one CS frame per byte, host reads the slave's bytes back through READ_FIFO),
three tests: all 4 modes with exact SCK half periods; mode 3 at half period 9 and mode 0 at the minimum 3; negative
tests. README programs table. No RTL change.
**Measured:** explore/pio tests 15/15 -> 18/18. In every mode the slave receives A5 3C FF 00, the host reads back
5A C3 00 FF, and all 32 active SCK levels last exactly 4 clocks. Negative tests (L7): a mode 0 program against a
mode 1 slave is rejected by the slave with "MOSI changed on bit 0's sampling edge"; with half period 2 the slave
still gets MOSI right, but the host reads MISO wrong, which confirms the 3-clock input budget from R010.
Local synth unchanged (8729 cells, depth 46). `src/` tests 3/3.
**Result:** worked. Designed protocols from programs alone: 2 (UART TX, SPI master in 4 modes). That meets the first
half of D1's continue rule (UART TX and SPI from programs) at step 5 of 10; the held-out half (WS2812 or 1-Wire) is
open. Three first-run failures, all in the test harness, none in the program: the slave saw the undriven pins (CS = 0)
before the program drove CS high (same pattern as R008's UART idle level); the capture window was shorter than the
host's FIFO write; cocotb fails a test on an exception in a background task, so the negative test needed the slave
task to return its error as a value. One note for the write-up: the SPI mode lives entirely in four side-set bits,
a clear way to explain the flexibility.
**Lesson:** candidate C5: undriven pins read as 0 in simulation, and 0 is an active level for CS, START or a start bit,
so every protocol test must wait for the program to drive the idle level before the bench model starts listening
(R008 UART, R011 SPI). The real board needs the same thing, as pull-ups or a defined reset level.
**Inbox:** none open.
**Next:** R012 is a REVIEW (multiple of 6): judge D1 at its mid-point (2 designed protocols, depth 46 with no real
slack figure, memory area C1, 8-bit delay vs program size), candidates C1-C5, how to get real timing for explore
designs, and whether a short D2 comparison is still possible before Converge.

---

## R010 · 2026-12-16 04:27 · WORK · D1 pio (step 4 of 10)
**Hypothesis:** If I add side-set (1-2 pins driven by a field of every instruction), IN (pins, X, Y, zeros into a
32-bit ISR, either direction), PUSH to a 4-deep RX FIFO the host reads with a new READ_FIFO command, and a 2-flop
synchroniser on the engine's input pins, then each works from programs, matches the reference model clock for clock,
and the old 11 tests pass unchanged on the new encoding, because these are the missing primitives an SPI master needs
(move SCK with the data instruction; sample MISO; hand bytes back to the host). Expect about +2k local cells.
**Did:** Planning SPI showed SET and OUT alone cannot move SCK without disturbing MOSI or CS. That is why side-set
came in: the operand lost 2 bits (`[11:10]` is now side-set; SET loads 0-255; JMP/OUT/IN fields start at bit 7).
`src/pio_engine.v`: side-set (values or directions, wins over SET/OUT), IN with INCFG base and SHIFTCFG bit 1,
PUSH (stalls when full), pin updates factored into one block. `src/host_spi.v`: READ_FIFO 0x04, MISO is a 32-bit shift
register, a word is popped when the host clocks its first bit (a word loaded after the last byte is not lost).
`src/project.v`: RX FIFO, INCFG (reg 4), SIDECFG (reg 5), status bits 5-6 (RX not empty, RX full), synchroniser.
`test/pioasm.py`: new encoding, `in_`, `push`, `read_fifo`, `sidecfg`, model with side-set, ISR, RX FIFO and input
pins as a function of time. `test/test.py`: 5 new tests (side-set on values and on directions, IN/PUSH with both
shift directions and a pin base, RX FIFO full stall with reads of 1/3/4/2 words and an empty read, input latency by
loopback). README updated.
**Measured:** explore/pio tests 11/11 -> 15/15 (old tests unchanged). The loopback test pins the input latency at
3 clocks from the driving instruction to the first IN that sees it (1 to the pin, 2 in the synchroniser). Mutation
check (L7, reverted): side-set losing to SET -> side-set test fails; IN direction ignored -> IN test fails; PUSH
ignoring full -> RX test fails; host pop at load instead of first bit -> RX test fails; synchroniser bypassed ->
loopback test fails (5/5). Local synth 6555 -> 8729 cells, 1177 -> 1400 flip-flops; logic depth 37 -> 46. Two
depth experiments, both reverted: building the masks by shifting ones (no subtract) gave 53, and thermometer
compares gave 54 (+470 cells), because yosys's `share` pass merges the OUT and IN shifters into one supercell and the
path runs through it either way. `src/` tests 3/3.
**Result:** worked for function (first-run failures were three mistakes in my own test expectations: a JMP's
side-set making a value I had not listed; two programs whose first instruction changed no pin, which the alignment
helper needs, so it now says so instead of raising StopIteration). Depth is back up to 46 for a reason I can see but
not fix by rewriting expressions: shared variable shifters. The real fix, if CI timing shows a problem, is
structural (IN and OUT shifting by 1 bit per instruction, or limiting counts to 8). That is a decision for the
review with real slack in hand, not for the proxy (C3).
**Lesson:** candidate C4: write the side-set (or any "move a control pin in the same instruction") requirement down
before encoding an instruction set: SPI was impossible with SET + OUT alone, and adding side-set later cost a
re-encoding of every instruction. Supports C2 too: yosys merges mutually exclusive variable shifters, so two
shifters on different registers still form one deep path.
**Inbox:** none open.
**Next:** D1 step 5: SPI master modes 0-3 from programs (side-set SCK, OUT MOSI, IN MISO with the 3-clock latency,
SET CS) checked by `bench.protocols.spi.SpiSlave` for each mode, with bytes read back through READ_FIFO.

---

## R009 · 2026-12-16 04:25 · WORK · D1 pio (step 3 of 10)
**Hypothesis:** If I take the program-memory read off the execute path (an instruction register loaded with
imem[pc_next] in the clock the PC moves, so programs see no extra clock) and drop the compare in OUT's bit count
(a plain 5-bit field, 0 = 32), then logic depth falls from 54 to about 30 with every test unchanged, because the
R008 path was memory read (13 levels) + count compare (9) + 32-bit shifter (18) + pin window (10) + pin mux (4).
**Did:** Read the R008 longest path from `yosys ltp -noff` (it starts at the memory read register and ends at
`pins_oe`). `explore/pio/src/pio_engine.v`: registered fetch (`instr <= imem[pc_next]`, `pc <= pc_next`, with
pc_next = 0 when stopped, pc while delaying or stalled, the target on a taken JMP, else pc + 1); OUT count field is
`[4:0]` with 0 = 32. `test/pioasm.py`: encoder and model follow the new field. New test `test_out_to_counters`
(OUT X/Y with 16 and 32 bits set loop counts from host data; nothing covered OUT into X/Y before). README updated.
**Measured:** logic depth 54 -> 37; local cells 7022 -> 6555, flip-flops 1158 -> 1177 (+24-bit instruction register,
-5 pc read flops merged before). explore/pio tests 10/10 -> 11/11, every old test unchanged. Mutation check (L7,
reverted): fetching from the old pc -> 9 tests fail; stall still advancing pc -> 3 fail; count 0 meaning 0 bits ->
`test_out_to_counters` fails (3/3 caught). `src/` tests 3/3.
**Result:** partial: depth fell 17 levels, not the 24 I aimed at. The new longest path (37) runs from SETCFG through a
shifter yosys built by sharing the SET and OUT pin-window rotations (its `share` pass) and ends in the 16-bit X
decrement, a ripple chain in generic gates. Both are artefacts of generic-gate counting as much as of the design:
an adder in the IHP library maps to faster cells and the IHP flow may not share the same way. So the local proxy has
reached its limit; the real question (setup slack at 60 MHz) needs the IHP flow, which only runs on `src/` today.
**Lesson:** candidate C3: local generic-gate depth is good for finding the big path (54 -> 37 came straight from the
ltp report) but not for judging the last 10-20 levels, which depend on cell mapping and on yosys resource sharing;
measure real slack once the design looks right instead of polishing the proxy.
**Inbox:** none open.
**Next:** D1 step 4: SPI master (modes 0-3) from a program against `bench.protocols.spi.SpiSlave`, which needs
reading MISO into the engine: an input shift register with IN from a pin and PUSH to a host RX FIFO. For the review
at R012: decide how D1 gets real timing before Converge (e.g. a gds run on `explore/pio` through a separate
workflow, or a short-lived promotion), since L3 says trust CI, and CI only sees `src/`.

---

## R008 · 2026-12-16 04:20 · WORK · D1 pio (step 2 of 10)
**Hypothesis:** If I add a 32-bit output shift register with OUT (pins, pin directions, X, Y, null; 1-32 bits;
LSB- or MSB-first) and PULL from a 4-deep host TX FIFO (with a status byte on MISO for flow control), then UART TX at
115200 runs from a program alone, matches the reference model clock for clock and is decoded by the bench
`UartSink`, for about +1.5k local cells, because UART TX is "shift + drive + wait" and nothing else.
**Did:** `explore/pio/src/pio_engine.v`: OSR, PULL (stalls on an empty FIFO; the only non-fixed-time instruction),
OUT with its own pin window (OUTCFG) and shift direction (SHIFTCFG). `src/host_spi.v`: command 0x03 WRITE_FIFO
(4 bytes per word), status byte latched at CS fall and shifted out on MISO during the first byte. `src/project.v`:
4 x 32 TX FIFO (drops words while full), registers 2 OUTCFG and 3 SHIFTCFG, status (full, empty, level, running).
`test/pioasm.py`: `pull`, `out`, `write_fifo`, model with FIFO, OSR and OUT window. `test/test.py`: 4 new tests
(status and FIFO full/drop, OUT shift directions, UART TX exact against model + `UartSink` + bit widths, UART TX
with host flow control over 12 bytes). README: host commands, registers, ISA, measurements, a programs table.
**Measured:** explore/pio tests 6/6 -> 10/10. UART TX program: 13 instructions; 4 bytes (0x55, 0x00, 0xFF, 0xA3) match
the model on all 20,940 clocks and every bit run is a multiple of 521 clocks; 12 bytes with host polling arrive in
order. Mutation check (L7, reverted): shift direction ignored -> shift test fails; PULL never stalls -> 3 tests
fail; status full/empty swapped -> 2 fail; FIFO accepts a push while full -> FIFO test fails (4/4 caught). Local
synth: 4600 -> 7022 cells, 930 -> 1158 flip-flops. Logic depth (ltp): 26 -> 54. `src/` tests 3/3.
**Result:** partial. Function worked: the first designed protocol (UART TX) runs from a program alone. Three
first-run failures were all test-side (a nibble trace starting with the pins' initial 0; the UART sink reading the
undriven pin as a start bit before the program set the idle level; the 3-clock idle before the first start bit in a
width check), each fixed in the test, none by loosening the hardware check. Two costs showed up: (1) logic depth
doubled to 54 levels, almost surely the variable 32-bit OUT shifter and its mask feeding the pin window in the same
clock as the instruction read; at D0's ratio (11 levels -> 5.2 ns used) 54 levels could exceed 16.6 ns, which is the
D1 "park" condition if it holds, so the next step measures and fixes it before adding features; (2) the 8-bit delay
makes each 521-clock UART bit 3 instructions (13 for 8N1, 40 % of the 32-word memory), so a wider delay or a per-engine
clock divider is worth testing against program size.
**Lesson:** candidate C2: keep the instruction-read-to-pin path free of wide variable shifters: one OUT with a
1-32-bit barrel shift and a pin window doubled the logic depth (26 -> 54). Shift by a fixed 1 per clock or limit the
pin-bound part to 8 bits.
**Inbox:** none open.
**Next:** D1 step 3: cut the logic depth (find the path with yosys, then e.g. restrict OUT-to-pins to 8 bits, or
register the decoded instruction with a fixed one-clock fetch so timing stays deterministic), aiming at <= 30 levels
with the tests unchanged; then SPI master.

---

## R007 · 2026-12-16 04:30 · WORK · D1 pio (step 1 of 10)
**Hypothesis:** If I build one engine with a 32-instruction register-file program memory loaded through a host SPI
port, and only SET (pins, pin directions, X, Y), JMP (always, X/Y zero, X--/Y--) and a delay field, then programs
alone produce exact edges (a square wave with fixed widths, X+1 loop counts, a 3000-clock wait from nested loops) and
the RTL matches a Python reference model clock for clock, at roughly 1-2k local cells, because these are the
"drive a pin", "wait" and "count and branch" primitives with nothing protocol-specific.
**Did:** `explore/pio/`: `src/project.v` (same top module and ports as `src/`; host SPI on `ui_in[2:0]` and
`uo_out[0]`, engine pins on `uio`), `src/host_spi.v` (synchronised SPI slave; commands WRITE_IMEM and WRITE_REG with
auto-increment), `src/pio_engine.v` (24-bit instructions: opcode, 8-bit delay, 12-bit operand; SET to a
base/count pin window that wraps; reserved opcodes are no-ops), `test/pioasm.py` (encoder, host frames, cycle-exact
reference `Engine`), `test/test.py` (6 tests through the pins only, using `bench.protocols.spi.SpiMaster` as the
host), `test/Makefile`, `README.md` (pins, host commands, ISA, measurements). Choice to note: the host port is a
serial SPI slave so the RP2350's hardware SPI can load programs while 21 pins stay free for protocols; it is
reversible, and the program-load path is not a taste decision at this stage. No change to `src/` or `bench/`.
**Measured:** explore/pio tests 6/6 (idle after reset, exact 10/10-clock square wave over 30+ periods with a reserved
opcode as no-op, X=4 gives exactly 5 pulses and X==0 / Y==0 jumps behave, 3000-clock high time from nested loops,
SET window base 6 count 3 wraps to pins 6, 7, 0, stop freezes pins and a reloaded program runs from PC 0); every
program matches the reference model on every clock. Mutation check (L7, reverted): delay off by one -> 4 tests fail;
window without wrap -> window test fails; restart keeping the PC -> restart test fails; X-- only when taken -> loop
test fails (4/4 caught). Local synth: 4600 cells, 930 flip-flops (D0: 153 / 27); 768 flip-flops are the 32 x 24-bit
program memory. Logic depth (yosys `ltp`): 26 (D0: 11, which has 11.4 ns slack on CI). `src/` tests 3/3.
**Result:** partial. Function worked as hypothesised (the first failures were a test-alignment bug: the capture
started after the engine had already run its first instruction; fixed by starting the capture before the run
frame). Area was 2-3x my guess: scaling D0's ratio (153 local cells -> 0.339 % on CI) puts this one engine near
10 % utilisation, almost all of it program memory in flip-flops plus its 32:1 read mux. That weakens L4 for this
design: with a private flip-flop memory per engine, about 4 engines reach the 40-50 % routing comfort zone.
Logic depth 26 is untested on CI; D0's numbers suggest it fits 16.6 ns, but this is the first thing CI must confirm
if D1 is promoted. Process slip: an inline Python edit opened test.py with an invalid newline argument and truncated
it; the file was rewritten from the version in this session.
**Lesson:** candidate C1: program memory in flip-flops dominates an engine's area (768 of 930 flip-flops, ~10 % of
the 8x4 core per 32 x 24-bit memory), so "area is free" (L4) holds for logic but not for memory; share one program
memory between engines, narrow the instruction word, or test an SRAM macro before multiplying engines.
**Inbox:** none open.
**Next:** D1 step 2: OUT/PULL with an output shift register and a host TX FIFO (WRITE_REG to a FIFO register), then
UART TX at 115200 from a program, checked by `bench.protocols.uart.UartSink`.

---

## R006 · 2026-12-16 04:10 · REVIEW · B0 -> D1 pio
**Hypothesis:** If I mark B0 done, promote the seven candidates, turn the bench's timing constants into clock counts
in FUNDAMENTALS and write D1 with exit criteria that can actually fail at 8x4, then D1 starts with requirements it
can be measured against, because so far the only constraints written down were area (which L4 shows does not bind).
**Did:** Read every journal entry (R000-R005). `LESSONS.md`: C1 -> L6, C2 -> L9, C3 -> L5, C4 + C7 merged into L7
("a check is evidence only once it has been seen to fail"), C5 rewritten as L4 for Yousef's 8x4 budget, C6 -> L8;
L3's build time corrected from 20-40 to 50-80 min. `FUNDAMENTALS.md`: core area, a table of bench timings in 60 MHz
clocks, the 1-to-540,000-clock wait range and what it implies for an instruction set, synchroniser latency, L5 in the
primitives, the load-path note, tile question answered. `DIRECTIONS.md`: B0 done (5 of 6 runs) with outcome; D1 pio
active from R007 with hypothesis, a 5-step plan, measures, exit criteria (continue / revise / park), 10-step budget,
inheritance and a timeline check. Recorded the gds run of e336186. No RTL or benchmark change.
**Measured:** CI for e336186 (gds run 49648329417): 278 cells, 0.339 %, setup slack 11.379 ns, hold 0.151 ns,
precheck 10/10, GL 3/3, all jobs green; the build took 77 min against 50 and 56 min for the two pushes before it with
the same RTL. `src/` tests 3/3 (rerun this step). Bench self-tests 22/22 (R005, unchanged).
**Result:** worked. Judgement on B0: done, its exit criteria met in 5 runs. Judgement on the candidates: all seven
held up; none was contradicted. Three findings that change decisions: (1) the old D1 drop rule ("fewer than 2
engines fit") could never fire at 0.34 % per D0, so it is replaced by timing, ISA-narrowness and held-out criteria;
(2) waits span 1 to about 540,000 clocks while WS2812 needs about 1-clock steps, so a PIO-style 5-bit delay alone is
not enough and a clock divider costs resolution: D1 starts with loops over a counter; (3) the gds build time is
noisy by about 25 min with no RTL change, so only a sustained rise is a signal. With B0 done the rule 5 exception
ends; six held-out models remain, so STATUS asks Yousef whether to extend it, and reviews add one model each
meanwhile. Phase check: 15 days of Explore left; D1's budget fits, and a short D2 comparison should follow so the
Converge choice (Yousef's) is between two measured options.
**Lesson:** promoted L4-L9 (see LESSONS); no new candidate.
**Inbox:** none open.
**Next:** R007, first D1 step: one engine in `explore/pio/` with a pin-loaded program memory and set-pins, delay and
jump, tested through the top-level pins with its own `test/` Makefile.

---

## R005 · 2026-12-16 · INBOX + WORK · B0 benchmark
**Hypothesis:** If I write a WS2812 chain model that sees the data pin once per clock and judges every bit by its
high time against datasheet bands (with a forbidden zone between 0 and 1) and every gap against the bit period and
the reset, plus a parametrised partner driver, then bench self-tests grow from 18 to about 22, each broken timing is
caught with its own reason, and B0's "done when" is met, because the 1-Wire "judge pulse widths, never guess" style
carries over to a push-pull line with no clock.
**Did:** `bench/protocols/ws2812.py`: `Ws2812Chain` (chain of `n` LEDs, GRB MSB first, first 24 bits per LED, extra
bits counted as overflow, frames latched after `reset_us` of low, keeps the colours of LEDs a short frame does not
reach) and `Ws2812Driver` (every timing a parameter, selectable byte order). Timing in ns scaled by `mhz` clocks per
microsecond. Four self-tests in `bench/selftest/test_models.py`. Updated `bench/README.md` (held-out table) and
`bench/CHANGELOG.md`. Recorded the gds run of f20d340. No RTL change.
**Measured:** bench self-tests 18/18 -> 22/22 (WS2812 adds about 1 s). `src/` tests 3/3. CI for f20d340 (gds run
49586518889, 50 min): 278 cells, 0.339 %, setup slack 11.379 ns, hold 0.151 ns, precheck 10/10, GL 3/3 (unchanged,
as expected). Negative tests: 600 ns high -> "ambiguous"; 200 ns and 1000 ns high -> "neither a 0 nor a 1"; 2.5 us
period and a 30 us reset -> "neither a bit gap nor a reset"; 250 ns low after a 1 -> "low for only"; 600 ns period
of 300/300 ns -> "bit period"; a 23-bit frame -> "pixel boundary"; RGB order decodes to swapped colours. Mutation
check (reverted, not committed): T0H_MAX 550 -> 500 ns, PERIOD_MAX 1850 -> 1800 ns and reset 50 -> 80 us each make
the hand-waveform test fail with the matching message.
**Result:** worked. Every test passed on the first run, which is exactly the case where a test might not be checking
anything, so the mutation check above was the real verification: the hand waveform sits on every band edge and each
narrowed limit is caught. Two choices to note: limits are the strict datasheet ones (period <= 1.85 us), stricter
than many real LEDs (which tolerate several us between bits); a design that passes works on any WS2812B, and a
design that needs longer gaps will show up here rather than on hardware. The 300 ns minimum low plus the 250 ns
minimum high leave only an all-zero stream able to break the 650 ns period rule, so that case sends black pixels.
Side note: Python on Windows writes CRLF in text mode; files written that way were converted back to LF.
**Lesson:** candidate C7: when a new model's self-tests all pass on the first run, narrow each limit in the model by
a little and check a test fails with the matching message; a passing suite alone does not show the tests reach the
limits. (R005: three mutations, three catches.)
**Inbox:** Yousef's 2026-12-15 answer on tile count (keep 8x4 as a deliberate budget, spend area on flexibility,
watch gds time and routing risk): understood; the question is removed from STATUS, C5 will be rewritten in the R006
review to match, and gds build time (now about 50 min) is tracked in STATUS from this run. Moved to Addressed.
**Next:** R006 is the first REVIEW (6 is a multiple of 6): B0's "done when" is now met (UART, SPI, I2C models, held-out
list with 2 models, ci_metrics), so mark B0 done, reread FUNDAMENTALS, judge C1-C7, and write D1 pio's hypothesis
with its exit criteria checked against the 8x4 budget before starting it.

---

## R004 · 2026-12-15 20:07 · INBOX + WORK · B0 benchmark
**Hypothesis:** If I write a 1-Wire device model that judges every slot by its low-pulse width (with forbidden bands
between write-1, write-0 and reset), plus a parametrised partner master, then bench self-tests grow from 12 to about
18 and the first held-out protocol has a model whose negative tests each fail for the stated reason, because the
open-drain line and the once-per-clock sampling style from I2C carry over.
**Did:** `bench/protocols/onewire.py`: `OneWireSlave` (64-bit ROM with CRC-8, 8-byte scratchpad; Read, Skip, Match
and Search ROM; Write and Read Scratchpad; logical layer is a generator that yields "receive a bit" or "send a bit",
under a slot layer that checks timing), `OneWireMaster` (all timings are parameters; Maxim search over many devices),
`crc8`, `make_rom`. Timing in standard-speed microseconds times `us` clocks per microsecond. Added
`OpenDrainLine.stop()` (R002 debt) and used it in the new tests. Six self-tests in `bench/selftest/test_models.py`.
Updated `bench/README.md`, `bench/CHANGELOG.md`. Recorded the R003 commit's gds run. No RTL change.
**Measured:** bench self-tests 12/12 -> 18/18 (about 11 s of wall time, 1-Wire is 10 s of it). `src/` tests 3/3.
CI gds for e95208e (run 49426665208): 278 cells, 0.339 %, setup slack 11.379 ns, precheck 10/10, GL 3/3 (same as
R003, as expected with no RTL change). Negative tests: write-0 of 30 us -> "ambiguous", 300 us reset -> "neither a
slot nor a reset", slot 100 us after reset -> "presence window", 40 us slots -> "apart", read slot held 20 us ->
"held a read slot", 1 clock of recovery -> "recovery"; a master sampling at 20 us reads FF x 8 instead of the ROM.
Hand waveform: presence starts 30 us after a 480 us reset and lasts 120 us (within 3 clocks); the slave holds a 0
bit 15 us after the master's edge and leaves a 1 alone.
**Result:** worked, after four fixes found by the tests. (1) The recovery check fired on the very first fall because
"last rise" started at cycle 0. (2) A check that the master did not pull during the presence pulse was unsound with
several devices: one device's presence ending while another's still holds the line looks the same. Removed; a master
talking in the presence window is still caught by the 480 us rule on its next slot. (3) With several devices, a
device sending 1 sees another's 0 end one clock later or not depending on task order, so the read-slot limit has one
clock of slack (`t <= hold`), and all devices on one line are assumed to share `hold_us`. (4) Test side: the hand
trace has to skip the tail of its own reset pulse, and the recovery case needs a real 1-clock gap (a gap of 0 merges
two slots into one long pulse, which fails for a different reason).
**Lesson:** candidate C6: on a shared open-drain line a model cannot tell who is pulling, so every check must be
phrased as something visible on the wire (pulse widths, gaps), not as "the master did X". The one check that broke
this rule failed as soon as a second device joined the line.
**Inbox:** the GUARDRAILS rule 5 note (benchmark additions allowed in work runs during B0): understood and applied;
moved to Addressed.
**Next:** B0: model for the second held-out protocol, WS2812 (the design drives pulse widths with no clock; the model
decodes 24-bit GRB words by high-time bands and detects the reset gap). After that B0 is done (run 6 of 6 budget at
most) and R006 is the first review.

---

## R003 · 2026-12-15 04:10 · WORK · B0 benchmark
**Hypothesis:** If I write `loop/ci_metrics.py` to download a finished gds run's `tt_submission`, `precheck_reports`
and `gatelevel_test_results` artifacts and parse them, then every later run can record real cells, utilisation,
slack, precheck and GL results in one command, and D0 gets its first CI row, because all of those numbers are already
in `tt_submission/stats/metrics.csv` and two JUnit files.
**Did:** `loop/ci_metrics.py` (stdlib only, uses `gh`): newest completed gds run on main by default, or a run id, or
`--from-dir` for artifacts already downloaded. Prints job conclusions, P&R cells (without fill), synth cells,
flip-flops, utilisation, worst setup and hold slack over all corners, DRC/LVS/antenna counts, precheck and GL test
pass counts with failed names, and the `record.py` arguments. Exits 1 on a failed precheck, failed GL test or any
timing violation. Falls back to the job conclusion when an artifact is missing. Recorded D0's CI row. No RTL change.
**Measured:** D0 at db242d7 (gds run 49382661749): 278 cells after P&R (209 after synthesis; P&R adds 63 timing
repair buffers, 46 of them hold buffers, plus clock buffers), 27 flip-flops, 4095 um^2 of standard cells in a
1.208e6 um^2 core = 0.339 % utilisation, setup slack 11.379 ns at the 16.6 ns clock (worst corner, slow 1.08 V
125 C), hold slack 0.151 ns, 0 DRC / LVS / antenna errors, precheck 10/10, GL test 3/3. Negative check: a copy of the
artifacts with one precheck `<failure>` injected and the GL folder removed reports "precheck fail (9/10) failed: Pin
check", "GL test None", and exits 1. `src/` tests 3/3 (rerun). CI before this run: R002 test, docs, gds all green.
**Result:** worked. B0 "done when" now has every item except the held-out list and its 2 models.
**Lesson:** candidate C5: area is far from the constraint at 8x4 tiles: D0 fills 0.34 % of the core, so roughly
100x D0's cell area fits before utilisation reaches the 40-60 % that routing tolerates. Exit criteria phrased as
"fits N engines" will hardly ever bite; timing at 60 MHz and flexibility should decide between directions, and the
review should check whether a smaller tile count would be the better trade (Yousef's call).
**Inbox:** none open.
**Next:** B0: write the held-out protocol list in `bench/README.md` (protocols the designs are not built for, e.g.
1-Wire, WS2812/NeoPixel, Manchester, DMX512 or a CAN-like bit-stuffed frame) and a self-tested model for the first
of them. Small debts still open: `OpenDrainLine.stop()`, a test for `design_puller`.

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
