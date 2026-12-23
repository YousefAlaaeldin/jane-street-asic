# How the chip was verified

The [datasheet](info.md) has the summary table. This page says what each kind of check covers, what it found, and what
is not covered. Step ids such as R059 point into the [journal](../loop/JOURNAL.md), where each result was written down
on the day.

## Three rules

1. **A test is never weakened to make something pass.** It may only be replaced by a stronger one.
2. **A check counts only after it has been seen to fail.** Every protocol model has tests with a deliberately wrong
   sender or receiver, and new checks are run once against planted faults.
3. **A held-out protocol counts only if the hardware did not change for it.** The instruction set was frozen before
   those protocols were attempted. The program memory then grew once from 32 to 64 words (R098); every program
   written before that was run again, unchanged, and passed, and that commit is the freeze everything since is held to.

The third rule can be checked with one command, which prints nothing while it holds:

```
git diff c09d6df:explore/pio/src HEAD:src -- '*.v'
```

## The parts

**A model of each partner.** Each protocol has a model of the device at the other end of the wire
([bench/](../bench/README.md)), written from the standard or a vendor's datasheet; the sources are listed in
[bench/CHANGELOG.md](../bench/CHANGELOG.md). A model touches the chip only through its pins, and complains about
timing as well as data: a 1-Wire pulse between a slot and a reset, a chip select that glitches at start-up, a pin driven
high on an open-drain bus. The models have 99 tests of their own.

**A model of the engine.** `Engine` in [test/pioasm.py](../test/pioasm.py) gives the pins after every clock. Programs
are tried on it first; most tests then require the RTL to match it on every clock, and some compare the words or bytes
that come back.

## What each kind of check adds

| Kind | Question it answers | Where |
|---|---|---|
| Directed | Does this program speak this protocol, at the edges of its timing as well as in the middle? | `test/test.py` |
| Random programs | Does the RTL equal the model for programs nobody would write? 2000 random 64-word programs, no mismatch; 40 in every run (R100) | `test_random_programs_differential` |
| Random host traffic | Does the host port survive full and empty FIFOs, frames cut mid-word, restarts? 3000 frames, no mismatch; 300 in every run (R101) | `test_random_host_frames` |
| Raw words | Do operand bits the datasheet calls ignored really do nothing? 20 random programs with those bits set at random (R185) | `test_random_ignored_bits` |
| Mutation sweep | Which small faults would the tests above miss? 326 of 361 caught, the rest explained (R190) | `tools/mutate.py` |
| Host-port timing | Does the port work at the shortest times the datasheet gives? (R185) | `test_host_port_shortest_timing` |
| Race sweep | A word pushed while the host reads an empty FIFO comes out exactly once, whichever clock it lands on (R101) | `test_read_empty_push_race` |
| Formal | Is it true for every input sequence, not only the ones tried? | [formal/](../formal/) |
| Gate level | Does the placed and routed netlist still behave like the RTL? 14 of 14 (R099) | `GL_TESTS` in `test/Makefile` |

A random test can pass by doing nothing: many random programs stop at once on an empty FIFO. So the random tests also
fail if the run did not cover every opcode, every jump taken and not taken, every way to stall, and the upper half of
the memory.

The formal proofs run with the suite and take a few seconds. They are proven by induction, so they hold for any length
of run:

- the FIFOs never overflow or underflow, and the status byte tells the truth about them (R115);
- every word leaves its FIFO unchanged and in order (R116);
- a stalled instruction changes nothing but its side-set pins, a stopped engine keeps its registers and pins, and
  `PULL` and `PUSH` touch a FIFO only when they may (R117).

The random tests and the proofs were tried against 17 faults planted in copies of the design. Sixteen were caught, and
the seventeenth turned out to behave exactly like the original.

Those faults were chosen by hand. `tools/mutate.py` chooses without judgement (R190): it makes every one-token change its
operators allow in the three source files (a comparison, an AND or OR, an inversion, a shift direction, a step, the arms of a
choice, a constant), one at a time, and runs the general tests on each. Of 361 faulty designs that compile, **326 are caught**.
The other 35 were read one by one, and none can be seen from the pins of a chip that is reset with the host port idle:

| Changes not caught | Why nothing changes |
|---|---|
| 24 reset values | the register is cleared or overwritten before it is used; or the value means the same (a divider of 1 is a divider of 0) |
| 4 in the host port | a value that every frame's first byte sets again; a byte counter that counts 0, 3, 2 in place of 0, 1, 2 |
| 7 in the engine | shifts by 32 and a window of 8 give the same result by the general formula; bits that a mask removes; a restart condition stated twice |

