# D1 pio: small programmable state machines

Prototype for direction D1 (see `loop/DIRECTIONS.md`). Same top module and ports as `src/`, so it can be promoted
unchanged. Tests: `bash loop/test.sh explore/pio/test` in WSL. Area: `bash loop/synth.sh explore/pio/src
tt_um_yousefalaaeldin_protoemu`. Gate level (R097): the GL job (`gds_explore -f gl_test=true`) runs only
`GL_TESTS` from `test/Makefile`, 14 fast model-exact tests, one per program class (`make GL_SUBSET=yes` runs the
same subset at RTL, about 8 s). Random programs (R100): `test_random_programs_differential` runs 40 random 64-word
programs (random config, input pins and FIFO words) against the model clock for clock, with a coverage gate;
`PIO_RANDOM_PROGRAMS=2000 PIO_RANDOM_SEED=1` ran 2000 with no mismatch. Random host frames (R101):
`test_random_host_frames` runs 300 random host-port frames (TX writes while full, RX reads while empty, frames cut
mid-word, stop and restart, clock divider, program writes while running, unknown commands, SCK at clk/8 to clk/12)
with an echo program, and checks every status byte, MISO byte and RX word against a transaction-level model, with a
coverage gate (`PIO_HOST_FRAMES`, `PIO_HOST_SEED`); `test_read_empty_push_race` sweeps an engine PUSH across the
first word of a read that found the RX FIFO empty, one clock at a time (the word must come out exactly once).
Formal (R115-R118): three property files proven by induction, run with the suite by `test_formal_proofs`; see
"Formal checks" below.

**ISA frozen at `c09d6df` (R098, 64-word program memory).** The first freeze was `e1c89ef` (R014); every held-out program written under it re-passes
unchanged on the 64-word RTL (R098), so its credit carries over. From R098 on, held-out protocols count only while
`git diff c09d6df -- explore/pio/src` is empty (`loop/GUARDRAILS.md` rule 6). D1 is the Converge design
(Yousef, 2026-12-18).

## Pins

| Pin | Use |
|---|---|
| `ui_in[0]`, `ui_in[1]`, `ui_in[2]` | host SPI SCK, MOSI, CS_N (mode 0, MSB first, SCK at most clk/8) |
| `uo_out[0]` | host SPI MISO: the status byte during the first byte of every frame, then 0 |
| `uio[7:0]` | engine pins: `uio_out` = values, `uio_oe` = directions (1 = drive). Open drain = keep the value 0 and switch the direction. `uio_in` is synchronised (2 flip-flops): a pin the engine drives and reads back is seen by `IN` 3 clocks after the instruction that drove it |

The host port is a serial SPI slave so that the RP2350's hardware SPI can load programs and leave most pins free for
protocols. `ui_in[7:3]` and `uo_out[7:1]` are unused so far.

## Host commands (one per CS-low frame)

| First byte | Then | Effect |
|---|---|---|
| `0x01` WRITE_IMEM | address, then 3 bytes per instruction (big-endian) | writes instructions, address auto-increments |
| `0x02` WRITE_REG | index, then 1 byte per register | writes registers, index auto-increments |
| `0x03` WRITE_FIFO | 4 bytes per 32-bit word (big-endian) | pushes words into the 4-deep TX FIFO; a word sent while it is full is dropped |
| `0x04` READ_FIFO | clock 4 bytes per word | MISO returns RX FIFO words, MSB first (0 when empty); a word is removed when its first bit is clocked, so stopping at a word boundary loses nothing |
| any other, e.g. `0x00` | | nothing; use it to read the status byte |

Status byte: bit 0 TX FIFO full, bit 1 TX FIFO empty, `[4:2]` TX FIFO level (0-4), bit 5 RX FIFO not empty,
bit 6 RX FIFO full, bit 7 engine 0 running.

| Register | Bits |
|---|---|
| 0 CTRL | bit 0: run engine 0. Writing 1 after 0 restarts it at PC 0; 0 freezes it (pins keep their values) |
| 1 SETCFG | `[2:0]` SET pin base, `[7:4]` SET pin count (1-8, 0 = 8). Reset value: base 0, count 8 |
| 2 OUTCFG | `[2:0]` OUT pin base, `[7:4]` OUT pin count, as SETCFG |
| 3 SHIFTCFG | bit 0: OUT shifts right, taking bits from the LSB end (reset 1); 0 = left, from the MSB end. Bit 1: IN shifts right, new bits entering at the MSB end (reset 1); 0 = left, entering at the LSB end |
| 4 INCFG | `[2:0]` IN pin base: pin base is bit 0 of what IN reads, then upward, wrapping past pin 7 |
| 5 SIDECFG | `[2:0]` side-set pin base, `[5:4]` side-set pin count (0 = off, 1, 2), bit 7: side-set drives pin directions instead of values |
| 6 JMPCFG | `[2:0]` the pin `JMP` condition 5 tests, relative to the IN base |
| 7 CLKDIV_LO, 8 CLKDIV_HI | 16-bit clock divider: 0 or 1 = the engine acts every clock; N = it acts on every Nth clock, so every instruction takes (1 + delay) x N clocks |

## Instruction set (24 bits)

`[23:20]` opcode, `[19:12]` delay, `[11:10]` side-set, `[9:0]` operand. **Every instruction takes 1 + delay
clocks**, whether a jump is taken or not, so a program's edges land on cycles you can count. The exceptions: `PULL`
from an empty TX FIFO, `PUSH` to a full RX FIFO and `WAIT` wait (their delay starts once they complete). Program
memory: 64 instructions (R098; 32 until then).

**Side-set:** when SIDECFG enables 1 or 2 side pins, every instruction also drives them (values, or directions) with
its `[11:10]` bits, in the clock it takes effect, and already while it waits; side-set wins over SET/OUT on a shared
pin. This lets a program move a clock pin in the same instruction that shifts data (SPI), or release SCL and wait
for it to rise in one instruction (I2C clock stretching).

