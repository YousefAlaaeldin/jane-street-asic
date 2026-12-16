# D1 pio: small programmable state machines

Prototype for direction D1 (see `loop/DIRECTIONS.md`). Same top module and ports as `src/`, so it can be promoted
unchanged. Tests: `bash loop/test.sh explore/pio/test` in WSL. Area: `bash loop/synth.sh explore/pio/src
tt_um_yousefalaaeldin_protoemu`.

## Pins

| Pin | Use |
|---|---|
| `ui_in[0]`, `ui_in[1]`, `ui_in[2]` | host SPI SCK, MOSI, CS_N (mode 0, MSB first, SCK at most clk/8) |
| `uo_out[0]` | host SPI MISO: the status byte during the first byte of every frame, then 0 |
| `uio[7:0]` | engine pins: `uio_out` = values, `uio_oe` = directions (1 = drive). Open drain = keep the value 0 and switch the direction |

The host port is a serial SPI slave so that the RP2350's hardware SPI can load programs and leave most pins free for
protocols. `ui_in[7:3]` and `uo_out[7:1]` are unused so far.

## Host commands (one per CS-low frame)

| First byte | Then | Effect |
|---|---|---|
| `0x01` WRITE_IMEM | address, then 3 bytes per instruction (big-endian) | writes instructions, address auto-increments |
| `0x02` WRITE_REG | index, then 1 byte per register | writes registers, index auto-increments |
| `0x03` WRITE_FIFO | 4 bytes per 32-bit word (big-endian) | pushes words into the 4-deep TX FIFO; a word sent while it is full is dropped |
| any other, e.g. `0x00` | | nothing; use it to read the status byte |

Status byte: bit 0 TX FIFO full, bit 1 TX FIFO empty, `[4:2]` TX FIFO level (0-4), bit 7 engine 0 running.

| Register | Bits |
|---|---|
| 0 CTRL | bit 0: run engine 0. Writing 1 after 0 restarts it at PC 0; 0 freezes it (pins keep their values) |
| 1 SETCFG | `[2:0]` SET pin base, `[7:4]` SET pin count (1-8, 0 = 8). Reset value: base 0, count 8 |
| 2 OUTCFG | `[2:0]` OUT pin base, `[7:4]` OUT pin count, as SETCFG |
| 3 SHIFTCFG | bit 0: OUT shifts right, taking bits from the LSB end (reset value 1); 0 = left, from the MSB end |

## Instruction set (24 bits)

`[23:20]` opcode, `[19:12]` delay, `[11:0]` operand. **Every instruction takes 1 + delay clocks**, whether a jump is
taken or not, so a program's edges land on cycles you can count. The one exception: `PULL` from an empty FIFO waits
(and its delay starts once it completes). Program memory: 32 instructions.

| Opcode | Name | Operand | Effect |
|---|---|---|---|
| 0 | `JMP` | `[11:9]` cond, `[4:0]` target | cond 0 always; 1 if X == 0; 2 if X != 0, and X is decremented either way; 3 if Y == 0; 4 if Y != 0, Y decremented either way; 5-7 never |
| 1 | `SET` | `[11:10]` dest, `[9:0]` value | dest 0 pins, 1 pin directions: value bits `[count-1:0]` go to pins `base .. base+count-1`, wrapping past pin 7, other pins unchanged; dest 2 X = value; 3 Y = value (X, Y are 16 bits) |
| 2 | `PULL` | unused | OSR (32 bits) = next TX FIFO word; waits while the FIFO is empty |
| 3 | `OUT` | `[11:9]` dest, `[4:0]` bit count (0 = 32) | shifts count bits out of the OSR (per SHIFTCFG); dest 0 pins, 1 pin directions (both through the OUT window), 2 X, 3 Y, 4 nothing |
| 4-15 | reserved | | no-op (still 1 + delay clocks) |

`JMP X--` (cond 2) loops X + 1 times. Long waits: two nested loops with an 8-bit delay reach about 16 million clocks
(NEC IR's 9 ms leader is 540,000), e.g. the 3000-clock WS2812 reset in `test_long_wait_3000`.

Fetch: the engine keeps the current instruction in a register, loaded from the program memory in the same clock
the PC moves, so the memory read is off the execute path. Programs cannot see it: timing is unchanged.

The executable specification is `test/pioasm.py` (`Engine`): every RTL test also runs the program on it and the pin
traces must match clock for clock.

## Measurements

| Step | Tests | Local cells / flip-flops | Logic depth (ltp) | Notes |
|---|---|---|---|---|
| R007 | 6/6 | 4600 / 930 | 26 (D0: 11) | 768 of the flip-flops are the 32 x 24-bit program memory |
| R008 | 10/10 | 7022 / 1158 | 54 | + OSR, PULL/OUT, 4 x 32 TX FIFO, status; UART TX program (13 instructions) |
| R009 | 11/11 | 6555 / 1177 | 37 | registered fetch; OUT count is a plain 5-bit field. Remaining depth: shared pin-window shifters and the 16-bit X decrement |

## Programs

| Protocol | Instructions | Test | Notes |
|---|---|---|---|
| UART TX 8N1, 115200 at 60 MHz (521 clocks per bit) | 13 | `test_uart_tx_exact`, `test_uart_tx_flow_control` | each bit is 3 instructions because the delay field stops at 256 clocks |
