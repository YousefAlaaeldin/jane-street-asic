# D2 pru: one small deterministic core with I/O instructions

Prototype for direction D2 (see `loop/DIRECTIONS.md`), a timeboxed comparison with D1 (`explore/pio`). The host port
(`src/host_spi.v`), the top level's FIFOs, registers, host commands and pin map are copied unchanged from D1, so only
the core differs. Tests: `bash loop/test.sh explore/pru/test` in WSL. Area: `bash explore/pru/area_sweep.sh`.

**ISA frozen at `11653de` (R022).** Held-out protocols count only while `git diff 11653de -- explore/pru/src` is
empty (`loop/GUARDRAILS.md` rule 6).

## Core

r0-r7 (16 bits, r0 reads as 0), carry C, 8 pins (values and directions). **Every instruction takes exactly 1 clock**,
branch taken or not; only DELAY, WAIT, PULL and PUSH take longer. Unlike D1 there is no delay field and no side-set:
timing and pin moves are separate instructions. Program memory: 32 x 24 bits, the same 768 bits as D1.

Instruction (24 bits): `[23:20]` op, `[19:17]` a, `[16:14]` b, `[13:0]` imm.

| Op | Name | Effect | Status |
|---|---|---|---|
| 0 | `LDI` | r[a] = imm (0-16383) | R019 |
| 1 | `ALU` | r[a] = r[a] op r[b]: add, sub, and, or, xor, mov | R022 |
| 2 | `ADDI` | r[a] = r[a] + signed imm | R019 |
| 3 | `SHIFT` | r[a] shifted by 1 left or right; bit in: 0, C or a pin (synchronised); C = bit out | R020 |
| 4 | `PIN` | one pin's value or direction: clear, set, = C, = not C | R019, R020 |
| 5 | `PINW` | all pins or directions = r[a][7:0], or r[a] = pins (synchronised) | R022 |
| 6 | `BRA` | branch if: always, r[b] == 0, r[b] != 0, C, not C, pin high, pin low | R022: all |
| 7 | `DJNZ` | r[a] = r[a] - 1, branch if the result is not 0 (r[a] = N loops N times) | R019 |
| 8 | `WAIT` | stall until a pin (synchronised) has a level | R022 |
| 9 | `PULL` | r[a] = TX FIFO word [15:0]; stalls while empty | R020 |
| 10 | `PUSH` | RX FIFO = r[a]; stalls while full | R020 |
| 11 | `DELAY` | 1 + imm clocks | R019 |
| 12-15 | reserved | no-op | |

Branch conditions are single-register tests, so the logic in front of the program-memory read stays short.
The executable specification is `test/pruasm.py` (`Core`).

## Programs

