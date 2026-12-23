<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.

(R113 draft for D1. It replaces docs/info.md when D1 is promoted to src/, see loop/PROMOTION.md; until then
docs/info.md describes src/.)
-->

## How it works

A protocol emulator: one small programmable engine that speaks a digital protocol by running a program, in the
style of the RP2040's PIO. The chip is not built for any one protocol. UART, SPI and I2C are programs, and so are
seventeen protocols written only after the instruction set was frozen, with no hardware change: 1-Wire, WS2812, NEC
infrared, PS/2 host, Manchester (transmit and receive), SWD host, JTAG host, DMX512, CAN 2.0A transmit, MDIO, I2S,
Modbus RTU receive (frames delimited by silence on the chip), HDLC receive on an NRZI line (flags, bit stuffing
and aborts on the chip), an ISO 7816-3 T=0 smart card reader (it makes the card's clock while it times the data
line in units of that clock), an HDMI CEC initiator (it shares the bus with other senders and withdraws inside the
bit when one of them wins), an HD44780 character display on its 4-bit parallel bus, and SENT receive (there the chip timestamps the edges and the
host decodes them). The chip can also take the other side of 1-Wire, as the device a bus master addresses; that is a
second role, not counted as another protocol.

A host (for example the demo board's RP2350) talks to the chip over a serial SPI port. It loads a program of up to
64 instructions, sets a few registers (which pins the program uses, shift directions, a clock divider), starts the
engine, and then exchanges 32-bit words with it through two 4-word FIFOs. The engine moves the 8 bidirectional pins
`uio[7:0]` with exact, countable timing: **every instruction takes 1 + delay clocks**, so a program's edges land on
clock cycles you can work out from the listing.

Inside the engine: a 6-bit program counter, two 16-bit scratch registers X and Y, a 32-bit output shift register
(OSR, filled from the TX FIFO by `PULL`) and a 32-bit input shift register (ISR, emptied into the RX FIFO by `PUSH`).
Built in the IHP flow it meets 60 MHz with 3.6 ns of setup slack, in 15765 cells (23 % of the 8x4-tile core), and
passes its gate-level test subset. [architecture.md](https://github.com/YousefAlaaeldin/jane-street-asic/blob/main/docs/architecture.md) has the block diagram, the reasons for each choice
and what it cost.

### Pins

| Pin | Use |
|---|---|
| `ui_in[0]`, `ui_in[1]`, `ui_in[2]` | host SPI SCK, MOSI, CS_N (SPI mode 0, MSB first, SCK at most clk/8) |
| `uo_out[0]` | host SPI MISO: the status byte during the first byte of every frame, then data or 0 |
| `uio[7:0]` | engine pins: `uio_out` = values, `uio_oe` = directions (1 = drive). Open drain = keep the value 0 and switch the direction. Inputs pass a 2-flip-flop synchroniser: `IN`, `WAIT` and `JMP PIN` see a pin as it was 2 clocks earlier, and one the engine drives itself 3 clocks after the instruction that drove it |

`ui_in[7:3]` and `uo_out[7:1]` are unused.

### Host commands (one per CS-low frame)

| First byte | Then | Effect |
|---|---|---|
| `0x01` WRITE_IMEM | address, then 3 bytes per instruction (big-endian) | writes instructions; the address auto-increments |
| `0x02` WRITE_REG | index, then 1 byte per register | writes registers; the index auto-increments |
| `0x03` WRITE_FIFO | 4 bytes per 32-bit word (big-endian) | pushes words into the 4-deep TX FIFO; a word sent while it is full is dropped |
| `0x04` READ_FIFO | clock 4 bytes per word | MISO returns RX FIFO words, MSB first (0 when empty); a word is chosen at the SCK fall before its first bit and removed when that bit is clocked, so stopping at a word boundary loses nothing |
| any other, e.g. `0x00` | | nothing; use it to read the status byte |

**Timing, in chip clocks.** SCK low and high for at least 4 each; CS_N low at least 4 before the first SCK rise, high
again no sooner than 4 after the last one, and high for at least 4 between frames. MISO changes up to 3 clocks after SCK
(or, for the first bit, CS_N) falls, since those pins pass a synchroniser. At clk/8 that leaves one clock, 16.7 ns, for the
pads, the board and the host's own setup time, which no simulation here covers: when reading, start at clk/16 or slower.

The status byte is taken when CS_N falls, so polling takes a new frame each time. **Poll in one frame and read in the next.**
In a READ_FIFO frame whose own status byte says the RX FIFO is empty, a word that arrived a moment later may still be
returned and removed; and a 0 read from an empty FIFO looks like a word of 0. There is no RX level: bit 5 promises one
word, bit 6 four.

**Whole units only.** A register, instruction or FIFO word is written when its last bit arrives, not when CS_N rises, and
the next status byte counts it; one cut short by CS_N is dropped. Program addresses use the low 6 bits; writes to
registers above 8 do nothing. The FIFOs can be written and read while the engine is stopped.

Status byte (MISO during the first byte of every frame): bit 0 TX FIFO full, bit 1 TX FIFO empty, `[4:2]` TX FIFO
level (0-4), bit 5 RX FIFO not empty, bit 6 RX FIFO full, bit 7 engine running.

| Register | Bits |
|---|---|
| 0 CTRL | bit 0: run the engine. 0 stops it, with the pins as they are; writing 1 after 0 starts it again from address 0 (it cannot resume), with the divider at the start of its count; writing 1 while it runs does nothing. A restart clears only the program counter and a running delay: X, Y, OSR, ISR, the FIFOs and the pins keep what they had, until reset |
| 1 SETCFG | `[2:0]` SET pin base, `[7:4]` SET pin count (1-8, 0 = 8). Reset: base 0, count 8 |
| 2 OUTCFG | `[2:0]` OUT pin base, `[7:4]` OUT pin count, as SETCFG |
| 3 SHIFTCFG | bit 0: OUT shifts right, taking bits from the LSB end (reset 1); 0 = left, from the MSB end. Bit 1: IN shifts right, new bits entering at the MSB end (reset 1); 0 = left, entering at the LSB end |
| 4 INCFG | `[2:0]` IN pin base: that pin is bit 0 of what `IN PINS` reads, then upward, wrapping past pin 7 |
| 5 SIDECFG | `[2:0]` side-set pin base, `[5:4]` side-set pin count (0 = off, 1, 2), bit 7: side-set drives pin directions instead of values |
| 6 JMPCFG | `[2:0]` the pin `JMP PIN` tests, counted from the IN base |
| 7 CLKDIV_LO, 8 CLKDIV_HI | 16-bit clock divider: 0 or 1 = the engine acts every clock; N = every Nth clock, so each instruction takes (1 + delay) x N clocks. Pins are tested and FIFOs used only on those clocks, `WAIT` included |

After reset the registers without a value above are 0, and all eight engine pins are inputs with the value 0. Reset is
Tiny Tapeout's `rst_n` (low), the clock its `clk`. A reset does not clear the program memory (switching the power on
leaves it undefined). Every pin window and pin index wraps past pin 7 to pin 0. Changing a
window register moves no pin until an instruction uses it.

**Emptying the FIFOs without a reset.** Before a different program, stop the engine, turn side-set off (`02 05 00`), load
and start this one, which discards TX words, the ISR's content included:
`01 00 40 00 60 20 00 00 00 00 01` (`in null, 32`, then `pull` and `jmp 1`). When the status byte says the TX FIFO is empty, stop
the engine and read RX words until bit 5 is 0. The pins do not move; X and Y keep their values.

**The pins keep their values too.** Eleven of the 29 example programs drive a pin before giving it a value, counting on the 0
that reset gives: after a program that left it at 1, I2C would drive its bus high and WS2812 would start with a false pulse. Between programs, stop the engine, load
`01 00 10 01 00 10 00 00 00 00 02` (`set pindirs, 0`, `set pins, 0`, then `jmp 2`, which keeps it out of the old program), set the reset
register values (`02 01 80 80 03 00 00 00 00 00`), start and stop: the pins are as reset leaves them. `tools/protoemu.py`, the host library, does both steps in `run()`.

### Instruction set (24 bits)

`[23:20]` opcode, `[19:12]` delay (0-255 extra clocks), `[11:10]` side-set, `[9:0]` operand. When SIDECFG enables
side-set pins, every instruction also drives them with its side-set bits, already while it waits, so a program can
move a clock pin in the same instruction that shifts data. `PULL` from an empty TX FIFO, `PUSH` to a full RX FIFO
and `WAIT` hold the program until they can complete; from that clock on they take 1 + delay clocks like any other. An instruction written without
`side` drives the side-set pins to 0; it does not leave them alone.

| Opcode | Text | Effect |
|---|---|---|
| 0 JMP | `jmp [cond,] target` | cond: always; `!x` (X == 0); `x--` (X != 0; X is decremented whether or not it jumps, so it ends at 65535); `!y`; `y--`, the same for Y; `pin` (the JMP pin is 1). Target: 6 bits, `{[8], [4:0]}` |
| 1 SET | `set pins\|pindirs\|x\|y, value` | pins or directions through the SET window, or X / Y = value (0-255) |
| 2 PULL | `pull` | OSR = next TX FIFO word (waits while it is empty) |
| 3 OUT | `out pins\|pindirs\|x\|y\|null, n` | shift n bits (1-32) out of the OSR to the OUT window's pins or directions, X, Y or nowhere |
| 4 IN | `in pins\|x\|y\|null, n` | shift n bits (1-32) of the pins (from the IN base), X, Y or zeros into the ISR |
| 5 PUSH | `push` | RX FIFO = ISR, then ISR = 0 (waits while the RX FIFO is full) |
| 6 WAIT | `wait 0\|1 pin index` | wait until input pin (IN base + index) has that level |
| 7-15 | `nop` (15) | no-op, 1 + delay clocks |

**Whole windows.** `SET` and `OUT` to pins or directions write every pin of their window (SETCFG, OUTCFG), whatever n
is: `out pins, 1` through a window of 8 also drives the other seven to 0. Give a window the pins the program means to
drive, and no more (the UART example below can leave the SET window at 8, because it uses no other pin). If side-set and `SET` or `OUT` reach the same pin in one instruction, side-set wins.

**Widths.** X and Y have 16 bits: `OUT` to them keeps the low 16 of its n bits, and `IN` from them gives 0 above bit 15.
`IN PINS` has 8 pins to give, and 0 above bit 7.

**Order.** The bits of one `IN` or `OUT` are never reversed: the window's first pin is the lowest bit, whichever way the
register shifts. Shifting right, eight `in pins, 1` leave the first bit in ISR bit 24 and the last in bit 31;
`in null, 24` after them moves the byte to bits 7-0.

A loop of `JMP x--` runs X + 1 times; `JMP PIN` in a loop with `JMP x--` is a wait with a timeout. A program that
runs past address 63 continues at 0.

### Encoding

What the assembler does, for a host that builds words itself. Word = opcode << 20 | delay << 12 | side << 10 | operand;
a count n of 32 is written as 0. Ignored bits have no effect; write 0.

| Opcode | Operand bits |
|---|---|
| 0 JMP | `[7:5]` condition: 0 `always`, 1 `!x`, 2 `x--`, 3 `!y`, 4 `y--`, 5 `pin`, 6-7 never jump. Target address: bit 5 in `[8]`, bits 4-0 in `[4:0]`; ignored: `[9]` |
| 1 SET | `[9:8]` destination: 0 `pins`, 1 `pindirs`, 2 `x`, 3 `y`. `[7:0]` value |
| 2 PULL | none; ignored: `[9:0]` |
| 3 OUT | `[7:5]` destination: 0 `pins`, 1 `pindirs`, 2 `x`, 3 `y`, 4 `null` (5-7 do the same as 4). `[4:0]` n; ignored: `[9:8]` |
| 4 IN | `[7:5]` source: 0 `pins`, 1 `x`, 2 `y`, 3 `null` (4-7 do the same as 3). `[4:0]` n; ignored: `[9:8]` |
| 5 PUSH | none; ignored: `[9:0]` |
| 6 WAIT | `[7]` level, `[2:0]` pin index; ignored: `[9:8]` and `[6:3]` |

| Text | Word |
|---|---|
| `jmp 0` | `000000` |
| `jmp x--, 37` | `000145` |
| `set pindirs, 1` | `100101` |
| `set y, 255 [3]` | `1033ff` |
| `pull side 1` | `200400` |
| `out pins, 1 [255]` | `3ff001` |
| `out x, 32` | `300040` |
| `in pins, 8` | `400008` |
| `push` | `500000` |
| `wait 1 pin 2 side 2 [1]` | `601882` |
| `nop [9]` | `f09000` |

### Programs as text

Programs are written in a PIO-like text and assembled by `tools/d1asm.py` (`--frame` prints the WRITE_IMEM bytes):
one instruction per line, `[label:] mnemonic operands [side N] [[delay]]`, with `.define` constants and expressions. A `.config` line holds the program's register settings, for example
`.config set=0:3 out=1:1:left in=3:left side=0:1 div=8` (base:count, shift direction; `side=..:dirs` for directions; `jmp=` the JMP
pin; what is not named keeps its reset value), and `--registers` prints it as a WRITE_REG frame.
The syntax looks like RP2040 PIO on purpose, but the meaning is this chip's (8-bit delays, side-set set up by
register, blocking `pull` and `push`, no `mov`, `irq` or `.wrap`). Numbers may be written `0x..` or `0b..`; expressions take `+ - * // %` and
parentheses; `//` divides, so comments start with `;`; `.word value` places any raw 24-bit word. On the command line
`-D NAME=VALUE` replaces a file's `.define`, and `-d` turns hex words back into text. The UART transmitter, 13 instructions:

