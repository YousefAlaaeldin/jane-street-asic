"""UART (8N1 by default) models, timed in clock cycles of the design clock.

UartSink   decodes bytes the design transmits (checks start and stop bits).
UartSource drives bytes into the design (for testing a design's UART receiver).
"""
from cocotb.triggers import ClockCycles, FallingEdge


class UartSink:
    def __init__(self, clk, get_tx, clks_per_bit: int, data_bits: int = 8):
        self.clk, self.get, self.cpb, self.bits = clk, get_tx, clks_per_bit, data_bits

    async def receive(self, timeout_cycles: int | None = None) -> int:
        """Wait for a start bit, sample each bit in its middle, check the stop bit, return the byte."""
        waited = 0
        while self.get() == 1:
            await FallingEdge(self.clk)
            waited += 1
            if timeout_cycles is not None and waited > timeout_cycles:
                raise TimeoutError("UART: no start bit")
        await ClockCycles(self.clk, self.cpb // 2)
        assert self.get() == 0, "UART: start bit glitch"
        value = 0
        for i in range(self.bits):
            await ClockCycles(self.clk, self.cpb)
            value |= self.get() << i
        await ClockCycles(self.clk, self.cpb)
        assert self.get() == 1, "UART: missing stop bit"
        return value


class UartSource:
    def __init__(self, clk, set_rx, clks_per_bit: int, data_bits: int = 8):
        self.clk, self.set, self.cpb, self.bits = clk, set_rx, clks_per_bit, data_bits
        self.set(1)  # idle high

    async def send(self, value: int, stop_bits: int = 1) -> None:
        self.set(0)
        await ClockCycles(self.clk, self.cpb)
        for i in range(self.bits):
            self.set((value >> i) & 1)
            await ClockCycles(self.clk, self.cpb)
        self.set(1)
        await ClockCycles(self.clk, self.cpb * stop_bits)
