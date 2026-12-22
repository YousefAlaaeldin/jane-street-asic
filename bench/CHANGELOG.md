# Benchmark changelog

- 2026-12-14 (R000): created. UART sink/source models with self-tests; designed and held-out protocol lists.
- 2026-12-14 (R001): added `spi.SpiSlave` / `spi.SpiMaster` (modes 0-3, any word size, MSB or LSB first) with
  self-tests: loopback in all modes, hand-built waveforms, and negative tests (wrong CPOL, wrong CPHA, short frame,
  no frame). The slave requires MOSI to hold for one design clock around the sampling edge. Fixed `pins.in_bit` so two
  models can write the same bus in one timestep. Addition made in a work run while B0 is still being built (no
  direction is scored against it yet); see the question in STATUS.md about GUARDRAILS rule 5.
- 2026-12-15 (R002): added `i2c.OpenDrainLine` (wired-AND line with pull-up, fed back to the design's input pin),
  `i2c.I2cSlave` (register-pointer memory: ACKs its address and every written byte, NACKs other addresses, optional
  clock stretching after every ACK, repeated START, event log) and `i2c.I2cMaster` (partner, can be told to ignore
  stretching). Self-tests: write and write+repeated-START+read at two speeds with and without stretching, wrong
  address NACKed with memory untouched, a hand-built waveform (ACKs on the bus, memory written, SCL held only after
  ACKs), negative tests (SDA changing on the clock SCL rises, STOP inside a byte, a master that ignores stretching).
  Work-run addition while B0 is still being built, same reading of GUARDRAILS rule 5 as R001.
- 2026-12-15 (R004): added the first held-out model, `onewire.OneWireSlave` (the design is the 1-Wire master; one
  device with a 64-bit ROM with CRC-8 and an 8-byte scratchpad; Read/Skip/Match/Search ROM, Write/Read Scratchpad),
  and its partner `onewire.OneWireMaster` (every timing a parameter; Search ROM over many devices). Timing is in
  standard-speed microseconds scaled by `us` clocks per microsecond. The slave judges each slot by the width of its
  low pulse: write-1 < 15 us, write-0 60-120 us, anything between is an error, as are short resets, slots inside the
  480 us presence window, slots closer than 61 us, recovery under 1 us, and read slots the master holds past 15 us.
  Self-tests: CRC against Maxim's published ROM example, transfers at 2 and 3 clocks/us, search finding 3 devices on
  one line, an empty line without presence, a hand-built waveform at the limits, six broken-master timings each caught
  with the right reason, and a late-sampling master that reads the wrong ROM. Also `i2c.OpenDrainLine.stop()`.
  Work-run addition during B0 (GUARDRAILS rule 5 exception confirmed by Yousef on 2026-12-15).
- 2026-12-16 (R005): added the second held-out model, `ws2812.Ws2812Chain` (the design drives a chain of `n`
  WS2812 LEDs on one push-pull pin; GRB, MSB first; each LED takes the first 24 bits after a reset and forwards the
  rest; bits past the last LED are counted as overflow), and its partner `ws2812.Ws2812Driver` (every timing a
  parameter, byte order selectable). Timing in nanoseconds scaled by `mhz` clocks per microsecond, limits from the
  WS2812B datasheet: 0 = high 250-550 ns, 1 = high 650-950 ns, anything between is "ambiguous", anything outside both is
  an error; bit period 650-1850 ns and >= 300 ns low between bits inside a frame; a low gap longer than a bit but
  shorter than the 50 us reset (parameter) is an error; a frame must end on a 24-bit boundary. Self-tests: full,
  short and long frames at 20 and 60 clocks/us, a hand-built waveform at every band edge that latches only after 50 us
  of low, seven broken driver timings plus a 23-bit frame each caught with the right reason, and RGB byte order
  decoding to the wrong colours. Mutation check (not committed): narrowing T0H_MAX to 500 ns, PERIOD_MAX to 1800 ns
  or raising the reset to 80 us each makes the hand-waveform test fail. Work-run addition during B0 (GUARDRAILS rule 5
  exception).
- 2026-12-16 (R018 review): added the third held-out model, `nec.NecReceiver` (the design transmits NEC infrared on
  one pin as demodulated marks and spaces, active high by default or active low), and its partner `nec.NecSender`
  (every timing a parameter). Timing in microseconds scaled by `us` clocks per microsecond. Bands: leader mark
  8100-9900 us, leader space 4050-4950 us (frame) or 2025-2475 us (repeat), bit mark 450-675 us, 0 space 450-675 us,
  1 space 1350-2025 us; a space between the 0 and 1 bands is "ambiguous", anything else outside the expected band is
  an error, and a space that outgrows every band inside a frame is reported as soon as it does. Logs frames as the 4
  bytes sent (complements are the test's business, so extended NEC works) and repeat codes. Self-tests: two frames
  and a repeat for both polarities, a hand-built waveform at every band edge, six broken sender timings each caught
  with the right reason. Mutation check (not committed): narrowing the 1-space minimum to 1400 us, the bit-mark
  maximum to 650 us or the leader minimum to 8200 us each makes the hand-waveform test fail. Review-run addition
  (GUARDRAILS rule 5).
- 2026-12-16 (R030 review): added the fourth held-out model, `ps2.Ps2Device` (the design is the PS/2 host, the model
  a small keyboard on two open-drain lines from `i2c.OpenDrainLine`), and its partner `ps2.Ps2Host` (timings and
  faults are parameters). The device makes the clock in both directions (half period 40 us by default, 30-50 allowed);
  it sends 11-bit frames (start, 8 data LSB first, odd parity, stop) with DATA changing in the middle of CLK high,
  waits while the host inhibits (CLK low) and resends a byte the host inhibited before its 11th falling edge; it takes
  commands after a request-to-send (CLK low >= 100 us, counted from when the device released CLK, then DATA low),
  reads each bit with CLK high, acknowledges in an 11th clock and answers like a keyboard (0xED + data -> 0xFA 0xFA and
  `leds`, 0xEE -> 0xEE, 0xFF -> 0xFA 0xAA, others 0xFA). Errors: request-to-send under 100 us, DATA low with CLK high
  outside a frame, DATA changing while CLK is high, the host holding CLK during a command, parity error, stop bit 0.
  Self-tests: parity, transfers both ways with the wire timing checked (11 lows of 40 us, DATA moving only mid-high),
  inhibit before and during a byte (aborted once, sent once), and five broken hosts each caught with the right reason.
  Mutation check (not committed): a 120 us request-to-send minimum fails the transfer test; removing the DATA-hold
  check fails the broken-host test. The README row said "PS/2 (device side)"; the model makes the design the host,
  because following a foreign clock is the primitive no model tested yet (the design as device would be another
  clock-generating protocol, like the SPI master); a device-side benchmark can be added later with `Ps2Host`.
  Review-run addition (GUARDRAILS rule 5).
- 2026-12-16 (R036 review): added the fifth held-out model, `manchester.py`: Manchester-coded serial with the IEEE
  802.3 convention (1 = rising edge at mid-bit, 0 = falling; boundary edges between equal bits). A frame is a start
  bit 1 (its mid-bit rise is the first edge), bytes LSB first, then idle low. `ManchesterSink` judges a design that
  transmits: it re-times on every mid-bit edge, allows boundary edges, and rejects an edge outside both windows (default
  +-1/8 bit), a missing mid-bit edge with the line left high, and a frame that is not whole bytes. `ManchesterSource`
  drives a design that receives (fractional bit period for off-rate senders; one edge can be moved; raw extra bits).
  Self-tests: frames at 40 and 37 clocks per bit, senders 3 % slow and fast, the wire timing of a frame, and five
  broken senders (edge a quarter bit early, a quarter bit late, 12 data bits, 15 % slow, line left high) each caught
  with the right reason. Mutation check (not committed): a quarter-bit window misses the early edge; no re-timing
  fails the 3 % sender. Review-run addition (GUARDRAILS rule 5).
- 2026-12-16 (R042 review): added the sixth held-out model, `swd.py`: Arm Serial Wire Debug with the design as the
  host (a debug probe). `SwdLine` is SWDIO: push-pull from either side, the pull-up when neither drives. `SwdTarget`
  is a debug port: line reset (>= 50 ones, then a 0; before it the target ignores the line), requests with start,
  parity, stop and park, turnarounds, ACK OK / WAIT / FAULT, read and write data with parity, DPIDR, CTRL/STAT with
  power-up acknowledges and STICKYERR, SELECT, RDBUFF, ABORT, and an access port of plain registers with posted
  reads as in ADIv5. `acks` scripts WAITs and FAULTs; a FAULT is sticky until ABORT clears it. Host errors are wire
  checks (L8): contention (no turnaround), SWDIO changing within `hold` clocks after SWCLK rises, request and write
  parity, stop/park bits, a first request after a line reset that is not a DPIDR read. Not modelled: JTAG-to-SWD
  switching, the JTAG port, overrun detection. Self-tests (5): parity, transfers including a posted AP read,
  WAIT-retry and sticky FAULT, a hand-checked wire (the DPIDR request is 0xA5, ACK 1 0 0, who drives at each of 150
  rising edges), and broken hosts each caught with the right reason (bad request parity, first request not DPIDR,
  no turnaround, bad write parity, a hold glitch; the glitch case uses hold = 2 because a 1-clock check races the
  partner model in the loopback); a host without a line reset gets no reply. Mutation checks (not committed): ACK
  bits sent MSB first fail 4 tests; without the contention check the no-turnaround host is still caught, by the hold
  check. Review-run addition (GUARDRAILS rule 5).
- 2026-12-17 (R048 review): added the seventh held-out model, `jtag.py`: IEEE 1149.1 JTAG with the design as the
  host (a JTAG probe). `JtagTarget` is one TAP: the 16-state controller on TMS at TCK rises, a 4-bit IR (Capture-IR
  loads 0b0001; Test-Logic-Reset selects IDCODE), data registers IDCODE (32, read-only), BYPASS (1, captures 0; also
  every unknown code) and USER (32, read/write), TDI shifted LSB first on rises and TDO changed on falls (driven only
  in the Shift states, otherwise 1), a register of length L delaying TDI by L bits. It logs Test-Logic-Reset entries,
  Update-IR values and Update-DR (instruction, bits shifted, value), and every state passed. Host errors are wire
  checks (L6, L8): TMS/TDI not held from the clock before a TCK rise (setup) or for `hold` clocks after it, and TCK
  phases shorter than `min_half`. Not modelled: TRST, boundary scan, several TAPs in a chain. Self-tests (4): IDCODE
  after reset, the IR capture pattern, BYPASS delaying by one bit, USER read/write with a scan through Pause-DR, a
  reset from Run-Test/Idle; a hand-checked wire (the exact state path of a reset and an IR scan, 16 rises 8 clocks
  apart, TDO 1 0 0 0 and changing only after TCK falls); broken hosts caught with the right reason (hold, with
  hold = 2 as for SWD; setup; short TCK phases) and a host that leaves TMS = 0 on the last bit seen in the log as the
  wrong instruction. Mutation checks (not committed): no shift on the Shift -> Exit1 edge fails 3 of 4 tests; TDO
  changed on rises instead of falls fails the wire test only; without the setup check the setup host passes.
  Review-run addition (GUARDRAILS rule 5).
- 2026-12-17 (R054 review): added the eighth and last planned held-out model, `dmx.py`: DMX512 with the design as the
  transmitter. `DmxMonitor` records the line once per clock and decodes it offline (`packets()`): break (>= 88 us
  low), mark after break (>= 8 us), slots of UART 8N2 at 250 kbaud (start bit low at its middle, both stop bits
  high, every edge inside a slot within 2 % of its distance from the start edge plus 2 clocks), at most 513 slots,
  and the line high before the first break (the harness models the RS-485 idle bias). Errors are wire checks (L8): a
  low between a slot's 9 low bits and a break, a short mark after break, a slot before any break, bad start or stop
  bits, an edge off the bit grid, a slot cut off. Not checked: the 1 s upper limits. Self-tests (4): two packets
  (different start codes, a 200 us break, 20 us between slots), a hand-checked wire (break 6000 clocks, mark 720,
  slot 0x00 as 2160 low and 480 high, slot 0x01's runs), senders 1.5 % off decode and 3.5 % off are rejected as off
  the grid, and broken senders caught with the right reason (80 us break, 6 us mark after break, one stop bit, no
  break). Mutation checks (not committed): without the grid check the off-rate senders pass; without the
  mark-after-break check the short mark passes. Review-run addition (GUARDRAILS rule 5).
- 2026-12-17 (R057 review): `SwdTarget` and `JtagTarget` take `out_delay` (clocks, default 0): every target output
  change (SWDIO drive and release; TDO after TCK falls) is applied that many clocks after the edge the target saw,
  as a real target's output delay. At 0 the models behave exactly as before (bench 45/45 unchanged, explore/pio
  54/54, explore/pru 36/36, `src/` 3/3). Two self-tests (`test_swd_output_delay`, `test_jtag_output_delay`): the
  change lands exactly 1 clock later at out_delay = 1 and the partner host still reads DPIDR / IDCODE; a delay of a
  whole cycle (SWD 8, JTAG 4 = the low phase) makes the host read wrong, so the option is seen to bite (L7). Why:
  candidate C21 (R053), every fastest rate so far was measured at zero output delay. Review-run addition (rule 5).
- 2026-12-17 (R060 review): `SpiSlave` takes `out_delay` (clocks, default 0): every MISO change (the first bit at
  CS fall in CPHA 0, then each shift edge) is applied that many clocks after the event the slave saw. At 0 nothing
  changes (D1 and D2 SPI suites rerun). Self-test `test_spi_slave_output_delay`: in all 4 modes at half period 5,
  every MISO change lands exactly 1 clock later at out_delay = 1 and the partner master still reads both bytes; a
  delay of a whole SCK period (10) makes it read wrong (L7). Why: L24 (was C21); the SPI master's minimum half
  periods (D1 3, D2 5 clocks) were measured against a zero-delay slave. Review-run addition (rule 5).
- 2026-12-17 (R066 review): added the ninth held-out model, `can.py`: CAN 2.0A with the design as the transmitter
  (B4's first model). `CanReceiver` reads the design's TX each clock, resolves the bus as a wired AND with its own
  ACK drive and passes it to the design's RX; it decodes online (the ACK must be driven during the frame and only
  after a correct CRC): bus integration (11 recessive bits), hard sync on SOF, resync on every recessive-to-dominant
  edge, sampling at the middle of each bit, destuffing, CRC-15 (0x4599, initial 0, over SOF through data), then the
  CRC delimiter, the ACK slot (driven dominant for one bit time when the CRC matched and `ack` is on), ACK delimiter,
  EOF and 3 bits of intermission. Wire errors (L8): 6 equal bits (stuff bit missing), CRC mismatch (no ACK),
  IDE recessive (extended frames not modelled), a dominant CRC delimiter, ACK delimiter, EOF or intermission bit,
  TX dominant in the ACK slot, an edge off the bit grid (2 % of its distance from the last sync edge plus 2 clocks),
  a frame cut off. DLC 9-15 means 8 bytes. Not modelled: arbitration, error and overload frames, extended IDs, the
  transceiver loop delay. Known limit, written in the test: a transmitter that omits only the stuff bit after the
  last CRC bit looks like a good frame to the receiver (which then ACKs one bit late), so a design harness must check
  that the design itself read the ACK. Self-tests (6): the CRC two ways (the model's shift register against plain
  polynomial division, 300 random frames; 0 for the all-zero frame); 7 frames (DLC 0-8, all-0 and all-1 data, a
  remote frame) decoded and ACKed both ways; a hand-checked wire at 480 clocks per bit (ID 0, DLC 0: 6 x (5 dominant,
  1 recessive) + 4 dominant, CRC delimiter, ACK by the receiver); the stuff bit after the last CRC bit (ID 0x009,
  CRC 0x7C20) and the sender that drops it reading no ACK; senders 1 % off decode, 5 % off rejected as off the grid;
  broken senders caught with the right reason (no stuffing, a flipped CRC bit and no ACK, dominant CRC delimiter,
  IDE recessive) and ACK off leaving the slot recessive. Mutation checks (not committed): no destuffing fails 5 of 6;
  the ACK one bit late fails 4 of 6; a wrong polynomial in the model only fails the two-ways test (and the stuff-after-
  CRC test), as a shared CRC would pass the loopback; no grid check fails the rate test. Review-run addition
  (GUARDRAILS rule 5).
- 2026-12-17 (R072 review): added the tenth held-out model, `mdio.py`: MDIO (IEEE 802.3 clause 22) with the design as
  the station (B4's second model). `MdioPhy` is one PHY at `phyad` on `MdioLine` (= `swd.SwdLine`: push-pull from
  either side, pull-up when neither drives; the station is the host side): 32 registers (2 and 3, the PHY ID,
  read-only), reads answered by driving TA's second bit 0 and 16 data bits MSB first, each changed just after an MDC
  rise, then released; frames to another address ignored. Wire errors (L8): a preamble of fewer than 32 ones, a bad
  ST or OP, a write TA that is not 1 0, MDIO changing in the clock before an MDC rise (setup) or within `hold` clocks
  after it while the station drives, MDC phases shorter than `min_half` (10 clocks = 160 ns at 60 MHz), contention
  (the station not releasing for a read). `out_delay` as for SWD and JTAG (R057). Not modelled: preamble
  suppression, clause 45, several PHYs. Self-tests (4): writes and reads incl. read-only ID registers, an unknown
  register, and an absent address (0xFFFF, TA at the pull-up); a hand-checked wire recorded at every MDC rise
  independently of both models (64 bits of a read of register 2, and the PHY driving at exactly TA bit 2 and the 16
  data rises); broken stations caught with the right reason (31-bit preamble, write TA 0 0, 8-clock MDC phases, no
  release for a read); out_delay 3 still reads right, 24 (a whole MDC period) reads wrong. Mutation checks (not
  committed): data LSB first fails 3 of 4; no preamble check and no contention check each fail the broken-station
  test; TA's 0 one bit early fails 3 of 4. Review-run addition (GUARDRAILS rule 5).
- 2026-12-17 (R076 review): added the eleventh held-out model, `i2s.py`: I2S (Philips format) with the design as the
  controller (B4's third model). `I2sReceiver` samples WS and SD on SCK rises, locks on the first WS change to 0
  (left), and logs (left, right) frames of `bits`-bit words in `bits`-bit slots (16). Wire errors (L8): SD or WS
  changing in the clock before a rise (setup) or within `hold` clocks after it, SCK phases shorter than `min_half`
  (2), a bit clock period (rise to rise) off the one it locked to by more than `jitter` (0: "the stream stalled or the
  clock is uneven"), and WS changing after other than `bits` bit clocks. Not modelled: wider slots, left- and
  right-justified formats, a master clock. Self-tests (3): 20 frames (extremes, sign bits, random) decoded back to
  back at 10 clocks per bit clock; a hand-checked wire recorded at every rise independently of both models (one
  frame of non-palindromic words: WS one bit clock before each MSB, every rise 10 clocks apart); broken senders caught
  with the right reason (a 4-clock stall before the 4th frame, SD and WS changing as SCK rises, a 17-bit-clock slot,
  2-clock phases against a minimum of 3, a 1-clock stall) while a 1-clock stall passes with `jitter` 1, and a
  left-justified sender decodes wrong with no wire error. Mutation checks (not committed): no one-bit delay fails
  3 of 3; no period check and no setup check each fail the broken-sender test; LSB first fails 2 of 3, and failed only
  1 until the hand-checked frame stopped using bit palindromes (0x8001, 0x4002 -> 0x8003, 0x4006). Review-run
  addition (GUARDRAILS rule 5).
- 2026-12-17 (R078 review): open-drain discipline moved into the bench. `i2c.design_puller` now raises
  AssertionError ("open-drain pin driven high (driver on with value 1)") whenever the design's driver is on with value
  1, the check both designs' harnesses added as a local wrapper in R064 (the wrappers are now plain imports of the
  bench's, equal strength). And `OpenDrainLine.level()` now asks every puller every time: before, it returned 0 as
  soon as a model pulled the line low without calling the design's puller, so a design driving high *against a
  device pulling low* (the fight the check exists for) went unseen in both the bench and the old wrappers. New
  self-test `test_design_puller_open_drain` (levels for every driver state; raises on a high drive, also while a
  device pulls low). Mutation checks (not committed): the old `level()` fails it (no error on the fight); no raise in
  the puller fails it. Both designs' suites still pass in full (D1 80/80, D2 53/53): no existing program fights a
  device. A stricter check, no assertion loosened (GUARDRAILS rule 1); review-run change (rule 5).
- 2026-12-17 (R084 review): two options for B5's spec corners, each defaulting to the old behaviour, so no existing
  test checks anything different. `ps2.Ps2Device(answer_us=...)`: the device starts clocking that long after the
  request-to-send state appears (0-10,000 us: a device "should check for this state at intervals not to exceed 10
  milliseconds", Chapweske's PS/2 page; the same page bounds the start at 15 ms from the host's first CLK-low edge),
  and checks that the host holds the state (CLK released, DATA low) meanwhile. `i2c.I2cSlave(valid_delay=...)`: the
  slave's SDA changes after a falling SCL edge (ACK, read data, release) appear that many clocks later (the spec's
  t_VD;DAT, at most 3.45 us in standard mode and 0.9 us in fast mode, UM10204), and SCL rising while one is still on
  its way is an error (t_LOW must cover t_VD;DAT + t_SU;DAT). Self-tests `test_ps2_late_answer` (a 10 ms poll: the
  command still goes through, the first clock exactly 20,000 clocks at 2 clocks/us after the release; a host that
  releases DATA during the wait caught by name; 10,001 us refused) and `test_i2c_slave_valid_delay` (a write and a
  read exact with an 8-clock delay and a 12-clock half period, the ACK seen on the slave's own pull exactly 8 clocks
  after its SCL fall; a 5-clock half period rejected by name). Why: the open-drain held-out programs and D1's I2C
  master were only ever judged against devices answering at once; B5 runs them at the slowest answer the specs allow.
  Review-run addition (GUARDRAILS rule 5).
- 2026-12-21 (R120 review): added the twelfth held-out model, `sent.py`: SENT (SAE J2716) with the design as the
  **receiver** (B8's first model; the first held-out that asks the design to measure pulse lengths). `SentSensor`
  drives an idle-high line with low-going pulses; information is the time between falling edges in sensor ticks:
  sync 56 ticks, a status nibble and 6 data nibbles of 12 + n ticks, a CRC-4 nibble, an optional pause; every pulse
  low for 5 ticks; a closing pulse after the last frame. Options: fractional `tick` (a sensor clock off nominal),
  `drift` per frame, `crc="legacy"`, `bad_crc`, `low_ticks`, `sync_ticks`. `SentReceiver` (partner and reference)
  takes the tick from each sync pulse and raises, phrased on the wire (L8), on a nibble outside 12-27 ticks, a sync
  pulse differing from the previous one by more than 1/64, a low pulse under 4 ticks, a CRC mismatch. CRC-4:
  x^4 + x^3 + x^2 + 1, seed 0101, data nibbles only, the 16-entry table T then one extra zero-nibble step (the form
  the newer revisions and the vendor examples use; "legacy" = without it, the 2008 form; the labels are ours).
  Sources (fetched 2026-12-21): TI SPRAB22 (https://www.ti.com/lit/pdf/sprab22: 12 + n ticks, falling edges,
  1/64 between syncs, seed and polynomial), NXP AN4219 (https://www.nxp.com/docs/en/application-note/AN4219.pdf:
  frame layout, 5 or more ticks low, +-20 % sensor clock, CRC over data), ST AN6024
  (https://www.st.com/resource/en/application_note/an6024-sr5-e1-linesent-emulation-via-tim-stmicroelectronics.pdf:
  3-90 us ticks, pause 12-768 ticks, worked example data F5A280 -> CRC 9), Renesas R01AN5553 (the CRC table and the
  zero-nibble post-step), Microchip SENT docs (data only, appended 0), Infineon AURIX TC4xx (receiver error list:
  1/64, nibble range, CRC). Sources disagree on whether the status nibble is in the CRC (TI and some sensors include
  it); the model follows NXP and Microchip (data only). Self-tests (4): `test_sent_crc` (table == polynomial
  division on 2016 messages for both forms, ST's example gives 9, legacy 6), `test_sent_loopback` (12 frames at 12
  clocks per tick, at +-20 % (14.4, 9.6), 1 % drift per frame, a pause), `test_sent_wire_timing` (a hand-checked wire
  at 4 clocks per tick: falling-edge gaps 224 60 52 56 60 64 68 72 56, every low 20 clocks, CRC 2 by division),
  `test_sent_rejects_bad_sensors` (wrong CRC, legacy CRC, 3 % drift, 3-tick lows, a 28-tick nibble, each by name).
  Mutation checks (not committed): seed 0 fails 2 tests; no zero-nibble step fails 3; nibbles 11 + n fail 3; no
  1/64 check and no low-pulse check each fail the broken-sensor test. Not modelled: the status nibble's serial
  messages, a status-in-CRC sensor, analog edges. Review-run addition (GUARDRAILS rule 5).
- 2026-12-21 (R126 review): two additions.
  (1) `sent.SentSensor.send` gains `align=False` (opt-in): with `align=True` the first level waits for a falling clock
  edge like every later one. The default is unchanged. Why: R121 found that a send started just after a rising edge
  has its first low pulse and its sync interval one clock short for a design sampling on rising edges (measured
  here: 19 and 223 clocks for 20 and 224). New self-test `test_sent_send_align` measures both cases on a rising-edge
  sampler; with `align` made a no-op it fails. D1's SENT harness now uses `align=True` instead of its own falling-edge
  wait (without either, its RTL-vs-model comparison fails). This tightens the stimulus and loosens no check.
  (2) the thirteenth held-out model, `wiegand.py`: the Wiegand reader interface with the design as the **panel**
  (B8's second model; the first held-out that asks the design to tell which of two lines pulsed, and to end a frame
  on silence). `WiegandReader` drives DATA0 and DATA1 (idle high; a 0 is a low pulse on DATA0, a 1 on DATA1; every
  level changes on a falling clock edge, C34); options `pulse_us`, `interval_us` (fractional allowed), `both_low`.
  `WiegandPanel` (partner and reference) raises, phrased on the wire, on a pulse outside 20-100 us, pulses closer
  than 200 us, both lines low at once, a frame of the wrong length (ended by 25 ms of silence), an H10301 parity
  error. `h10301_bits` / `h10301_decode`: even parity over the first 13 bits, 8-bit facility, 16-bit card (MSB
  first), odd parity over the last 13. Sources (fetched 2026-12-21; the SIA AC-01-1996.10 text itself is paywalled,
  so its numbers are as vendors quote them): Suprema (https://support.supremainc.com/en/support/solutions/articles/
  24000028006: "following the SIA standard", width 20-100 us, interval 200 us-20 ms); Baltech
  (https://docs.baltech.de/developers/wiegand.html: both wires idle high, pulses never overlap, default 50 us / 2 ms);
  HID "Understanding card formats" (https://www.idesco.com/files/articles/HID%20-%20Understanding%20card%20formats.pdf:
  zeros on DATA0, ones on DATA1, H10301 layout and parity coverage); SimonsVoss
  (https://help.simons-voss.com/system3060/srel3/en-GB/1447490315.html: bit numbers of both parity spans, MSB first);
  Keri (https://kerisys.com/?p=972: 100 us / 1 ms nominal); Telaeris (https://telaeris.com/down-and-dirty-with-wiegand:
  facility 1, card 741 = 10000000100000010111001011); Tibbo (https://docs.tibbo.com/object_ser_mode_wiegand: a frame
  ends by timeout). Sources disagree on the typical pulse (50 or 100 us) and interval (1 or 2 ms); the defaults are
  50 us / 1 ms, inside every range. No source gives a standard end-of-frame timeout: 25 ms is ours, longer than the
  20 ms longest interval. "Both lines low is an error" is our reading of "never overlap" (a rule for the sender).
  Self-tests (4): `test_wiegand_h10301` (Telaeris's example; 2000 random cards against an independent string
  version; every single-bit flip of 50 frames refused), `test_wiegand_loopback` (5 frames at nominal timing, at the
  SIA limits 20 and 100 us pulses 200 us apart, and at a 733.3 us interval), `test_wiegand_wire_timing` (a
  hand-checked wire at 1 clock per us: falls on DATA0 at 0 and 3000, DATA1 at 1000 and 2000, lows 50), and
  `test_wiegand_rejects_bad_readers` (15 and 110 us pulses, 150 us apart, both low, 25 bits, a parity error, each
  by name). Mutation checks (not committed): odd parity made even, no both-low check, no minimum pulse width, no
  minimum interval, the reader's lines swapped: each fails a test. Review-run addition (GUARDRAILS rule 5).
- 2026-12-21 (R132 review): the fourteenth held-out model, `modbus.py`: Modbus RTU with the design as the
  **receiver** (B9's first model; the first held-out whose frames end on silence on one line, with a maximum gap
  inside a frame). `ModbusMaster` drives an idle-high line with 11-bit characters (start, 8 data bits LSB first,
  even/odd parity or a second stop bit, stop), every level on a falling clock edge (C34); options: fractional `cpb`,
  `char_gap`, per-frame `gaps` before a character, `bad_parity`, `bad_crc`. `ModbusReceiver` (partner and reference)
  decodes at bit middles, ends a frame after t3.5 of silence (counted from the end of the stop bit) and reports each
  frame as "ok", "parity", "crc", "incomplete" (a gap over t1.5 inside it) or "framing"; t1.5 and t3.5 default to
  1.5 and 3.5 character times and can be set (above 19200 baud the spec recommends 750 us and 1750 us). It raises
  nothing: a real receiver discards bad frames, and tests compare. `crc16` (0xA001 reflected, init 0xFFFF, low byte
  sent first), `rtu_frame`, `char_bits`. Sources (fetched 2026-12-21): MODBUS over Serial Line V1.02
  (https://www.modbus.org/file/secure/modbusoverserial.pdf; mirror
  https://cars.uchicago.edu/software/epics/Modbus_over_serial_line_V1_02.pdf): sec. 2.5.1 (11-bit character, even
  parity default, no parity needs 2 stop bits, frame layout, 256 bytes max), 2.5.1.1 (t3.5 between frames; "more
  than 1.5 character times ... declared incomplete and should be discarded"; 750 us / 1.750 ms above 19200), 2.5.1.2
  and 6.2.2 (CRC algorithm, low byte first), 3.2 (19200 required default, 9600 required; receivers must accept 2 %
  baud error), 2.2 (addresses); MODBUS Application Protocol V1.1b3
  (https://www.modbus.org/file/secure/modbusprotocolspecification.pdf) sec. 4.1 (256-byte ADU). The spec has no
  worked CRC frame; the example used is Simply Modbus (https://www.simplymodbus.ca/FC03.htm): request 11 03 00 6B
  00 03 with CRC bytes 76 87. Self-tests (4): `test_modbus_crc` (that example; 2000 random messages against an
  independent MSB-first computation; a frame with its CRC leaves 0), `test_modbus_loopback` (4 frames of 2-24 bytes
  with even, odd and no parity, at 12.6 clocks per bit, with 1.4-character gaps inside), `test_modbus_wire_timing`
  (hand-checked runs of 0x01 even parity and 0x03 no parity at 4 clocks per bit), `test_modbus_rejects_bad_frames`
  (a 2-character gap -> incomplete, a parity flip -> parity, a bad CRC -> crc, frames 3.4 characters apart merge and
  are incomplete, 3.6 apart are two good frames). My first version of the last case expected the merged frame to be
  reported "crc"; the model reports "incomplete", which is what the spec's state machine does (the inside gap is
  over t1.5), so the test was corrected before it was committed. Mutation checks (not committed): CRC init 0, parity
  sense swapped, no t1.5 check, t3.5 at 2.5 characters, data MSB first: each fails a test. Review-run addition
  (GUARDRAILS rule 5).
- 2026-12-21 (R138 review): the fifteenth held-out model, `hdlc.py`: bit-synchronous HDLC framing on an NRZI line
  (the framing AX.25 uses at baseband), the design as the **receiver** (B9's second model; the first held-out coded
  NRZI, and the first whose frames are delimited by a bit pattern found in-stream). `HdlcSender` drives an idle-high
  line: idle 1s, flags (0x7E; one shared flag between frames by default, or more), each frame's octets LSB first with
  a 0 stuffed after every five 1s, NRZI (a 0 changes the level, a 1 keeps it), every level on a falling clock edge
  (C34); options: fractional `cpb`, `flags_between`, `abort` (half a frame then fifteen 1s), `bad_fcs`, `extra_zeros`
  (a frame that is not whole octets). `HdlcReceiver` (partner and reference) re-times its sample on every edge,
  decodes NRZI, removes stuffed 0s, ends a frame on a flag and aborts on seven 1s, and reports "ok", "fcs", "align",
  "short" (under 4 octets) or "abort"; idle and back-to-back flags report nothing. `fcs16`, `with_fcs`, `stuff`,
  `line_bits`, `nrzi`. Sources (fetched 2026-12-21): RFC 1662 (https://www.rfc-editor.org/rfc/rfc1662) sec. 5.1 (flag,
  no shared-zero flags), 5.2 (stuffing after five 1s, the FCS included), 5.3 (a frame ending in more than six 1s,
  or under 4 octets with FCS-16, is discarded), 5.4 (flags or at least 15 1s between frames), 5.5 (octets LSB
  first), 3.1 (FCS low octet first), App. C (polynomial x^16+x^12+x^5+1 as 0x8408, preset 0xFFFF, ones complement
  sent, good residue 0xF0B8); AX.25 v2.2 (https://www.ax25.net/AX25.2.2-Jul%2098-2.pdf) sec. 3.1 (flag, two frames may
  share one), 3.6 (stuffing), 3.10 (abort: at least fifteen 1s), 3.9 and 4.4.6 (frames not octet-aligned or too
  short are discarded). Choices where the sources differ or are silent: the FCS order follows RFC 1662 (AX.25's text
  says "bit 15 first", which contradicts ISO 3309 and RFC 1662 and is not what is modelled); AX.25's minimum of 15
  octets between flags is not applied (RFC 1662's 4 is: the model is HDLC framing, not AX.25 addressing); NRZI's
  sense (0 = change) is the usual HDLC convention: none of the documents read defines it (RFC 1662 5.5 and RFC 1549
  only recommend NRZI). No document has a worked frame: the FCS check uses CRC-16/X-25's catalogue check value
  ("123456789" -> 0x906E), not from the documents. Self-tests (5): `test_hdlc_fcs` (that value; 2000 random messages
  against an independent MSB-first computation; the 0xF0B8 residue), `test_hdlc_stuffing_and_nrzi` (stuffing across
  octets, the flag's bits, NRZI, only flags have six 1s, the longest level is 7 bits), `test_hdlc_wire_timing`
  (hand-checked: a flag low 28 clocks at 4 per bit, then 0x01), `test_hdlc_loopback` (four frames of 4-22 octets
  with 0x7E and 0xFF inside, at 12 and 12.6 clocks per bit, 1 or 3 flags between, sender 3 % fast and slow),
  `test_hdlc_rejects_bad_frames` (fcs, abort then a good frame, align, short, idle silent). Mutation checks (not
  committed): no stuffing, NRZI sense swapped, FCS not complemented, octets MSB first, receiver keeping stuffed 0s:
  each fails 2-4 tests. Review-run addition (GUARDRAILS rule 5).
- 2026-12-21 (R144 review): the sixteenth held-out model, `iso7816.py`: an ISO/IEC 7816-3 asynchronous smart card
  speaking T=0, the design as the **interface device** (the reader; B9's model 5). Chosen for the one primitive no
  held-out has needed (FUNDAMENTALS item 11, concurrency): the card counts the CLK the reader supplies, so the reader
  must keep CLK running while it times the I/O line in units of that clock, and must answer a parity error inside
  the character. `SmartCard` is clocked by the design's CLK pin (a rising edge seen at a falling design-clock edge
  is one card clock), reads RST, pulls a shared `OpenDrainLine`; cold and warm reset, ATR (default 3B 02 14 50), READ
  BINARY (0xB0) and UPDATE BINARY (0xD6) on a 256-byte memory, other INS -> SW 6D 00; options `bad_parity`, `nack`,
  `atr_delay`, `clk_hz` (enables the clock checks); it records `violations` (RST low too short, characters under
  12 etu apart in either direction, CLK outside 1-5 MHz or 40-60 % duty) and a `log`. `Reader` (partner and
  reference) drives CLK, RST and the line, activates, reads the ATR and runs commands. Sources (fetched
  2026-12-21; ISO/IEC 7816-3 and EMV Book 1 themselves were not reachable: one is sold, the other sits behind a
  terms page): ETSI TS 102 221 V17.1.0 (https://www.etsi.org/deliver/etsi_ts/102200_102299/102221/17.01.00_60/ts_102221v170100p.pdf),
  a free standard that adopts 7816-3's timing: 5.1.4 (CLK 1-5 MHz, duty 40-60 %), 5.1.5 (I/O pull-up), 7.2.1
  (character: start L, 8 data, even parity; sample bit n at (n + 0.5 +- 0.2) etu; 10 +- 0.2 etu plus guard),
  7.2.2.1 (at least 12 etu start to start; F 372 / D 1 by default), 7.2.2.2 and Table 7.1 (T=0 header and procedure
  bytes), 7.2.2.4 (error signal: L from 10.5 +- 0.2 etu for 1 to 2 etu; the sender checks at 11 +- 0.2 etu and
  repeats after at least 2 etu), Annex D (TS 0x3B direct convention); Microchip AN1370 (DS01370A,
  https://gcbasic.sourceforge.io/library/MICROCHIP/CONTROLLER/AN1370.pdf, a mirror: microchip.com refused) p.4 (RST
  low at least 400 clock cycles; ATR 400-40000 clock cycles after RST rises; etu = 372 / f during the ATR) and p.3, 8
  (error signal); ST AN2598 Rev 6 (https://www.st.com/resource/en/application_note/an2598-smartcard-interface-with-the-stm32f101xx-and-stm32f103xx-stmicroelectronics.pdf)
  5.1-5.2 (the ATR window; TS line patterns; 1-5 MHz); ST RM0090 Rev 23 30.3.4 (open-drain TX, a 1-etu NACK). Where
  the sources differ: EMV (NXP AN13950 Rev 1.0, https://www.nxp.com/docs/en/application-note/AN13950.pdf, 1.1,
  citing EMV's Level 1 test specification, not Book 1) holds RST low 40000-45000 clock cycles and tests CLK at
  4.7-5 MHz; the model checks ISO's 400 and 1-5 MHz, the looser rule a reader must at least meet. **Model choices
  no fetched document gives (stated, not sourced):** the card answers 16 etu after the start of the reader's last
  character (a card may answer any time later; the reader is only held to the 12 etu above); a sender gives up
  after 3 repetitions of one character (no fetched document gives the limit, ISO or EMV); the extra guard time N is
  0. Self-tests (5): `test_iso7816_chars` (even parity on all 256 bytes against an independent XOR; TS's levels by
  hand), `test_iso7816_wire_timing` (by hand at 4 clocks per card clock and 31 card clocks per etu, F 372 / D 12:
  TS starts 400 card clocks after RST; its runs 1, 2, 1, 3, 2 etu and the next start at 12 etu),
  `test_iso7816_commands` (ATR, read, update, read back, unknown INS at 31 per etu; ATR and a read at 372 per etu
  with CLK at 3.85 MHz; no violations), `test_iso7816_error_signal` (both directions; the card's error signal on the
  wire from 10.5 etu for 1 etu), `test_iso7816_violations` (RST low 100, CLK 0.746 MHz, a reader answering 11 etu
  after the card's last start; 12 etu needed). Mutation checks (not committed): odd parity, MSB first, the error
  signal at 9.5 etu, no repetition, characters 11 etu apart, the change-of-direction check removed: each fails 1-5
  tests. The error-signal and no-repetition mutants first hung the simulation (a receiver waiting for a repetition
  that never comes), so the ISO tests now carry a cocotb timeout and fail in 12 s instead. Review-run addition
  (GUARDRAILS rule 5).
- 2026-12-22 (R156 review): the seventeenth held-out model, `cec.py`: HDMI CEC, the design as an **initiator that
  shares the bus** (B9's model 6). Chosen for a primitive no held-out has needed: a sender that checks its own output
  and withdraws inside the bit when another sender wins (arbitration; the CAN models do not have it). One open-drain
  line, so not C35's two-line failure; no division, no XOR. `CecBus` is the follower at one address and the judge
  (every edge against its band, free time, a log of frames; options `refuse`, `ack_us`); `CecInitiator` is the
  reference and the rival. Sources (read 2026-12-22 through a fetch agent; the HDMI specification itself was not read:
  the copy found refuses automated fetches): ST RM0041 section 24 and RM0390 section 32, read on a mirror
  (https://docs.dirba.io/rm0041-stm32f100/24-high-definition-multimedia-interface-consumer-electronics-co/ and
  https://docs.dirba.io/rm0390-stm32f446/32-hdmi-cec-controller-cec/): start bit low 3.7 +-0.2 ms, total 4.5 +-0.2;
  0 low 1.5 +-0.2; 1 low 0.6 +-0.2; bit total 2.4 +-0.35; nominal sample 1.05 ms; a follower pulls within 0.35 ms;
  broadcast ACK inverted; arbitration covers the start bit and the initiator address only, the loser becomes a
  follower; free time 7 / 5 / 3 bit periods; header, opcode and up to 14 operands (16 blocks). The same numbers in
  Linux `drivers/media/cec/core/cec-pin.c`
  (https://github.com/torvalds/linux/blob/master/drivers/media/cec/core/cec-pin.c, lines 1-1000 of 1405),
  https://en.wikipedia.org/wiki/Consumer_Electronics_Control (sample 1.05 +-0.2 ms) and
  https://docs.kernel.org/userspace-api/media/cec/cec-pin-error-inj.html. **Where the sources differ: the start of the
  free time.** RM0041's definition counts from the start of the previous frame's final bit, but its hardware waits 4 /
  6 / 8 bit times; RM0390's automatic mode waits 2.5 / 4 / 6 and in one mode counts from the end of the final bit.
  **Model choices, not sourced:** the free time is counted from the line's last rising edge, between those two
  readings, so the model is stricter than RM0041's definition by the last bit's low time (0.25-0.6 bit); a lost
  arbitration waits 5 bit periods; a frame may stop at a refused block. Not modelled: the 3.6 ms error bit.
  Self-tests (4): `test_cec_wire_timing` (by hand), `test_cec_frames` (directed, broadcast, refused and retried, an
  absent address, ACK at 0 and 350 us), `test_cec_arbitration` (both directions, decided as late as the 4th bit; a
  sender that ignores arbitration damages the frame), `test_cec_violations` (values just inside every band pass, just
  outside are reported). Mutation checks (not committed; run when the model was drafted in R155's session, the file
  is unchanged since): LSB first (fails 4 tests), destination from the wrong nibble (4), free time always 5 bits (2),
  a refusal ignored (2), the loser not withdrawing (1). Review-run addition (GUARDRAILS rule 5).
- 2026-12-22 (R156 review): `iso7816.SmartCard(answer_etu=)`, 12 to 9600 etu from the reader's last start edge to the
  card's answer; the default 16 is the old constant, so existing tests are unchanged. Reason: R153 could not measure a
  card that answers late, which a real card may do. Self-test `test_iso7816_late_card` (16 and 100 etu, measured on
  the wire); ignoring the option fails it. Review-run addition (GUARDRAILS rule 5).
- 2026-12-22 (R162 review): the eighteenth held-out model, `hd44780.py`: a character display on its 4-bit parallel bus,
  the design as the controller (B9's model 7). Chosen for a primitive no held-out has needed: **several data pins at
  once, on a bus that both sides drive in turn** (every earlier protocol has one data line per direction). `Lcd` checks
  the bus in 60 MHz clocks and keeps the memories, the address counter, the busy flag and the power-on sequence;
  `LcdHost` is the reference controller. Source: the Hitachi HD44780U datasheet (ADE-207-272(Z), read as text from
  https://cdn.sparkfun.com/assets/9/5/f/7/b/HD44780.pdf): bus timing for a 2.7-4.5 V supply, the slower of its two
  tables, since the board's pins are 3.3 V (E cycle 1000 ns, E high 450, RS and RW setup 60 and hold 20, write data
  setup 195 and hold 10, read data delay at most 360, read hold at least 5), Table 6 (execution 37 us, clear and home
  1.52 ms, at 270 kHz; instruction codes), Figure 24 (4-bit initialising by instruction: 40 ms from 2.7 V, 4.1 ms,
  100 us, then 0x2; BF not readable before), the 4-bit interface text (DB4-DB7, high nibble first, a status read is two
  pulses). **Model choices, not sourced:** power-on always needs the initialisation by instruction (the internal reset
  is assumed to have failed); after the third 0x3 the ordinary 37 us applies; before the read data is valid the bus
  shows its complement, so an early sample fails; pulse times are rounded up to clocks; display shift, cursor and
  fonts have no effect. Self-tests (4): `test_lcd_wire_timing` (a status read by hand), `test_lcd_session` (init, two
  lines, read back, CGRAM, address wraps, decrement; read delay 1 and 22; a display 3 times slower),
  `test_lcd_violations` (a controller exactly at every limit passes, one clock inside each is reported),
  `test_lcd_power_on` (each wait cut short). Mutation checks (not committed), 9 of 9 caught: nibble order (4 tests
  fail), BF always 0 (3), line wrap missing (1), data taken at E's rise (4), busy ignored (1), no wrong data before
  the delay (2), address counter stuck (2), waits ignored (1), contention ignored (1). Review-run addition
  (GUARDRAILS rule 5).
- 2026-12-22 (R168 review): the nineteenth held-out model, `onewire_host.py`: a 1-Wire bus master that judges the design
  as the **device** (B9's model 8). R004's `onewire.OneWireSlave` has the design as the master; this is the other role,
  and it is a separate protocol task: nothing of the master's program can be reused. Chosen because no held-out has the
  design as the addressed device of a bus with commands. `OneWireHost` judges the design's own drive (not the line):
  presence start and length, a sent 0's start and end, pulls where none belong. Source: a DS18B20 datasheet text
  (https://cdn.shopify.com/s/files/1/1509/1638/files/DS18B20_KY-001_datasheet.pdf, a vendor's copy of the text;
  analog.com and mouser.com did not answer), section "1-Wire Signaling": reset at least 480 us, presence after 15-60 us
  for 60-240 us, slots of at least 60 us with 1 us of recovery, a written 1 released within 15 us, a written 0 held at
  least 60 us, the device samples 15-60 us after the edge, a read slot opened by at least 1 us of low, data valid 15 us
  after the edge, a sent 0 released by the end of the slot; Read Scratchpad 9 bytes, Write Scratchpad 3 bytes, LSB
  first. **Model choices, not sourced from it:** the slow corner (reset 960 us, slots of 120 us, a 0 of 119 us; 120 us is
  R004's limit), the samples at 12, 13 and 14.5 us, and the rule that a sent 0 must start before the master lets go
  (otherwise the line would show a glitch), and a pull in the first 60 us of a reset is allowed (a reset opens like a
  slot, so a device that owes a 0 pulls before it can know). Self-tests (3): `test_owh_sessions` (nominal, fast and slow master),
  `test_owh_wire_timing` (by hand), `test_owh_violations` (10 broken devices). Mutation checks (not committed), 8 of 8
  caught: presence lower and upper limits, hold lower and upper limits, bit order, late start ignored, write-slot
  pulls ignored, read data stuck at 1. Review-run addition (GUARDRAILS rule 5).
