# Fundamentals

What does any chip need to speak a digital protocol it was not designed for? Every architecture is judged against
this list. Reviews update it as evidence comes in; mark each claim as **[given]** (from the rules or the physics),
**[belief]** (reasoned but untested) or **[evidence: Rxxx]**.

*Last reviewed: R192 (2026-12-23).*

## Fixed constraints [given]
- 60 MHz clock (16.6 ns). One bit time is 520 clocks at 115200 baud, 6 clocks at 10 Mbit/s Ethernet,
  40 clocks at 1.5 Mbit/s low-speed USB. Fast protocols leave only a few clocks per bit for any decision.
- 8 inputs, 8 outputs, 8 bidirectional pins (with per-pin output enable), clock, reset. Pins are 3.3V on the board.
- 8x4 tiles, kept on purpose by Yousef (2026-12-15). Core area 1.208e6 um^2 **[evidence: R003]**; D0's 278 cells use
  0.34 % of it. One D1 engine with host port, program memory and FIFOs is about 48x (MUX-aware count) to 60x (cmos2)
  D0, an estimated 16-20 % of the core, so about 2 fit before the 40-60 % routing band **[evidence: R017; L4]**. Real
  IHP builds: D1 whole 10995 cells, 16.0 %, D2 8835, 13.1 % **[evidence: R045, R046]**. A register program memory's
  cost is mostly its read multiplexer, not its flip-flops **[evidence: R017]**.
- Both explore designs meet 60 MHz on the real flow: D1 +4.40 ns, D2 +2.79 ns setup slack **[evidence: R045, R046]**,
  so timing does not separate them; local logic depth ranks paths but is good to about +-1.5 ns (L11).
- The host is the RP2350 on the demo board. It must load programs and exchange data with the chip through the pins.
- Registers do not start at 0: everything needs reset.
- A gds build takes 50 to 80 minutes at D0's size **[evidence: R003-R006]**, so CI feedback arrives one push late.
  CI builds `src/` on every push; an `explore/` design gets real numbers from `gds_explore` (rule 10b), about 1-2 h.

## Timing the benchmark demands, in 60 MHz clocks [evidence: bench models R001-R005]

| Protocol | Shortest thing to place | Tolerance | Longest wait |
|---|---|---|---|
| UART 115200 | bit = 520 clocks | about +-2 % per frame | stop bit, 520 |
| WS2812 | 0-high 15-33 clocks, 1-high 39-57 | bands 18 clocks wide; bit period 39-111 | reset >= 3000 (50 us) |
| 1-Wire | write-1 low < 900 (15 us), sample at about 900 | a few us; both designs' masters sample 9-10 us into a read slot, 5 us inside the spec's 15, and pass every presence-timing corner **[evidence: R082]** | reset 28,800 (480 us) |
| SPI / I2C master | half period chosen by the program (>= 2); real I2C needs SCL low >= 4.7 us (standard) / 1.3 us (fast), because a slave's data may appear up to 3.45 / 0.9 us after SCL falls (t_VD;DAT, modelled from R084); D1's master meets t_LOW, t_HIGH and the slave's data valid time in both modes from CLKDIV alone (SCL low 6.0 / 1.75 us, so 2.55 / 0.85 us of margin over t_VD;DAT); its START/STOP setup and hold and bus free time are not checked **[evidence: R085]** | edges must keep data stable across the sampling edge | clock stretching: unbounded, needs wait-on-pin |
| NEC IR (held-out, model R018) | 560 us = 33,600 | about 10 % | leader 9 ms = 540,000 |
| PS/2 host (held-out, model R030) | the device's clock: half period 30-50 us = 1800-3000 clocks; DATA may change only while CLK is low | the whole CLK-low half; both designs follow the clock with WAIT on its edges and pass the whole session at both ends of the rate (30 and 50 us half periods) **[evidence: R083]** | request-to-send >= 100 us = 6000; the device may poll for it only every 10 ms, so after releasing CLK a host may wait up to 10 ms for the first clock (modelled from R084; the spec also bounds it at 15 ms from the first CLK-low edge); both designs' programs wait on the edge with no timeout and pass with a 10 ms poll **[evidence: R086]** |
| DMX512 (held-out, model R054) | bit 240 (250 kbaud, 8N2 slots of 11 bits) | +-2 % on every edge of a slot | break >= 88 us = 5,280, mark after break >= 8 us = 480 |
| SWD host (held-out, model R042) | SWCLK chosen by the host (no minimum rate); 46 cycles per transaction; the target drives SWDIO from the turnaround after the request | the host must release SWDIO by the turnaround edge and read the target's bit before the next rising edge (synchroniser: 3 clocks after SWCLK rises); D1 reaches 6 clocks per SWCLK cycle with a zero-delay target, 8 with 1 clock of margin for the target's output delay; D2 6 with 2 clocks of margin **[evidence: R047, R053, R058]** | WAIT retries, unbounded |
| MDIO station (held-out, model R072) | MDC chosen by the station, phases >= 160 ns = 10 clocks (2.5 MHz max: 24 clocks per cycle) | MDIO stable from the clock before an MDC rise until `hold` after; the PHY's read bits change after a rise and are read before the next: a PHY may be 21 (D1) / 20 (D2) clocks late at 2.5 MHz **[evidence: R073, R074]** | none (frames on demand) |
| I2S controller (held-out, model R076) | bit clock chosen by the design (16-bit stereo at 48 kHz: about 39 clocks per bit clock; 32 bit clocks per frame) | every bit clock period equal to the first (the stream has no idle state: a stall is a glitch); WS one bit clock before each MSB | none: continuous |
| JTAG host (held-out, model R048) | TCK chosen by the host (model minimum: 2 clocks per phase); a scan's last bit carries TMS = 1 | TMS/TDI stable from the clock before TCK rises until `hold` after; TDO changes after TCK falls, read before the next rise (synchroniser: 3 clocks) | Run-Test/Idle, unbounded |

