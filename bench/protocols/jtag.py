"""JTAG (IEEE 1149.1) models (held-out protocol), timed in clock cycles of the design clock.

JTAG has four lines: TCK, TMS and TDI from the host, TDO from the target. On every TCK rising edge the target samples
TMS (which moves its 16-state TAP controller) and, in Shift-IR or Shift-DR, shifts TDI into the selected register; it
changes TDO on TCK falling edges, so a host reads a TDO bit before the next rising edge. Registers shift LSB first.
The last bit of a scan is sent with TMS = 1 (Shift -> Exit1), which a program must place on that bit, not after it.

JtagTarget is the benchmark model: the design is the host (a JTAG probe), the model one TAP with a 4-bit instruction
register (Capture-IR loads 0b0001, as the standard requires: its two low bits are 0 1), and data registers selected by
the instruction: IDCODE (0b1110, 32 bits, read-only, selected after Test-Logic-Reset), BYPASS (0b1111 and every
unknown code, 1 bit, captures 0) and USER (0b1010, 32 bits: Capture-DR loads its value, Update-DR stores what was
shifted in). A data register of length L delays TDI by L bits onto TDO, as in hardware. TDO is driven only in the
Shift states; elsewhere it reads 1 (pull-up). Five TCK cycles with TMS = 1 reach Test-Logic-Reset from any state.

It logs ("tlr",) on entering Test-Logic-Reset, ("ir", value) on Update-IR and ("dr", instruction, bits shifted,
register value at update) on Update-DR, and records every state it passes through in `states`. It raises
AssertionError on a host error, phrased on the wire (L8): TMS or TDI changing at a TCK rising edge (it samples the
levels held in the clock before the edge, L6, and they must still hold at the edge: setup) or within `hold` clocks
after it, and a TCK high or low phase shorter than `min_half` clocks. TRST and boundary scan are not modelled.
`out_delay` (default 0, added R057) delays every TDO change by that many clocks after the target sees TCK fall, as a
real target's output delay does; a host must still read the right bit (C21: check sample points with 1 clock).
JtagHost is its partner, used by the self-tests; flags make it a broken host.
"""
from cocotb.triggers import FallingEdge

IR_LEN = 4
IDCODE_IR, BYPASS_IR, USER_IR = 0b1110, 0b1111, 0b1010

TLR, RTI, SEL_DR, CAP_DR, SH_DR, EX1_DR, PAUSE_DR, EX2_DR, UPD_DR, SEL_IR, CAP_IR, SH_IR, EX1_IR, PAUSE_IR, \
    EX2_IR, UPD_IR = range(16)
NAMES = ["TLR", "RTI", "SelDR", "CapDR", "ShDR", "Ex1DR", "PauseDR", "Ex2DR", "UpdDR", "SelIR", "CapIR", "ShIR",
         "Ex1IR", "PauseIR", "Ex2IR", "UpdIR"]
# next state for TMS = 0, TMS = 1
NEXT = {
    TLR: (RTI, TLR), RTI: (RTI, SEL_DR), SEL_DR: (CAP_DR, SEL_IR), CAP_DR: (SH_DR, EX1_DR), SH_DR: (SH_DR, EX1_DR),
    EX1_DR: (PAUSE_DR, UPD_DR), PAUSE_DR: (PAUSE_DR, EX2_DR), EX2_DR: (SH_DR, UPD_DR), UPD_DR: (RTI, SEL_DR),
    SEL_IR: (CAP_IR, TLR), CAP_IR: (SH_IR, EX1_IR), SH_IR: (SH_IR, EX1_IR), EX1_IR: (PAUSE_IR, UPD_IR),
    PAUSE_IR: (PAUSE_IR, EX2_IR), EX2_IR: (SH_IR, UPD_IR), UPD_IR: (RTI, SEL_DR),
}