| Protocol | Instructions (D1) | Test | Notes |
|---|---|---|---|
| **MDIO station (held-out, B4, R074)**: IEEE 802.3 clause 22 reads and writes | 32 of 32 (D1: 26) | `test_mdio_heldout`, `test_mdio_heldout_exact`, `test_mdio_heldout_negative`, `test_mdio_heldout_margin` | written after the freeze, no RTL change; D1's frames, PHY and checks, chip-handled. MDC 12 clocks high and at least 12 low (2.5 MHz). Two TX words per frame: ST OP PHYAD REGAD and TA's slot (1 0 for a write, 0 0 for a read), then the data (0 for a read); both pulled before the preamble, so no PULL stalls a frame. One bit loop serves the whole frame after the preamble: it shifts r1:r3 out as one 32-bit register (two SHIFTs, carry chained) while it samples MDIO into r7 in the clock before each MDC rise; after 14 bits what is left of r1 is TA's slot (nonzero: write, keep driving; zero: read, release MDIO), then 18 more bits. A phase counter at 1 picks the loop's exit (DJNZ falls through at 1 -> 0, branches at 0 -> 0xFFFF). Two RX words per frame: r7 (a read's data, or a write's own data read back from the line) and r5, whose bit 0 is TA's second bit (the PHY's 0, or 1 from the pull-up when no PHY answers). Margin (measured): a PHY may drive its bit up to 20 clocks after it sees MDC rise (D1: 21) |
| **CAN 2.0A transmitter (held-out, B4, R068)**: base data and remote frames, DLC 0-8, ACK read back | 32 of 32 (D1: 30) | `test_can_heldout_exact`, `test_can_heldout_exact_stuff_after_crc` (R069), `test_can_heldout`, `test_can_heldout_negative` | written after the freeze, no RTL change; D1's frames, receiver and checks, chip-handled with **bit stuffing on the chip**. No register holds the last bit: before driving a bit the program reads the bus (RX), which still shows the last one, and a two-level branch on (C = new bit, RX) picks "same" (DJNZ on the run in r3, falling into a stuff bit = NOT C on the 5th) or "changed" (r3 = 4). The four branch leaves are padded to 3 clocks, every tail is D + 3 and every head A + 5, so every bit, stuff bits and word boundaries included, is exactly 480 clocks. TX word: up to 15 bits with a marker above (the SWD trick), a 0 word ends the frame; CRC on the host. After the frame the pins are read in the middle of the ACK slot and pushed (RX = bit 1). Fills the program memory and ends by wrapping from 31 to 0, which re-sets the idle pin, instead of a jump |
| **DMX512 transmitter (held-out, B2, R056)**: packets of a start code and levels | 20 (D1: 17) | `test_dmx_heldout_exact`, `test_dmx_heldout`, `test_dmx_heldout_negative` | written after the freeze, no RTL change; D1's word format, monitor and tests, framing on the chip (chip-handled); a data bit is SHIFT, PIN = C, DELAY 236, DJNZ (240 clocks); the break and the mark after break are one 14-bit DELAY each (5633 and 768 clocks), where D1 needs a loop; RTL = model clock for clock |
| **JTAG host (held-out, B2, R051)**: reset, IR and DR scans | 14, 15 with a DELAY (D1: 27, but a different split) | `test_jtag_heldout`, `test_jtag_heldout_fast_and_negative` | written after the freeze, no RTL change. Walking the TAP on the chip, as D1 does, counts to about 49 words here on paper, so this is a bit engine and the host walks the TAP: a TX word holds up to 7 TCK cycles as (TMS, TDI) pairs with an end marker, an RX word their TDO bits; TDO is read in TCK's high phase (it changes only after a fall). The host's encoding (`jtag2_cycles`, `jtag2_words`, `jtag2_tdo`) is shared by the RTL test and the model check (C20). D1's script and checks; one host round trip per 7 cycles (6 per 32-bit scan, against D1's 1). Down to 9 clocks per TCK cycle (D1: 8), and there with 5 clocks of margin for the target's output delay (R058 `test_jtag_heldout_margin`: passes 5 late, fails 6; D1 has 1 at 8) |
| **SWD host (held-out, B2, R049)**: line reset, DP and AP reads and writes, ACK OK / WAIT / FAULT | 20, 22 with a DELAY per phase (D1: 29, but a different split) | `test_swd_heldout`, `test_swd_heldout_fast_and_negative` | written after the freeze, no RTL change. D1's split (the chip reads an OK read's data phase itself) counts to about 33-36 words here on paper (16-bit PULL/PUSH, one instruction per SWCLK edge), so the program is a generic bit engine instead: a TX word is either n <= 14 bits to drive or n bits to read with SWDIO released (pushed in the top of a 16-bit RX word); a marker bit above the data ends each loop without a counter (shift right until 0). The host does every SWD decision after reading the ACK, with SWCLK held low meanwhile (SWD allows it): about 4-5 host round trips per transaction against D1's 1-2. D1's script, checks and hand count of SWCLK rises; down to 6 clocks per SWCLK cycle (high 1 clock), the same as D1, and there with 2 clocks of margin for the target's output delay (R058 `test_swd_heldout_margin`: passes 2 late, fails 3 by contention; D1's programs have 0 at 6) |
| **Manchester transmitter (held-out, B2)**, IEEE 802.3 convention | 22 (D1: 29) | `test_manchester_tx_heldout`, `test_manchester_tx_fast_and_negative` | written after the freeze, no RTL change; D1's word format and tests; no branch on the bit value: SHIFT puts the bit in C, then PIN = not C (first half) and PIN = C (second half), so 0s and 1s share one code path (D1 needs a copy per bit value and one for the 8th bit); the start bit is that code entered with C = 1; the byte boundary has its own shorter DELAY; every half bit exact, down to 18 clocks per bit (3.3 Mbit/s, the same as D1) |
| **Manchester receiver (held-out)**, IEEE 802.3 convention | 15 (D1: 14) | `test_manchester_rx_heldout`, `test_manchester_rx_heldout_limits_and_negative` | written after the freeze, no RTL change; D1's method (sample at 3/4 bit, WAIT or poll with a timeout for the mid-bit edge, re-time on it); the byte is pushed in [15:8] (the host shifts: right-justifying would not fit the window at a byte boundary), and the boundary path has its own shorter DELAY; down to 10 clocks per bit (6 Mbit/s) with senders 3 % off |
| **PS/2 host (held-out)**: reads a keyboard, sends commands | 32 of 32 (D1: 26) | `test_ps2_heldout`, `test_ps2_heldout_inhibit`, `test_ps2_heldout_negative` | written after the freeze, no RTL change; the same transactions and tests as D1, with CLK held low between them; sends data as is (PIN direction = not C), parity from the host; after releasing CLK it waits 5 clocks so the synchroniser shows the release before the first WAIT for a falling edge (at one instruction per clock that WAIT otherwise passes at once); fills the whole program memory. Open-drain discipline (R064): every test of it fails if the program ever turns the pin's driver on with value 1 |
| **NEC IR transmitter (held-out)**, frames and repeat codes, active high | 32 of 32 (D1: 22) | `test_nec_heldout`, `test_nec_heldout_negative` | written after the freeze, no RTL change; no divider, so every wait is a loop of 16385-clock iterations (2 per NEC unit: 546 us, 2.9 % short, inside every band); r3:r2 shift as one 32-bit register (two SHIFTs per bit, carry chained); the stop mark is the bit-mark code with no bits left; host sends a control word, then two 16-bit halves; every run equals its hand-counted clocks and the model's. Fills the whole program memory |
| **1-Wire master (held-out)**, reset/presence, byte slots | 28 (D1: 21) | `test_onewire_heldout`, `test_onewire_heldout_negative` | written after the freeze, no RTL change; no divider, so delays are in clocks (60 per us); PIN = not C on the direction means the host sends data as is; CRC-8 on the chip would need about 9 more instructions and does not fit. Open-drain discipline (R064): every test of it fails if the program ever turns the pin's driver on with value 1 |
| **WS2812 (held-out)**, 60 MHz, two words per LED ((G << 8) \| R, then B << 8) | 22 (D1: 9) | `test_ws2812_heldout`, `test_ws2812_heldout_negative` | written after the freeze, no RTL change; per bit PIN high, SHIFT, DELAY, PIN = C, DELAY, PIN low, DELAY, DJNZ: 75 clocks; two copies of the bit loop because PULL loads 16 bits |
| SPI slave, modes 0-3, MSB first, 8-bit words | 12 (D1: 14 / 11) | `test_spi_slave_modes`, `test_spi_slave_min_half_and_negative` | written after the freeze, no RTL change; the same pins, frames and replies as D1 (host queues byte << 8); MISO by SHIFT into C and PIN = C; minimum half period 10 clocks for CPHA 0 (D1: 7), because 7 one-clock instructions run between a byte's last trailing edge and the next MISO bit; 6 for CPHA 1 (D1: 6). MISO (R062, `test_spi_slave_miso_released_until_selected`): undriven from reset until CS_N first falls, by reordering (same size and speed); before, it was driven from the first clock, which a second slave on the bus would fight. Not released between frames: the program does not watch CS_N while it follows SCK, so that needs the host to mark each frame's last byte (on paper about 4-6 more instructions and, in CPHA 0, a slower first bit of the next byte) |
| UART RX 8N1, 115200 at 60 MHz (521 clocks per bit) | 12 (D1: 10) | `test_uart_rx_exact`, `test_uart_rx_baud_tolerance`, `test_uart_rx_negative` | written after the freeze, no RTL change; the same tests and RX word as D1 (data [7:0], stop bit [8]); WAIT, DELAY, BRA on the pin rejects a glitch, then DELAY / SHIFT from the pin / DJNZ per bit, within 1 clock of mid-bit; 3 of the 12 instructions right-justify the 16-bit register (9 if the host takes bits [15:7]) |
| SPI master, modes 0-3, MSB first, 8-bit frames | 20 (D1: 11) | `test_spi_master_modes`, `test_spi_master_min_half_and_negative` | the mode is the instruction order and edge levels (D1: 4 side-set bits); minimum half period 5 clocks (D1: 3); the host sends each byte as byte << 8. Start-up (R059, C22): SCK idle and CS high are set before those pins are driven; the old order drove CS low for 2 clocks at start and, in modes 2 and 3, raised SCK while CS was low (a clock edge a slave could take as a bit); a frame now returns to the CS-high instruction, 1 clock longer between frames. Margin (R061, `test_spi_master_margin`): at the minimum half period 5 a slave may answer 3 clocks late (4 fails), all 4 modes; D1 has 0 at its minimum 3 and 1 at 4 |
| UART TX 8N1, 115200 at 60 MHz (521 clocks per bit) | 14 (D1: 13, 9 with its divider) | `test_uart_tx_exact` | per bit: SHIFT into C, PIN = C, DELAY, DJNZ; the last bit leaves through a NOP so it is as long as the others. Start-up (R059, C22, `test_startup_idle_levels`): the value is set before the pin is driven; the old order drove it low for 1 clock at start |