Every fastest rate above was measured against bench targets with no output delay; reads at the synchroniser
minimum have no margin for a real target's delay (R053: D1's JTAG read TDO exactly 3 clocks after TCK fell and failed
with a target 1 clock slower). Quote rates with their margin **[evidence: R053; candidate C21]**. Since R057 the SWD
and JTAG targets take `out_delay` (clocks from the edge they see to their output change; default 0, self-tested at
0, 1 and a value large enough to break a host), so the re-quote is a measurement, not a hand edit of the model.
R058 measured it: every D1 program reads a target-driven bit on the instruction that raises the clock, so its margin
is h - 3 clocks (h = clocks per half cycle): SWD and the SWD bit engine 0 at 6 clocks per cycle, 1 at 8; JTAG and the
JTAG bit engine 1 at 8. D2's bit engines read later in the cycle: SWD 2 clocks of margin at 6 clocks per cycle, JTAG
5 at 9. So with at least 1 clock of margin SWD runs at 8 clocks per cycle on D1 and 6 on D2, JTAG at 8 on D1 and 9
on D2 **[evidence: R058]**. The SPI master is the same (R061): D1 half - 3 clocks of margin (none at its minimum
half period 3, 1 at 4), D2 3 clocks at its minimum 5 **[evidence: R061]**.

Consequences **[belief, from the table]**:
- Waits must span 1 clock to about 540,000 clocks (20 bits). A short delay field in each instruction (PIO has 5 bits)
  cannot do this alone; an engine needs loops over a counter register, a long-wait instruction, or a per-engine
  clock divider. A divider trades resolution (WS2812 needs about 1-clock steps in its 15-57 clock bands) for range,
  so loops or a wide counter are the safer default.
- Edges must land on known cycles: instruction timing must be deterministic, including jumps and loop overhead,
  or a program cannot hit an 18-clock WS2812 band.
- Clock stretching and slave-driven bits (I2C, 1-Wire, PS/2) need **wait for pin level** with no fixed bound,
  ideally with a timeout so a dead bus does not hang the engine.
- A device's output delay eats into every read: a program that samples a device-driven pin needs its read placed
  at least 1 clock after the synchroniser minimum, and its fastest rate is quoted with that margin (L24)
  **[evidence: R053, R058]**.
- Start-up is part of the protocol: from reset, a pin must be driven only once it holds its idle level (L25); the
  benchmark checks this for every program from reset **[evidence: R055, R059]**.

## Primitives every protocol is built from [belief]
1. **Drive a pin**: set a level, possibly several pins in the same cycle (SPI clock and data together). A *parallel*
   bus turned round for reads (HD44780, 4 data pins and 3 control pins) is chip-handled in 41 words: OUT window on the
   data, side-set on strobe and direction, SET for the rest **[evidence: R163, R164]**. A clock pin
   must be able to move in the same instruction that shifts data without disturbing other pins: side-set
   **[evidence: R010, R011; L12]**.
2. **Release a pin**: open-drain behaviour for I2C, 1-Wire, PS/2: drive low or let it float (use `uio_oe`). The
   bench enforces it: a driver turned on with value 1 on an open-drain line fails the test, also while a device
   pulls the line low **[evidence: R064, R078]**.
3. **Sample a pin** at a precise time, and synchronise inputs (2 flops) before using them (L1). A pin the engine drives
   and reads back is seen 3 clocks after the driving instruction (1 to the pin, 2 in the synchroniser)
   **[evidence: R010 loopback]**; an SPI master at a half period of 2 reads MISO wrong, at 3 it works
   **[evidence: R011]**. Programs reading a reply (1-Wire read slot, I2C ACK, SPI MISO) budget for it.
4. **Wait**: a fixed number of cycles (range above), or until a pin condition (edge or level), ideally with a timeout.
5. **Shift**: serialise and deserialise bits in either order (UART LSB first, SPI and I2C MSB first, WS2812 MSB first
   in GRB), any width (8, 9 with parity, 24 for WS2812, 64 for a 1-Wire ROM).
