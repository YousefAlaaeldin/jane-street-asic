# D1 pio: small programmable state machines

Prototype for direction D1 (see `loop/DIRECTIONS.md`). Same top module and ports as `src/`, so it can be promoted
unchanged. Tests: `bash loop/test.sh explore/pio/test` in WSL. Area: `bash loop/synth.sh explore/pio/src
tt_um_yousefalaaeldin_protoemu`.

## Pins

| Pin | Use |
|---|---|
| `ui_in[0]`, `ui_in[1]`, `ui_in[2]` | host SPI SCK, MOSI, CS_N (mode 0, MSB first, SCK at most clk/8) |
| `uo_out[0]` | host SPI MISO (0 for now) |
| `uio[7:0]` | engine pins: `uio_out` = values, `uio_oe` = directions (1 = drive). Open drain = keep the value 0 and switch the direction |

The host port is a serial SPI slave so that the RP2350's hardware SPI can load programs and leave most pins free for
protocols. `ui_in[7:3]` and `uo_out[7:1]` are unused so far.

## Host commands (one per CS-low frame)

| First byte | Then | Effect |
|---|---|---|
| `0x01` WRITE_IMEM | address, then 3 bytes per instruction (big-endian) | writes instructions, address auto-increments |
| `0x02` WRITE_REG | index, then 1 byte per register | writes registers, index auto-increments |

| Register | Bits |
|---|---|
| 0 CTRL | bit 0: run engine 0. Writing 1 after 0 restarts it at PC 0; 0 freezes it (pins keep their values) |
| 1 SETCFG | `[2:0]` SET pin base, `[7:4]` SET pin count (1-8, 0 = 8). Reset value: base 0, count 8 |

## Instruction set (24 bits)

`[23:20]` opcode, `[19:12]` delay, `[11:0]` operand. **Every instruction takes 1 + delay clocks**, whether a jump is
taken or not, so a program's edges land on cycles you can count. Program memory: 32 instructions.

| Opcode | Name | Operand | Effect |
|---|---|---|---|
| 0 | `JMP` | `[11:9]` cond, `[4:0]` target | cond 0 always; 1 if X == 0; 2 if X != 0, and X is decremented either way; 3 if Y == 0; 4 if Y != 0, Y decremented either way; 5-7 never |
| 1 | `SET` | `[11:10]` dest, `[9:0]` value | dest 0 pins, 1 pin directions: value bits `[count-1:0]` go to pins `base .. base+count-1`, wrapping past pin 7, other pins unchanged; dest 2 X = value; 3 Y = value (X, Y are 16 bits) |
| 2-15 | reserved | | no-op (still 1 + delay clocks) |

`JMP X--` (cond 2) loops X + 1 times. Long waits: two nested loops with an 8-bit delay reach about 16 million clocks
(NEC IR's 9 ms leader is 540,000), e.g. the 3000-clock WS2812 reset in `test_long_wait_3000`.

The executable specification is `test/pioasm.py` (`Engine`): every RTL test also runs the program on it and the pin
traces must match clock for clock.

## Measurements

| Step | Tests | Local cells / flip-flops | Logic depth (ltp) | Notes |
|---|---|---|---|---|
| R007 | 6/6 | 4600 / 930 | 26 (D0: 11) | 768 of the flip-flops are the 32 x 24-bit program memory |