## Measurements

| Step | Tests | Top cells (cmos2 / MUX-aware) | Core alone (cmos2 / MUX-aware) | Depth | Notes |
|---|---|---|---|---|---|
| R075 | 53/53 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: start-up check (L25) of the CAN and MDIO programs (`test_startup_idle_levels_b4`) |
| R074 | 52/52 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: MDIO station held-out program (32 of 32 instructions, chip-handled) |
| R069 | 48/48 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: CAN stuff bit after the last CRC bit checked clock for clock |
| R068 | 47/47 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: CAN 2.0A transmitter held-out program (32 instructions, stuffing on the chip) |
| R064 | 44/44 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: open-drain discipline checked in every 1-Wire and PS/2 test |
| R063 | 43/43 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: host-port word rate on the pins, the same as D1 (one port) |
| R062 | 42/42 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: SPI slave leaves MISO undriven until first selected (reordered, same size) |
| R061 | 41/41 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: SPI master margin with the slave late (3 clocks at the minimum half period 5) |
| R059 | 40/40 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: start-up check of every idle-level program on the RTL from reset (C22); UART TX and SPI master fixed by reordering, same sizes |
| R058 | 38/38 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: sample-margin tests with the bench target's output late: SWD 2 clocks of margin at 6 clocks per cycle, JTAG 5 at 9 |
| R056 | 36/36 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: DMX512 transmitter held-out program (20 instructions) |
| R051 | 33/33 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: JTAG host held-out program (bit engine, 14 instructions) |
| R049 | 31/31 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: SWD host held-out program (bit engine, 20 instructions) |
| R041 | 29/29 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: Manchester transmitter held-out program |
| R038 | 27/27 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: Manchester receiver held-out program |
| R035 | 25/25 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: PS/2 host held-out program |
| R033 | 22/22 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: NEC IR held-out program |
| R031 | 20/20 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: SPI slave program, modes 0-3 (B1) |
| R028 | 18/18 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: UART RX program (B1) |
| R025 | 15/15 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: 1-Wire held-out program |
| R023 | 13/13 | 7120 / 3847 | 5871 / 3102 | 66 | no RTL change since the freeze: WS2812 held-out program |
| R022 | 11/11 | 7120 / 3847 | 5871 / 3102 | 66 | + ALU (add, sub, and, or, xor, mov), PINW, WAIT, BRA on a pin: ISA complete. Depth 66: yosys merges ADD, SUB and ADDI into one 16-bit two-register adder (a ripple chain in generic gates, L11) |
| R021 | 9/9 | 6144 / 3374 | 4844 / 2611 | 48 | no RTL change: SPI master program |
| R020 | 7/7 | 6144 / 3374 | 4844 / 2611 | 48 | + SHIFT, PIN = C, BRA on C, PULL/PUSH: FIFOs now in use, so comparable with D1's 9177 / 4877 (top) and 7340 / 3759 (engine): about 67-69 % of D1. Deepest path: register read, 16-bit ripple add, register |
| R019 | 5/5 | 5157 / 2834 | 4595 / 2512 | 46 | ISA subset; no PULL/PUSH yet, so the synthesizer removes most of the unused FIFO logic: not yet comparable with D1's 9177 / 4877. Deepest path: register read, 16-bit ripple add, register |