6. **Count and branch**: loops over bits and bytes, decisions on sampled values (ACK/NACK, arbitration). Framing
   events can fall inside a clock already counted as the next bit (L5), so a program's bit counter must allow them.
   A branch on a pin (JMP PIN) is enough for a three-way answer when only one outcome is time-critical: D1's SWD host
   tests the first ACK bit, pushes the whole ACK, and leaves WAIT and FAULT to the host **[evidence: R047; L22]**.
   A scan's last bit must carry a second signal (JTAG TMS = 1) in the same cycle: a loop with a separate last
   iteration, or side-set on that pin. D1 does both: a copy of the 3-instruction loop body with TMS 1 in its side-set
   **[evidence: R050]**.
7. **Move data to and from the host**: FIFOs or a mailbox, plus flow control.
8. **Timing precision**: deterministic instruction timing, so a program's output edges land on known cycles.
9. **Clock recovery**: find bit centres in an incoming stream without a clock (UART RX, USB, Manchester). For
   one start edge per frame (UART), WAIT plus counted delays is enough: both designs sample within 1 clock of every
   bit's middle, with glitch and framing checks, in 10 (D1) and 12 (D2) instructions **[evidence: R027, R028]**.
   With an edge in every bit (Manchester), both designs recover the clock by re-timing on each mid-bit edge (14 and
   15 instructions). Both reach 10 clocks per bit (6 Mbit/s) with senders 3 % off once the byte boundary's sample is
   compensated; D1's first program stopped at 28 because it was not, a program choice, not an ISA limit
   **[evidence: R037, R038, R039]**. 10BASE-T (6 clocks per bit) is therefore close to, not far beyond, what software does here; D4's case for
   a Manchester assist is weaker than assumed. Runs without edges: HDLC on NRZI goes up to 7 bit times without one
   (six 1s of a flag, seven of an abort) and D1 re-times on every edge: senders -7..+6 % **[evidence: R140-R142]**; USB's
   own case (SE0 on two lines) stays out (C35).
