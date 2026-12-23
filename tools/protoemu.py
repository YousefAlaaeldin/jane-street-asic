"""Host library for the protocol emulator chip (R187).

    from protoemu import Chip
    chip = Chip(xfer)              # xfer(data: bytes) -> bytes: one SPI frame, CS_N low throughout, mode 0, MSB first;
                                   # returns what came back on MISO, as many bytes as were sent
    chip.run(words, registers)     # a program (24-bit words, see d1asm.py) and the values of registers 1-8
    chip.send([0x48, 0x69])        # 32-bit words to the program; waits for room, never loses one
    chip.receive(1)                # 32-bit words from it; waits for them

Plain Python with no imports, so that MicroPython can run it too. Tested in simulation against the chip's RTL
(test_host_library*), not yet on a board. The frames and the reasons are in docs/info.md, "Host commands".

Waiting is bounded by `polls` status reads that bring nothing, not by a clock; at the end of them HostTimeout is raised.
NoChip is raised as soon as a status byte is one the chip cannot send, such as 0x00 or 0xFF from a dead or unplugged one.
"""


class HostTimeout(Exception):
    """`done`: words sent before the wait gave up, or the list of words received."""

    def __init__(self, what, done=None):
        super().__init__(what)
        self.done = done


class NoChip(Exception):
    pass


class Status:
    """The status byte, decoded."""

    def __init__(self, byte):
        self.byte = byte
        self.tx_full, self.tx_empty, self.tx_level = bool(byte & 1), bool(byte & 2), (byte >> 2) & 7
        self.rx_ready, self.rx_full, self.running = bool(byte & 0x20), bool(byte & 0x40), bool(byte & 0x80)
        # the flags repeat the level, in every state of the chip
        self.possible = (self.tx_empty == (self.tx_level == 0) and self.tx_full == (self.tx_level == 4)
                         and self.tx_level <= 4 and (self.rx_ready or not self.rx_full))


class Chip:
    DEPTH = 64                                   # instructions
    FIFO = 4                                     # words, each way
    RELEASE = (0x100100, 0x100000, 0x000002)     # set pindirs, 0 / set pins, 0 / here: jmp here
    FLUSH = (0x400060, 0x200000, 0x000001)       # in null, 32 / again: pull / jmp again

    def __init__(self, xfer, polls=10000):
        self.xfer, self.polls = xfer, polls

    # ---- one frame each ----

    def status(self):
        s = Status(self.xfer(b"\x00")[0])
        if not s.possible:
            raise NoChip("status byte 0x%02x: no chip answers" % s.byte)
        return s

    def write_registers(self, index, values):
        self.xfer(bytes([0x02, index]) + bytes(values))

    def stop(self):
        self.write_registers(0, [0])

    def start(self):
        """Start from address 0. A running program is stopped first: writing 1 over 1 would do nothing."""
        self.stop()
        self.write_registers(0, [1])

    def load(self, words, address=0):
        """Write instructions. Stops the engine: it may still run an instruction that is being replaced."""
        words = list(words)
        if address < 0 or address + len(words) > self.DEPTH:
            raise ValueError("program memory holds 64 words")
        data = b""
        for w in words:
            if not 0 <= w < 1 << 24:
                raise ValueError("an instruction has 24 bits")
            data += bytes([w >> 16, (w >> 8) & 255, w & 255])
        self.stop()
        self.xfer(bytes([0x01, address]) + data)

    # ---- words to and from the program ----

    def send(self, words):
        """Queue 32-bit words, waiting for room. Only the host fills this FIFO, so the room a status byte shows is
        still there in the next frame."""
        words, done, left = list(words), 0, self.polls
        while done < len(words):
            part = words[done:done + self.FIFO - self.status().tx_level]
            if part:
                data = b""
                for w in part:
                    data += bytes([(w >> 24) & 255, (w >> 16) & 255, (w >> 8) & 255, w & 255])
                self.xfer(b"\x03" + data)
                done, left = done + len(part), self.polls
            else:
                left -= 1
                if left <= 0:
                    raise HostTimeout("the program takes no more words", done)

    def receive(self, n):
        """The next n words. Polls in one frame and reads in the next: a read of an empty FIFO returns 0, or removes a
        word its own status byte did not show. HostTimeout may only mean that nothing happens on the wire: if
        status().running still holds, call it again."""
        out, left = [], self.polls
        while len(out) < n:
            got = self.receive_ready(n - len(out))
            if got:
                out, left = out + got, self.polls
            else:
                left -= 1
                if left <= 0:
                    raise HostTimeout("no more words from the program", out)
        return out

    def receive_ready(self, limit=4):
        """The words known to be there, without waiting: up to `limit`, perhaps none."""
        s = self.status()
        k = min(limit, self.FIFO if s.rx_full else 1 if s.rx_ready else 0)
        if not k:
            return []
        b = self.xfer(b"\x04" + bytes(4 * k))[1:]
        return [(b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3] for i in range(0, 4 * k, 4)]

    # ---- changing the program ----

    def flush(self):
        """Empty both FIFOs and the ISR without a reset, moving no pin. Leaves the engine stopped, and side-set, the JMP
        pin and the divider at 0."""
        self.load(self.FLUSH)
        self.write_registers(5, [0, 0, 0, 0])
        self.start()
        left = self.polls
        while not self.status().tx_empty:
            left -= 1
            if left <= 0:
                raise HostTimeout("the TX FIFO does not empty")
        self.stop()
        for _ in range(self.FIFO + 1):           # the engine is stopped: at most 4 words, then none
            if not self.receive_ready():
                return
        raise HostTimeout("the RX FIFO does not empty")

    def release(self):
        """Make all eight pins inputs with the value 0, as after a reset. Leaves the engine stopped and registers 1-8 at
        their reset values."""
        self.load(self.RELEASE)
        self.write_registers(1, [0x80, 0x80, 3, 0, 0, 0, 0, 0])
        self.start()
        self.stop()
        self.status()                            # a dead chip released nothing

    def run(self, words, registers, first=(), keep_pins=False):
        """Replace whatever was running: empty the FIFOs, release the pins (an open-drain program switches directions
        and counts on values of 0, which the last program may have changed; keep_pins=True leaves them driven), load, set registers 1-8, queue up to 4 `first` words (for a
        program that must not wait at its start), start."""
        registers, first = list(registers), list(first)
        if len(registers) != 8:
            raise ValueError("registers 1 to 8: SETCFG, OUTCFG, SHIFTCFG, INCFG, SIDECFG, JMPCFG, CLKDIV low, CLKDIV high")
        if len(first) > self.FIFO:
            raise ValueError("the FIFO holds 4 words")
        self.flush()
        if not keep_pins:
            self.release()
        self.load(words)
        self.write_registers(1, registers)
        self.send(first)
        self.write_registers(0, [1])
