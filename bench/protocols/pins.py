"""Pin-access helpers: turn a bit of a cocotb bus into get/set callables for the protocol models."""


def out_bit(dut, bus: str, bit: int):
    """Return get() for bit `bit` of an output bus driven by the design, e.g. out_bit(dut, "uo_out", 0)."""
    sig = getattr(dut, bus)

    def get() -> int:
        return (int(sig.value) >> bit) & 1

    return get


def in_bit(dut, bus: str, bit: int):
    """Return set(v) for bit `bit` of an input bus the testbench drives, e.g. in_bit(dut, "ui_in", 3)."""
    sig = getattr(dut, bus)

    def set_(v: int) -> None:
        cur = int(sig.value) if sig.value.is_resolvable else 0
        sig.value = (cur & ~(1 << bit)) | ((v & 1) << bit)

    return set_
