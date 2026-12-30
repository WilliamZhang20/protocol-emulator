"""Emit register declarations and clock edges from the models' LSB-first layouts."""
from pathlib import Path
import re


def expand(template, fields):
    text = (Path(__file__).resolve().parents[1] / template).read_text().rstrip()
    markers = re.compile(r"@(\w+)@")
    mismatch = set(markers.findall(text)) ^ fields.keys()
    if mismatch:
        raise ValueError(f"{template}: unmatched template fields {sorted(mismatch)}")
    return markers.sub(lambda match: fields[match[1]], text)


def bundle(layout, **aliases):
    unknown = aliases.keys() - layout.widths.keys()
    if unknown:
        raise ValueError(f"unknown register fields: {unknown}")
    return "{" + ",".join(aliases.get(k, k) for k in reversed(layout.widths)) + "}"


def registers(layout, *, ports=(), d="next_state", **aliases):
    lines = []
    for field, width in layout.widths.items():
        if field not in ports:
            size = f"[{width-1}:0] " if width > 1 else ""
            lines.append(f"  reg {size}{aliases.get(field, field)};")
    q = bundle(layout, **aliases)
    lines += [f"  wire [{layout.width-1}:0] current = {q};",
              f"  wire [{layout.width-1}:0] next_state;"]
    return {"REGISTERS": "\n".join(lines), "COMMIT": f"  always @(posedge clk) {q} <= {d};"}


def instance(model, module, name, **connections):
    """Wire same-name nets by default. Reject overrides for nonexistent ports."""
    inputs = model.Py.input_t.field_dict
    outputs = model.Py.output_t.field_dict
    ports = [*inputs, *("result" if k == 0 else k for k in outputs)]
    unknown = connections.keys() - set(ports)
    if unknown:
        raise ValueError(f"{module}: unknown connections {sorted(unknown)}")
    fields = [f"    .{key}({connections.get(key, key)})" for key in ports]
    return f"  {module} {name} (\n" + ",\n".join(fields) + "\n  );"
