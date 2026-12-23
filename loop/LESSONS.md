# Lessons

Short principles that would change a decision on another design, not just this one. Each has evidence (run ids) and a
confidence. Reviews promote candidates, merge duplicates and delete lessons the evidence no longer supports.

Format: **L<n>. Principle.** Why it matters. *Evidence: R0xx, R0yy. Confidence: low / medium / high.*

## Design

**L1. Synchronise every input from outside the chip before using it.** An unsynchronised pin can be seen at two
different values by two flops in the same cycle. *Evidence: R000 (design rule, not yet observed). Confidence: high.*

**L2. Test only through the top-level pins.** Then the same tests run on the RTL and on the gate-level netlist after
place and route, which is where reset and timing bugs show up. *Evidence: R000. Confidence: high.*

**L4. At 8x4 tiles small logic is cheap, but an engine with memories is not: price it before multiplying it.** D0
fills 0.34 % of a 1.208e6 um^2 core, and Yousef keeps 8x4 on purpose (2026-12-15). One D1 engine with host port, a
32 x 24 program memory and two 4 x 32 FIFOs is about 48x (MUX-aware count) to 60x (cmos2) D0, an estimated 16-20 % of
the core, so about 2 fit before the 40-60 % routing band. Real builds (R045, R046) confirm the scale: D1 whole is 10995
cells, 16.0 % of the core, D2 8835, 13.1 %, both meeting 60 MHz; by D1's engine share of its local count (80 %),
three D1 engines with one host port would be about 42 %. Most of a register memory's cost is its read multiplexer,
so sharing one memory between engines saves little (7-11 % of a second engine). Judge directions on flexibility per
cell, timing at 60 MHz and gds build time. *Evidence: R003 (D0), R007, R010, R017 (local counts), R045, R046 (real
builds of D1 and D2). Confidence: medium-high. R012 and R018 rewrote this lesson: first "area is
free", then "flip-flops dominate"; R017's MUX-aware counts corrected the second.*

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
each limit in the model a little and check a test fails with the matching message. A random test needs two more
things: a coverage gate (programs that stall at once on PULL or WAIT pass trivially), and, for each planted fault
it misses, a look at why: a fault hidden by a guard elsewhere may still show in a timing window the random test's
settled timing never reaches, which a clock-by-clock sweep across that window does. The same holds for a program
path that runs once per frame (a hunt after idle): sweep its margin with the least input the standard allows, since
generous bench defaults (two opening flags) give it a second chance and hide its error. And a bench that runs both
ends on one clock hides a minimum time programmed at exactly its limit: run each program once with the partner's
clock 1 % off either way (R160: CEC's wait of exactly 5 bit periods failed at 1 % fast). Faults chosen by hand miss what every
test sets up the same way: a mechanical sweep of 361 one-token faults found 8 gaps (registers always written, never read from
reset) that 17 chosen ones had not (R190). A test's own host stays inside the range its author needed, and its chip always answers: try each
documented limit at its edge (R194: 16 clocks per word written, 13 true) and each promise on a dead partner (R196: "every wait is bounded"
was not). *Evidence: R001 (CPHA), R002
(stretch 6 -> 20), R005 (3 limit mutations, 3 catches), R100 (random programs: gate and 3 mutants), R101 (random
host frames: 2 of 4 mutants caught, 1 equivalent, 1 behind a guard, caught by a race sweep), R140-R141 (HDLC's
re-timing delay 1 instead of 10 passed at the exact rate; the rate sweep rejected it), R142 (the hunt's delay 13
lost frames after idle with one opening flag at 6 % slow; the bench's two flags hid it), R160. Confidence: high.*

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

**L10. Wide variable shifters set the logic depth, whether or not they are merged.** OUT's 1-32-bit shift plus a pin
window doubled depth (26 -> 54, R008); later yosys's `share` pass merged the IN and OUT shifters (and two mask
shifters) into one deep path, so rewriting the expressions did not help (R010: 53 and 54 against 46). Keep pin-bound
paths free of wide variable shifters, or shift a fixed amount per instruction. *Evidence: R008, R009, R010.
Confidence: medium.*

**L11. A local generic-gate depth finds the big path and ranks designs, but its nanosecond figure is good to about
+-1.5 ns.** The ltp report led straight to the registered-fetch fix (54 -> 37, R009). Against real IHP builds
(11 / 46 / 66 levels -> 5.2 / 12.2 / 13.8 ns for D0 / D1 / D2) a fit is about 3.8 ns + 0.16 ns per level with residuals
up to 1 ns; extrapolating per level from one small design predicted 22 ns for D1 and 31 ns for D2 (2x too slow), and
the two-point fit missed D1 by 1.5 ns. Use depth to compare and to find paths; for a go/no-go with less than about
3 ns of predicted margin, build it (`gds_explore`). Placed-and-routed cells were 1.20x (D1) and 1.24x (D2) the local
cmos2 count. *Evidence: R009, R010, R045, R046. Confidence: medium (three designs).*

## Design (continued)

**L12. Write down "move a control pin in the same instruction" (side-set) before encoding an instruction set.** SPI
was impossible with SET + OUT alone: SCK could not move without disturbing MOSI or CS. Adding side-set later
re-encoded every instruction. *Evidence: R010, R011 (with side-set the SPI mode is just 4 side-set bits).
Confidence: high.*

## Verification (continued)

**L13. Undriven pins read 0 in simulation, and 0 is an active level (CS, a start bit, START).** Every protocol test
must wait for the program to drive the idle level before the bench model listens; the board needs pull-ups or a
defined reset level for the same reason. *Evidence: R008 (UART), R011 (SPI). Confidence: high.*

**L14. When an instruction can stall, decide where its side effects go before writing the pipeline.** Side-set only
at completion deadlocked I2C ("release SCL, wait for SCL high"); applying side-set while stalled and keeping stall out
of the pin-update logic fixed the semantics and removed 3 levels of depth. *Evidence: R013. Confidence: medium.*

**L15. An opt-in clock divider makes slow protocols short and readable without costing fast ones.** With 1 us ticks
1-Wire needed no nested loops (21 instructions, delays in microseconds) and UART TX shrank from 13 to 9, while WS2812
runs at full speed with 1-clock resolution. It pays most when set to the protocol's own time unit: at CLKDIV = 527
the NEC unit (562.5 us) is 64 ticks, every NEC wait became one delay and the counters were freed for data (22
instructions, against D2's 32 without a divider). *Evidence: R014, R016, R032, R033. Confidence: medium-high.*

**L16. Generic cmos2 gate counts overstate multiplexers 2-3x against flip-flops.** A 32 x 24 read port is 2361 cmos2
cells but 833 with MUX cells; memory-heavy designs look larger than they are. Compare such designs with a MUX-aware
gate set (`explore/pio/area_sweep.sh`). *Evidence: R017. Confidence: medium.*

**L17. A delay field and side-set on every instruction roughly halve protocol programs against a plain
one-action-per-instruction core.** Same bench, same program memory: SPI 11 vs 20 instructions (and 3 vs 5 clocks
minimum half period), WS2812 9 vs 22, UART 13 vs 14 (9 with a divider); the plain core is about 22 % smaller.
Program size is flexibility here, since a program that does not fit is a protocol the chip cannot speak. The gap is
a transmit-side effect: receiving moves few pins, so it narrows (UART RX 10 vs 12, and 3 of D2's 12 only
right-justify its 16-bit register). Exception (R041): a transmitter whose pin level is a function of the data bit
(Manchester: not-bit, then bit) is shorter on D2 (22 vs 29), because D2 can set a pin from the carry or its inverse
without branching; D1's best program with one byte per word is 29 (R040). With host-encoded half bits D1 needs 8
(R043), so the exception holds only under one host/chip split (L22).
*Evidence: R011, R015, R020, R021, R023, R027, R028, R040, R041. Confidence: medium (two architectures, six protocols;
one counterexample).*

**L18. With a fixed program memory, a general ALU adds flexibility only if the protocol leaves room for it.** D2's
1-Wire master used 28 of 32 instructions, so on-chip CRC-8 (about 9 more) did not fit; its ALU's advantage stayed
theoretical. Measure instructions left over next to instructions used when comparing instruction sets. D2 then
filled all 32 instructions twice (NEC IR, PS/2 host; D1 22 and 26), so its memory, not its ISA, is its ceiling.
Count a program's size on paper before writing it; when it overflows, the fixes that work are structural (one counter
over a two-register shift, shared wait loops, reusing a code path with a counter at 0), not instruction-level.
Two later programs show both halves: CAN transmit (R068, paper estimate over 32) and MDIO (R074, sketched at
32-34) each came out at exactly 32 of 32 after those fixes (a bus read back instead of a register; one shared
loop over a two-register shift with a phase counter at its exit). So D2's paper counts run 1-2 words high, but an
exact fit leaves no room for the fixes that come later (a release, a timeout, a CRC): four D2 programs are now at
32 of 32 (NEC, PS/2, CAN, MDIO), D1's largest is 30.
*Evidence: R025, R033, R035 (with L17's program sizes), R068, R074. Confidence: medium-high.*

**L19. A device that follows someone else's clock through a synchroniser samples late, and its speed limit is the
reply path.** D1's SPI slave samples MOSI 2-3 clocks after each edge, so a mode 0 program even works against a mode
1 master (tolerance in one direction, so a mode-mismatch negative must use a pairing that can fail); and it receives
at a half period of 5 clocks but answers on MISO only from 7. Budget such slaves by "edge seen -> reply pin moved",
and choose negatives that are seen to fail (L7). *Evidence: R029. Confidence: low (one design, one protocol; the
reason is general).*

**L20. At one instruction per clock, a line the program has just released reads its old level for the input
synchroniser's depth; after a release, wait a fixed number of clocks, not for a level.** D2's PS/2 host received
every frame one bit early (the first WAIT for a falling edge passed on the stale low), and waiting for CLK high
instead missed a device that answers within 1 clock. A slow-ticking design (D1 at 60 clocks per instruction) hides
both, so test programs at the design's fastest instruction rate. *Evidence: R035 (two failures, one fix).
Confidence: medium (one protocol; the cause is the synchroniser, which every design has, L1).*

## Process (continued)

**L21. Run every new program on the reference model before the first RTL simulation, and wrap every simulation in a
wall-clock timeout** (`timeout 1500 bash loop/test.sh ...`). An idle-terminated bench model (a sink that decodes until
the line idles) waits forever on a program that never idles; the model shows such a bug in a second.
Share the host-side encoding and decoding between the model check and the RTL test: a model check that re-implements
the host driver does not cover the RTL test's driver. *Evidence: R040 (a transmitter that sent zeros forever; the RTL
run was stopped after 10 minutes), R041, R047, R050 (checked on the model first, the RTL passed at once), R049 (the RTL
test's own driver awaited one RX word per bit, which the model's separate driver could not show), R051 (shared
encoding, passed at once), R074 (model first, passed at once), R077 (model skipped: the first RTL run failed 2 of 3
on a missing last rise that the model then showed at once). Confidence: medium-high.*

**L22. Fix the host/engine split before comparing programs or ISAs: who encodes, who computes parity or CRC, and
which decisions wait for the host move program size more than the ISA does.** Manchester transmit on D1 is 29
instructions when the chip encodes and 8 when the host sends half bits (R040, R043), against D2's 22; PS/2 and 1-Wire
fit because parity and CRC stay on the host (R016, R034); D1's SWD host fits in 29 of 32 because only the
time-critical decision (a read answered OK must be clocked in at once) is the engine's, while a write's data is sent
by the host after it has read the ACK, so nothing queued must be discarded after WAIT or FAULT (R047). The ISO 7816 reader's SEND is 10 words because the host keeps the data and
repeats a refused character while the chip only reports taken or refused; the cost is one host answer within 3 etu
(R152). Compare D1 and D2 under the same split, and record the split with every program size. *Evidence: R016, R034,
R040, R041, R043, R047, R152. Confidence: medium.*

**L23. A red gds on `main` is not always the design: classify the failed log before touching `src/`**
(`python loop/ci_failure.py <run-id>`). All four gds failures so far were infrastructure (two IHP PDK download
timeouts, two GitHub Pages deploy timeouts), and the fix each time was a rebuild of an unchanged `src/`.
*Evidence: R022, R026, R044. Confidence: medium.* R149: a fifth red gds of the same shape (2 minutes into Build
GDS, `src/` unchanged) went green on an unchanged rebuild; its log could not be read (`gh` logged out), so the cause
is inferred from the shape, and the session spent about 70 minutes waiting for the rebuild under rule 3.

**L24. A bench model that answers with zero output delay hides sample points at the synchroniser minimum: run every
read of a device-driven pin with the device 1 clock late, and quote the fastest rate with its margin.** D1's JTAG
program read TDO exactly 3 clocks after TCK fell and passed; a target 1 clock slower broke every scan (R053). With
the targets' `out_delay` (R057) the margins are measured, not argued: every D1 program that samples on the
instruction raising the clock has h - 3 clocks (SWD and its bit engine 0 at 6 clocks per cycle, so their quoted
fastest rates had none), while D2's bit engines, which read later in the cycle, keep 2 (SWD) and 5 (JTAG) at their
fastest (R058). Each test keeps its failing limit, so the margin cannot shrink unnoticed.
*Evidence: R053, R057, R058. Confidence: medium-high (two designs, four programs; the reason is the synchroniser, L1).*

**L25. Set an output pin's value before enabling its driver, and check every program from reset with no host data.**
The other order drives the pin at its reset value (0) for an instruction: a 1-clock low on an idle-high line, which a
UART or DMX receiver takes as a start bit and an SPI slave as a chip select. Found first by `DmxMonitor` (R055), then
by a from-reset check of every program (R059) in UART TX on both designs (D1's divider version low for a whole
130-clock tick), the SPI master's CS on both, and D2's SCK rising inside that CS pulse in modes 2-3; all passed their
tests, because each harness waits for the idle level before its model listens (L13), so the harness hid the bug.
A harness that waits for a start condition must also check what the pins did before it. From reset is not enough either: 11 of
D1's 28 programs drive a pin counting on the value 0 a reset left, and after a UART the I2C program drove its open-drain bus
high (R189, R191). Check what a program takes from its start over all its paths, and restore that when switching.
*Evidence: R055, R059 (5 programs, both designs; fixed by reordering, no size change), R075 (the 4 B4 programs,
written with the rule, pass; each case seen to fail under a mutation), R122 and R137 (receivers checked from reset: SENT,
Modbus RTU at 19200 baud: `uio_oe` 0 on every clock). Confidence: high.*

**L26. The host port, not the engine, bounds every sustained stream, transmit or receive: one 32-bit word per 256
clocks at best, so a stream needs (bit times per word) x (clocks per bit) >= 256; pack words densely and batch them.** Measured on the
pins of both designs (one shared port RTL): words in one WRITE_FIFO frame arrive exactly 256 clocks apart (32 bits at
the port's limit of clk/8). With the bench's host model, one word per frame costs 332 clocks and a status poll per
word 408; those two include the bench host's 12-clock gap between frames, so they are host numbers, not chip
numbers. A stream with no flow control also needs a head start: the first streamed word lands about 320 clocks
after its frame begins. A stream with no idle state shows it on the wire: I2S runs gap-free down to 10 clocks per
bit clock on D1 (one 32-bit word per stereo frame) and 22 on D2 (two 16-bit PULLs per frame), so the width of the
host-to-engine word sets a stream's rate as much as the port does. Receiving is the same (R095): a CAN receiver
that stores every wire bit fills D2's RX FIFO from 20 clocks per bit (one 16-bit word per 16 bits against a read of
about 400 clocks with the bench host), where D1's 32-bit words keep up on the same frames. *Evidence: R043
(arithmetic), R063 (measured), R077, R079 (I2S on both designs, measured over 40 frames), R095 (receive), R137 (Modbus RTU's longest frame, 256 bytes: one word per 6875 clocks, whole). Confidence:
high for the 256; the other numbers depend on the host.*

**L27. Keep out of storage any state the line already shows; when counters run out, a copy of the code can hold a
bit of state.** CAN bit stuffing fit both 32-word designs only by not storing the last bit: D1 keeps it in the program
counter (two copies of the bit code, so Y alone counts the run), D2 reads it back from the bus before driving the next
bit (RX still shows it), and D1's listen-only receiver keeps it in the program counter too. Read back what the pin
carries (a last level, a release) at the cost of the synchroniser's latency, and spend words, not counters, on a
binary state. *Evidence: R067, R068, R071. Confidence: medium-high.*

**L28. A harness takes "done" from the program's own result word, never from the TX FIFO emptying, and drains the RX
FIFO while it waits.** "TX FIFO empty" comes when the last word is pulled, which can be dozens of bits before the
transfer ends; and a program that pushes a word per transfer stalls at PUSH once the 4-deep RX FIFO is full, so a
harness that reads only at the end hangs (the first CAN session hung for 14 minutes). *Evidence: R067 (the hang),
R068 and R071 (written this way from the start, no hang). Confidence: medium.*

**L29. A program fed by the host mid-transfer needs a recovery for every way the transfer can break, checked on
the wire, and the recovery must clear every piece of state it relies on.** D1's full CAN receiver waits at PULL for
chunk lengths: a host 3400 clocks late (budget 3840) put engine and host out of step, so every later frame was lost
and most ACK pulses hit the bus outside their slots (R105); the from-reset check (L25) could not show it, because
with no host it waits safely. The cure had two halves: a START that resynchronises by itself (7 recessive bits) and
a host that stops and restarts instead of writing late (R106); but a restart clears only D1's PC and delay counter,
not the FIFOs, so after a stuff error the stale chunk lengths stayed, and the program itself had to report the error
and drain to a known end marker (R107). Give each host-fed program a late-host test and an injected-error test, log
every drive of a shared line against where it is allowed, and read what a restart actually resets before relying
on it. *Evidence: R105, R106, R107 (one program, three failure modes, each seen to fail). Confidence: medium.*

**L30. Prove a property on the smallest block that owns it, with its inputs free; reach past a serial port only by
induction.** D1's FIFO-order proof through the top level (R116) could not be checked from reset in any useful depth:
a host-port frame is about 85 clocks, 60 steps took 49 s without reaching a FIFO push and 100 steps exhausted the
solver's memory, so its non-vacuity rested on simulation. The same tool on `pio_engine` alone with every input free
(R117) proved a stronger statement (any input sequence, not only what the host port can send) at the same speed, and
every false assertion and planted fault gave a real counterexample within 3 clocks. Put a property at the top only
when it is about the port itself. *Evidence: R116, R117 (same tool and design, opposite reachability).
Confidence: medium.*

**L31. A model that is the specification must be fed every bit pattern the hardware can hold, not only what the encoder
writes.** D1's encoder refuses odd pin counts and never sets unused operand bits, so 2000 random programs built with it
could not show that the model read a count of 0 as no pins (RTL: 8) or took OUT's and IN's ignored bits [9:8] as part of
the destination. Both were found by reading, by someone who took the documents literally. Give the random test a
layer below the encoder: raw words, raw registers. *Evidence: R179, R185 (two cases, one design). Confidence: medium.*

**L32. To find what a document leaves out, take the source away from the reader and give them a job.** R179's cold reader
had the RTL beside the datasheet and reported unclear wording; R185's had the datasheet alone and had to write a driver
and encode words by hand: that showed no operand encodings, no way to empty a FIFO and a read that can lose a word.
R197's had to write a host, which then ran on the RTL and passed: the job's result is the measure, its list of guesses the repair list. Any
example in a text must be replayed by a test: one written by hand was wrong twice. *Evidence: R179, R185, R197. Confidence:
medium-high.*

**L33. With one pin-branch source, two lines can be watched only if one frames the other.** D1 branches on one pin and otherwise only
blocks. Wiegand signals by *which* of two lines moves, and either may move first: out of reach on the chip. An I2C target must see SDA
move while SCL is high, which looks the same, but SDA matters only around SCL's edges: branching on SCL, sampling SDA at both of its
edges and a timeout for STOP does it in 24 words. Before choosing a branch mechanism, or giving a protocol up, ask when the second line
matters. *Evidence: R127-R128 (paper and model, no), R193-R194 (RTL, yes). Confidence: medium.*

## Candidates (from work runs, to be judged in the next review)

- **C48 (R199). When a test must not depend on something, make that thing random and keep what stays the same.** The self-test's
  programs were chosen by running each 60 times with random host stalls, floating pins and start values, not by rules for the
  generator; all 12 then passed on the RTL at once. *Evidence: R199 (one case). Confidence: low.*
- **C25 (R078). A check inside a short-circuiting expression runs only when it cannot matter.** The bench's
  open-drain line returned "low" as soon as a device pulled, without asking the design's puller, so the
  open-drain check (a raise inside that puller) never ran in the one case it was for: the design driving high
  against a device pulling low. Evaluate every party's check unconditionally, then combine; and give each check a
  self-test of the exact case it exists for, not only the easy one. *Evidence: R078 (one case). Confidence: low.*
- **C26 (R088). A timed search for an edge must watch the whole bit, or a drifting phase settles where it sees no
  edge.** D1's CAN receiver first polled from tick 6 to 53 of each 60-tick recessive bit; against a slow sender the
  sample phase drifted over a long idle until edges fell in the unwatched end of the bit, and from then on it never
  resynchronised (lost at +2 % on 7 frames back to back, while each frame alone passed). One continuous poll, storing
  a 1 on each timeout and polling on, cured it (+-4.5 %). Test resync with long idle gaps and many frames, not one
  frame. *Evidence: R088 (one case, found on the model). Confidence: low.*
- **C29 (R111). A round trip through one shared table cannot catch an error in that table.** D1's text assembler and
  disassembler both read the same name tables, so disassemble -> assemble stays exact even with `!x` and `x--`
  swapped (planted in R111); only the hand-written CAN receiver text, compared with the Python builder's words,
  caught it. Pair every round-trip test with one source written independently of the code under test. *Evidence:
  R111 (one case, a planted fault). Confidence: low.*
- **C34 (R121). A bench sender that sets its first level at once and later ones on clock edges makes its first
  interval a clock short for one kind of sampler.** SENT's sensor set the line low immediately and then waited on
  falling edges, so started just after a rising edge its first low pulse and its sync interval were each one clock
  short for a design sampling on rising edges; D1's RTL then differed from the cycle-exact model by one count in
  some words. Start every timed sender on the edge it uses for the rest (R126: `SentSensor.send(align=True)`, with a
  self-test that measures both cases on a rising-edge sampler; the harness fails without it). Near L24 (bench timing
  hiding sample points) but a different cause. *Evidence: R121 (one case), R126 (measured: 19 and 223 clocks for 20
  and 224). Confidence: low.*
- **C37 (R139). When a receiver is one counter short, push what the counters already hold and let the host expand
  it.** D1's HDLC receiver needed three counters (bit window, run of 1s, bits per octet) and has two; pushing the run
  length the destuffer counts anyway (one word per 0 bit) removed the packing counter, at the cost of host words.
  *Evidence: R139 (paper), R140 (39 words, RTL = model), R142 (the host keeps up at 640 clocks per bit). One
  program, so one case. Confidence: low.*
- **C36 (R134). In a receiver that looks for the next start after each character, put the bit loop's delay before
  the sample.** D1's Modbus receiver first had it after: the last sample's delay hid the next start bit, which was
  then seen 5 ticks late, and the error grew by about 2 ticks per back-to-back character until bytes shifted.
  The same handover sets the fast-sender margin: R134's program decoded senders from 2 % fast only, because a fast
  sender's next start came before the first silence poll; sampling 3 ticks earlier gave 4 % (R135 model, R136 RTL).
  *Evidence: R134-R136 (one program, so one case; found and measured on the model). Confidence: low.*
- **C39 (R145, R151-R153; C40 merged in R156). On a single engine that must keep a pin moving, forbid every
  instruction that can stall, prove it statically, and list the ones left.** WAIT, PULL on empty and PUSH on full hold
  the side-set pins, so they stop the moving pin (the smart card's CLK): find edges by polling and keep the FIFO ahead
  from the host. A 2-colouring of the control-flow graph (every edge flips the side bit, no delays, no WAIT) covers
  every path, where a simulation covers only the paths it takes; it cannot cover PULL and PUSH, so measure the host
  latency those allow (3 etu, 17856 clocks). *Evidence: R145 (paper), R151-R153 (RTL, no violations). One program, so
  one case. Confidence: low.*
- (R198: C47 (R194) merged into L7 with R196; C46 (R193) and C35 (R127) became L33: two cases, opposite outcomes. The others unchanged.)
- (R192: C44 (R189, R191) merged into L25; C45 (R190) into L7. C25-C39 unchanged.)
- (R186: C43 (R179) promoted to L31 with R185's second case; L32 new from the two cold reads. C25-C39 unchanged.)
- (R162: C42 (R160, a limit met exactly) merged into L7 beside R142's hidden margin: two cases of one shape. None
  promoted. C25-C39 unchanged.)
- (R156: C40 merged into C39: the same program and cause. C41 (R152, the host keeps the data of a repetition, the chip
  decides) moved into L22 as evidence. None promoted: model 5 is one protocol. C25-C37 unchanged.)
- (R150: C39 (R145) written here from R145's journal and kept a candidate: paper only, one protocol. L23 gained
  R149's case (unconfirmed without the log). No other new candidates in R145-R149 (R146-R148 were B9's spare list,
  R149 a CI rebuild). None promoted; C25-C37 unchanged.
  R144: C38 (R142) merged into L7 with R140-R141's hidden delay: two cases of one shape. C37 (R139) written here
  and kept a candidate, one program. C35 and C36 unchanged. R138: C36 kept a candidate: R134-R136 are one program, so one case with two faces. L25 and L26 gained R137's
  evidence. None promoted. R120: C32 (R116) and C33 (R117) merged into L30: one tool, one design, the same week, opposite outcomes for the
  same reason. C30 (R115, `-set-init-zero` over undefined-value modelling) and C31 (R116, `keep` before `expose`) are
  yosys usage notes, not decisions for another design: they live in D1's README "Formal checks" and `run.sh`, and
  leave this list. C25, C26 and C29 stay candidates, one case each.
  R132: C35 (R127) kept a candidate (one case, paper plus a model measurement in R128); C34 still one case. None
  promoted. C25, C26 and C29 unchanged.
  R126: C34 (R121) added and kept a candidate: one case, now measured and fixed opt-in in the bench. None new from
  R122-R125 (R123-R125 wrote program listings). C25, C26 and C29 stay candidates, one case each.
  R114: none new from R110-R113 beyond C29, which stays a candidate: one case, a planted fault.
  R108: C27 (R105) and C28 (R107) merged into L29, with R106; C25 and C26 stay candidates, one case each.
  R102: R100's and R101's candidates (a coverage gate for random tests; a mutant behind a guard needs a timing
  sweep) merged into L7, two cases; C25 and C26 stay candidates, one case each. R096: R095's word-width point merged into L26 (a receive case beside R079's transmit one); C26 stays a candidate. R093: none new from R091-R092; C26 stays a candidate (D2 used the continuous poll from the start, so it is not a second case). R090: none new from R088-R089; C26 stays a candidate, one case; R089 is more evidence for R070's "on D1 the limit is counters", recorded in FUNDAMENTALS. R084: none new from R082-R083; C25 stays a candidate, still one case. R076: none new from R073-R075; L18 and L25 gained evidence. R072 promoted C24 -> L27 and C23 -> L28.)
- Older: (R065 promoted C16 -> L26. R060 promoted C21 -> L24 and C22 -> L25 with L13's harness point. R057 kept C16, C21 and C22 as candidates: none has a second case or a measurement
  yet; B3 tests C21 and C22. R054 merged C20 into L21; C16 and C21 stay candidates: C21 until the bench
  targets have an output-delay option. R048 merged C15 and C19 into L22, promoted C17 -> L23, merged C18 into L11; C16
  stays a candidate until a sustained-rate run measures it. R042 promoted C14 -> L21. R036 merged C11 into L15 and C12 into L18, promoted C13 -> L20. R030 promoted C10 -> L19 and added R027/R028 to L17. R026 promoted C9 -> L18. R024 added L17 from the D1/D2 comparison. R018 promoted C6 -> L14, C7 -> L15, C8 -> L16 and rewrote L4. R012 merged C1 into L4, C2 + the sharing
  half of C4 into L10, C3 -> L11, the side-set half of C4 -> L12, C5 -> L13. R006 promoted C1 -> L6, C2 -> L9, C3 -> L5,
  C4 + C7 -> L7, C5 -> L4, C6 -> L8.)
