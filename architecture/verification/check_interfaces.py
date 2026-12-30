"""Keep generated kernel instances named and the PEak adapter boundary explicit."""
from pathlib import Path
import re

from architecture.blocks import BLOCKS, module
from architecture.logic_pe.tile import paired_step
from architecture.primitives.wrappers import instance
from architecture.sequencer.execute import transition


def check():
    kernels = {module(m, name) for name, (_, models) in BLOCKS.items() for m in models}
    usage = re.compile(r"^\s*(" + "|".join(sorted(kernels)) + r")\s+\w+\s*\(\s*([^.\s])", re.M)
    for path in Path("src").glob("*.v"):
        match = usage.search(path.read_text())
        if match:
            raise AssertionError(f"{path}: positional instance of {match[1]}")

    for model in (paired_step, transition):
        cls = model.Py
        outputs = cls.output_t.field_dict
        assert all(isinstance(k, str) for k in outputs)
        text = instance(model, "kernel", "dut")
        for key in (*cls.input_t.field_dict, *outputs):
            assert text.count(f".{key}({key})") == 1
        try:
            instance(model, "kernel", "dut", bad_port="ignored")
        except ValueError as error:
            assert "bad_port" in str(error)
        else:
            raise AssertionError("ignored misspelled port")
    print("PASS named kernel connections and adapter signatures")


if __name__ == "__main__":
    check()
