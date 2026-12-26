"""Require a concrete counterexample for each broken safety rule."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CASES = [
    ('wrong abort sink', 'tile_prove', 'tile_shifter.v', '.retry(lines[3])', '.retry(s[2])'),
    ('early pop', 'prove', 'reply.sv', '.consume(consume), .data(data)', '.consume(issue), .data(data)'),
    ('lost retry', 'prove', 'tile_shifter.v', '.launch(launch), .retry(retry)', ".launch(launch), .retry(1'b0)"),
    ('stale return', 'prove', 'reply.sv', ' && outstanding == 0', ''),
    ('bank overlap', 'reader_prove', 'stream_reader.v',
     'next_addr[10] == inflight_bank', "1'b1"),
    ('short deadline', 'deadline_prove', 'deadline.sv', 'age < 8', 'age < 7'),
]


def reject(name, task, file, old, new):
    script, files = (HERE / 'transactions.sby').read_text().split('[files]')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        sources = [HERE / line for line in files.splitlines() if line]
        for source in sources:
            shutil.copy(source, work)
        path = work / file
        text = path.read_text()
        assert text.count(old) == 1, name
        path.write_text(text.replace(old, new))
        script = script.replace('mode prove', 'mode bmc\nsafety: depth 22')
        script = script.replace('abc pdr', 'smtbmc boolector')
        (work / 'test.sby').write_text(script + '[files]\n' +
                                       ''.join(p.name + '\n' for p in sources))
        result = subprocess.run([sys.argv[1], '-d', 'run', 'test.sby', task],
                                cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=120)
        if 'DONE (FAIL' not in result.stdout or not list(work.glob('run/engine_0/*.vcd')):
            sys.exit(f'{name} produced no counterexample\n{result.stdout[-1500:]}')
        print(f'Caught {name}')


if __name__ == '__main__':
    for case in CASES:
        reject(*case)
