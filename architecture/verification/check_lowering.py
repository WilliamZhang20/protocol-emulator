"""Check the optional kernel gate against the production frame admission function."""
from pathlib import Path
import re

from architecture.sg13g2.kernels import verified_kernel


def check():
    name = "temporal_frame_admission"
    rtl = Path("src/temporal_pe.v").read_text()
    start = rtl.index(f"module {name}(")
    reference = rtl[start:rtl.index("endmodule", start) + len("endmodule")]
    rewrite = re.sub(r"output\s+result", "output logic result", reference)
    assert rewrite != reference
    verified_kernel(name, reference, rewrite)

    def reject(candidate, reason):
        if candidate == rewrite:
            raise AssertionError("mutation did not apply")
        try:
            verified_kernel(name, reference, candidate)
        except ValueError as error:
            if reason not in str(error).lower():
                raise
        else:
            raise AssertionError(f"expected rejection for {reason}")

    assignment = r"assign\s+result\s*=\s*[^;]+;"
    reject(re.sub(assignment, "assign result = 1'b0;", rewrite), "proof did fail")
    reject(re.sub(assignment, "always_latch if (room) result = valid;", rewrite), "dlatch")
    reject(re.sub(r"receive_only,\s+valid,", "valid, receive_only,", rewrite), "port order")
    print("PASS equivalent SV export, rejected logic, port order and storage mutations")


if __name__ == "__main__":
    check()
