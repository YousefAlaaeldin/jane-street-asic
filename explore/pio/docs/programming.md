# Writing a program for a new protocol

This guide goes from a protocol's timing table to a program that runs, on one real example: WS2812 LEDs, a protocol the
chip was not designed for. The instruction set, the registers and the host commands are in the
[datasheet](info.md); this page is about how to use them. Its listing, simulation and frames are checked by a test
(`test_programming_md_examples`).

## 1. Decide who does what

The engine is good at time and pins; the host is good at arithmetic and decisions that can wait. Put on the chip what
must happen within a few bit times, and leave the rest to the host:

| On the chip | On the host |
|---|---|
| every edge, every sample, start and stop conditions, bit stuffing, timeouts | byte values, parity, CRCs, command tables, retries |
| a decision that changes the next few bits (an SWD target's ACK, a lost CEC arbitration) | a decision that changes the next transfer |

The chip has no exclusive-or and no division, so CRCs always go to the host.

For WS2812 the host sends one 32-bit word per LED, `0x00GGRRBB`, and the chip makes the pulses.

## 2. Turn the timing table into clocks

At 60 MHz a clock is 16.7 ns. A WS2812 bit is a high pulse then a low one: short high for a 0, long high for a 1.
Both start high and end low, so a bit splits into three parts, and only the middle one depends on the data:

| Part | Pin | Clocks | Time |
|---|---|---|---|
| T1 | 1 | 24 | 400 ns |
| T2 | the data bit | 24 | 400 ns |
| T3 | 0 | 27 | 450 ns |

A 0 is high for 24 clocks, a 1 for 48. Aim for the middle of each allowed band, not its edge.

If the protocol is slow, set the clock divider to its own time unit first. With CLKDIV 60 a tick is 1 us and a 1-Wire
slot is written in microseconds; with 527 the unit of an infrared remote is 64 ticks. Then one delay (up to 255 ticks)
covers most waits, and X and Y stay free for data.

## 3. Write it

Every instruction takes 1 + delay clocks, so `[T1 - 1]` makes an instruction last T1:

```
.define T1 24
.define T2 24
.define T3 26

    set pindirs, 1
led:
    pull                      ; next LED: 0x00GGRRBB
    out null, 8               ; drop the unused top byte
    set x, 23                 ; 24 bits
bit:
    set pins, 1 [T1 - 1]
    out pins, 1 [T2 - 1]      ; the data bit
    set pins, 0 [T3 - 1]
    jmp x--, bit              ; one more low clock: 27
    jmp led
```

Nine words. The file is `programs/ws2812.pio`. The jump back costs one clock, so T3 is 26 and the low part lasts 27:
count the loop's own instructions into the part where they do no harm.

## 4. Choose the registers

The program names windows of pins; the registers say where they are. This one drives pin 0 and sends the most
significant bit first, so OUT shifts left:

| Register | Value | Meaning |
|---|---|---|
| 1 SETCFG | `0x80` | SET window from pin 0, 8 pins: `set pindirs, 1` makes pin 0 an output and the other seven inputs, which nothing else here uses |
| 2 OUTCFG | `0x10` | OUT window: pin 0, 1 pin |
| 3 SHIFTCFG | `0x02` | OUT shifts left |
| 4-8 | 0 | no input, no side-set, no divider |

As one host frame: `02 01 80 10 02 00 00 00 00 00`.

## 5. Try it without a chip

`test/pioasm.py` holds the assembler and a model of the engine that is exact to the clock. From the folder that
contains `test/` and `programs/`, with no simulator installed:

```python
import sys
sys.path.insert(0, "test")
import pioasm as pa

words, labels = pa.assemble_text(open("programs/ws2812.pio").read())
eng = pa.Engine(words, out_count=1, shift_right=False, fifo=[0x00800001, 0x00000000])
runs = []                                     # [level, clocks] of pin 0
for _ in range(3700):
    eng.step()
    level = eng.pins_out & eng.pins_oe & 1
    if runs and runs[-1][0] == level:
        runs[-1][1] += 1
    else:
        runs.append([level, 1])
print(len(words), "words")
print("first bits: ", runs[1:7])
print("LED to LED: ", runs[47:51])
```

It prints:

```
9 words
first bits:  [[1, 48], [0, 27], [1, 24], [0, 51], [1, 24], [0, 51]]
LED to LED:  [[1, 48], [0, 31], [1, 24], [0, 51]]
```

The first bit is a 1 (48 high, 27 low), the next two are 0s. The low before the second LED is 4 clocks longer: the four
instructions from `jmp led` to `set x`. WS2812 allows that. Look for this path in every program: what runs once per
word or per frame is where the timing goes wrong.

For the hardware itself, `test/test.py` runs the RTL against models of the device on the other end; `ws2812_run` there
is a short one to copy.

The model's arguments are the registers under other names. Left out, they have the values after reset:

| Register | `Engine(...)` arguments |
|---|---|
| 1 SETCFG | `base`, `count` |
| 2 OUTCFG | `out_base`, `out_count` |
| 3 SHIFTCFG | `shift_right`, `in_right` (True or False) |
| 4 INCFG | `in_base` |
| 5 SIDECFG | `side_base`, `side_count`, `side_dirs` (True: side-set moves directions) |
| 6 JMPCFG | `jmp_pin` |
| 7, 8 CLKDIV | `clkdiv`, the whole number |

`fifo` is the list of words the host sends; unlike the chip's FIFO it may be longer than 4. Words the program pushes
are in `eng.rx`; at 4 the program waits, so take them out with `eng.rx.pop(0)`. For an input, pass `pins_in`, a function
that gives the 8 pins' levels in clock `t`. It is what the engine sees after the synchroniser, so for a signal `wire(t)` at the
chip's pins write `pins_in=lambda t: wire(t - 2)`.

## 6. Load and run

`python tools/d1asm.py --frame programs/ws2812.pio` prints the frame that loads the program. Then the order is always:
stop (`02 00 00`), load, registers, start (`02 00 01`), data. Read the status byte before writing: a word sent to a
full FIFO is dropped.

`tools/protoemu.py` does all of this, and what a second program needs after the first: empty FIFOs and released pins. It needs
one function from you, `xfer(data)`, which sends the bytes in one SPI frame and returns the bytes that came back:

```python
import sys
sys.path[:0] = ["test", "tools"]
import pioasm as pa
from protoemu import Chip

text = open("programs/uart_tx.pio").read()
chip = Chip(xfer)
chip.run(pa.assemble_text(text)[0], pa.config_registers(text))
chip.send(b"Hi")
```

The registers come from the program's `.config` line; write one in yours. To replace a `.define`, as `-D IDLE=50` does on the command
line, give both functions the new value: `pa.assemble_text(text, {"IDLE": 50})`, `pa.config_registers(text, {"IDLE": 50})`. `chip.receive(n)` waits for n words. A chip that does not answer raises `NoChip`. The library also
compiles with MicroPython's compiler, for the demo board, but has not been tried on one; the assembler does not run there, so give the board the words
and registers that `tools/d1asm.py` prints. In simulation one session ran SPI, UART, I2C, WS2812 and UART again on the same pins
after a single reset, each against a model of its partner.

## Techniques

| To do this | Write |
|---|---|
| Move a clock and data together | side-set: every instruction carries up to 2 extra pins (`programs/spi_master.pio`) |
| Drive an open-drain line | keep the value 0 and switch the direction: `set pindirs, 1` pulls low, `0` releases (`programs/onewire.pio`) |
| Wait for a pin with a timeout | `set x, N`, then a loop of `jmp pin` and `jmp x--`; `wait` has no timeout |
| Wait longer than 256 ticks | raise the clock divider, chain `nop [255]`, or loop: `set x, N` then `jmp x--` to itself with a delay, (N + 1) x (1 + delay) ticks |
| Load a number over 255 | send it from the host: `pull`, then `out x, 16` (`programs/iso7816_reader.pio`) |
| Do two timed jobs at once | let one set the loop's beat, and copy the loop once per phase of the other (`programs/uart_duplex.pio`) |
| Watch a second line although `jmp pin` tests one | branch on the clock, sample the other line at both of its edges, and let the host compare the samples; a long silence is an event too (`programs/i2c_target.pio`) |
| Find a bit's middle in a stream without a clock | wait for an edge, then count to the middle; re-time on every edge (`programs/manchester_rx.pio`) |
| Remember a bit without a register | have two copies of the code, one per value: the program counter is the memory (`programs/can_tx.pio`) |
| Keep a clock running while doing something else | put it on side-set and flip it in every instruction; then use no `wait` and no delays (`programs/iso7816_reader.pio`) |
| Save a counter | send the host the count you already have, and let it expand the data (`programs/hdlc_rx.pio`) |

## Before calling it done

Each of these comes from a real fault met while writing these programs, several of them after the tests had passed.

- **Set the value before the direction.** `set pins, 1` then `set pindirs, 1`. The other order drives a low for one
  clock, which a UART receiver takes for a start bit.
- **Give a window only its own pins.** `SET` and `OUT` write every pin of their window: with a window of 8, `set pins, 1`
  also puts 0 on the other seven, chip selects included.
- **Count the synchroniser.** `wait` sees an edge 2 clocks late, and a pin the program just drove is read back
  3 clocks later. A line you have just released still reads low: wait a fixed time before testing it.
- **Leave a margin on both sides.** Run it with the other end's clock 1 % fast and 1 % slow. A wait programmed at
  exactly the minimum fails one of them.
- **Let the host be late.** `pull` on an empty FIFO and `push` on a full one stop the program with the pins held. Check
  that the protocol survives that, or tell the host its deadline.
- **Plan the way back from an error.** Stopping and starting resets the program counter, not the FIFOs, X, Y or
  the shift registers: the next run finds the words, and the half-filled ISR, that the last one left.
