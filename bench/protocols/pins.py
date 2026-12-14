"""Pin-access helpers: turn a bit of a cocotb bus into get/set callables for the protocol models."""
from cocotb.utils import get_sim_time

# cocotb applies writes at the end of the timestep, so reading `sig.value` right after a write still returns the old
# value. Two models setting different bits of one bus in the same timestep would then undo each other's write.
# Each bus therefore keeps the value it was last given and the timestep it was given in.
_pending: dict[int, tuple[float, int]] = {}


def out_bit(dut, bus: str, bit: int):
    """Return get() for bit `bit` of an output bus driven by the design, e.g. out_bit(dut, "uo_out", 0)."""
    sig = getattr(dut, bus)

    def get() -> int:
        return (int(sig.value) >> bit) & 1

    return get


def in_bit(dut, bus: str, bit: int):
    """Return set(v) for bit `bit` of an input bus the testbench drives, e.g. in_bit(dut, "ui_in", 3).

    Several setters on the same bus may be called in the same timestep: each builds on the others' pending writes.
    """
    sig = getattr(dut, bus)
    key = id(sig)

    def set_(v: int) -> None:
        now = get_sim_time()
        pending = _pending.get(key)
        if pending is not None and pending[0] == now:
            cur = pending[1]
        else:
            cur = int(sig.value) if sig.value.is_resolvable else 0
        new = (cur & ~(1 << bit)) | ((v & 1) << bit)
        _pending[key] = (now, new)
        sig.value = new

    return set_
