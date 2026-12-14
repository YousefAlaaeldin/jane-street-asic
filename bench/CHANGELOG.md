# Benchmark changelog

- 2026-12-14 (R000): created. UART sink/source models with self-tests; designed and held-out protocol lists.
- 2026-12-14 (R001): added `spi.SpiSlave` / `spi.SpiMaster` (modes 0-3, any word size, MSB or LSB first) with
  self-tests: loopback in all modes, hand-built waveforms, and negative tests (wrong CPOL, wrong CPHA, short frame,
  no frame). The slave requires MOSI to hold for one design clock around the sampling edge. Fixed `pins.in_bit` so two
  models can write the same bus in one timestep. Addition made in a work run while B0 is still being built (no
  direction is scored against it yet); see the question in STATUS.md about GUARDRAILS rule 5.
