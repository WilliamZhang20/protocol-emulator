"""Compare Python state and combinational status with the generated cores."""
from pathlib import Path
from random import Random
import subprocess
import tempfile

from spec import cycle, ports, state

ROOT = Path(__file__).resolve().parents[2]


def vector(layout, values):
    return '{' + ', '.join(f"{n}'d{values[k]}" for k, n in layout.items()) + '}'


def bench(w, count):
    rng = Random(72)
    inputs, regs = ports(w), state(w)
    yield 'module tb; reg clk, rst_n;'
    for kind, layout in [('reg', inputs), ('wire', regs)]:
        for k, n in layout.items():
            yield f'{kind} [{n-1}:0] {k};'
    yield f'wire configured; timer_{w} dut(.*);'
    yield 'initial begin clk=0;'
    q = {}
    for j in range(count):
        i = {k: rng.randrange(1 << n) for k, n in inputs.items()}
        i.update(mode=rng.randrange(8) | (rng.randrange(256) << 8),
                 arm=int(j % 13 != 1), cfg_we=1, live_we=int(j % 9 == 3))
        rst_n = int(j % 101 != 0)
        q, configured = cycle(w, q, rst_n=rst_n, **i)
        yield f"rst_n={rst_n}; {{{', '.join(inputs)}}}={vector(inputs, i)}; #1;"
        # The first edge resets the otherwise unconstrained register bank.
        if j:
            yield f'if (configured !== {configured}) $fatal(1,"configured at {j}");'
        yield '#1 clk=1; #1;'
        yield f"if ({{{', '.join(regs)}}} !== {vector(regs, q)})"
        yield f'  $fatal(1,"state at {j}");'
        yield 'clk=0;'
    yield f'$display("W={w} passed {count} cycles"); $finish; end endmodule'


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT) as work:
        for width in (8, 16):
            Path(work, 'tb.sv').write_text('\n'.join(bench(width, 500)))
            subprocess.run(['iverilog', '-g2012', '-s', 'tb', '-o', 'sim',
                            ROOT / 'src/timer_pe.v', 'tb.sv'], cwd=work, check=True)
            subprocess.run(['vvp', 'sim'], cwd=work, check=True)
