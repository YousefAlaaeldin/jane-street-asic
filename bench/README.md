# Benchmark

The shared yardstick every direction is measured with. Protocol models live in `bench/protocols/` and talk to a design
only through pin-access callables (`bench/protocols/pins.py`), so the same model works for any pin mapping and for the
gate-level netlist. Model self-tests live in `bench/selftest/` (`bash loop/test.sh bench/selftest` in WSL).

Rules (see `loop/GUARDRAILS.md`): the benchmark only grows, changes happen in review runs, and every change is logged
in `CHANGELOG.md`.

## Designed protocols (the chip is built with these in mind)

| Protocol | Model | Status |
|---|---|---|
| UART TX side (design transmits) | `uart.UartSink` | done |
| UART RX side (design receives) | `uart.UartSource` | done |
| SPI master (design is master), modes 0-3 | `spi.SpiSlave` (partner: `spi.SpiMaster`) | done |
| I2C master (design is master), ACK/NACK, clock stretching, repeated START | `i2c.I2cSlave` (partner: `i2c.I2cMaster`; lines: `i2c.OpenDrainLine`) | done |

## Held-out protocols (the flexibility score)

These must be done later with **only a new program and a new testbench model, no RTL change** (GUARDRAILS rule 6).
Directions must not add hardware aimed at one of these by name; they should come for free from general primitives.

