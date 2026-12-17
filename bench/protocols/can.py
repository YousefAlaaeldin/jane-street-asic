"""CAN 2.0A models (held-out protocol), timed in clock cycles of the design clock.

CAN is a two-level bus: dominant (0) wins over recessive (1), a wired AND of every node's transmit pin. A node's
controller has a transmit pin TX and reads the bus back on RX through its transceiver. A base (2.0A) data frame is

    SOF (0) | ID 11 bits | RTR | IDE (0) | r0 | DLC 4 bits | data 0-8 bytes | CRC 15 bits | CRC delimiter (1)
    | ACK slot | ACK delimiter (1) | EOF 7 x (1)

with every field MSB first. The CRC (generator x^15+x^14+x^10+x^8+x^7+x^4+x^3+1 = 0x4599, initial value 0) covers SOF
through the last data bit, unstuffed. From SOF through the last CRC bit the transmitter stuffs: after 5 equal bits it
inserts one bit of the other value, which counts as the first bit of the next run, so a stuff bit also follows the
last CRC bit when that bit ends a run of 5. In the ACK slot the transmitter sends recessive and every receiver that
saw a correct frame drives dominant; the transmitter reads that back on RX. After EOF the bus stays recessive for at
least 3 bits (intermission) before the next SOF. 125 kbit/s at 60 MHz is 480 clocks per bit.

CanReceiver is the benchmark model: the design is the transmitter. Each clock it reads the design's TX, resolves the
bus (TX AND NOT its own ACK drive) and passes it to the design's RX through `set_rx`. It decodes online, because the
ACK must be driven during the frame and only after a correct CRC. It joins the bus after 11 recessive bits (bus
integration, as a real node does: dominant levels before that are ignored), hard-syncs on SOF, resyncs on every
recessive-to-dominant edge inside a frame, and samples each bit at `sample_point` of its nominal time. Transmitter
errors are recorded, phrased on the wire (L8), and raised by `frames()`: 6 equal bits in the stuffed region (stuff
error), a CRC that does not match (no ACK is driven), IDE recessive (an extended frame: not modelled), a CRC
delimiter, ACK delimiter, EOF bit or intermission bit that is not recessive, TX dominant in the ACK slot, an edge off
the bit grid (more than `tol` of its distance from the last sync edge, plus 2 clocks), and a frame cut off by the end
of the recording. After an error it waits for 11 recessive bits again. DLC 9-15 means 8 data bytes (as the spec
says). Not modelled: arbitration against other nodes, error and overload frames, extended IDs, remote-frame replies,
the transceiver's loop delay.
CanSender is its partner, used by the self-tests; parameters make it a broken transmitter.
"""
from cocotb.triggers import FallingEdge

POLY = 0x4599


def crc15(bits) -> int:
    """CAN CRC-15 of a bit sequence, as the spec's shift register (initial value 0)."""
    crc = 0
    for b in bits:
        nxt = (b & 1) ^ ((crc >> 14) & 1)
        crc = (crc << 1) & 0x7FFF
        if nxt:
            crc ^= POLY
    return crc


def frame_bits(ident: int, data=(), rtr: bool = False, dlc=None) -> list[int]:
    """Unstuffed bits from SOF through the last data bit (the CRC's input)."""
    data = list(data)
    if dlc is None:
        dlc = len(data)
    bits = [0] + [(ident >> (10 - k)) & 1 for k in range(11)] + [1 if rtr else 0, 0, 0]
    bits += [(dlc >> (3 - k)) & 1 for k in range(4)]
    if not rtr:
        for v in data:
            bits += [(v >> (7 - k)) & 1 for k in range(8)]
    return bits


def stuff(bits) -> list[int]:
    """Insert a complement bit after every run of 5 equal bits (the stuff bit starts the next run)."""
    out, last, run = [], None, 0
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            out.append(1 - b)
            last, run = 1 - b, 1
    return out


