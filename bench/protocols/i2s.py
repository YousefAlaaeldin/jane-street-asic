"""I2S models (held-out protocol, Philips I2S format), timed in clock cycles of the design clock.

I2S carries a continuous stream of stereo audio samples on three lines, all driven by the controller (here the
design): SCK (the bit clock), WS (word select: 0 = left, 1 = right) and SD (serial data). Data is two's complement,
MSB first, changed while SCK is low and sampled on SCK rising edges. WS changes one bit clock *before* the MSB of the
word it selects (the Philips one-bit delay), so the rise where WS first shows a new channel carries the LSB of the
previous word. This model uses slots as wide as the word (`bits`, 16 by default: 32 bit clocks per stereo frame).

Unlike every other benchmark protocol, I2S has no idle state between words: a receiver (a DAC) runs from the bit
clock, so a sender that stops for a moment (waiting for data from its host) is a glitch in the audio, not a pause.
The receiver therefore requires every bit clock period, rising edge to rising edge, to equal the first one it measured
after locking (within `jitter` clocks, default 0), and WS to change exactly every `bits` bit clocks.

I2sReceiver is the benchmark model: it locks on the first WS change to 0 (left), then logs every complete stereo frame
as (left, right) in `frames` (unsigned `bits`-bit values) and raises AssertionError on a sender error, phrased on the
wire (L8): SD or WS changing in the clock before an SCK rise (setup) or within `hold` clocks after it, an SCK phase
shorter than `min_half` clocks, a bit clock period off the locked one by more than `jitter` (a stalled or uneven
stream), and WS changing after a number of bit clocks other than `bits`. The period it locked to is `period`.
Not modelled: slots wider than the word, the left-justified and right-justified formats (a left-justified sender is
decoded one bit off, so its data checks fail), the receiver's master clock.
I2sSender is its partner, used by the self-tests; parameters make it a broken sender.
"""
from cocotb.triggers import FallingEdge


class I2sReceiver:
    def __init__(self, clk, get_sck, get_ws, get_sd, bits: int = 16, hold: int = 1, min_half: int = 2,
                 jitter: int = 0, period: int | None = None, name: str = "i2s"):
        self.clk, self.get_sck, self.get_ws, self.get_sd, self.name = clk, get_sck, get_ws, get_sd, name
        self.bits, self.hold, self.min_half, self.jitter, self.period = bits, hold, min_half, jitter, period
        self.frames: list[tuple[int, int]] = []
        self.locked = False
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    async def run(self) -> None:
        prev_sck, prev_lines = self.get_sck(), (self.get_ws(), self.get_sd())
        t = phase = 0
        seen_edge = False
        hold_left, hold_v = 0, None
        last_rise = None
        prev_ws = None
        word = n = 0
        ch = None
        left = None
        while not self._stopped:
            await FallingEdge(self.clk)
            t += 1
            phase += 1
            sck, lines = self.get_sck(), (self.get_ws(), self.get_sd())
            if hold_left:
                if lines != hold_v:
                    self._err(f"{'WS' if lines[0] != hold_v[0] else 'SD'} changed within {self.hold} clocks "
                              f"after SCK rose (hold)")
                hold_left -= 1
            if sck != prev_sck:
                if seen_edge and phase < self.min_half:
                    self._err(f"SCK {'high' if prev_sck else 'low'} for {phase} clocks (minimum {self.min_half})")
                seen_edge, phase = True, 0
                if sck:                                        # rising edge: sample WS and SD
                    if lines != prev_lines:
                        self._err(f"{'WS' if lines[0] != prev_lines[0] else 'SD'} changed in the clock before "
                                  f"SCK rose (setup)")
                    hold_left, hold_v = self.hold, lines
                    if self.locked and last_rise is not None:
                        p = t - last_rise
                        if self.period is None:
                            self.period = p
                        elif abs(p - self.period) > self.jitter:
                            self._err(f"bit clock period {p} clocks, locked at {self.period} (jitter allowed "
                                      f"{self.jitter}): the stream stalled or the clock is uneven")
                    last_rise = t
                    ws, sd = lines
                    if self.locked:
                        word, n = (word << 1) | sd, n + 1
                        done, changed = n == self.bits, ws != prev_ws
                        if done != changed:
                            self._err(f"WS changed after {n} bit clocks (want {self.bits})" if changed else
                                      f"WS did not change after {self.bits} bit clocks")
                        if done:
                            if ch == 0:
                                left = word
                            elif left is not None:
                                self.frames.append((left, word))
                                left = None
                            word = n = 0
                            ch = ws
                    elif prev_ws == 1 and ws == 0:             # lock: the next rise carries the left word's MSB
                        self.locked, word, n, ch = True, 0, 0, 0
                    prev_ws = ws
            prev_sck, prev_lines = sck, lines


class I2sSender:
    """Partner model for the self-tests: drives SCK, WS and SD, `half` clocks per SCK phase, changing WS and SD in the
    middle of the low phase. Broken-sender options: `msb_delay` 0 (left-justified: WS changes with the MSB),
    `change_on_rise` (SD and WS change in the clock SCK rises), `slot` (bit clocks per word, `bits` + 1 to make WS
    late), and `stall` = (frame index, clocks): SCK held low that many clocks longer before that frame."""

    def __init__(self, clk, set_sck, set_ws, set_sd, bits: int = 16, half: int = 5):
        self.clk, self.set_sck, self.set_ws, self.set_sd = clk, set_sck, set_ws, set_sd
        self.bits, self.half = bits, half
        set_sck(0)
        set_ws(1)
        set_sd(0)

    async def _wait(self, n: int) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def send(self, frames, msb_delay: int = 1, change_on_rise: bool = False, slot: int | None = None,
                   stall=None, lead: int = 2, tail: int = 2) -> None:
        slot = slot or self.bits
        sd, chans, starts = [0] * lead, [1] * lead, {}
        for i, (lft, rgt) in enumerate(frames):
            starts[len(sd)] = i
            for c, w in ((0, lft), (1, rgt)):
                sd += [(w >> (self.bits - 1 - k)) & 1 for k in range(self.bits)] + [0] * (slot - self.bits)
                chans += [c] * slot
        sd += [0] * tail
        chans += [0] * tail
        ws = [chans[min(i + msb_delay, len(chans) - 1)] for i in range(len(chans))]
        lo1 = self.half // 2
        for i in range(len(sd)):
            if stall and starts.get(i) == stall[0]:
                await self._wait(stall[1])
            if change_on_rise:
                await self._wait(self.half)
                self.set_ws(ws[i])
                self.set_sd(sd[i])
            else:
                await self._wait(lo1)
                self.set_ws(ws[i])
                self.set_sd(sd[i])
                await self._wait(self.half - lo1)
            self.set_sck(1)
            await self._wait(self.half)
            self.set_sck(0)
