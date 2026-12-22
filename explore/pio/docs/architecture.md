# Architecture, and why it looks like this

The [datasheet](info.md) says what the chip does; this page says how it is built, which choices were made on the way,
and what each one cost. Step ids such as R014 point into the [journal](../loop/JOURNAL.md).

## The blocks

```
 host (SPI)            inside the chip                                  protocol pins

 ui_in[2:0] ---> +-----------+ --- program words ---> +---------------+
 SCK MOSI CS_N   | host port |                        |    engine     |
                 | host_spi  | --- 9 registers -----> |  pio_engine   | ---> uio_out  (values)
                 |           |                        |               | ---> uio_oe   (directions)
                 |           | --> TX FIFO 4 x 32 --> | 64 x 24 bits  |
 uo_out[0] <---- |           |                        | of program,   | <--- 2 flip-flops <--- uio_in
 MISO            |           | <-- RX FIFO 4 x 32 <-- | PC X Y OSR ISR|
                 +-----------+                        +---------------+
```

Three files, about 660 lines: [src/project.v](../src/project.v) (top level, registers, FIFOs),
[src/host_spi.v](../src/host_spi.v) (the host port) and [src/pio_engine.v](../src/pio_engine.v) (the engine and its
program memory). There is one clock. The host's SPI lines and the engine pins are both sampled through two flip-flops.

The engine executes one instruction per tick and never overlaps two: an instruction takes 1 + delay ticks whether or
not a jump is taken. Only `PULL` on an empty FIFO, `PUSH` on a full one and `WAIT` take longer. That is what lets a
program's timing be read off its listing. The next instruction is fetched in the clock the current one ends, so the
memory read is not in the same clock as the shift and the pins, and programs see no extra clocks for it.

## What it is made of

Built with the IHP flow (R099): 15765 cells, 2206 flip-flops, 23.2 % of the 8x4 tiles, 3.63 ns of setup slack at
60 MHz. The program memory dominates: 64 x 24 bits is 1536 of those flip-flops, with a
wide read multiplexer on top. Going
from 32 to 64 words took the build from 10995 to 15765 cells and cost 0.8 ns of slack.

## The choices

**An engine for pins, not a small processor.** Two designs were built and measured against the same tests: this one,
in the style of the RP2040's PIO, and a small processor with registers, an adder and pin instructions
([explore/pru/](../explore/pru/)). With 32-word memories (R045, R046, R056, R081):

| | This design | The processor |
|---|---|---|
| Real build | 10995 cells, +4.40 ns | 8835 cells, +2.79 ns |
| Held-out protocols passed, of the first 11 | 11, all handled on the chip | 11, two of them with the host deciding mid-transfer |
| WS2812 / SPI master / SWD | 9 / 11 / 29 words | 22 / 20 / 20 words (SWD with the host deciding) |
| Programs that fill all 32 words | none | 4 |

The processor is a fifth smaller, and its adder never paid for itself: no program needed it where this design had no
equivalent. Protocol programs are mostly pin moves at exact times, and three features make those short:

- **a delay in every instruction** (0 to 255), so waiting costs no words;
- **side-set**: every instruction can also move up to two pins, so a clock moves with its data. Without it SPI was not
  possible at all, because no instruction could move the clock and leave the data pin alone (R010);
- **a clock divider**, so slow protocols count in their own unit (R014).

**64 words.** Yousef chose this at the end of the comparison (R098). It bought whole classes of program: the CAN
receiver that destuffs, resynchronises and acknowledges uses all 64, the smart card reader 59. With 32 words a program
can do two of the three CAN jobs. The sixth address bit went into a bit of `JMP` that had been unused, so every older
program kept its encoding.

**One engine.** Two would fit, but a second needs its own program memory or its own read port, which costs nearly as
much (R017). One engine turned out to manage a free-running clock beside a timed data line (the smart card reader), by
moving the clock on side-set in every instruction. Two independent timed jobs fit too, if their
rates are close: UART sends and receives at once in 60 words (R181), because every pass of the bit loop sends one bit and the
loop exists once per quarter bit of receive phase. The price is words, a receiver without a glitch check, and a host that
must keep sending, idle characters included, since `PULL` waits.

**A register file, not an SRAM macro**, for the program. It is large, but it needs nothing special
from the build flow, and its read is fast enough.

**The host port is SPI.** Three input pins and one output leave all eight bidirectional pins to the protocol. The price
is bandwidth: 32 bits per 256 clocks at best, which limits long streams more than the engine does (R063).

**Side-set acts while an instruction waits.** The first version moved the pins only when the instruction completed, and
I2C locked up: "release the clock, then wait for it to rise" never released it (R013).

## What it cannot do

It tests one pin at a time, cannot divide, has no exclusive-or, and has two counters. Each of these limits was met by a
real protocol; the datasheet's "Known limits" lists them with what was measured. The cheapest one to remove is the
first: a jump on a second pin is an unused encoding, and with it an 18-word Wiegand reader works on the reference model
(R128). It was left out because the instruction set was already frozen.
