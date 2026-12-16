# Fundamentals

What does any chip need to speak a digital protocol it was not designed for? Every architecture is judged against
this list. Reviews update it as evidence comes in; mark each claim as **[given]** (from the rules or the physics),
**[belief]** (reasoned but untested) or **[evidence: Rxxx]**.

*Last reviewed: R012 (2026-12-16).*

## Fixed constraints [given]
- 60 MHz clock (16.6 ns). One bit time is 520 clocks at 115200 baud, 6 clocks at 10 Mbit/s Ethernet,
  40 clocks at 1.5 Mbit/s low-speed USB. Fast protocols leave only a few clocks per bit for any decision.
- 8 inputs, 8 outputs, 8 bidirectional pins (with per-pin output enable), clock, reset. Pins are 3.3V on the board.
- 8x4 tiles, kept on purpose by Yousef (2026-12-15). Core area 1.208e6 um^2 **[evidence: R003]**; D0's 278 cells use
  0.34 % of it. Logic is cheap, storage is not: one D1 engine with its program memory and FIFOs is about 57x D0, an
  estimated 19 % of the core, so about 2 fit before the 40-60 % routing band **[evidence: R007, R010; lesson L4]**.
- The host is the RP2350 on the demo board. It must load programs and exchange data with the chip through the pins.
- Registers do not start at 0: everything needs reset.
- A gds build takes 50 to 80 minutes at D0's size **[evidence: R003-R006]**, so CI feedback arrives one push late.
  CI builds only `src/`, so an `explore/` design has no real slack figure until it is built by the IHP flow.

## Timing the benchmark demands, in 60 MHz clocks [evidence: bench models R001-R005]

| Protocol | Shortest thing to place | Tolerance | Longest wait |
|---|---|---|---|
| UART 115200 | bit = 520 clocks | about +-2 % per frame | stop bit, 520 |
| WS2812 | 0-high 15-33 clocks, 1-high 39-57 | bands 18 clocks wide; bit period 39-111 | reset >= 3000 (50 us) |
| 1-Wire | write-1 low < 900 (15 us), sample at about 900 | a few us | reset 28,800 (480 us) |
| SPI / I2C master | half period chosen by the program (>= 2) | edges must keep data stable across the sampling edge | clock stretching: unbounded, needs wait-on-pin |
| NEC IR (held-out, no model yet) | 560 us = 33,600 | about 10 % | leader 9 ms = 540,000 |
| DMX512 (held-out) | bit 240 (250 kbaud) | +-2 % | break >= 88 us = 5,280 |

Consequences **[belief, from the table]**:
- Waits must span 1 clock to about 540,000 clocks (20 bits). A short delay field in each instruction (PIO has 5 bits)
  cannot do this alone; an engine needs loops over a counter register, a long-wait instruction, or a per-engine
  clock divider. A divider trades resolution (WS2812 needs about 1-clock steps in its 15-57 clock bands) for range,
  so loops or a wide counter are the safer default.
- Edges must land on known cycles: instruction timing must be deterministic, including jumps and loop overhead,
  or a program cannot hit an 18-clock WS2812 band.
- Clock stretching and slave-driven bits (I2C, 1-Wire, PS/2) need **wait for pin level** with no fixed bound,
  ideally with a timeout so a dead bus does not hang the engine.

## Primitives every protocol is built from [belief]
1. **Drive a pin**: set a level, possibly several pins in the same cycle (SPI clock and data together). A clock pin
   must be able to move in the same instruction that shifts data without disturbing other pins: side-set
   **[evidence: R010, R011; L12]**.
2. **Release a pin**: open-drain behaviour for I2C, 1-Wire, PS/2: drive low or let it float (use `uio_oe`).
3. **Sample a pin** at a precise time, and synchronise inputs (2 flops) before using them (L1). A pin the engine drives
   and reads back is seen 3 clocks after the driving instruction (1 to the pin, 2 in the synchroniser)
   **[evidence: R010 loopback]**; an SPI master at a half period of 2 reads MISO wrong, at 3 it works
   **[evidence: R011]**. Programs reading a reply (1-Wire read slot, I2C ACK, SPI MISO) budget for it.
4. **Wait**: a fixed number of cycles (range above), or until a pin condition (edge or level), ideally with a timeout.
5. **Shift**: serialise and deserialise bits in either order (UART LSB first, SPI and I2C MSB first, WS2812 MSB first
   in GRB), any width (8, 9 with parity, 24 for WS2812, 64 for a 1-Wire ROM).
6. **Count and branch**: loops over bits and bytes, decisions on sampled values (ACK/NACK, arbitration). Framing
   events can fall inside a clock already counted as the next bit (L5), so a program's bit counter must allow them.
7. **Move data to and from the host**: FIFOs or a mailbox, plus flow control.
8. **Timing precision**: deterministic instruction timing, so a program's output edges land on known cycles.
9. **Clock recovery**: find bit centres in an incoming stream without a clock (UART RX, USB, Manchester).
10. **Line coding** for fast protocols: NRZI, bit stuffing, Manchester, CRC. Too fast to do bit-by-bit in software
    at 6 to 40 clocks per bit, so these may need small hardware assists. CRC-8 for 1-Wire is slow enough for software
    if the instruction set has XOR and shift.
11. **Concurrency**: some protocols need two things at once (full-duplex UART, SPI master while listening, several
    buses). Options: several engines, or one engine interleaving.
12. **Reprogramming**: loading a new program after manufacture, which is the point of the whole chip. The load path
    uses pins too, so it competes with protocol pins; a loader that reuses the host data pins while engines are
    stopped costs no protocol pins.

## Program size so far [evidence: R008, R011]
- UART TX 8N1 at 115200: 13 instructions, because one bit (521 clocks) needs 3 instructions with an 8-bit delay.
- SPI master, any of the 4 modes: 11 instructions; the mode is only the side-set values.
- Both fit a 32-instruction memory, but not together in one engine. An opt-in per-engine clock divider (1 = full
  speed, so WS2812 keeps its 1-clock resolution) would shrink UART to about 7 instructions; untested.

## Open questions [belief, to test]
- Is an instruction set with "wait for pin" plus loops enough for every slow protocol? (D1 tests this first.)
- Is several small engines better than one bigger core (D1 vs D2)? Storage now decides part of it (L4): compare
  flip-flops per engine and engine count, as well as flexibility per program and timing at 60 MHz.
- Which line-coding assists give the most new protocols per cell?
- Program memory: registers (big, simple) or an SRAM macro (dense, but more flow risk)? Registers are now most of the
  area (L4), so the question is live: shared memory between engines, shallower FIFOs, or a macro.
- Answered: tile count stays 8x4 (Yousef, 2026-12-15).
