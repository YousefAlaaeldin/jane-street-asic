<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

A protocol emulator for the Jane Street ASIC competition. The current version is milestone 1: a fixed-function
UART transmitter. When SEND (`uio_in[0]`) rises, the byte on `ui_in[7:0]` goes out on `uo_out[0]` at 115200 baud,
8N1, from the 60 MHz demo-board clock. `uo_out[1]` stays high while the byte is being sent.

Later versions replace the fixed UART with a programmable engine that can bit-bang UART, SPI, I2C and other protocols.

## How to test

1. Run the chip at 60 MHz and reset it.
2. Put a byte on `ui_in[7:0]` and raise `uio_in[0]`.
3. Read `uo_out[0]` with a USB-serial adapter set to 115200 baud, 8N1. Wait for BUSY (`uo_out[1]`) to drop before sending the next byte.

## External hardware

A 3.3V USB-serial adapter connected to `uo_out[0]` (TX) and ground.
