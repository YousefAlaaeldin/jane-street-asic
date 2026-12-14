# Fundamentals

What does any chip need to speak a digital protocol it was not designed for? Every architecture is judged against
this list. Reviews update it as evidence comes in; mark each claim as **[given]** (from the rules or the physics),
**[belief]** (reasoned but untested) or **[evidence: Rxxx]**.

## Fixed constraints [given]
- 60 MHz clock (16.6 ns). One bit time is 520 clocks at 115200 baud, 6 clocks at 10 Mbit/s Ethernet,
  40 clocks at 1.5 Mbit/s low-speed USB. Fast protocols leave only a few clocks per bit for any decision.
- 8 inputs, 8 outputs, 8 bidirectional pins (with per-pin output enable), clock, reset. Pins are 3.3V on the board.
- 8x4 tiles, about 32K IHP cells nominal; real usable logic is lower after clock tree and routing.
- The host is the RP2350 on the demo board. It must load programs and exchange data with the chip through the pins.
- Registers do not start at 0: everything needs reset.

## Primitives every protocol is built from [belief]
1. **Drive a pin**: set a level, possibly several pins in the same cycle (SPI clock and data together).
2. **Release a pin**: open-drain behaviour for I2C, 1-Wire, PS/2: drive low or let it float (use `uio_oe`).
3. **Sample a pin** at a precise time, and synchronise inputs (2 flops) before using them.
4. **Wait**: a fixed number of cycles, or until a pin condition (edge or level), ideally with a timeout.
5. **Shift**: serialise and deserialise bits in either order (UART LSB first, SPI and I2C MSB first), any width.
6. **Count and branch**: loops over bits and bytes, decisions on sampled values (ACK/NACK, arbitration).
7. **Move data to and from the host**: FIFOs or a mailbox, plus flow control.
8. **Timing precision**: deterministic instruction timing, so a program's output edges land on known cycles.
9. **Clock recovery**: find bit centres in an incoming stream without a clock (UART RX, USB, Manchester).
10. **Line coding** for fast protocols: NRZI, bit stuffing, Manchester, CRC. Too fast to do bit-by-bit in software
    at 6 to 40 clocks per bit, so these may need small hardware assists.
11. **Concurrency**: some protocols need two things at once (full-duplex UART, SPI master while listening, several
    buses). Options: several engines, or one engine interleaving.
12. **Reprogramming**: loading a new program after manufacture, which is the point of the whole chip.

## Open questions [belief, to test]
- Is an instruction set with "wait for pin" plus "delay" fields enough for every slow protocol?
- How many engines fit in 8x4 tiles, and is several small engines better than one bigger core?
- Which line-coding assists give the most new protocols per cell?
- Program memory: registers (big, simple) or an SRAM macro (dense, but more flow risk)?