class JtagTarget:
    def __init__(self, clk, get_tck, get_tms, get_tdi, set_tdo, idcode: int = 0x4BA00477, user: int = 0,
                 hold: int = 1, min_half: int = 2, name: str = "jtag", out_delay: int = 0):
        self.clk, self.get_tck, self.get_tms, self.get_tdi, self.set_tdo = clk, get_tck, get_tms, get_tdi, set_tdo
        self.idcode, self.user, self.hold, self.min_half, self.name = idcode, user, hold, min_half, name
        self.state = TLR
        self.ir = IDCODE_IR
        self.sr: list[int] = []
        self.shifted = 0
        self.log: list[tuple] = []
        self.states: list[str] = []
        self._stopped = False
        self.out_delay = out_delay
        self._pending: list[list] = []  # [clocks left, TDO level]
        set_tdo(1)

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    def _dr_len(self) -> int:
        return 32 if self.ir in (IDCODE_IR, USER_IR) else 1

    def _rise(self, tms: int, tdi: int) -> None:
        s = self.state
        if s == CAP_DR:
            n = self._dr_len()
            v = self.idcode if self.ir == IDCODE_IR else self.user if self.ir == USER_IR else 0
            self.sr = [(v >> i) & 1 for i in range(n)]
            self.shifted = 0
        elif s == CAP_IR:
            self.sr = [(0b0001 >> i) & 1 for i in range(IR_LEN)]
            self.shifted = 0
        elif s in (SH_DR, SH_IR):
            self.sr = self.sr[1:] + [tdi]
            self.shifted += 1
        nxt = NEXT[s][tms]
        if nxt == UPD_IR:
            self.ir = sum(b << i for i, b in enumerate(self.sr))
            self.log.append(("ir", self.ir))
        elif nxt == UPD_DR:
            value = sum(b << i for i, b in enumerate(self.sr))
            if self.ir == USER_IR:
                self.user = value
            self.log.append(("dr", self.ir, self.shifted, value))
        elif nxt == TLR and s != TLR:
            self.ir = IDCODE_IR
            self.log.append(("tlr",))
        self.state = nxt
        self.states.append(NAMES[nxt])

    def _fall(self) -> None:
        v = self.sr[0] if self.state in (SH_DR, SH_IR) else 1
        if self.out_delay:
            self._pending.append([self.out_delay, v])
        else:
            self.set_tdo(v)

    def _tick_pending(self) -> None:
        for p in self._pending:
            p[0] -= 1
            if p[0] == 0:
                self.set_tdo(p[1])
        self._pending = [p for p in self._pending if p[0] > 0]

    async def run(self) -> None:
        prev_tck, prev_tms, prev_tdi = self.get_tck(), self.get_tms(), self.get_tdi()
        hold_left, hold_v, phase = 0, (0, 0), self.min_half  # the first phase is not judged
        while not self._stopped:
            await FallingEdge(self.clk)
            self._tick_pending()
            tck, tms, tdi = self.get_tck(), self.get_tms(), self.get_tdi()
            if hold_left:
                if (tms, tdi) != hold_v:
                    self._err(f"TMS/TDI changed within {self.hold} clocks after TCK rose (hold)")
                hold_left -= 1
            if tck != prev_tck:
                if phase < self.min_half:
                    self._err(f"TCK {'low' if tck else 'high'} for {phase} clocks (minimum {self.min_half})")
                phase = 0
                if tck:
                    hold_v = (prev_tms, prev_tdi)  # the levels held before the edge (L6)
                    if (tms, tdi) != hold_v:
                        self._err("TMS/TDI changed at the TCK rising edge (setup)")
                    hold_left = self.hold
                    self._rise(prev_tms, prev_tdi)
                else:
                    self._fall()
            phase += 1
            prev_tck, prev_tms, prev_tdi = tck, tms, tdi


class JtagHost:
    """Partner model for the self-tests: drives TCK, TMS, TDI through setters with `half` clocks per phase and reads
    TDO just before each rising edge. Broken-host flags: glitch_cycle (inverts TDI 1 clock after TCK rises in that
    cycle, counted from the host's first cycle), setup_cycle (changes TDI together with TCK's rise in that cycle),
    no_exit_tms (sends a scan's last bit with TMS = 0 and leaves the Shift state one cycle later)."""

    def __init__(self, clk, set_tck, set_tms, set_tdi, get_tdo, half: int = 4, glitch_cycle=None,
                 setup_cycle=None, no_exit_tms=False):
        assert half >= 2
        self.clk, self.set_tck, self.set_tms, self.set_tdi, self.get_tdo = clk, set_tck, set_tms, set_tdi, get_tdo
        self.half, self.glitch_cycle, self.setup_cycle, self.no_exit_tms = half, glitch_cycle, setup_cycle, no_exit_tms
        self.n = 0
        set_tck(0)
        set_tms(1)
        set_tdi(0)

    async def _ticks(self, n: int) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def cycle(self, tms: int, tdi: int = 0) -> int:
        """One TCK cycle, low then high; returns TDO as read just before the rise."""
        self.set_tms(tms)
        if self.setup_cycle == self.n:
            await self._ticks(self.half)
            v = self.get_tdo()
            self.set_tdi(tdi)
        else:
            self.set_tdi(tdi)
            await self._ticks(self.half)
            v = self.get_tdo()
        self.set_tck(1)
        if self.glitch_cycle == self.n:
            await self._ticks(1)
            self.set_tdi(1 - tdi)
            await self._ticks(self.half - 1)
        else:
            await self._ticks(self.half)
        self.set_tck(0)
        self.n += 1
        return v

    async def reset(self) -> None:
        """Test-Logic-Reset (5 x TMS = 1), then Run-Test/Idle."""
        for _ in range(5):
            await self.cycle(1)
        await self.cycle(0)

    async def _scan(self, value: int, n: int, pause_at=None) -> int:
        out = 0
        for i in range(n):
            last = i == n - 1
            pause = pause_at is not None and i == pause_at - 1  # bit i goes out with TMS = 1: Shift -> Exit1
            tms = 1 if (last and not self.no_exit_tms) or pause else 0
            out |= (await self.cycle(tms, (value >> i) & 1)) << i
            if pause:
                await self.cycle(0)   # Pause
                await self.cycle(1)   # Exit2
                await self.cycle(0)   # back to Shift (no shift on this edge)
        if self.no_exit_tms:
            await self.cycle(1)       # Exit1, one extra bit late
        await self.cycle(1)           # Update
        await self.cycle(0)           # Run-Test/Idle
        return out

    async def shift_ir(self, value: int, n: int = IR_LEN) -> int:
        """From Run-Test/Idle: Select-DR, Select-IR, Capture-IR, Shift-IR; returns what TDO showed."""
        for tms in (1, 1, 0, 0):
            await self.cycle(tms)
        return await self._scan(value, n)

    async def shift_dr(self, value: int, n: int, pause_at=None) -> int:
        """From Run-Test/Idle: Select-DR, Capture-DR, Shift-DR; `pause_at` = i passes through Pause-DR before bit i."""
        for tms in (1, 0, 0):
            await self.cycle(tms)
        return await self._scan(value, n, pause_at)