def wire_bits(ident: int, data=(), rtr: bool = False, dlc=None, crc_xor: int = 0, stuffing: bool = True,
              crc_delim: int = 1, drop_last_stuff: bool = False) -> list[int]:
    """Transmitter's bits from SOF through EOF, with the ACK slot recessive. `drop_last_stuff` leaves out a stuff
    bit that follows the last CRC bit (a common transmitter bug)."""
    body = frame_bits(ident, data, rtr, dlc)
    crc = crc15(body) ^ crc_xor
    body += [(crc >> (14 - k)) & 1 for k in range(15)]
    if stuffing:
        unstuffed, body = body, stuff(body)
        if drop_last_stuff and len(body) == len(stuff(unstuffed[:-1])) + 2:
            body = body[:-1]  # the last CRC bit ended a run of 5: its stuff bit is the final bit
    return body + [crc_delim, 1, 1] + [1] * 7


class CanReceiver:
    def __init__(self, clk, get_tx, set_rx, cpb: float = 480, sample_point: float = 0.5, tol: float = 0.02,
                 ack: bool = True, name: str = "can"):
        self.clk, self.get_tx, self.set_rx, self.name = clk, get_tx, set_rx, name
        self.cpb, self.sp, self.tol, self.ack = cpb, sample_point, tol, ack
        self.samples: list[int] = []      # the bus, once per clock
        self.received: list[tuple] = []   # (id, rtr, dlc, bytes) of every correct frame
        self.acked: list[bool] = []       # the bus in each correct frame's ACK slot
        self.errors: list[str] = []
        self._stopped = False
        self._acking = False
        self._c = -1
        self._state = "integrate"
        self._recessive = 0               # clocks of recessive bus while integrating
        self._prev = 1

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        self.errors.append(f"{self.name}: frame {len(self.received)}: {msg}")
        self._acking = False
        self._state, self._recessive = "integrate", 0

    def frames(self) -> list[tuple]:
        if self.errors:
            raise AssertionError(self.errors[0])
        if self._state in ("frame", "tail"):
            raise AssertionError(f"{self.name}: frame cut off by the end of the recording")
        return list(self.received)

    def _start_frame(self, c: int) -> None:
        self._state = "frame"
        self._ref_c, self._ref_k = c, 0   # sync edge: clock and the raw bit it starts
        self._k = 0                       # next raw bit to sample
        self._raw_last, self._run = None, 0
        self._bits: list[int] = []        # destuffed
        self._need = None                 # destuffed length through the last CRC bit, once DLC is known
        self._tail = 0                    # bits sampled after the stuffed region
        self._crc_ok = False

    def _bit_start(self, k: int) -> float:
        return self._ref_c + (k - self._ref_k) * self.cpb

    def _edge(self, c: int, falling: bool) -> None:
        d = c - self._ref_c
        n = round(d / self.cpb)
        if abs(d - n * self.cpb) > self.tol * d + 2:
            self._err(f"edge {d} clocks after the last sync edge is off the bit grid "
                      f"({self.cpb:g} clocks per bit +-{self.tol:.0%})")
            return
        if falling:
            self._ref_c, self._ref_k = c, self._ref_k + n

    def _sample(self, bus: int, tx: int) -> None:
        k = self._k
        self._k += 1
        if self._state == "frame":
            if self._run == 5:
                if bus == self._raw_last:
                    self._err(f"6 equal bits ({bus}) at bit {k}: stuff bit missing")
                    return
                self._raw_last, self._run = bus, 1
                if self._need is not None and len(self._bits) == self._need:
                    self._state = "tail"  # that was the stuff bit after the last CRC bit
                return
            self._run = self._run + 1 if bus == self._raw_last else 1
            self._raw_last = bus
            self._bits.append(bus)
            b = self._bits
            if len(b) == 14 and b[13] != 0:
                self._err("IDE recessive (an extended frame; only base frames are modelled)")
                return
            if len(b) == 19:
                dlc = int("".join(map(str, b[15:19])), 2)
                nbytes = 0 if b[12] else min(dlc, 8)
                self._need = 19 + 8 * nbytes + 15
            if self._need is not None and len(b) == self._need:
                body, crc = b[:-15], int("".join(map(str, b[-15:])), 2)
                self._crc_ok = crc == crc15(body)
                if self._run != 5:
                    self._state = "tail"
            return
        # tail: CRC delimiter (0), ACK slot (1), ACK delimiter (2), EOF (3-9), intermission (10-12)
        t = self._tail
        self._tail += 1
        if t == 0:
            if bus != 1:
                self._err("CRC delimiter dominant")
                return
            if not self._crc_ok:
                self._err("CRC does not match (no ACK driven)")
                return
            if self.ack:
                self._ack_from = round(self._bit_start(k + 1))
                self._ack_to = round(self._bit_start(k + 2))
        elif t == 1:
            if tx != 1:
                self._err("transmitter drove the ACK slot dominant")
                return
            b = self._bits
            ident = int("".join(map(str, b[1:12])), 2)
            dlc = int("".join(map(str, b[15:19])), 2)
            data = [int("".join(map(str, b[19 + 8 * j:27 + 8 * j])), 2) for j in range((len(b) - 34) // 8)]
            self.received.append((ident, b[12], dlc, data))
            self.acked.append(bus == 0)
        elif bus != 1:
            where = "ACK delimiter" if t == 2 else f"EOF bit {t - 2}" if t <= 9 else f"intermission bit {t - 9}"
            self._err(f"{where} dominant")
            return
        if t == 12:
            self._state = "idle"

    async def run(self) -> None:
        self.set_rx(1)
        while not self._stopped:
            await FallingEdge(self.clk)
            self._c += 1
            c = self._c
            if self.ack and self._state == "tail" and self._tail >= 1 and getattr(self, "_ack_from", None) is not None:
                self._acking = self._ack_from <= c < self._ack_to
            else:
                self._acking = False
            tx = self.get_tx() & 1
            bus = 0 if (self._acking or not tx) else 1
            self.set_rx(bus)
            self.samples.append(bus)
            prev, self._prev = self._prev, bus
            if self._state == "integrate":
                self._recessive = self._recessive + 1 if bus else 0
                if self._recessive >= 11 * self.cpb:
                    self._state = "idle"
                continue
            if self._state == "idle":
                if prev == 1 and bus == 0:
                    self._ack_from = None
                    self._start_frame(c)
                continue
            if bus != prev:
                self._edge(c, falling=bus == 0)
                if self._state == "integrate":
                    continue
            if c >= int(self._bit_start(self._k) + self.sp * self.cpb):
                self._sample(bus, tx)


class CanSender:
    """Partner model for the self-tests: drives TX through `set_tx` (1 = recessive) and reads the bus on `get_rx`
    in the middle of the ACK slot. `cpb` may be fractional (an off-rate sender)."""

    def __init__(self, clk, set_tx, get_rx, cpb: float = 480):
        self.clk, self.set_tx, self.get_rx, self.cpb = clk, set_tx, get_rx, cpb
        set_tx(1)

    async def idle(self, bits: float) -> None:
        self.set_tx(1)
        for _ in range(int(round(bits * self.cpb))):
            await FallingEdge(self.clk)

    async def send(self, ident: int, data=(), rtr: bool = False, dlc=None, **kw) -> bool:
        """Send one frame; return True if the bus was dominant in the middle of the ACK slot."""
        bits = wire_bits(ident, data, rtr, dlc, **kw)
        ack_bit = len(bits) - 9
        t, acked = 0.0, None
        for k, b in enumerate(bits):
            self.set_tx(b)
            end = (k + 1) * self.cpb
            n = round(end) - round(t)
            for j in range(n):
                await FallingEdge(self.clk)
                if k == ack_bit and j == n // 2:
                    acked = self.get_rx() == 0
            t = end
        self.set_tx(1)
        return bool(acked)
