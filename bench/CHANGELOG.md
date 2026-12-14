# Benchmark changelog

- 2026-12-14 (R000): created. UART sink/source models with self-tests; designed and held-out protocol lists.
- 2026-12-14 (R001): added `spi.SpiSlave` / `spi.SpiMaster` (modes 0-3, any word size, MSB or LSB first) with
  self-tests: loopback in all modes, hand-built waveforms, and negative tests (wrong CPOL, wrong CPHA, short frame,
  no frame). The slave requires MOSI to hold for one design clock around the sampling edge. Fixed `pins.in_bit` so two
  models can write the same bus in one timestep. Addition made in a work run while B0 is still being built (no
  direction is scored against it yet); see the question in STATUS.md about GUARDRAILS rule 5.
- 2026-12-15 (R002): added `i2c.OpenDrainLine` (wired-AND line with pull-up, fed back to the design's input pin),
  `i2c.I2cSlave` (register-pointer memory: ACKs its address and every written byte, NACKs other addresses, optional
  clock stretching after every ACK, repeated START, event log) and `i2c.I2cMaster` (partner, can be told to ignore
  stretching). Self-tests: write and write+repeated-START+read at two speeds with and without stretching, wrong
  address NACKed with memory untouched, a hand-built waveform (ACKs on the bus, memory written, SCL held only after
  ACKs), negative tests (SDA changing on the clock SCL rises, STOP inside a byte, a master that ignores stretching).
  Work-run addition while B0 is still being built, same reading of GUARDRAILS rule 5 as R001.
