"""Local register boundary, observation ports and technology reset mask."""
from peak import family

from architecture.primitives.wrappers import instance, registers
from architecture.sequencer.execute import observations, transition
from architecture.sequencer.paging import tap_classes
from architecture.sequencer.registers import STATE


def sequencer():
    ports = ("active", "level", "pulse", "rx_data", "rx_valid", "fault")
    lo = STATE.offsets["bits_left"]
    hi = lo + STATE.widths["bits_left"]
    # The counter alone uses a technology-specific reset mask after lowering.
    d = f"{{next_state[{STATE.width-1}:{hi}],frame_count,next_state[{lo-1}:0]}}"
    fields = registers(STATE, ports=ports, d=d, fmt="format")
    fields.update(COUNT_LO=str(lo), COUNT_HI=str(hi-1), COUNT_WIDTH=str(hi-lo))
    py = family.PyFamily()
    probes = observations(py)
    fields["PROBES"] = "\n".join(
        f"  wire {name};" if kind is py.Bit else f"  wire [{kind.size - 1}:0] {name};"
        for name, kind in probes.items() if name != "last")
    fields["TAPS"] = instance(tap_classes, "temporal_tapclasses", "taps", mode="paging", pc="next_state[1:0]",
                              owner="next_owner", full="next_full", result="next_classes")
    fields["STEP"] = instance(transition, "temporal_transition", "step_pe", serial_site="ROLE!=0")
    return fields
