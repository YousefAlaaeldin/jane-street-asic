"""NEC infrared models (held-out protocol), timed in clock cycles of the design clock.

The design drives one pin with the demodulated IR signal: "mark" (carrier on) and "space" (carrier off). By default
a mark is the pin high (`active=1`, as for an LED driver); `active=0` models an active-low receiver output. Timing is
given in microseconds and scaled by `us`, the number of design clocks per microsecond (60 at 60 MHz; the self-tests
use 2 to run fast).

  frame:   leader mark 9 ms, leader space 4.5 ms, 32 bits LSB first (address, ~address, command, ~command; extended
           NEC uses a 16-bit address instead), then a stop mark.
  bit:     mark 562.5 us, then space 562.5 us (0) or 1687.5 us (1).
  repeat:  leader mark 9 ms, space 2.25 ms, stop mark.

Bands: +-10 % on the leader mark and spaces, +-20 % on bit marks and bit spaces (typical receiver tolerance). A mark
or space outside every band that could come next, including the gap between the 0 and 1 space bands, is an error
rather than a guess. Between frames the line idles (space) for any time.

NecReceiver is the benchmark model: the design is the transmitter. It logs ("frame", [b0, b1, b2, b3]) with the bytes
as sent (checking the complements is up to the test, so extended NEC also works) and ("repeat",), and raises
AssertionError on a timing or framing error.
NecSender is its partner, used by the self-tests; every timing is a parameter so it can play broken senders.
"""
from cocotb.triggers import FallingEdge

LEADER_MARK = (8100, 9900)
LEADER_SPACE = (4050, 4950)
REPEAT_SPACE = (2025, 2475)
BIT_MARK = (450, 675)
SPACE0 = (450, 675)
SPACE1 = (1350, 2025)


def _in(band, t):
    return band[0] <= t <= band[1]


class NecReceiver:
    def __init__(self, clk, get_line, us: float, active: int = 1, name: str = "nec"):
        assert us >= 1
        self.clk, self.get_line, self.us, self.active, self.name = clk, get_line, us, active, name
        self.log: list[tuple] = []

    def _mark(self) -> bool:
        return self.get_line() == self.active

    async def serve(self, timeout_cycles: int, events: int = 1) -> list[tuple]:
        """Follow the line until `events` frames or repeat codes have been decoded; returns the log."""
        us = self.us
        assert not self._mark(), f"{self.name}: line must idle in space"
        state = "idle"   # idle -> leader_space -> data (bits) / repeat_stop
        bits: list[int] = []
        run_start = 0
        cyc = 0
        prev = False
        target = len(self.log) + events
        while len(self.log) < target:
            await FallingEdge(self.clk)
            cyc += 1
            if cyc > timeout_cycles:
                raise TimeoutError(f"{self.name}: {events} event(s) not decoded within {timeout_cycles} cycles")
            m = self._mark()
            t_now = (cyc - run_start) / us  # length of the current run so far, in us
            # A space that has already outgrown every band it could be is an error now (the line may idle forever).
            if not m and state == "leader_space" and t_now > LEADER_SPACE[1]:
                raise AssertionError(f"{self.name}: space after the leader longer than {LEADER_SPACE[1]} us")
            if not m and state == "data" and len(bits) < 32 and t_now > SPACE1[1]:
                raise AssertionError(f"{self.name}: space of more than {SPACE1[1]} us inside a frame "
                                     f"(after {len(bits)} bits)")
            if m == prev:
                continue
            t = (cyc - run_start) / us  # length of the run that just ended, in us
            run_start = cyc
            prev = m
            if m:
                # a space just ended
                if state == "leader_space":
                    if _in(LEADER_SPACE, t):
                        state, bits = "data", []
                    elif _in(REPEAT_SPACE, t):
                        state = "repeat_stop"
                    else:
                        raise AssertionError(f"{self.name}: space of {t:.0f} us after the leader is neither a frame "
                                             f"({LEADER_SPACE}) nor a repeat ({REPEAT_SPACE})")
                elif state == "data":
                    if _in(SPACE0, t):
                        bits.append(0)
                    elif _in(SPACE1, t):
                        bits.append(1)
                    elif SPACE0[1] < t < SPACE1[0]:
                        raise AssertionError(f"{self.name}: bit space of {t:.0f} us, between a 0 (<= {SPACE0[1]}) and "
                                             f"a 1 (>= {SPACE1[0]}): ambiguous")
                    else:
                        raise AssertionError(f"{self.name}: bit space of {t:.0f} us is neither a 0 nor a 1")
            else:
                # a mark just ended
                if state == "idle":
                    if not _in(LEADER_MARK, t):
                        raise AssertionError(f"{self.name}: mark of {t:.0f} us where a leader "
                                             f"({LEADER_MARK} us) was expected")
                    state = "leader_space"
                elif state in ("data", "repeat_stop"):
                    if not _in(BIT_MARK, t):
                        raise AssertionError(f"{self.name}: bit mark of {t:.0f} us outside {BIT_MARK} us")
                    if state == "repeat_stop":
                        self.log.append(("repeat",))
                        state = "idle"
                    elif len(bits) == 32:  # that was the stop mark
                        self.log.append(("frame", [sum(bits[8 * k + i] << i for i in range(8)) for k in range(4)]))
                        state = "idle"
                else:
                    raise AssertionError(f"{self.name}: mark of {t:.0f} us while waiting for the leader space")
        return self.log


class NecSender:
    """NEC transmitter. set_line(v) drives the pin; mark = `active`. Timings in us are parameters."""

    def __init__(self, clk, set_line, us: float, active: int = 1, leader_mark=9000, leader_space=4500,
                 repeat_space=2250, bit_mark=562.5, space0=562.5, space1=1687.5):
        self.clk, self.set_line, self.us, self.active = clk, set_line, us, active
        self.leader_mark, self.leader_space, self.repeat_space = leader_mark, leader_space, repeat_space
        self.bit_mark, self.space0, self.space1 = bit_mark, space0, space1
        self.set_line(1 - active)

    async def _hold(self, mark: bool, t_us: float) -> None:
        self.set_line(self.active if mark else 1 - self.active)
        for _ in range(int(round(t_us * self.us))):
            await FallingEdge(self.clk)

    async def send_bytes(self, data4, gap_us: float = 2000) -> None:
        await self._hold(True, self.leader_mark)
        await self._hold(False, self.leader_space)
        for byte in data4:
            for i in range(8):
                await self._hold(True, self.bit_mark)
                await self._hold(False, self.space1 if (byte >> i) & 1 else self.space0)
        await self._hold(True, self.bit_mark)
        await self._hold(False, gap_us)

    async def send(self, address: int, command: int) -> None:
        await self.send_bytes([address, ~address & 0xFF, command, ~command & 0xFF])

    async def repeat(self, gap_us: float = 2000) -> None:
        await self._hold(True, self.leader_mark)
        await self._hold(False, self.repeat_space)
        await self._hold(True, self.bit_mark)
        await self._hold(False, gap_us)