| Opcode | Name | Operand | Effect |
|---|---|---|---|
| 0 | `JMP` | `[7:5]` cond, target = `{[8], [4:0]}` (R098: bit 8, unused before, is target bit 5, so every 32-word program keeps its encoding) | cond 0 always; 1 if X == 0; 2 if X != 0, and X is decremented either way; 3 if Y == 0; 4 if Y != 0, Y decremented either way; 5 if the JMP pin is 1; 6-7 never |
| 1 | `SET` | `[9:8]` dest, `[7:0]` value | dest 0 pins, 1 pin directions: value bits `[count-1:0]` go to pins `base .. base+count-1`, wrapping past pin 7, other pins unchanged; dest 2 X = value; 3 Y = value (X, Y are 16 bits, SET loads 0-255) |
| 2 | `PULL` | unused | OSR (32 bits) = next TX FIFO word; waits while the FIFO is empty |
| 3 | `OUT` | `[7:5]` dest, `[4:0]` bit count (0 = 32) | shifts count bits out of the OSR (per SHIFTCFG); dest 0 pins, 1 pin directions (both through the OUT window), 2 X, 3 Y, 4 nothing |
| 4 | `IN` | `[7:5]` source, `[4:0]` bit count (0 = 32) | shifts count bits of the source into the ISR (32 bits, per SHIFTCFG); source 0 pins (from INCFG's base, 8 pins, higher bits 0), 1 X, 2 Y, 3 zeros |
| 5 | `PUSH` | unused | RX FIFO = ISR, then ISR = 0; waits while the RX FIFO is full |
| 6 | `WAIT` | `[7]` level, `[2:0]` pin index | waits until input pin `in_base + index` (mod 8, synchronised) equals level |
| 7-15 | reserved | | no-op (still 1 + delay clocks) |

`JMP X--` (cond 2) loops X + 1 times. `JMP PIN` (cond 5) in a loop with `JMP X--` is a wait with a timeout. Long waits: two nested loops with an 8-bit delay reach about 16 million clocks
(NEC IR's 9 ms leader is 540,000), e.g. the 3000-clock WS2812 reset in `test_long_wait_3000`.

Fetch: the engine keeps the current instruction in a register, loaded from the program memory in the same clock
the PC moves, so the memory read is off the execute path. Programs cannot see it: timing is unchanged.

The executable specification is `test/pioasm.py` (`Engine`): every RTL test also runs the program on it and the pin
traces must match clock for clock.

## Program text (R111)

Programs can be written as text and assembled by `pioasm.assemble_text` (the tests use it) or from the command line
by `python tools/d1asm.py prog.pio [--frame]` (hex words, or the host's WRITE_IMEM bytes; `-d` disassembles). One
instruction per line: `[label:] mnemonic operands [side N] [[delay]]`.

| Text | Word |
|---|---|
| `jmp target`, `jmp !x, target`, `jmp x--, target`, `jmp !y, ...`, `jmp y--, ...`, `jmp pin, ...` | JMP cond 0-5 |
| `set pins\|pindirs\|x\|y, value` | SET |
| `pull`, `push` | PULL, PUSH |
| `out pins\|pindirs\|x\|y\|null, bits` (1-32) | OUT |
| `in pins\|x\|y\|null, bits` (1-32; `null` shifts in zeros) | IN |
| `wait 0\|1 pin index` | WAIT |
| `nop` | reserved opcode 15 |
| `.word value` | any raw word (fields with no name: JMP cond 6-7, OUT dest 5-7, IN source 4-7, opcodes 7-14) |
| `.define NAME value` | a constant |

Targets, values, delays and side-sets are expressions: numbers, labels, constants, `+ - * // %` and parentheses
(`jmp y--, O + 2`, `out x, 32 [T - 6]`). Comments start with `;` (`//` only at the start of a line: inside one it
is integer division). A value given to the assembler replaces a `.define` of the same name.
`test_asm_text` checks that the canonical 64-word CAN receiver written as text (`programs/can_rx_full.pio`; a string
in `test.py` in R111) assembles to the builder's words, and that disassembling and reassembling gives back every
builder program, 2000 random programs and 50000 random words exactly.

**Example programs as text (R112)**, in `programs/`: `uart_tx.pio` (13 words), `uart_rx.pio` (10), `spi_master.pio`
(11, any mode: `MODE` and `HALF` are `.define` defaults), `i2c_master.pio` (23), `ws2812.pio` (9, held-out) and
`can_rx_full.pio` (64, the canonical CAN receiver), and the held-out programs `sent_rx.pio` (12, R123: the SENT
edge timestamper of R121), `can_tx.pio` (30), `mdio.pio` (26) and `i2s.pio` (17) (R124), `onewire.pio` (21),
`nec_tx.pio` (22), `ps2_host.pio` (26) and `dmx_tx.pio` (17) (R125), `manchester_rx.pio` (14),
`manchester_tx.pio` (29) and `manchester_tx_encoded.pio` (8) (R129), `swd_host.pio` (29) and `jtag_host.pio` (26)
(R130), `modbus_rx.pio` (29, R137), `hdlc_rx.pio` (39, R142), `iso7816_reader.pio` (59, R154): every held-out program has a listing. Their negative variants that change only a number are `.define`
values (`GAP`, `PREAMBLE`, `H`, `RELEASE`, `LJ`, `RTS`, `BREAK_ITERS`, `STOP_DELAY`, `CPB`, `ZERO_EXTRA`, `HALF_EXTRA`,
`NO_RELEASE`, `NO_EXIT`, `EARLY` / `N1`: R134's Modbus program is `-D EARLY=0 -D N1=209`, HDLC's `D` / `DH` / `N`, and the ISO 7816 reader's `YB`); variants that reorder instructions stay builders in the tests. Each file's header gives the registers and the host's word format.
`test_program_files` assembles every file there, with its defaults and with the parameters other tests use (`-D` /
`defines` replace a file's `.define` values), and checks the words equal the builder those tests load (the ISO 7816 reader has no builder: its tests load the file, which is checked against a frozen list of its 59 words); a new `.pio`
file without a case fails it. `python tools/d1asm.py -D MODE=3 explore/pio/programs/spi_master.pio --frame` prints
the bytes that load SPI mode 3.

**Where it differs from RP2040 PIO assembly** (the syntax looks the same on purpose; the meaning is D1's):
- every instruction takes 1 + delay clocks, and the delay field is 8 bits (`[0]` to `[255]`), not 5;
- side-set is always 2 bits in the word and is not optional per instruction: SIDECFG decides how many pins (0-2)
  it drives and whether it drives values or directions; there is no `.side_set` directive and no `opt`;
- `pull` and `push` always block (no `ifempty`, `iffull`, `noblock`), and there is no autopull or autopush;
- `jmp pin` tests the JMP pin (a register, counted from INCFG's base); there is no `jmp x!=y` and no `!osre`;
- `wait` waits only on an input pin, relative to INCFG's base; there is no `gpio` or `irq` source;
- there is no `mov` or `irq`; X and Y are 16 bits, `set` loads 0-255 and `out x, 32` keeps the low 16 bits;
- `nop` is a reserved opcode, not `mov y, y`;
- there is no `.wrap`: a program that runs off address 63 continues at 0 (the CAN receiver uses this);
- pin bases, counts, shift directions and the clock divider are host registers, not directives in the text.

## A known limit: two lines (R127-R128)

A program can branch on one pin only (the JMP pin), and `WAIT` blocks with no timeout, so it cannot notice a pulse
on a second line without hanging when that line stays idle. Wiegand (a 0 is a pulse on DATA0, a 1 on DATA1, the frame
ends on silence) is therefore out of reach on the chip with this ISA (R127, on paper). The smallest fix measured so
far: a JMP condition 6 = "pin JMPCFG + 1 is 1" (cond 6 never jumps today, so every program keeps its encoding).
`test_wiegand_pin2_model` (R128) runs an 18-word Wiegand panel on the reference model with that condition added
(`Pin2Engine`, test only): H10301 frames exact at nominal timing and at the SIA limits, a 20 ms interval inside a
frame not split, a 25-bit frame reported as 25 bits; on the frozen ISA the same program reads garbage. The RTL does
not have it: adding it would be a new freeze (GUARDRAILS rule 6), Yousef's decision.

## Formal checks (V2, R115-)

`bash explore/pio/formal/run.sh` (WSL, about 1 s per file; the suite runs it as `test_formal_proofs`, R118) proves properties of the unchanged RTL by induction with
yosys's built-in SAT solver (`yowasp-yosys`, no other tool). Each `formal/*_props.sv` is a wrapper `formal_top`
around the top module; its `// expose:` line names internal signals that yosys's `expose` makes ports first (this
yosys has no `bind`), so `src/` is not edited; an optional `// top:` line proves a submodule instead. The proof starts from reset (rst_n low in step 1, free afterwards);
`-set-init-zero` keeps undefined-value modelling off, which otherwise makes the induction step fail on states that
cannot occur. `--src DIR` proves the same properties on another copy of the RTL (for planted faults; it must be
under the working directory, since the WebAssembly yosys sees nothing else: `/tmp` fails from the repo root, while `promote.sh`'s tree under `/tmp` works because the proofs run from there). Before `expose` the design is flattened and its
memories mapped to flip-flops without merging registers into read ports (`memory -nordff`), and the exposed wires are
marked `keep`, so a FIFO word is the port `\txf[0] `, an engine port is `\u_eng0.tx_data `, and a planted fault that
leaves a pointer unused yields a failed proof rather than a missing port. `--bmc N` checks the first N steps from
reset instead (a bounded check, to show a deliberately false assertion is reachable).

| File | Proven (for every input sequence) | Planted faults that break it |
|---|---|---|
| `fifo_props.sv` (R115) | TX and RX FIFOs hold 0-4 words; write pointer = read pointer + level (mod 4); status bits 0-6 equal full, empty, level, not empty, full | a push accepted while full and an RX pop while empty (the induction step fails up to length 8); TX full and empty swapped in the status byte (a counterexample in the first step) |
| `engine_props.sv` (R117) | on `pio_engine` alone (`// top: pio_engine`), every input free on every clock: `instr == imem[pc]` except in the clock after a host write to the address being fetched (the read returns the old word); PULL pops only a non-empty TX FIFO and PUSH never pushes to a full RX FIFO, and neither happens while stopped or stalled; a stalled PULL, PUSH or WAIT changes no register (PC, delay, X, Y, OSR, ISR) and the pins only inside the side-set window; run low keeps X, Y, OSR, ISR and the pins and sends PC and the delay count to 0; only an executed instruction changes X, Y, OSR, ISR, the pins change only on a tick with no delay pending, and between ticks or during a delay only the delay count moves (one per tick) | a stalled instruction that still executes (`exec` without `!stall`), the pins updated while stopped, PULL popping an empty FIFO, the fetch reading `imem[pc]` instead of `imem[pc_next]` (each: a counterexample from reset at depth 2-3) |
| `order_props.sv` (R116) | every word leaves each FIFO unchanged, on exactly the pop after the words that were ahead of it when it was pushed (first in, first out), checked against the word the engine is actually given (`u_eng0.tx_data`) and the word the host reads (`rxf_head`); a one-word scoreboard follows a word chosen by a free input, so this covers every word | the TX memory written on a host write while full (overwrites the oldest word; `fifo_props.sv` still proves), the host reading the RX word at the write pointer, the engine given the TX word at the write pointer (each: the induction step fails up to length 8) |

For the engine alone the inputs are free, so false assertions and planted faults show up as real counterexamples
from reset within 3 clocks. The fetch exception is a correction to the engine's header comment ("`instr` always holds
`imem[pc]`"): a host write to the word being fetched leaves the old word in `instr` until the PC moves (or, with the
engine stopped, for one clock). Programs are loaded with the engine stopped, so no test meets it.

Limits. Induction proves a property from every state that satisfies the assertions, so a planted fault shows up as a
failed induction step even when the base case finds no counterexample within 8 steps: a host frame takes about 85
clocks (5 bytes of SPI, two clocks per bit after the synchronisers), so FIFO events are deeper than 8 steps from
reset. A bounded check deep enough to reach them does not fit: 60 steps take 49 s with no FIFO push yet, and 100
steps exhaust the WebAssembly yosys's memory. That the scoreboard's antecedents occur is shown by simulation instead
(every UART TX test pushes host words through the TX FIFO and the engine pops them; the chosen-word input is free),
and deliberately false variants (the scoreboard never following a word; the checked pop one position late) fail their induction step.

## Measurements

| Step | Tests | Local cells / flip-flops | Logic depth (ltp) | Notes |
|---|---|---|---|---|
| R007 | 6/6 | 4600 / 930 | 26 (D0: 11) | 768 of the flip-flops are the 32 x 24-bit program memory |
| R008 | 10/10 | 7022 / 1158 | 54 | + OSR, PULL/OUT, 4 x 32 TX FIFO, status; UART TX program (13 instructions) |
| R009 | 11/11 | 6555 / 1177 | 37 | registered fetch; OUT count is a plain 5-bit field. Remaining depth: shared pin-window shifters and the 16-bit X decrement |
| R098 | 89/89 | 12553 / 2207 | | **64-word program memory** (Yousef): AW 5 -> 6 in the engine, the host port and the top; JMP target bit 5 in operand bit 8. +3380 cells, +770 flip-flops (32 x 24 bits + PC and write address), as R017's 103 cells per word predicted (3.3k). Every existing test and held-out program passes unchanged; `test_imem_64_words` runs code at 32-63 and the wrap from 63 to 0 |
| R099 | 89/89 | 12553 / 2207 | | **real build of the 64-word RTL** (gds_explore 50164838288 at `c09d6df`): 15765 cells after P&R, 23.2 % of the 8x4 core, setup slack +3.63 ns at 60 MHz (32 words: +4.40), hold +0.112 ns, precheck 10/10, gate-level subset 14/14 on the real netlist |
| R094 | 88/88 | 9173 / 1437 | 46 | no RTL change since the freeze: R088's CAN receiver at CLKDIV 1: +-3.2 % relative rate offset down to 20 clocks per bit (CAN's 1 Mbit/s is 60, USB low speed 40), lost at 16 (slow sender); the exact rate down to 12, lost at 10; the RX FIFO never full (timing, not the host port) |
| R088 | 87/87 | 9173 / 1437 | 46 | no RTL change since the freeze: CAN receiver that resynchronises on every recessive-to-dominant edge (20 instructions, CLKDIV 8; the host destuffs): exact on 8 frames, rate offset +-4.5 % passes on a frame with six 10-bit edge gaps, +-5 % fails (R071's hard sync: +-0.5 %) |
| R086 | 85/85 | 9173 / 1437 | 46 | no RTL change since the freeze: PS/2 against a keyboard that polls for a request-to-send only every 10 ms (the spec's longest): the whole session passes, 30 ms longer |
| R085 | 84/84 | 9173 / 1437 | 46 | no RTL change since the freeze: I2C at real standard and fast mode timing (CLKDIV 60 and 15) against a slave at the longest data valid time, with and without stretching: exact; t_LOW and t_HIGH met; a slave slower than the shortest SCL low is rejected |
| R083 | 83/83 | 9173 / 1437 | 46 | no RTL change since the freeze: PS/2 at the keyboard's clock-rate corners (30 and 50 us half periods): the whole session passes at both |
| R082 | 82/82 | 9173 / 1437 | 46 | no RTL change since the freeze: 1-Wire at the slave's presence-timing corners (all pass) and its read margin (a 0 held 10 us reads right, 9 us fails) |
| R080 | 81/81 | 9173 / 1437 | 46 | no RTL change since the freeze: I2S pulls its first frame before any SCK edge (17 instructions); started empty, it streams |
| R077 | 80/80 | 9173 / 1437 | 46 | no RTL change since the freeze: I2S controller held-out program (14 instructions, a gap-free stream; host-port rate measured) |
| R075 | 76/76 | 9173 / 1437 | 46 | no RTL change since the freeze: start-up check (L25) of the CAN and MDIO programs (`test_startup_idle_levels_b4`) |
| R073 | 75/75 | 9173 / 1437 | 46 | no RTL change since the freeze: MDIO station held-out program (26 instructions) |
| R071 | 71/71 | 9173 / 1437 | 46 | no RTL change since the freeze: CAN listen-only receiver (31 instructions, destuffing on the chip; a measurement, not a held-out pass) |
| R069 | 69/69 | 9173 / 1437 | 46 | no RTL change since the freeze: CAN stuff bit after the last CRC bit checked clock for clock |
| R067 | 68/68 | 9173 / 1437 | 46 | no RTL change since the freeze: CAN 2.0A transmitter held-out program (30 instructions, stuffing on the chip) |
| R064 | 65/65 | 9173 / 1437 | 46 | no RTL change since the freeze: open-drain discipline checked in every I2C, 1-Wire and PS/2 test |
| R063 | 64/64 | 9173 / 1437 | 46 | no RTL change since the freeze: host-port word rate on the pins (256 clocks per word streamed, 332 per frame, 408 polled) |
| R062 | 63/63 | 9173 / 1437 | 46 | no RTL change since the freeze: SPI slave leaves MISO undriven until first selected (reordered, same size) |
| R061 | 62/62 | 9173 / 1437 | 46 | no RTL change since the freeze: SPI master margin with the slave late (half - 3 clocks; none at the minimum 3) |
| R059 | 61/61 | 9173 / 1437 | 46 | no RTL change since the freeze: start-up check of every idle-level program on the RTL from reset (C22); UART TX (both) and SPI master fixed by reordering (value before direction), same sizes |
| R058 | 59/59 | 9173 / 1437 | 46 | no RTL change since the freeze: sample-margin tests with the bench target's output 1-2 clocks late (SWD, JTAG, both bit engines): every program's margin is h - 3 clocks |
| R055 | 54/54 | 9173 / 1437 | 46 | no RTL change since the freeze: DMX512 transmitter held-out program (17 instructions) |
| R053 | 51/51 | 9173 / 1437 | 46 | no RTL change since the freeze: JTAG program reads TDO at the rise (26 instructions), margin for the target's output delay |
| R052 | 51/51 | 9173 / 1437 | 46 | no RTL change since the freeze: SWD and JTAG as bit engines (D2's split), 13 and 8 instructions |
| R050 | 49/49 | 9173 / 1437 | 46 | no RTL change since the freeze: JTAG host held-out program (27 instructions) |
| R047 | 47/47 | 9173 / 1437 | 46 | no RTL change since the freeze: SWD host held-out program (29 instructions) |
| R043 | 45/45 | 9173 / 1437 | 46 | no RTL change since the freeze: Manchester transmitter with host-encoded half bits (8 instructions) |
| R040 | 43/43 | 9173 / 1437 | 46 | no RTL change since the freeze: Manchester transmitter held-out program |
| R039 | 41/41 | 9173 / 1437 | 46 | no RTL change since the freeze: Manchester receiver with a compensated byte boundary |
| R037 | 40/40 | 9173 / 1437 | 46 | no RTL change since the freeze: Manchester receiver held-out program |
| R034 | 38/38 | 9173 / 1437 | 46 | no RTL change since the freeze: PS/2 host held-out program |
| R032 | 35/35 | 9173 / 1437 | 46 | no RTL change since the freeze: NEC IR held-out program |
| R029 | 33/33 | 9173 / 1437 | 46 | no RTL change since the freeze: SPI slave program, modes 0-3 (B1) |
| R027 | 31/31 | 9173 / 1437 | 46 | no RTL change since the freeze: UART RX program (B1) |
| R016 | 28/28 | 9173 / 1437 | 46 | no RTL change since the freeze: 1-Wire held-out program |
| R015 | 26/26 | 9173 / 1437 | 46 | no RTL change since the freeze: WS2812 held-out program |
| R014 | 24/24 | 9173 / 1437 | 46 | + JMP on a pin (cond 5), 16-bit clock divider with a registered tick |
| R013 | 21/21 | 8708 / 1400 | 46 | + WAIT, side-set while stalled; shifts by n without a 32 - n subtract; stall off the pin path; I2C master program |
| R011 | 18/18 | 8729 / 1400 | 46 | no RTL change: SPI master program, 4 modes, plus negative tests |
| R010 | 15/15 | 8729 / 1400 | 46 | + side-set, IN, PUSH, 4 x 32 RX FIFO, host READ_FIFO, input synchroniser; yosys shares the OUT and IN shifters into one deep path |

## Area breakdown (R017, `bash explore/pio/area_sweep.sh`)

| Part | Generic cmos2 cells | With MUX/AOI/OAI cells |
|---|---|---|
| Whole design (engine, host port, 2 FIFOs, registers) | 9177 (1437 flip-flops) | 4877 |
| Engine alone, 32 instructions | 7340 | 3759 |
| Each extra instruction word (24 bits) | about 103 (flat from 8 to 64 words) | |
| Program memory 32 x 24, one read port | 3206 | 1654 |
| Its second read port | +2361 | +833 |
| Host SPI port | 653 | |
| D0 (`src/`), for scale | 153 | 102 |

Most of a register program memory is its read multiplexer, not its flip-flops. A second engine sharing the program
memory still needs its own read port, so sharing saves only about 7-11 % against a private memory. By D0's single
CI calibration point the whole design is an estimated 16 % (MUX-aware count) to 20 % (cmos2) of the 8x4 core.

## Programs

| Protocol | Instructions | Test | Notes |
|---|---|---|---|
| UART TX 8N1, 115200 at 60 MHz (521 clocks per bit) | 13 | `test_uart_tx_exact`, `test_uart_tx_flow_control` | each bit is 3 instructions because the delay field stops at 256 clocks. Start-up (R059, C22, `test_startup_idle_levels`): the value is set before the pin is driven; the old order drove it low for 1 clock at start |
| UART TX 8N1 with CLKDIV = 130 (520 clocks per bit) | 9 | `test_uart_tx_with_divider` | 4 ticks per bit; 0.16 % from 115200 baud. Start-up (R059, C22): value before direction; the old order drove the pin low for one tick (130 clocks) at start |
| I2C master: START, repeated START, STOP, 9-bit transfers (data + ACK), clock stretching | 23 | `test_i2c_master_write_and_read`, `test_i2c_master_nack`, `test_i2c_master_spec_timing` | open drain through pin directions; SCL by side-set on directions, `WAIT` on SCL for stretching; one host word per byte with START/STOP flags; the host sends data inverted (a 1 pulls SDA low). Open-drain discipline (R064): every test of it fails if the program ever turns the pin's driver on with value 1 |
| **SENT receiver (held-out, B8, R121; host-assisted)**: SAE J2716, 6 data nibbles, nominal 3 us tick | 12 | `test_sent_heldout`, `test_sent_heldout_negative`, `test_sent_heldout_pause_and_reset` (R122), `test_sent_heldout_short_tick` (R122) | written after the freeze, no RTL change: an edge timestamper. X counts down one per 3 clocks in the low and the high part of every pulse alike (a 3-instruction low loop; a 2-instruction high loop with one delay), and every falling edge pushes X; both X-- jumps target the next instruction, so X passing 0 changes nothing. The host takes differences mod 2^16 (one interval per word, in units of 3 clocks, error at most a few clocks against a 180-clock tick), takes the tick from each 56-tick sync, decodes the nibbles and checks the CRC-4 and the 1/64 sync rule. Host-assisted under R054's rule: no division, increment or XOR on D1, so the chip measures and the host decides the values. On the RTL every timestamp equals the reference model's; sensors at the nominal tick and +-20 % decode exactly; a bad CRC, a 3 % per-frame clock drift and a cut frame are refused, 1 % drift is accepted. R122: frames with a 100-tick pause pulse equal the model and decode (the host takes 10 intervals per frame); from reset to the last frame no pin driver is ever on (L25); on the model it decodes down to 10 clocks per tick with +-20 % sensors (9 fails), 18 times shorter than 3 us at 60 MHz, so at real rates the measuring error is far inside SENT's limits; at such short ticks the host port, not the program, would bind (not run on the RTL). Harness note: the bench sensor must start on a falling clock edge, or its first segment is a clock short for the design (bench fix due in the R126 review). Listing `programs/sent_rx.pio` |
| **ISO 7816-3 T=0 reader (held-out, B9, R151-R152)**: the design as the interface device: activation, ATR, commands both ways, parity errors signalled and repeated in both directions | 59 | `test_iso7816_reader_model`, `test_iso7816_reader_heldout`, `test_iso7816_reader_commands_model`, `test_iso7816_reader_commands`, `test_iso7816_reader_late_card_model`, `test_iso7816_reader_late_card` | written after the freeze, no RTL change, chip-handled: the first held-out protocol that needs two timed things at once. CLK is a side-set pin that every instruction flips (CLKDIV 8: 3.75 MHz, 50 % duty at 60 MHz), so the card's clock never pauses: no delays, no WAIT, and a static check (`iso_alternation_errors`: every reachable instruction has the opposite side bit of each successor) proves it for every path; only two instructions can stall, the dispatch PULL and the receive PUSH (`iso_stall_points`, R153), and there CLK keeps running only while the host keeps up (measured in R153: a host that serves the FIFOs every 17000 clocks is clean, every 24000 stops CLK); the I/O line is timed in the same instructions (one etu = 372 card clocks = 744 instructions). RST by SET, I/O open drain by pin direction. The host keeps the TX FIFO ahead with script words (IDLE n, ACT n: RST low then high, RECV with a timeout, SEND 11 levels), because a PULL on an empty FIFO would stop CLK. Receive: a 2-word poll for the start edge (one per card clock, the timeout in X), 10 samples, and parity held in the program counter (two copies of the bit block, even and odd); a wrong parity bit gets the error signal at 10.5 etu for 1 etu and the card repeats. Send: the host gives the levels (parity computed by the host, as R054 allows), the last one releasing the line at 10 etu; at 11 etu the program reads the line and pushes taken or refused, and the host sends a refused character again. On the RTL a whole session (ATR, READ BINARY, UPDATE BINARY, READ back, an unknown INS) equals the model word for word with no card violations, and with errors both ways (two card characters with bad parity, one refused, one host character with bad parity) every character is repeated once and the log is right. Listing `programs/iso7816_reader.pio` (R154) |
| **HDMI CEC initiator (held-out, B9, R159)**: frames on a bus shared with other initiators, with arbitration | 43 | `test_cec_heldout_model`, `test_cec_heldout` | written after the freeze, no RTL change, chip-handled: the first held-out protocol in which the design checks its own output while it sends. One open-drain line by pin direction; a tick is 10 us (CLKDIV 600). The program waits for 3, 5 or 7 bit periods of free line (the host's number; if another sender takes the line, 5 from its end), sends the start bit and up to 16 blocks, reads the line back at 1.05 ms on every 1 and withdraws inside the bit if it is 0, reads each block's ACK (its sense inverted in a broadcast) and stops at a refused block. It then drops the frame's remaining host words itself and pushes one result word: sent, refused or lost. The host builds the blocks and decides on a retry |
| **Modbus RTU receiver (held-out, B9, R134)**: 11-bit characters (8 data bits, parity, stop), frames delimited by silence | 29 | `test_modbus_rtu_model`, `test_modbus_rtu_heldout`, `test_modbus_rtu_baud_margin_model`, `test_modbus_rtu_baud_2pct`, `test_modbus_rtu_19200_from_reset`, `test_modbus_rtu_256_byte_frame` | written after the freeze, no RTL change, chip-handled: 25 ticks per bit (CLKDIV = clocks per bit / 25; 125 at 19200 baud). WAIT for a start edge, a glitch check at its middle, 10 samples 3 ticks before the bit middles (R136), one RX word per character ([7:0] data, [8] parity, [9] stop). Then a two-stage silence timer on JMP PIN, polling from 9.5 ticks before the stop bit ends: a start within t1.5 continues the frame; one within t3.5 continues it and pushes 0x0000FFFF after that character (the host discards the frame); t3.5 of silence pushes 0xFFFFFFFF (end of frame). Each poll stage has its own entry into the character code, timed like the WAIT path. Measured on the model: a gap inside a frame is flagged from 1.50 characters (1.48 is not), frames separate from 3.50 characters (3.48 merge), on a 0.02-character sweep. On the RTL the words equal the model's and decode as the bench receiver reports. The host checks parity and CRC-16 (R054 allows both). First version: the bit loop's delay sat after the sample, so polling began after the next start edge and back-to-back characters drifted later by about 2 ticks each, until bytes shifted (found on the model, L21). Baud margin (R136): with samples at the middles a sender 3 % fast failed (its next start came before the first poll); 3 ticks early, senders from 4 % fast to 3 % slow decode on the model, and 2 % fast and slow give the model's words on the RTL (four frames, one of 32 bytes). R137: at 19200 baud (CLKDIV 125) the RTL equals the model and never drives a pin from reset (L25); a 256-byte frame (Modbus's longest) arrives whole, one word per 6875 clocks, far inside the host port's limit (L26). Listing `programs/modbus_rx.pio` |
| **HDLC receiver on an NRZI line (held-out, B9, R140)**: flag-delimited frames, bit stuffing, aborts, octets LSB first, FCS-16 | 39 | `test_hdlc_model`, `test_hdlc_heldout`, `test_hdlc_rate_margin_model`, `test_hdlc_rate_3pct_from_reset`, `test_hdlc_idle_between_frames_model`, `test_hdlc_idle_between_frames`, `test_hdlc_256_octet_frame` | written after the freeze, no RTL change, chip-handled: 32 ticks per bit (CLKDIV = clocks per bit / 32). NRZI is decoded by the program counter: one bit window per line level, from bit center to bit center, a JMP PIN poll every 2 ticks (Y); an edge in the window is a 0, none a 1, and every edge re-times the bit clock. X counts the run of 1s down from 5. A 1 pushes nothing; a 0 pushes X << 16, the run of 1s before it (X = 0: five 1s and a stuffed 0, dropped by the host), so no third counter is needed to pack octets (R139). A sixth 1 (JMP X-- falls through, X = 0xFFFF) enters a second window pair: an edge is a flag (0xFFFF0000, the same code as a 0), none an abort (0xFF000000, then WAIT for the next edge). The host expands the runs into bits, drops each flag's leading 0, packs octets and checks alignment, the 4-octet minimum and the FCS (R054 allows the check). On the RTL the words equal the model's for four frames (flag octets and 0xFF runs inside) and an aborted frame. Margin (R141): senders from 7 % fast to 6 % slow decode on the model (8 % and 7 % fail); the delay from an edge to the next bit's center is 13 ticks (12 + 1), chosen by a sweep (11 ticks gave -8..+5 %); 3 % fast and slow equal the model on the RTL, and `uio_oe` stays 0 from reset. Idle and long frames (R142): after 15 or more 1s of idle mark the program sends one abort word (ignored outside a frame) and waits for the next edge; with a single opening flag after idle, the hunt's delay from that edge was one tick short (13) and a 6 % slow sender's flag read as an abort, losing frames; 14 restores -7..+6 % after idle (bench HdlcReceiver agrees on the RTL). A 256-octet frame ending in 56 zero octets (one RX word per bit, the host's heaviest load) equals the model. Listing `programs/hdlc_rx.pio` |
| **I2S controller (held-out, B4, R077, R080)**: Philips format, 16-bit stereo, a gap-free stream | 17 (14 in R077) | `test_i2s_heldout`, `test_i2s_heldout_exact`, `test_i2s_heldout_negative`, `test_i2s_heldout_host_rate`, `test_i2s_heldout_start_empty` (R080), I2S in `test_startup_idle_levels_b4` (R080) | written after the freeze, no RTL change: SCK and WS on side-set (2 pins), SD by OUT; one TX word per stereo frame, (left << 16) \| right, MSB first. Each word's first 15 bits are a 2-instruction loop and its LSB its own pair with WS changed, so every word's MSB comes one bit clock after the WS change; the frame's last high phase is PULL, SET X [h-3], JMP, so the next word is taken after the rise that samples the last bit (a stream that ends leaves the last frame complete) and every bit clock is exactly 2h with the host keeping up. Judged by the bench receiver with 0 clocks of jitter allowed. The host port sets the fastest gap-free rate (L26, measured over 40 frames): h = 6 (5 MHz bit clock, 156 kHz) with one word per WRITE_FIFO frame, h = 5 (6 MHz, 187.5 kHz) with 4 per frame; the program alone runs at h = 3. Start (R080): the first frame is pulled before any SCK edge, then two lead bit clocks (WS 1, WS 0), so the engine can be started before the host writes (R077's program ran its lead first and stalled: the receiver locked to a 383-clock period) and SCK stays low until there is data. Listing `programs/i2s.pio` |
| **MDIO station (held-out, B4, R073)**: IEEE 802.3 clause 22 reads and writes | 26 | `test_mdio_heldout`, `test_mdio_heldout_exact`, `test_mdio_heldout_negative`, `test_mdio_heldout_margin` | written after the freeze, no RTL change: MDC on side-set (12 clocks low and high: 2.5 MHz, the clause 22 maximum), MDIO by OUT, released for a read by SET PINDIRS, read by IN on the instruction that raises MDC. One TX word per frame, MSB first: the 14 header bits, then a bit that is TA's first 1 for a write (then TA's 0 and 16 data bits) or 0 for a read; one RX word back per frame (0 for a write; for a read bit 16 = TA's second bit, [15:0] the data), so the host knows each frame is done (L28). Margin (measured): a PHY may drive its bit up to 21 clocks (350 ns) after it sees MDC rise; 802.3 allows 300 ns. Listing `programs/mdio.pio` |
| CAN 2.0A full receiver: destuff, resync and ACK (P1, R103 listing and model; R104 RTL) | 53 | `test_canrx_full_model`, `test_canrx_full`, `test_canrx_full_limit`, `test_canrx_full_no_host`, `test_canrx_full_host_deadline`, `test_canrx_full_idle_start`, `test_canrx_full_safe_host`, `test_canrx_full_error_drain`, `test_canrx_full_error_rate_limit`, `test_canrx_full_delim_check` | no RTL change: CLKDIV 8 (60 ticks per bit). PC = the last bit (code copies), Y = the run (Y == 0 in the 1-copy: a stuff 0 is due), X = the destuffed bits left in a host-sized chunk (SOF..DLC by SET X 18; then one TX word per chunk, n - 1, the first, 8 bits, queued before the frame; 0 after the chunk ending at the CRC delimiter = ACK next; one RX word per chunk). The resync timeout counter R089 lacked is replaced by code: after each recessive sample an unrolled chain of 7 polls (6 to 54 ticks, 8 apart; two words each, since JMP tests only pin = 1) finds a falling edge and re-centres the next sample 26 ticks after the poll. ACK by side-set on pin 0's direction (open drain). On the model: R071's 7 frames and the 10-bit-gap frame back to back, every bit SOF..CRC delimiter exact and every frame ACKed, at 0 and +-3.2 % (also -4.5 %; +4 % and +5 % lost). On the RTL (R104; bench `CanSender` and the design sharing one open-drain line, the host answering as fast as its port allows): the same 8 frames exact and ACKed at 0 and +-3.2 % (tests), and a sweep agrees with the model at every point: +-1.6, +3.5, -4.0, -4.5 % received; +4.0, +4.5, -5.0 % lost (+5 % lost is kept as a test). From reset with no host (R105) it stores frame 1's SOF..DLC, then waits at PULL and never drives the bus. The host's deadline: chunk 3's word must be queued before chunk 2 (8 bits) ends; at 125 kbit/s a host answering 3000 clocks after reading chunk 1 is fine, 3400 is not, and a late host does not just lose a frame: the engine and the host's queue go out of step, every later frame is lost and the ACK pulses land outside ACK slots (a hazard on a real bus). R106 makes a late host fail safe in 57 words: START (PC 0, where a restart and both error paths enter) first waits for 7 recessive bit times, which stuffing never allows inside a frame, and the ACK skips that wait; the host gives up 2400 clocks after reading chunk 1 and, instead of writing, stops the engine, discards the RX words, restarts it and queues the 7. Late on one frame by 2600 to 12000 clocks: that frame is lost and not ACKed, every other frame exact and ACKed, no pull outside an ACK slot. R107 makes the program's own error path fail safe in 64 words: both error exits (a dominant stuff bit, 6 recessive bits) push the word 1 (the host caps chunks at 31 bits, so a chunk word has bit 0 = 0) and then pull TX words up to the 0 that ends the frame's list, because a restart does not clear the TX FIFO; the host drops the frame and queues 0 and 7 only if it never had the frame's chunk 1. With 3 unstuffed frames among 8 good ones at 0 and +-3.2 %: 3 error words, the broken frames not ACKed, the good ones exact and ACKed, no pull outside a slot; at +5 % (R106: one pull outside) none. Still unsafe past the rate limit: at +6 % a misread frame that hits no error exit is ACKed 5 or 11 bits early, because nothing checks the CRC or the form of the frame. R109 (the canonical listing, `canrx_full_program(420, err_drain=True, delim_check=True)`, still 64 words: DRAIN now ends at 63 and falls through the wrap to START, and the freed word checks the CRC delimiter on the Z path): a dominant delimiter after a 0 is read but not ACKed and the error word follows (R107's program ACKed it); after a 1 it arrives on a path with no ACK check and no word left, and that frame and the next are lost, unACKed and safe. The +6 % early ACKs remain (they follow a recessive sample). Does not check the CRC (no XOR: it ACKs a corrupt frame) or handle error frames |
| CAN 2.0A listen-only receiver (R071, a measurement, not a held-out pass: the benchmark lists CAN as a transmitter only) | 31 | `test_canrx_listen_only`, `test_canrx_rate_tolerance` | no RTL change; stimulus: the bench's `CanSender`, nothing ACKs. CLKDIV = 16; WAIT for SOF, then a sample at every bit's middle (IN PINS into the ISR, pushed every 32 bits by X) and JMP PIN on the same bit picks the next copy of the bit code (the last bit is the program counter, Y the run, as in the transmitter). **Destuffing on the chip**: on the 5th equal bit the next sample is the stuff bit, checked and not stored; 6 equal recessive bits end the frame (they come only after the CRC: delimiter, ACK, EOF), so no frame length is needed. END pushes the partial word and X (it holds 31 - X bits). Stores exactly SOF..CRC plus 1-5 recessive bits for R067's 7 frames, never drives a pin. Hard sync on SOF only (no counter is left for a resync timeout): senders within 0.5 % pass on a 98-bit frame (8 bytes, SOF..CRC), 0.7 % and 1 % fail (CAN allows 1.58 %). No ACK and no CRC check (no XOR) |
| CAN 2.0A receiver with resynchronisation (R088, a measurement, not a held-out pass) | 20 | `test_canrx_resync_frames`, `test_canrx_resync_rate_tolerance` | no RTL change; CLKDIV = 8 (60 ticks per bit). Gives up R071's on-chip destuffing and end-of-frame check to free Y for an edge search: after a recessive sample it polls the bus every 2 ticks for a whole bit (Y the timeout); a dominant level at poll t re-centres the next sample half a bit after t - 1; no edge stores a 1 (IN Y: Y is 0xFFFF after the timeout) and polls on, so the search covers every recessive bit but 8 ticks of each. Stores every wire bit, 32 per RX word, idle 1s included (one word per 32 bits while the bus is idle); the host destuffs and takes each frame's length from its DLC. Exact on R071's 7 frames plus a frame with six 10-bit gaps between falling edges (the most stuffing allows). Rate offset (sender against the receiver's exact clock): +-3.2 % and +-4.5 % pass on that frame and on 8 x 0x55, +-5 % fails (10 bits x 5 % is half a bit). CAN's 1.58 % is per node, so two nodes may differ by about 3.2 % (Bosch's bit timing note: 2 df): this covers it. Not tried in the same program: the ACK slot and the frame end (they need the run count, now spent). **At real rates (R094, `test_canrx_resync_rate_ceiling`, CLKDIV 1):** +-3.2 % passes down to 20 clocks per bit, a slow sender is lost at 16; the exact rate passes down to 12 and is lost at 10 |
| **CAN 2.0A transmitter (held-out, R067)**: base data and remote frames, DLC 0-8, ACK read back | 30 | `test_can_heldout_exact`, `test_can_heldout_exact_stuff_after_crc` (R069), `test_can_heldout`, `test_can_heldout_negative` | written after the freeze, no RTL change: CLKDIV = 16, so a bit at 125 kbit/s (480 clocks) is 30 ticks. **Bit stuffing on the chip**: two copies of the bit code, one per value of the last bit, so the program counter holds the last bit and Y alone counts the run (JMP Y-- falls into a stuff bit on the 5th equal bit); the bit is driven by OUT and read back from the bus (RX) by JMP PIN, which picks the next copy. Every path from one edge to the next is 30 ticks, stuff bits and word boundaries included (a 4-tick PAD matches the word-refill path), so every bit is exactly 480 clocks. The host computes the CRC-15 (allowed, like 1-Wire's CRC) and sends SOF..CRC unstuffed, up to 26 bits per word with a count and a last-word flag (a frame is at most 4 words: it fits the TX FIFO). After the frame: CRC delimiter, the bus read in the middle of the ACK slot and pushed (bit 31 = 0: ACKed), then recessive through EOF and exactly 3 bits of intermission. The stuff bit after the last CRC bit needs no special case: the end of frame is tested after the stuff decision. Listing `programs/can_tx.pio` |
| **DMX512 transmitter (held-out, R055)**: packets of a start code and levels | 17 | `test_dmx_heldout_exact`, `test_dmx_heldout`, `test_dmx_heldout_negative` | written after the freeze, no RTL change: one TX word per slot (bit 0 = break first, bits [8:1] the value); every bit is one instruction's 240 clocks (4 us, no divider needed: the 8-bit delay field reaches it); break 22 x 256 + 2 = 5634 clocks (93.9 us) by a JMP loop, mark after break 768 (12.8 us); stop bits 480 clocks plus 3 of mark between slots; line at mark while the FIFO is empty. The pin's value is set before its direction, or the first clock is a low glitch (the model check caught it). Listing `programs/dmx_tx.pio` |
| SWD and JTAG as bit engines (R052, D2's split, not new protocols) | 13 (SWD), 8 (JTAG) | `test_swd_bit_engine`, `test_jtag_bit_engine` | the host makes every decision, as on D2 (R049, R051): SWD words drive n <= 26 bits or release SWDIO and read n <= 32; JTAG words are 16 TCK cycles of (TMS, TDI) pairs by `OUT PINS, 2`, TDO read at the rise. Same scripts and checks; SWD 6 clocks per cycle (D2: 6), JTAG 8 (D2: 9). Measures L22: under the same split D1 is 13 vs 20 and 8 vs 14 words. Margins (R058, `test_swd_bit_engine_margin`, `test_jtag_bit_engine_margin`): h - 3 clocks for the target's output delay, so SWD's 6 clocks per cycle has none (a 1-clock-late target causes contention) and 8 has 1; JTAG's 8 has 1 |
| **JTAG host (held-out, R050, R053)**: reset, IR and DR scans of 2-32 bits | 26 (27 in R050) | `test_jtag_heldout`, `test_jtag_heldout_fast_and_negative` | written after the freeze, no RTL change: TCK and TMS on two side-set pins, TDI by OUT, TDO by IN. The chip walks the TAP: per scan the host sends a command word (IR or DR, n) and a TDI word; the program makes the TMS path (Select, Capture, Shift, TMS 1 on the last bit, Update, Run-Test/Idle) and pushes the n TDO bits in the top of one RX word; a reset command clocks 5 x TMS 1. One host round trip per scan. TDI changes as TCK falls; TDO is read by the instruction that raises TCK, h clocks after the fall, which leaves h - 3 clocks for the target's output delay (R053: R050 read it 3 clocks after the fall, with no margin, and a target 1 clock slower broke every scan). Down to 8 clocks per TCK cycle (7.5 MHz) with 1 clock of margin. The last bit is a copy of the loop body with TMS 1 in its side-set. R058 `test_jtag_heldout_margin`: passes with the target 1 clock late, fails with 2. Listing `programs/jtag_host.pio` |
| **SWD host (held-out, R047)**: line reset, reads and writes of DP and AP registers, ACK OK / WAIT / FAULT | 29 | `test_swd_heldout`, `test_swd_heldout_fast_and_negative` | written after the freeze, no RTL change: SWCLK on side-set (pin 0), SWDIO on pin 1 (OUT, SET PINDIRS to release it for the turnaround, IN and JMP PIN to read it). Two TX word kinds: raw (up to 26 driven bits: line reset, idle, a write's 33 data bits) and transaction (request byte built by the host, parity included, plus a read flag). The program pushes the ACK as one RX word; JMP PIN on the first ACK bit sends a read answered OK into a 32-bit read (one RX word) plus parity (a third word); a write, WAIT or FAULT ends with the turnaround, and the host sends write data only after it has seen OK, so no data is ever queued behind a WAIT (SWCLK stays low meanwhile, which SWD allows). Retries, parity checks and ABORT are the host's. ACK 0b111 (no target) passes as OK on the first bit; the host sees ACK 7. Down to 6 clocks per SWCLK cycle (10 MHz) against a target with no output delay; the target's bit is read h clocks after the rise, so the margin is h - 3 clocks: 8 clocks per cycle (7.5 MHz) leaves 1 (R053: a target 1 clock slower fails at 6, passes at 8; R058 `test_swd_heldout_margin` and `_limit` keep both facts as tests, and 2 clocks late fails at 8). JMP PIN was added in R014 after the held-out list (which names SWD) was known; this is the first held-out program to branch on it. Listing `programs/swd_host.pio` |
| **WS2812 (held-out)**, 60 MHz, one word per LED (0x00GGRRBB) | 9 | `test_ws2812_heldout`, `test_ws2812_heldout_negative` | written after the freeze, no RTL change: high 24 clocks, then the bit value for 24, then low; 0 = 400/850 ns, 1 = 800/450 ns. Listing `programs/ws2812.pio` |
| **Manchester transmitter, host-encoded half bits (R043)** | 8 | `test_manchester_tx_encoded`, `test_manchester_tx_encoded_fast_and_negative` | written after the freeze, no RTL change: the host sends every bit as two half bits (not-bit, bit), 32 per word, padded with idle low to a word per frame (`man_encoded_words`); the program is a timed serialiser, one `OUT PINS, 1` with its delay per half bit, the 32nd with its own shorter copy for JMP, PULL, SET X; every half bit exact down to 8 clocks per bit (7.5 Mbit/s); 6 cannot be reached, since a word boundary needs 4 clocks between two half bits. Listing `programs/manchester_tx_encoded.pio` |
| **Manchester transmitter (held-out)**, IEEE 802.3 convention | 29 | `test_manchester_tx_heldout`, `test_manchester_tx_fast_and_negative` | written after the freeze, no RTL change: one TX word per byte (bit 8 = last byte of the frame); every half bit exactly cpb/2 clocks on every path (the 8th bit has its own copy whose delays absorb the byte boundary); 2 bits of idle after a frame; pins equal the model clock for clock; 40 and 18 clocks per bit (3.3 Mbit/s, the shortest it encodes). Listing `programs/manchester_tx.pio` |
| **Manchester receiver (held-out)**, IEEE 802.3 convention, frames of bytes | 14 (15 compensated) | `test_manchester_rx_heldout`, `test_manchester_rx_heldout_limits_and_negative` | written after the freeze, no RTL change: syncs on the start bit's mid-bit rise; per bit samples at 3/4 bit, then WAITs (0) or polls with a timeout (1, or end of frame) for the mid-bit edge, which re-times the next sample: the clock is recovered from the data. 500 kbit/s and up to 2.1 Mbit/s (28 clocks per bit) with senders 3 % off; with `compensate=True` (R039, `test_manchester_rx_compensated`) the byte boundary has its own shorter delay and the rate goes down to 10 clocks per bit (6 Mbit/s), like D2; at 120 clocks per bit senders 40 % slow or 30 % fast fail. Frame ends are not reported to the host. Listing `programs/manchester_rx.pio` |
| **PS/2 host (held-out)**: reads a keyboard, sends commands | 26 | `test_ps2_heldout`, `test_ps2_heldout_inhibit`, `test_ps2_heldout_negative`, `test_ps2_heldout_corners`, `test_ps2_heldout_late_answer` | written after the freeze, no RTL change: CLKDIV = 60 (1 us ticks); open drain by pin direction; one TX word per transaction (0 = receive a byte, or a command byte to send, inverted, with its parity: parity is computed by the host, like 1-Wire's CRC); between transactions the program holds CLK low, so the keyboard waits instead of sending to nobody; the device's clock is followed by WAIT on CLK edges. Open-drain discipline (R064): every test of it fails if the program ever turns the pin's driver on with value 1. Listing `programs/ps2_host.pio` |
| **NEC IR transmitter (held-out)**, frames and repeat codes, active high | 22 | `test_nec_heldout`, `test_nec_heldout_negative` | written after the freeze, no RTL change: CLKDIV = 527 makes the NEC unit (562.5 us) 64 ticks, so every mark and space is one instruction's delay (the 9 ms leader is four) and Y is free to count the 32 bits; host sends a control word (bit 0 = repeat), then the 32-bit frame; every run equals its hand-computed tick count and the model's clock count. Listing `programs/nec_tx.pio` |
| **1-Wire master (held-out)**, reset/presence, byte slots (a read is a write of 0xFF) | 21 | `test_onewire_heldout`, `test_onewire_heldout_negative` | written after the freeze, no RTL change; CLKDIV = 60 makes 1 tick = 1 us; open drain by pin direction; host sends data inverted; ROM search and CRC stay on the host. Open-drain discipline (R064): every test of it fails if the program ever turns the pin's driver on with value 1. Listing `programs/onewire.pio` |
| UART RX 8N1, 115200 at 60 MHz (521 clocks per bit) | 10 | `test_uart_rx_exact`, `test_uart_rx_baud_tolerance`, `test_uart_rx_negative` | written after the freeze, no RTL change: WAIT for the start edge, JMP PIN rejects a glitch at the start bit's middle, then 9 samples 521 clocks apart (model: within 1 clock of each bit's middle); one RX word per byte, bit 8 = stop bit (0 = framing error); back to back bytes, senders 3 % fast or slow pass, 8 % slow fails |
| SPI slave, modes 0-3, MSB first, 8-bit words | 14 (CPHA 0), 11 (CPHA 1) | `test_spi_slave_modes`, `test_spi_slave_min_half_and_negative` | written after the freeze, no RTL change: WAIT on SCK levels, IN for MOSI, OUT for MISO; the host queues one reply byte (<< 24) per byte it expects; minimum half period 7 clocks for CPHA 0 (SCK up to 4.3 MHz), 6 for CPHA 1 (5 MHz); CS_N is waited for once, then the program follows SCK, so frames must be whole bytes. PUSH must come before PULL, or an empty TX FIFO holds back a frame's last byte. MISO (R062, `test_spi_slave_miso_released_until_selected`): undriven from reset until CS_N first falls, by reordering (same size and speed); before, it was driven from the first clock, which a second slave on the bus would fight. Not released between frames: the program does not watch CS_N while it follows SCK, so that needs the host to mark each frame's last byte (on paper about 4-6 more instructions and, in CPHA 0, a slower first bit of the next byte) |
| SPI master, modes 0-3, MSB first, 8-bit frames | 11 | `test_spi_master_modes`, `test_spi_master_slower_clock`, `test_spi_master_negative` | SCK on side-set, MOSI by OUT, CS by SET, MISO by IN; the mode is only the side-set values; half period = a delay field, at least 3 clocks (input latency). Start-up (R059, C22): CS high and SCK idle are set before the pins are driven (the old order drove CS low for 1 clock at start); a frame now jumps back to that instruction, so CS stays high 1 clock longer between frames. Margin (R061, `test_spi_master_margin`): IN reads MISO 3 clocks old on the sampling edge, so a slave may answer half - 3 clocks late: none at the minimum half period 3, 1 clock at 4 (7.5 MHz), checked in all 4 modes with its failing limit |