```
.define CPB 521               ; clocks per bit: 115200 baud at 60 MHz
.define A 256
.define B 256
.define REST CPB - A - B
    set pins, 1               ; idle high, before the pin is driven
    set pindirs, 1
next:
    pull                      ; wait for a byte
    set x, 7
    set pins, 0 [A - 1]       ; start bit (three instructions: one delay reaches only 256 clocks)
    nop [B - 1]
    nop [REST - 1]
bit:
    out pins, 1 [A - 1]       ; data bits, LSB first
    nop [B - 1]
    jmp x--, bit [REST - 1]
    set pins, 1 [A - 1]       ; stop bit; PULL and SET X complete it
    nop [B - 1]
    jmp next [REST - 3]
```

[programming.md](https://github.com/YousefAlaaeldin/jane-street-asic/blob/main/docs/programming.md) shows how to write one for a new protocol, from its timing table to a run on the
reference model. More examples (UART receiver, UART in both directions at once, SPI master in any mode, I2C master with clock stretching, I2C target, WS2812, a full CAN 2.0A
receiver with destuffing, resynchronisation and ACK in 64 instructions, and protocols written only after the
instruction set was frozen: a 1-Wire master (21), an NEC infrared transmitter (22), a PS/2 host (26), a DMX512
transmitter (17), a Manchester receiver that recovers the clock from the data (14) and transmitter (29), an SWD debug
host that branches on the target's ACK (29), a JTAG host that walks the TAP itself (26),
a CAN 2.0A transmitter with bit stuffing (30), an MDIO station (26), an I2S controller (17), a Modbus RTU receiver
that ends frames on silence (29), an HDLC receiver on an NRZI line (39), a smart card reader (ISO 7816-3 T=0, 59),
an HDMI CEC initiator with bus arbitration (43), an HD44780 display controller (41), a 1-Wire device (24) and
a SENT receiver that timestamps every falling edge for the host to decode (12)) are in `programs/`. Each file has
its register settings in its `.config` line, and its header explains them and the host's word format.

### What has been shown to work

Every program is checked in simulation against a cycle-exact reference model of the engine and against
independent protocol models (a UART receiver, SPI and I2C slaves, a 1-Wire device, a keyboard, a JTAG and an SWD
target, a CAN node, an Ethernet PHY's MDIO, an I2S receiver, a smart card, an HDMI CEC bus with a second sender, a
character display, a 1-Wire bus master, and others).

| Protocol | Instructions |
|---|---|
| UART TX / RX, 8N1 at 115200 | 13 / 10 |
| UART, both directions at once, 115200; senders 3.5 % fast to 3.5 % slow | 60 |
| SPI master, modes 0-3 | 11 |
| SPI slave, modes 0-3 | 14 (CPHA 0), 11 (CPHA 1) |
| I2C master (START, repeated START, STOP, ACK, clock stretching) | 23 |
| I2C target (the addressed device): START, STOP, repeated START and every bit on the chip, the host compares the address and chooses the data. SCL is held in every bit and until the host has answered each word, other devices' frames included: masters at 100 kHz, and at 400 kHz when assembled with `-D IDLE=50`, work if they support clock stretching (SCL high for under 8 us in a bit, so not much slower than 100 kHz), at a lower real rate, and a host that stops answering stops the bus | 24 |
| 1-Wire master | 21 |
| WS2812 LED chain | 9 |
| NEC infrared transmitter | 22 |
| PS/2 host | 26 |
| Manchester transmit / receive | 29 / 14; transmit with the host coding the half bits: 8 |
| SWD host (debug probe) | 29 |
| JTAG host | 26 |
| DMX512 transmitter | 17 |
| CAN 2.0A transmitter (bit stuffing, ACK read back) | 30 |
| CAN 2.0A receiver, full: destuffing, resynchronisation, ACK, recovery after errors | 64 |
| MDIO station (IEEE 802.3 clause 22) | 26 |
| I2S controller (16-bit stereo) | 17 |
| SENT receiver (SAE J2716): the chip timestamps every falling edge, the host decodes nibbles and CRC | 12 |
| Modbus RTU receiver: 11-bit characters, frames ended by 3.5 characters of silence, gaps over 1.5 flagged | 29 |
| HDLC receiver on an NRZI line: clock recovered from edges, stuffed 0s removed, flags and aborts found; FCS on the host | 39 |
| ISO 7816-3 T=0 smart card reader: card clock, reset, characters both ways, parity errors signalled and seen; the commands run on the host | 59 |
| HDMI CEC initiator: waits for a free bus, sends, withdraws when it loses arbitration, checks each block's ACK; the host decides on retries | 43 |
| HD44780 character display, 4-bit bus: nibbles, strobe, bus turnaround, busy flag and power-on waits on the chip | 41 |
| 1-Wire device (emulates a DS18B20-like thermometer): resets, presence and bytes both ways on the chip; the host interprets the commands | 24 |

### Known limits

Measured, not guessed: each limit below was met by a real protocol and is recorded with the program that met it.

| Limit | What it rules out | What was measured |
|---|---|---|
| **One pin-branch source.** `JMP PIN` tests one pin (the JMP pin), and only for 1; `WAIT` blocks on any pin with no timeout | a protocol that signals by *which* of two lines moved (Wiegand: a 0 is a pulse on DATA0, a 1 on DATA1) | out of reach on the chip: waiting for a DATA1 pulse hangs on a frame of 0s. A JMP condition on a second pin would fix it: an 18-word Wiegand panel reads H10301 cards exactly on the reference model with that condition added, but the chip does not have it, so this is not counted as a pass. Sampling both lines (`in pins, 2`) and decoding on the host would work for any slow protocol, so it is not counted either. An I2C target must watch two lines as well, and works (24 words): SDA matters only around SCL's edges, so two samples per clock and a timeout replace watching it. It needs a master that keeps SDA for at least 5 clocks (83 ns) after SCL falls; the I2C specification asks 300 ns |
| **No division.** The engine counts, but cannot divide one length by another | lengths measured in a unit the sender sets (SENT: the tick comes from each sync pulse) | the chip timestamps every falling edge (12 words) and the host divides: SENT passes host-assisted. Lengths with fixed thresholds stay on the chip (Manchester receive, Modbus RTU's 1.5- and 3.5-character silences) |
| **No XOR.** No exclusive-or, so no CRC on the chip | checking a CRC before acting on a frame | the host checks Modbus's CRC-16, HDLC's FCS-16 and SENT's CRC-4; the 64-word CAN receiver ACKs a frame before anyone has checked its CRC. NRZI, which is an XOR of two samples, is decoded by the program counter instead: one copy of the bit code per line level |
| **Two counters, 64 words.** X and Y are the only counters | protocols that need a third counter at once | a counter can be traded for words: the full CAN receiver unrolls its edge search and uses 64 of 64 words; the HDLC receiver pushes the run length it already counts instead of packing octets (39 words) |
| **One thread.** One program, so two jobs that run at once must share its instructions | a clock that must never pause while something else waits | the smart card reader makes the card's clock with a side-set pin that every instruction flips, so it uses no delays and no `WAIT`, and takes 59 words. Its clock stops only if `PULL` finds no word or `PUSH` finds no room, so the host must answer a sent character within 3 bit times (17856 clocks, 0.30 ms at 60 MHz): serving the FIFOs every 17000 clocks ran clean, every 24000 stopped the clock. Two independent jobs cost copies of the code: UART in both directions takes 60 words, one bit loop per quarter bit of receive phase; it has no glitch check, needs one idle character after a bad stop bit, and stops receiving if the host stops sending words |
| **Host port.** One 32-bit word per 256 clocks at best (32 bits at clk/8); the test bench's host, which polls the status byte before each word, takes about 408 | receive streams that make one word per bit at under about 408 clocks per bit | the HDLC receiver makes one word per 0 bit: a 256-octet frame ending in 56 zero octets arrives whole at 640 clocks per bit. A program that packs 32 bits per word is bounded by the port below 8 clocks per bit (256 / 32); the I2S controller measured 10 with the bench host |

### How it is verified

[verification.md](https://github.com/YousefAlaaeldin/jane-street-asic/blob/main/docs/verification.md) has the full account: the rules, what each check found, and what is not covered.

Four kinds of checking. The random tests and the formal proofs were each seen to fail on faults planted in a copy
of the design (17 planted faults: 16 caught; the other one behaves exactly like the original). The gate-level run
reuses directed tests that pass only when the netlist matches the model clock for clock.

| Kind | What it checks | Size |
|---|---|---|
| Directed | every program above against a cycle-exact model of the engine (most pin for pin on every clock, some by the words or bytes they return), and against independent models of the device on the other end of the wire | most of the suite's 197 tests (all kinds together take 45 to 60 minutes one after another, about 6 in parallel) |
| Random | random 64-word programs (random configuration, pins and FIFO words) against the model; random host-port frames (writes to a full FIFO, reads from an empty one, frames cut mid-word, restarts, program writes while running) against a model of the host port | 2000 programs and 3000 frames without a mismatch; 40 and 300 in every run |
| Formal | proven for every input sequence, by induction with yosys's SAT solver: the FIFOs never overflow or underflow and the status byte always tells the truth; every word leaves a FIFO unchanged and in order; a stalled instruction changes nothing but its side-set pins, a stopped engine keeps its registers and pins, and only an executed instruction changes them | 3 property files, about 4 s, run with the tests |
| Gate level | 14 model-exact tests, one per kind of program, on the netlist the IHP flow built | 14 of 14 pass |

The formal proofs also pinned down one detail: in the clock after the host writes the instruction the engine is
about to fetch, the engine may still execute the old instruction once. Load programs with the engine stopped, as
the steps below do.

## How to test

The host can be any SPI master (mode 0, SCK at most clk/8, 7.5 MHz with the 60 MHz clock; start slower, see "Timing"); the demo board's RP2350
drives `ui_in` and reads `uo_out`. Example: send "Hi" as UART at 115200 baud on `uio[0]`.

1. Run the chip at 60 MHz and reset it.
2. Stop the engine: `02 00 00`.
3. Load the UART program (`python tools/d1asm.py --frame programs/uart_tx.pio` prints this frame):
   `01 00 10 00 01 10 01 01 20 00 00 10 02 07 1f f0 00 ff f0 00 f0 80 00 3f f0 01 ff f0 00 00 80 47 1f f0 01 ff f0 00 00 60 02`
4. Set registers 1-8 (SET window pin 0 count 8, OUT window pin 0 count 1, both shifts right, no side-set, no
   divider): `02 01 80 10 03 00 00 00 00 00`.
5. Start it: `02 00 01`.
6. Queue the bytes, one per 32-bit word: `03 00 00 00 48 00 00 00 69`. `uio[0]` sends them at 115200 baud, 8N1.
7. Before queueing more, read the status byte (`00`): bit 0 set means the TX FIFO is full.

For a receiving program (UART RX, SPI, I2C reads), read words back with `04` followed by 4 bytes per word, and check
the status byte's bit 5 (RX FIFO not empty) first.

**Is the chip good?** `tools/selftest.py` answers that through the host port, with nothing connected to `uio[7:0]`: reset the chip, then
`selftest.run(Chip(xfer))`, with `Chip` from `tools/protoemu.py`, returns an empty list, or says which answer was wrong. If it raises `NoChip`, look at the
wiring, the clock and the reset first. [verification.md](https://github.com/YousefAlaaeldin/jane-street-asic/blob/main/docs/verification.md) says how much of the
chip it checks.

## External hardware

None to load and run programs: the host port is driven by the demo board. What the engine pins need depends on the
protocol: a 3.3 V USB-serial adapter on `uio[0]` for the UART example; pull-up resistors (for example 4.7 kOhm) on
open-drain buses such as I2C, 1-Wire and PS/2; a CAN transceiver for CAN; a WS2812 LED strip (with a level shifter
if it runs at 5 V) for WS2812; a pull-up to 3.3 V on an HDMI CEC line; an HD44780 character display powered at 3.3 V (a
5 V display drives its data pins at 5 V when it is read, so it needs a two-way level shifter).