That is an argument, not a proof. The first sweep caught 318: eight more showed that no test looked at the reset values of
registers 1-8, at the program memory after a reset, or at MISO between frames. Two tests were added for them.

## A self-test for the finished chip

Everything above needs a simulator that sees the pins on every clock. A chip on a board can only be asked through its host port, so
`tools/selftest.py` does that (R199-R201): a program that relies on the registers' reset values, the status byte while the FIFOs fill
and empty, then 15 programs, 12 of them random, whose answers were worked out on the engine model. A pin the engine drives reads its own level back, so nothing
has to be connected. It takes 23.6 ms at 60 MHz with the fastest host.

Its answers may not depend on the host's speed, on the level of a pin nobody drives, or on what a register held before. The random programs
were chosen for that: each gave the same answers in 60 runs of the model with all three random. In simulation the design passes at two host
speeds with random levels on undriven pins, and every pin stuck at 0, stuck at 1 or following its neighbour is reported.

How much of the chip does it check? Run alone on the faulty designs of the sweep above, it catches **311 of the 326** that can be caught.
The 15 it misses:

| Faults missed | Why |
|---|---|
| 6: X, Y, OSR, ISR, pin values and directions after a reset | the self-test sets them before it uses them |
| 2: a pin driven that should not be | the host cannot see a direction; an undriven pin may have any level |
| 1: the seven unused outputs | not connected to anything the host reads |
| 2 in the host port: MISO before a frame starts, a memory write during reset | outside any frame |
| 2: a pin count written as 0, the OSR after `out` of 32 bits | no program in it does that |
| 2: a program that starts late, by a clock or by what was left of the last one's delay | the host cannot tell to the clock when a program began |

How long a delay lasts shows in no answer, so the last part makes up 32768 clocks once from each bit of the delay and once from each bit of the
divider, and counts how often the host can poll meanwhile: every way must take about as many polls (R201). Each of these 23 bits
stuck at 0 is reported (the lowest divider bit makes no difference: 0 and 1 mean the same). This needs a host whose polls are evenly
spaced, not a clock, so it does not show how fast the chip's clock is, nor that a chip that passes at 60 MHz has margin there. And it has only ever run in simulation.

## What the checks found

Neither the random tests nor the proofs found a fault in the hardware; the proofs did correct one sentence of its
documentation (R117). The faults were in programs, and nearly all in programs that already passed a test:

| Found | By | Step |
|---|---|---|
| Programs that read an input with no time to spare: a partner one clock slower broke JTAG | making the partner answer late | R053, R057 |
| A one-clock low on an idle-high line at start-up, in UART transmit and on SPI's chip select | watching the pins from reset, before the partner listens | R059 |
| A CAN receiver that never recovered from a late host, and pulled the bus outside its slot | a host that is late on purpose | R105-R107 |
| An HDLC receiver that lost frames after an idle line | sweeping the sender's rate with the least idle the standard allows | R142 |
| A CEC initiator that started too early when its clock ran 1 % fast | running the two ends on different clocks | R160 |
| Two places where the engine's *model* read a word or register differently from the RTL (odd pin-count codes, ignored operand bits); the encoder never makes either, so no test had met them | reading the model against the RTL, then testing raw codes | R179, R185 |
| An open-drain check in the bench that could not fire in the case it was written for | reading the check, then testing that case | R078 |

These led to habits now applied to every program: check from reset, with a late partner, with a late host, and with the
clocks 1 % apart.

## What is not covered

- **No silicon and no FPGA.** Everything here is simulation, proof, and the flow's own timing analysis and precheck. The self-test above
  is ready for the first chip.
- **The gate-level run is a subset**: 14 tests, one per kind of program, without wire delays. Timing at 60 MHz rests on
  the flow's static analysis (3.63 ns of setup slack). It has no program with a two-way parallel bus yet.
- **Models and programs come from the same author.** The models are separate code written from the standards, but a
  standard misread the same way twice would pass. None has been checked against a real device.
- **Metastability** is handled by a two-flip-flop synchroniser on every input, which simulation cannot exercise.
- **Tests are short in real time**, mostly well under a second of chip time, and HDMI CEC's hardware tests run in
  scaled time (4 clocks per 10 us tick instead of 600).

## Run it

`cd test && make` runs everything one test after another; look at the summary, since `make` itself does not fail. `bash loop/ptest.sh test 14` runs the same tests 14 at a
time, and counts a test with no result as a failure.