| Protocol | Why it is a good test | Model |
|---|---|---|
| 1-Wire (master) | open-drain, timed slots, reading a bit the slave drives | `onewire.OneWireSlave` (partner: `onewire.OneWireMaster`), done |
| WS2812 / NeoPixel | pulse-width encoding with tight timing, no clock | `ws2812.Ws2812Chain` (partner: `ws2812.Ws2812Driver`), done |
| PS/2 (host: the design reads a keyboard) | the device drives the clock in both directions, open-drain, odd parity, inhibit and request-to-send | `ps2.Ps2Device` (partner: `ps2.Ps2Host`), done |
| NEC infrared | pulse-distance coding with long gaps | `nec.NecReceiver` (partner: `nec.NecSender`), done |
| DMX512 (transmitter: the design is a lighting controller) | UART 8N2 at 250 kbaud with +-2 % on every edge, a break of at least 88 us and a mark after break of at least 8 us, packets of up to 513 slots | `dmx.DmxMonitor` (partner: `dmx.DmxSender`), done (R054) |
| SWD (host: the design is a debug probe) | one bidirectional pin with turnarounds, a three-way ACK (OK, WAIT and retry, sticky FAULT), 33-bit data phases with parity | `swd.SwdTarget` on `swd.SwdLine` (partner: `swd.SwdHost`), done (R042) |
| JTAG (host: the design is a JTAG probe) | 4-wire, a 16-state TAP driven by TMS, TMS = 1 on a scan's last bit, TDO read before the next rise, registers of different lengths (IR 4, DR 1 or 32) | `jtag.JtagTarget` (partner: `jtag.JtagHost`), done (R048) |
| CAN 2.0A (transmitter: the design sends base frames and reads the ACK back) | a wired-AND bus read back on RX, bit stuffing after 5 equal bits (including after the last CRC bit), CRC-15, an ACK slot driven by the receiver during the frame, resync on recessive-to-dominant edges | `can.CanReceiver` (partner: `can.CanSender`), done (R066) |
| MDIO (station: the design manages an Ethernet PHY, IEEE 802.3 clause 22) | a clock the design always drives, one bidirectional data line with a turnaround it must release for reads (the PHY drives TA's second bit and 16 data bits, changed after each MDC rise), a 32-bit preamble, setup and hold on MDC rises, MDC phases of at least 160 ns | `mdio.MdioPhy` on `mdio.MdioLine` (partner: `mdio.MdioStation`), done (R072) |
| I2S (controller: the design streams stereo audio to a DAC, Philips format) | the first stream with no idle state: SCK, WS and SD all driven by the design, WS one bit clock before each word's MSB, and every bit clock period equal to the first (a sender that waits for host data is a glitch, not a pause); 16-bit words in 16-bit slots | `i2s.I2sReceiver` (partner: `i2s.I2sSender`), done (R076) |
| SENT, SAE J2716 (receiver: the design reads a sensor) | the first held-out that asks the design to measure pulse lengths: values are falling-edge-to-falling-edge intervals of 12-27 sensor ticks, the tick comes from a 56-tick sync pulse (sensor clock +-20 %, successive syncs within 1/64), a CRC-4 over the data nibbles | `sent.SentSensor` (partner and reference: `sent.SentReceiver`), done (R120) |
| Wiegand, 26-bit H10301 (panel: the design reads a card reader) | the first held-out that asks the design to tell which of two lines pulsed (a 0 on DATA0, a 1 on DATA1, 20-100 us low, 200 us-20 ms apart) and to end a frame on silence (no start, stop or length); parity on the host is allowed | `wiegand.WiegandReader` (partner and reference: `wiegand.WiegandPanel`), done (R126) |
| Modbus RTU (receiver: the design reads a serial line) | the first held-out whose frames end on silence on one line: 11-bit characters (8 data bits, even parity), at least 3.5 character times between frames, more than 1.5 inside a frame makes it incomplete; CRC-16 and parity on the host are allowed | `modbus.ModbusMaster` (partner and reference: `modbus.ModbusReceiver`), done (R132) |
| HDLC on NRZI (receiver: the design reads a serial line) | the first held-out coded NRZI (a 0 is a change, a 1 none) and the first framed by an in-stream pattern: flags 0x7E, a 0 stuffed after five 1s, seven 1s abort; octets LSB first, FCS-16 (on the host is allowed) | `hdlc.HdlcSender` (partner and reference: `hdlc.HdlcReceiver`), done (R138) |
| ISO 7816-3 T=0 smart card (reader: the design is the interface device) | the first held-out that needs two timed jobs at once: the design supplies the card's clock (CLK, 1-5 MHz, which the card counts) without a pause while it times the I/O line in units of it (372 clocks per etu); cold reset (RST low 400+ clocks, ATR 400-40000 clocks after RST rises); one open-drain I/O line; 8 data bits LSB first with even parity; a parity error answered by an error signal at 10.5 etu and the character repeated; T=0 commands (header, procedure byte, data, status word) | `iso7816.SmartCard` (partner and reference: `iso7816.Reader`), done (R144) |
| HDMI CEC (initiator on a shared bus) | the first held-out in which the design checks its own output while it sends and withdraws inside the bit (arbitration on the 4 initiator address bits); one open-drain line; a bit is a low of 0.6 ms (1) or 1.5 ms (0) in 2.4 ms, after a start bit of 3.7 / 4.5 ms; blocks of 8 bits MSB first, EOM and ACK (read back at 1.05 ms, inverted in a broadcast); 3, 5 or 7 bit periods of free line before a frame | `cec.CecBus` (partner, reference and rival: `cec.CecInitiator`), done (R156) |
| HD44780 character display, 4-bit bus (controller: the design is the MPU side) | the first held-out with a parallel bus: four data pins, RS and RW must be stable around the strobe E, and both sides drive the data pins in turn; bytes as two nibbles, high first; the busy flag is read back and paces every access; power-on waits of 40 ms, 4.1 ms and 100 us | `hd44780.Lcd` (partner and reference: `hd44780.LcdHost`), done (R162) |
| 1-Wire, the design as the **device** (a DS18B20-like thermometer) | the first held-out in which the design is the addressed device of a bus with commands: it tells three pulse lengths apart (1, 0, reset), answers a reset with a presence pulse, and sends a 0 inside a slot the master opened, within 1 us of its edge; the master may be fast or slow anywhere in the standard | `onewire_host.OneWireHost` (partner: `onewire.OneWireSlave`), done (R168) |
| Manchester-coded serial (IEEE 802.3 convention) | clock recovery from an edge in every bit | `manchester.ManchesterSink` (design transmits) and `manchester.ManchesterSource` (design receives), done |

Stretch (may need assists, see D4): low-speed USB, 10BASE-T.