9b. **Follow a foreign clock** (SPI slave, PS/2, I2C slave): the input synchroniser (2 clocks) plus the instructions
   between seeing an edge and moving a reply pin set the speed limit: D1's SPI slave needs a half period of 7 clocks
   (CPHA 0) or 6 (CPHA 1), against 5 / 4 for receiving alone **[evidence: R029]**. A slave that samples a few clocks
   after an edge also tolerates a master that changes data on that edge (L19). Both designs follow the PS/2
   keyboard's clock in both directions **[evidence: R034, R035]**; being the *addressed device* of a bus with commands
   (1-Wire: answer within 1 us of the master's edge) takes 24 words on D1, one loop for both directions, a reset told
   from a slot by a timeout on the low; the host interprets commands and has about 30 us per byte to answer
   **[evidence: R169, R170]**; at one instruction per clock a released line reads
   stale for the synchroniser's depth (L20).
10. **Line coding** for fast protocols: NRZI, bit stuffing, Manchester, CRC. Manchester is done in software on both
    designs: receiving down to 10 clocks per bit, transmitting down to 18 with one byte per word (every half bit
    exact; the byte boundary's instructions must fit in a half bit) **[evidence: R037-R041]**, and down to 8 on D1
    when the host sends half bits and the program only serialises them (8 instructions; the word boundary's 4
    instructions set the limit) **[evidence: R043]**. So 10BASE-T (6 clocks per bit) is 1.33x off on transmit, not 3x.
    For sustained streams the host port binds first: at SCK <= clk/8 it delivers one 32-bit word per 256 clocks at
    best, which is 16 bit times of host-encoded Manchester (sustained only down to 16 clocks per bit) and 8 bit times
    with one byte per word (32); faster rates are bursts of the 4-word FIFO. A line-coding assist therefore matters
    less than host bandwidth or a deeper FIFO. Measured on the pins of both designs (R063, one shared host port):
    words streamed in one WRITE_FIFO frame arrive exactly 256 clocks apart; one word per frame 332; a status poll
    before each write 408 **[evidence: R063]**. A stream with no flow control also needs the host to start early
    enough: the first streamed word lands about 320 clocks after the frame begins, so the program must be preloaded
    with at least 2 words, and a 4-word FIFO absorbs a rate mismatch of only a few words (R063's first attempt). Bit
    stuffing is done in software on D1 both ways (CAN TX R067, CAN RX R071-R104, HDLC RX R140) and NRZI on receive
    (HDLC, R140), with the last level held in the program counter, not in a register **[evidence: R067, R140]**. CRC-8 for 1-Wire is slow enough for software if the instruction set has XOR and
    shift.
11. **Concurrency**: some protocols need two things at once (full-duplex UART, SPI master while listening, several
    buses). Options: several engines, or one engine interleaving. D1 has one engine, so only interleaving, and it is
    enough for a free-running clock beside one timed line (the ISO 7816-3 T=0 reader, model 5). On one engine, interleaving means the side-set field moves the free-running pin (the
    smart card's CLK) on every instruction, so every instruction that can stall (WAIT, PULL on an empty FIFO, PUSH on
    a full one) stops that pin and is forbidden on the main path; edges are found by a `jmp pin` poll instead, and
    the host must keep the FIFO ahead, so the host port bounds latency as well as throughput. Measured: 59 of 64
    words, RTL = model, no card violations, CLKDIV 7-30, each host answer due within 3 etu (17856 clocks)
    **[evidence: R151-R153]**. Two *independent* timed jobs fit when their rates are close: full-duplex UART in 60 words,
    the receive phase kept in the program counter (one copy of the bit loop per quarter bit) while transmit keeps the
    loop's beat; received rate +-3.5 %. A PULL that does not wait is the missing primitive: the host must stream idle
    words **[evidence: R181, R182]**.
11b. **Arbitrate**: send, read back what was sent, and withdraw inside the bit when another sender wins (HDMI CEC,
    I2C multi-master, a full CAN node). The parts are proven (read back, L27; branch on a pin, item 6); the combination
    was tested by model 6 (R159-R160): an HDMI CEC initiator in 43 words, a JMP PIN after every 1 it sends. No new
    hardware is needed; the limit is drift, since a sender that does not follow the other's edges is about 1 % of clock
    away from trouble by the 4th address bit **[evidence: R159, R160]**.
12. **Reprogramming**: loading a new program after manufacture, which is the point of the whole chip. The load path
    uses pins too, so it competes with protocol pins. Switching programs also needs the queues emptied: D1 has no flush
    command, and a 3-word program does it **[evidence: R185]**; and output values left by the last program returned to 0, which
    11 of 28 programs count on **[evidence: R191]**. A loader that reuses the host data pins while engines are
    stopped costs no protocol pins.

## Program size on D1 [evidence: R008-R016]
| Protocol | Instructions | Note |
|---|---|---|
| UART TX 8N1, 115200 | 13 (9 with CLKDIV = 130) | the divider removes the 3-instructions-per-bit cost |
| SPI slave, modes 0-3 (R029) | 14 (CPHA 0) / 11 (CPHA 1) | SCK up to 4.3 / 5 MHz (half period 7 / 6 clocks) |
| UART RX 8N1, 115200 (R027) | 10 | WAIT for the edge, JMP PIN rejects glitches, samples within 1 clock of mid-bit |
| SPI master, modes 0-3 | 11 | the mode is only the side-set values |
| I2C master | 23 | START/STOP flags in the host word; WAIT on SCL for stretching |
| WS2812 (held-out) | 9 | full speed, 1-clock resolution |
| 1-Wire master (held-out) | 21 | CLKDIV = 60, 1 tick = 1 us |
| Manchester transmitter (held-out, R040) | 29 | exact half bits on every path; down to 18 clocks per bit |
| Manchester transmitter, host-encoded half bits (R043) | 8 | a timed serialiser (OUT 1 bit per half bit); down to 8 clocks per bit |
| Manchester receiver (held-out, R037, R039) | 14 / 15 | re-times on every mid-bit edge; 28 clocks per bit, or 10 with the byte boundary compensated |
| DMX512 transmitter (held-out, R055) | 17 | one bit per instruction (delay 238 + 1); break by a JMP loop; one host word per slot |
| JTAG host (held-out, R050, R053) | 26 | the chip walks the TAP (TMS on side-set, TMS 1 on the last bit by a copy of the loop body); one host word pair per scan; 8 clocks per TCK cycle; TDO read at the rise (margin h - 3 clocks) |
| SWD host (held-out, R047) | 29 | JMP PIN on the first ACK bit; host builds requests and parities, sends write data after seeing OK; 6 clocks per SWCLK cycle |
| PS/2 host (held-out, R034) | 26 | CLKDIV = 60; host computes parity and inverts sent data |
| NEC IR transmitter (held-out, R032) | 22 | CLKDIV = 527: the protocol's 562.5 us unit is 64 ticks |
Every program fits 32 instructions; no two fit together. Open-drain protocols send inverted data from the host.

## D1 vs D2 so far [evidence: R007-R023]
| | D1 pio (frozen `e1c89ef`) | D2 pru (frozen `11653de`) |
|---|---|---|
| Local area, whole design (cmos2 / MUX-aware cells) | 9177 / 4877 | 7120 / 3847 (about 78 %) |
| Core / engine alone | 7340 / 3759 | 5871 / 3102 |
| Local logic depth (generic gates) | 46 | 66 (16-bit two-register adder) |
| UART TX | 13 instructions (9 with the divider) | 14 |
| UART RX (B1) | 10, samples within 1 clock of mid-bit, glitch and framing checks | 12 (9 without right-justifying), same tests, same sampling |
| SPI master, modes 0-3 | 11, minimum half period 3 clocks with a zero-delay slave, 4 with 1 clock of margin (R061) | 20, minimum half period 5 clocks, with 3 clocks of margin (R061) |
| I2C master | 23 | not written |
| SPI slave, modes 0-3 (B1) | 14 (CPHA 0) / 11 (CPHA 1); minimum half period 7 / 6 clocks | 12 in every mode; minimum half period 10 / 6 clocks |
| WS2812 (held-out) | 9, one word per LED | 22, two words per LED |
| 1-Wire master (held-out) | 21 (CRC on the host; host inverts data) | 28 of 32 (CRC on the host: on-chip CRC does not fit beside it; data not inverted) |
| NEC IR transmitter (held-out) | 22, CLKDIV = 527 (the NEC unit = 64 ticks), frame and repeat | 32 of 32 (no divider: wait loops of 273 us; 32-bit shift through two registers) |
| PS/2 host (held-out) | 26, 1 us ticks, follows the keyboard's clock with WAIT, inhibits between transactions | 32 of 32; data not inverted; must wait out the synchroniser after releasing CLK |
| Manchester receiver (held-out, B2) | 15 with the byte boundary compensated (R039), down to 10 clocks per bit, byte right-justified | 15; byte pushed in [15:8] (host shifts); down to 10 clocks per bit |
| Manchester transmitter (B2) | 29; every half bit exact (the 8th bit has its own copy for the byte boundary); down to 18 clocks per bit | 22 (R041): no branch on the bit (PIN = not C, then PIN = C); every half bit exact; down to 18 clocks per bit. Shorter than D1 with one byte per word; with host-encoded half bits D1 needs 8 instructions and reaches 8 clocks per bit (R043) |
| SWD host (held-out, B2) | 29 (R047): ACK pushed, JMP PIN on its first bit; write data sent by the host after OK; 6 clocks per SWCLK cycle | 20 (R049) as a generic bit engine with every decision on the host (D1's split: about 33-36 on paper, over 32); 6 clocks per SWCLK cycle; 4-5 host round trips per transaction. D1 under the same split: 13, measured (R052) |
| JTAG host (held-out, B2) | 26 (R050, R053): the chip walks the TAP; 8 clocks per TCK cycle with 1 clock of margin (TDO read at the rise) | 14 (R051) as a bit engine with the host walking the TAP (the chip walking it: about 49 on paper); 9 clocks per TCK cycle; 6 round trips per 32-bit scan. D1 as the same bit engine: 8, measured (R052) |
| DMX512 transmitter (held-out, B2) | 17 (R055): one bit per instruction, break by a loop; one word per slot | 20 (R056): 4 instructions per bit, break and mark after break as single DELAYs; chip-handled |
| MDIO station (held-out, B4) | 26 (R073): MDC on side-set at 2.5 MHz, MDIO released for TA by pin direction, read by IN as MDC rises; one word per frame each way; PHY may be 21 clocks late | 32 of 32 (R074), chip-handled: one shared bit loop shifts r1:r3 as one 32-bit register while it samples the line into r7, a phase counter picks the exit, the read/write decision is what is left of the header word after 14 bits; two words per frame each way; PHY may be 20 clocks late |
| I2S controller (held-out, B4) | 17 (R077: 14; R080 pulls the first frame before any SCK edge): SCK and WS on side-set, SD by OUT; one word per stereo frame; every bit clock exactly 2h; PULL in the frame's last high phase; gap-free down to h = 5 with batched host writes (the host port binds; the program runs at h = 3) | 25 (R079): one loop over two 32-bit shifts (data r1:r5, WS pattern r3:r4 = 0x0001FFFE); two words per frame; gap-free down to h = 11 batched, 13 unbatched (about 2.2x D1: two host words per frame); the program runs at h = 9; must be started with its first frame preloaded (the pull-first fix is about 33 words) |
| CAN 2.0A transmitter (held-out, B4) | 30 (R067): bit stuffing on the chip (the last bit is the program counter, Y counts the run), every bit exactly 480 clocks, ACK read back; CRC on the host | 32 of 32 (R068): stuffing on the chip with no register for the last bit (the bus is read before driving: RX still shows it); every bit exactly 480 clocks; CRC on the host |
| Held-out protocols passed | 11 (all chip-handled) | 11 (9 chip-handled + 2 host-assisted) |
| Real (IHP) timing, 60 MHz | +4.40 ns slack, 10995 cells (R046) | +2.79 ns slack, 8835 cells (R045) |

The pattern: D1's per-instruction delay field, side-set and shift-to-pin OUT make programs about 2x shorter and edges
faster; D2's simpler core is about a fifth smaller but deeper (its adder) and spends instructions on every pin move.
After B1 (R027-R035) both pass the same 4 held-out protocols, but D2 needed all 32 instructions for two of them (NEC
IR, PS/2), so its program memory is a hard ceiling now; D1's largest program is 26 **[evidence: R033, R035]**.
By R074 four D2 programs fill all 32 words (NEC, PS/2, CAN transmit, MDIO), each only after a structural fix (L18),
and D1's largest is 30 (CAN); every program written since R066 passes on both designs chip-handled, but D2 does it
with no word to spare **[evidence: R067, R068, R073, R074]**.
After B2 (R037-R056) both designs pass all 8 held-out models with no RTL change since each freeze, but not in the
same way: D1 handles all 8 on the chip (largest program 29, SWD); D2 handles 6 and passes SWD and JTAG only as a
generic bit engine with the host making the protocol decisions (4-6 host round trips per transaction against 1-2),
because the chip-handled split does not fit 32 words (about 33-36 and 49 on paper). Under the same split D1's
programs are 0.57-0.65x D2's; the gap is widest for fast pin-moving transmitters (WS2812 9 vs 22) and narrowest for
slow fixed-timing ones (DMX512 17 vs 20, UART TX 13 vs 14) **[evidence: R047-R056]**.

Where the 32-word programs stop (R070, R071): a CAN transmitter fits both designs (30 and 32 words) and a
listen-only CAN receiver that destuffs fits D1 (31), but a full CAN node does not fit D1 at all: it needs a resync
timeout (CAN allows 1.58 %; hard sync alone gave 0.5 %, measured), the frame length to place the ACK, and a CRC check
before it, each a counter or an XOR beyond D1's two counters. On D1 the limit is counters, on D2 it is words
**[evidence: R070 (estimate), R071 (measured)]**. R088 traded one job for another: with Y spent on an edge search
instead of the run, D1 resynchronises on every falling edge in 20 words and takes a +-4.5 % rate offset (the most a
50 % sample point allows over CAN's 10-bit edge gap is 5 %), but the host then destuffs and the chip no longer knows
where a frame ends **[evidence: R088]**. *Unit note (R088):* CAN's 1.58 % is a per-node tolerance df, and two nodes
may differ by 2 df, about 3.2 %; the bench's sweeps (perfect receiver, off-rate sender) measure that relative offset,
so R071's +-0.5 % is about df 0.25 %, and the comparisons with 1.58 % written before R088 understate the gap by 2. That is the case D4's assists (edge-tracking clock recovery,
destuffing, CRC) or a larger program memory would have to answer.

Measuring codes (R121-R122): D1 measures pulse lengths well (a count-down on X, 3 clocks per count, pushed at each
edge: SENT's 180-clock tick read to a few clocks, exact down to 10 clocks per tick on the model) but cannot turn a
length into a value on the chip when the unit is set by the sender (SENT's tick comes from each sync pulse: a
division), nor check an XOR CRC. So a code whose symbols are lengths in a sender-set unit is **host-assisted** on
D1: the chip is a timestamper, the host decodes **[evidence: R121]**. A code with a fixed threshold (one length
short, another long, as in DCC or Manchester) is different: a timed poll decides it on the chip, which is the
Manchester receiver's primitive (R037) **[belief, from R037's structure]**. Untested so far: telling *which of two
lines* moved. D1 branches on one pin (JMP PIN) and blocks on one pin (WAIT); a protocol that puts 0s and 1s on two
separate wires (Wiegand) tests whether that is enough. It is not, on paper: with one non-blocking pin test, a
DATA1 pulse can only be waited for, which hangs on a frame of 0s; a second-pin JMP condition would fix it
**[evidence: R127, paper]**. Measured on the reference model with that condition added (R128, test only): 18 words. A frame that ends on *silence* on one line, with a limit on the gap inside it (Modbus RTU), is chip-handled on D1:
after each character a two-stage JMP PIN poll with a counter per stage times t1.5 and t3.5 and pushes marker words,
29 words; the boundaries land at 1.50 and 3.50 characters (0.02-character sweep), senders from 4 % fast to 3 % slow
decode, and the spec's 19200 baud and 256-byte frames pass on the RTL. Where the bit loop's delay sits decides both
the drift between back-to-back characters and the fast-sender margin (C36) **[evidence: R134, R136, R137]**. Next
untested primitive (R138): **NRZI with flag-delimited frames** (bit-synchronous HDLC, as AX.25 uses): a 0 is a
transition and a 1 none, so the data is in the *change* between samples, which D1 cannot XOR; it can keep the last
level in the program counter (two copies of the bit code, as CAN TX keeps its last bit, R067). Frames start and end
on a flag (six 1s) and a seventh 1 aborts, so the run counter has three outcomes (stuff, flag, abort) where CAN's has
two. The FCS-16 needs XOR: host. **Measured (R140-R142):** chip-handled in 39 words: NRZI by the program counter
(a bit window per line level), one run counter for stuff, flag and abort, one RX word per 0 bit holding the run
length before it (so no third counter packs octets); RTL = model word for word; senders -7..+6 %, also after an idle
line with one opening flag; a 256-octet frame at one word per 0 bit keeps up at 640 clocks per bit
**[evidence: R140, R141, R142]**. Next untested primitive (R144): **concurrency** (item 11), which no held-out has
needed yet: ISO 7816-3 T=0 with the design as the reader supplies the card's clock without a break while it times
the I/O line in units of that clock (372 clocks per bit), and must answer a parity error on the same line inside
the character (model 5).

## For the Converge choice: D1 or D2 (summary, R081) [evidence: R007-R080]
**Decided by Yousef, 2026-12-18: D1, with a 64-word program memory (done in R098). D2 is parked.** The summary below
is kept as the record of the evidence.
The choice is Yousef's (GUARDRAILS rule 14). What the evidence says, on the scoring order of PROTOCOL.md:
1. **Held-out protocols (flexibility):** 11 on each, zero RTL change since each freeze. D1: all 11 chip-handled.
   D2: 9 chip-handled, SWD and JTAG only as bit engines with the host making the protocol decisions (4-6 host round
   trips per transaction against 1-2), because the chip-handled split does not fit 32 words.
2. **Designed protocols:** D1 5 (UART TX and RX, SPI master and slave modes 0-3, I2C master); D2 4 (no I2C master
   written).
3. **Hardware:** both meet 60 MHz on the real IHP flow (D1 +4.40 ns, D2 +2.79 ns). D2 is smaller: 8835 cells (13.1 %)
   against D1's 10995 (16.0 %), and about 78 % locally. Neither is near the routing band; the 8x4 tile budget holds
   either with room for a second engine (L4).
4. **Headroom:** D1's largest program is 30 of 32 (CAN), most are 9-26. D2 has five programs at 32 of 32 or over
   (NEC, PS/2, CAN, MDIO, and I2S's start fix at about 33), each fitted only by a structural fix (L18), so any later
   fix (a release, a timeout, a CRC) does not fit. If D2 were chosen, a 64-word memory looks necessary: about 3.3k
   cells on D1's measure (R017), which would roughly close the area gap. D1's own limit showed in R088-R089: a full
   CAN receiver (destuff, resync and ACK) needs a third counter and about 40-45 words, so D1 too would need an
   assist and 64 words for that class. *(R108: superseded. With 64 words, code replaced the counter: 53 words, 64
   with fail-safe recovery, no RTL change, R103-R107.)*
5. **Speed and margins:** D1's side-set and delay field make edges faster and programs about 0.6x D2's; D2's later
   sample points give more read margin at its fastest (SWD 2 clocks, JTAG 5, against D1's 0-1). Streams: D1's 32-bit
   OUT takes one host word per I2S frame, D2's 16-bit PULL two, so D2 streams about 2.2x slower (host-bound).
6. **Clarity:** D2's ISA (registers, ALU, one instruction per clock) reads like a small CPU; D1's (side-set, delay,
   shift windows) is PIO-like and denser. The ALU's advantage stayed theoretical: no program needed it where D1 had
   no equivalent (L18).

## Open questions [belief, to test]
- Is an instruction set with "wait for pin" plus loops enough for every slow protocol? D1 says yes for the five
  tried (three designed, two held-out) **[evidence: R008-R016]**, and for receiving: UART RX on both designs and
  SPI slave on D1 **[evidence: R027-R029]**. A three-way data-dependent decision (SWD's OK / WAIT / FAULT, acted on
within one bit time) fits D1's chip-handled program, not D2's 32 words **[evidence: R047, R049]**. A receiver that
recovers the clock from data with bit stuffing fits D1 only by giving up a job (CAN, R088-R089: two of destuff,
resync, ACK; D2 R091-R092: resync in 30 words, destuffing or the ACK beside it only in 64 words). Still untested:
USB low speed (NRZI as well), and anything faster than 6 clocks per bit. Clock recovery at real rates: D1's
resync receiver keeps 3.2 % down to 20 clocks per bit (CAN 1 Mbit/s is 60; USB low speed's bit time is 40, but
only the bit time: USB's NRZI, the D+/D- pair, SE0 and its 7-bit stuffing gap were not tried) and the exact rate
down to 12 **[evidence: R094]**; D2's keeps 3.2 % down to 30 and is host-bound below (one 16-bit RX word per 16
bits), its timing limit about 20 **[evidence: R095]**. Both cover CAN at 1 Mbit/s (60 clocks per bit at 60 MHz).
- Is several small engines better than one bigger core (D1 vs D2)? Storage now decides part of it (L4): compare
  flip-flops per engine and engine count, as well as flexibility per program and timing at 60 MHz.
- Which line-coding assists give the most new protocols per cell? (R144: bit stuffing and NRZI are now done in
  software, so neither needs an assist; what is still missing is XOR for CRCs: D1's datasheet draft, "Known limits", R143.) Before R067 bit
  stuffing was untested on any design; B4's first new model (CAN 2.0A transmit, R066) tests whether a program can do it at all within 32 instructions:
  on D1 it fits in 30 with no assist (R067: the last bit's value is held in the program counter by two copies of
  the bit code, so one counter suffices for the run) **[evidence: R067]**; on D2 in exactly 32 (R068: the last bit
  is read back from the bus before the next is driven, so no register holds it) **[evidence: R068]**. Both keep the
  state the line already shows out of storage. A receiver that destuffs fits D1 (R071, 31 words, listen-only),
  but with hard sync only: a 0.5 % relative rate offset, where two CAN nodes may differ by about 3.2 % (2 df, df at
  most 1.58 %), because no counter is left for a resync timeout **[evidence: R071]**. A receiver that resynchronises
  on every falling edge fits D1 in 20 words if destuffing moves to the host: 4.5 % relative offset, near the 5 % a
  mid-bit sample allows over CAN's 10-bit edge gap **[evidence: R088]**. Answer for D1: any two of destuffing (with
  the frame end), resynchronisation and the ACK slot, never all three: they need three counters and D1 has two
  (an ACK variant without resync counts about 37 words on paper); a full node needs a third counter and a 64-word
  memory **[evidence: R088 (measured), R089 (paper)]**. D2 resynchronises with the same scheme in 30 words and the
  same 4.5 % (R091): its registers would hold the run and the ACK count, so on D2 the limit is words again
  **[evidence: R091]**.
- Can a program keep a stream with no idle state gap-free (I2S, model R076)? Every protocol so far tolerates a
  pause between words or frames; I2S does not, so a PULL that stalls for host data, or a word boundary path longer
  than a bit path, is an error. Arithmetic (L26): 16-bit stereo is one 32-bit host word per frame on D1 (32 bit
  clocks), two on D2 (PULL takes 16 bits), so the host port bounds the bit clock at 8 clocks per bit clock on D1
  and 16 on D2 (about 234 and 117 kHz sample rates); 48 kHz (about 39) is far from either. **[belief, to test in
  B4]** D1 (R077): yes, in 14 instructions with every bit clock exact; measured with the bench host the fastest
  gap-free bit clock is 10 clocks (batched writes; 12 with one word per write and a poll), against the 8 the port
  alone would allow, so the port plus the host's polling bind, not the engine (h = 3) **[evidence: R077]**. D2
  (R079): yes, in 25 instructions; gap-free down to 22 clocks per bit clock batched (26 unbatched), about 2.2x D1,
  as the arithmetic said: a 16-bit PULL halves the host bandwidth per frame. So for streams the width of the
  host-to-engine word matters as much as the engine **[evidence: R079]**.
- Verification depth (V1, R097-R101), on D1 only: gate-level, random and race checking now beside the directed
  tests. A 14-test GL subset passed on the real 64-word netlist; 2000 random programs and 3000 random host frames
  matched their models with no mismatch; 6 of 7 planted faults were caught (the seventh is equivalent). No RTL fault
  was found, so the directed suite was not hiding one in the engine or the port; formal checking is still untried
  **[evidence: R099, R100, R101]**.
- Can D1 do a full CAN receiver (destuff, resync, ACK) with 64 words and no RTL change? **Yes [evidence: R103,
  R104]**: an unrolled edge search (7 polls, two words each, since JMP tests only pin = 1) stands in for R089's
  timeout counter, so on D1 a counter can be traded for words once the memory has room: 53 of 64 words, exact and
  ACKed from +3.5 % to -4.5 % on the RTL. Safe on a shared bus took 11 more words (64 of 64): a START that waits for
  7 recessive bits, an error word and a drain of the host's queue, because a restart clears only the PC (R105-R107,
  L29). What is still missing is arithmetic: no CRC check (no XOR), so it ACKs a corrupt frame, and past the rate
  limit (+6 %) it ACKs a misread frame early. So "two of three, never all three" (R089) was a 32-word limit; at 64
  words the limits are the memory (full) and the missing XOR.
- Clarity (R110-R113, C0): every D1 program has an exact text form in a PIO-like syntax (labels, `side`,
  `[delay]`, constants), proven by round trips over every builder program and random words, and the main programs
  are `.pio` files the tests check against the builders **[evidence: R111, R112]**. The syntax borrows PIO's look,
  so the differences (8-bit delays, side-set set up by register, blocking `pull`/`push`, no `mov`, `irq`, `.wrap`)
  are written down for readers who know PIO.
- Formal (V2, R115-R118): D1 now has all four kinds of checking. Three property groups are proven by induction on
  the unchanged RTL with `yowasp-yosys`'s built-in SAT (FIFO bounds and status byte; FIFO order and integrity; the
  engine alone with free inputs: fetch, handshakes, stall, stop), each broken by planted faults (10 in all), and
  `test_formal_proofs` runs them with the suite (about 4 s) **[evidence: R115-R118]**. No RTL fault was found; one
  documentation error was (the engine's header says `instr` always holds `imem[pc]`; a host write to the fetched
  word leaves the old one for a clock, R117). The limit is the serial host port: datapath events are tens of clocks
  deep from reset, past what a bounded check from reset reaches (100 steps exhaust the WebAssembly yosys's memory),
  so properties behind the port are proven by induction and their reachability shown by simulation, while a block
  proven alone with free inputs gets real counterexamples within 3 clocks **[evidence: R116, R117]** (L30).
- What a user meets first (H1, T1, R187-R197): a program is usable by a stranger when its file carries registers, word formats and a
  replayed example; a host written from the documents alone then ran on the RTL first time **[evidence: R197]**. Two lines on one
  branch source: possible when one line frames the other **[evidence: R127, R193]** (L33).
- Can the chip be checked with only its host port, as a finished chip must be? **[belief, to test in S1]** Most of the engine should be
  visible, since a driven pin reads its own level back; how long a delay lasts should not be, without a clock on the host's side.
- B3 showed that a passing suite is not the same as robust programs: 7 hidden faults (zero-margin reads, start-up
  pulses) in programs that passed every test, found only by checks the harnesses did not make (L24, L25)
  **[evidence: R058-R064]**.
- Program memory: registers (big, simple) or an SRAM macro (dense, but more flow risk)? Registers are now most of the
  area (L4), so the question is live: shared memory between engines, shallower FIFOs, or a macro.
- Answered: tile count stays 8x4 (Yousef, 2026-12-15).
