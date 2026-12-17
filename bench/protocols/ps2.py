"""PS/2 models (held-out protocol), timed in clock cycles of the design clock.

PS/2 (keyboard and mouse port) uses two open-drain lines, CLK and DATA, each with a pull-up (`i2c.OpenDrainLine`).
The device always generates the clock, in both directions, at 10-16.7 kHz; the host can only hold CLK low to stop
(inhibit) the device, or hold it low and then pull DATA low to ask to send (request-to-send). Timing is given in
microseconds and scaled by `us`, the number of design clocks per microsecond (60 at 60 MHz; the self-tests use 2).

  device to host:  11 bits, start 0, 8 data bits LSB first, odd parity, stop 1. The device changes DATA in the middle
                   of CLK high; the host reads it on CLK falling edges. If the host holds CLK low before the 11th
                   falling edge, the device aborts and sends the byte again later.
  host to device:  the host holds CLK low for at least 100 us, pulls DATA low (the start bit), releases CLK. The
                   device then clocks 10 bits: the host changes DATA while CLK is low and must hold it while CLK is
                   high (the device reads it then): 8 data bits LSB first, odd parity, stop 1 (DATA released). The
                   device acknowledges by pulling DATA low during an 11th clock.

Ps2Device is the benchmark model: the design is the host (it receives scan codes and sends commands), the model is a
small keyboard. It answers commands like a keyboard: 0xED (set LEDs) -> 0xFA, then its data byte -> 0xFA (stored in
`leds`); 0xEE (echo) -> 0xEE; 0xFF (reset) -> 0xFA, 0xAA; anything else -> 0xFA. Replies go out before queued scan
codes. It logs ("tx", byte) for every byte it finished sending, ("abort", bit) for every send the host inhibited,
("rx", byte) for every command, and raises AssertionError on a host error: a request-to-send under 100 us, DATA
pulled low with CLK high outside a frame, DATA changing while CLK is high, CLK held by the host during a command,
a parity error or a stop bit of 0.
`answer_us` (R084) makes the device answer a request-to-send late: it starts clocking that long after the
request-to-send state (CLK released, DATA low) appears; 0 (the default) starts at once. A device "should check for
this state at intervals not to exceed 10 milliseconds" (Chapweske, "Host-to-Device Communication"), so 0-10,000 us.
(The same page bounds the start at 15 ms from the host's first CLK-low edge; with a 100 us request and a 10 ms poll
that holds, and a host that inhibits for long stretches, as the designs' programs do, is only bounded by the poll.)
The host must keep DATA low and CLK released meanwhile (checked).
Ps2Host is its partner, used by the self-tests; its timings are parameters so it can play broken hosts.
"""
from cocotb.triggers import FallingEdge

from .i2c import OpenDrainLine


def odd_parity(byte: int) -> int:
    """The parity bit that makes the count of ones in byte + parity odd."""
    return 1 ^ (bin(byte & 0xFF).count("1") & 1)


class Ps2Device:
    def __init__(self, clk, clk_line: OpenDrainLine, data_line: OpenDrainLine, us: float, half_us: float = 40,
                 name: str = "ps2", answer_us: float = 0):
        assert us >= 1 and 30 <= half_us <= 50, "PS/2 clock is 10-16.7 kHz: a half period of 30-50 us"
        assert 0 <= answer_us <= 10_000, "a device polls for a request-to-send at least every 10 ms"
        self.answer = round(answer_us * us)
        self.clk, self.cl, self.dl, self.us, self.name = clk, clk_line, data_line, us, name
        self.half = round(half_us * us)
        self.queue: list[int] = []
        self.log: list[tuple] = []
        self.leds = None
        self._led_next = False
        self._stopped = False
        self._host_low = 0

    def send(self, *codes: int) -> None:
        """Queue scan codes for the host."""
        self.queue += [c & 0xFF for c in codes]

    def stop(self) -> None:
        self._stopped = True

    async def _tick(self, n: int = 1) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def run(self) -> None:
        """Serve the bus until stop(): send queued bytes when the bus is idle, take commands when asked."""
        low = idle = 0
        while not self._stopped:
            await self._tick()
            c, d = self.cl.level(), self.dl.level()
            if c == 0:  # the host holds CLK low (the device only pulls it inside a frame)
                low, idle = low + 1, 0
                continue
            if d == 0:
                assert low, f"{self.name}: host pulled DATA low with CLK high outside a frame"
                held = low / self.us
                assert held >= 100, f"{self.name}: request-to-send held CLK low {held:.0f} us (minimum 100)"
                for _ in range(self.answer):  # the late device: it has not polled yet
                    await self._tick()
                    assert self.cl.level() == 1 and self.dl.level() == 0, \
                        f"{self.name}: host left the request-to-send state before the device answered"
                low = idle = 0
                await self._receive()
                continue
            low, idle = 0, idle + 1
            if self.queue and idle >= 50 * self.us:  # both lines high for 50 us
                if await self._transmit(self.queue[0]):
                    self.queue.pop(0)
                idle, low = 0, self._host_low  # a host may start holding CLK during the last high phase

    async def _clock_low(self) -> None:
        self.cl.pull(self.name, 1)
        await self._tick(self.half)
        self.cl.pull(self.name, 0)

    async def _receive(self) -> None:
        bits = []
        for k in range(10):
            await self._clock_low()
            v = self.dl.level()  # the value held up to the rising edge ...
            for _ in range(self.half):
                await self._tick()
                assert self.cl.level() == 1, f"{self.name}: host holds CLK low during a command (bit {k})"
                assert self.dl.level() == v, f"{self.name}: host changed DATA while CLK was high (bit {k})"
            bits.append(v)  # ... and still there at the end of the high phase
        byte = sum(b << i for i, b in enumerate(bits[:8]))
        assert bits[8] == odd_parity(byte), f"{self.name}: parity error in command {byte:#04x}"
        assert bits[9] == 1, f"{self.name}: stop bit 0 in command {byte:#04x} (host did not release DATA)"
        self.dl.pull(self.name, 1)  # acknowledge: DATA low through an 11th clock
        await self._tick(self.half // 2)
        await self._clock_low()
        await self._tick(self.half // 2)
        self.dl.pull(self.name, 0)
        self.log.append(("rx", byte))
        self._respond(byte)

    def _respond(self, byte: int) -> None:
        if self._led_next:
            self.leds, self._led_next, reply = byte, False, [0xFA]
        elif byte == 0xED:
            self._led_next, reply = True, [0xFA]
        elif byte == 0xEE:
            reply = [0xEE]
        elif byte == 0xFF:
            reply = [0xFA, 0xAA]
        else:
            reply = [0xFA]
        self.queue[0:0] = reply

    async def _high(self, n: int, abort: bool = True) -> bool:
        """Wait n clocks with CLK released; False if the host pulls it low meanwhile (inhibit). Without `abort`,
        count the trailing clocks the host holds CLK low in `_host_low`."""
        self._host_low = 0
        for _ in range(n):
            await self._tick()
            if self.cl.level() == 0:
                if abort:
                    return False
                self._host_low += 1
            else:
                self._host_low = 0
        return True

    async def _transmit(self, byte: int) -> bool:
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [odd_parity(byte), 1]
        q = self.half // 2
        for k, b in enumerate(bits):
            self.dl.pull(self.name, 1 - b)  # DATA changes in the middle of CLK high
            if not await self._high(q):
                return self._abort(k)
            await self._clock_low()
            if not await self._high(self.half - q, abort=k < 10):  # after the 11th falling edge it is sent
                return self._abort(k)
        self.dl.pull(self.name, 0)
        self.log.append(("tx", byte))
        return True

    def _abort(self, k: int) -> bool:
        self.dl.pull(self.name, 0)
        self.cl.pull(self.name, 0)
        self.log.append(("abort", k))
        return False


class Ps2Host:
    """Partner model: the host side, for the self-tests. `rts_us` is how long it holds CLK low before sending;
    `late_data` makes it change DATA just after CLK rises instead of while CLK is low (a broken host);
    `parity_error` sends the wrong parity bit; `keep_data_low` never releases DATA for the stop bit."""

    def __init__(self, clk, clk_line: OpenDrainLine, data_line: OpenDrainLine, us: float, rts_us: float = 110,
                 late_data: bool = False, parity_error: bool = False, keep_data_low: bool = False,
                 name: str = "host"):
        self.clk, self.cl, self.dl, self.us, self.name = clk, clk_line, data_line, us, name
        self.rts = round(rts_us * us)
        self.late_data, self.parity_error, self.keep_data_low = late_data, parity_error, keep_data_low

    async def _tick(self, n: int = 1) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def _edge(self, to: int, timeout_cycles: int) -> None:
        prev = self.cl.level()
        for _ in range(timeout_cycles):
            await self._tick()
            c = self.cl.level()
            if prev != c and c == to:
                return
            prev = c
        raise TimeoutError(f"{self.name}: no CLK {'rising' if to else 'falling'} edge")

    async def receive(self, timeout_cycles: int = 1_000_000) -> int:
        """Read one byte the device sends (on CLK falling edges); check start, parity and stop."""
        bits = []
        for _ in range(11):
            await self._edge(0, timeout_cycles)
            bits.append(self.dl.level())
        byte = sum(b << i for i, b in enumerate(bits[1:9]))
        assert bits[0] == 0 and bits[10] == 1 and bits[9] == odd_parity(byte), f"{self.name}: bad frame {bits}"
        await self._edge(1, timeout_cycles)  # the end of the 11th clock
        return byte

    async def inhibit(self, clocks: int) -> None:
        self.cl.pull(self.name, 1)
        await self._tick(clocks)
        self.cl.pull(self.name, 0)

    async def send(self, byte: int, timeout_cycles: int = 1_000_000) -> bool:
        """Send one command byte; return True if the device acknowledged it."""
        self.cl.pull(self.name, 1)
        await self._tick(self.rts)
        self.dl.pull(self.name, 1)  # start bit
        await self._tick(round(5 * self.us))
        self.cl.pull(self.name, 0)
        par = odd_parity(byte) ^ int(self.parity_error)
        bits = [(byte >> i) & 1 for i in range(8)] + [par, 0 if self.keep_data_low else 1]
        for b in bits:
            await self._edge(0, timeout_cycles)
            if self.late_data:
                await self._edge(1, timeout_cycles)
                await self._tick(2)
            self.dl.pull(self.name, 1 - b)
        await self._edge(0, timeout_cycles)  # 11th falling edge: the device's acknowledge
        acked = self.dl.level() == 0
        await self._edge(1, timeout_cycles)
        self.dl.pull(self.name, 0)
        return acked
