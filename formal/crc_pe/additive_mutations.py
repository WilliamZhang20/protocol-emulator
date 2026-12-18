#!/usr/bin/env python3
"""The CRC additive-mode proof must fail on each of these RTL mutations.

Each mutation is applied to a copy of src/crc_pe.v and the
k-induction proof is rerun; a mutation that still passes means the proof
lost its teeth.
"""
import pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
RTL = HERE.parents[1] / 'src' / 'crc_pe.v'
# Mutate stable module connections or the register boundary. CIRCT's
# temporary wire names may change between compiler versions.
MUTATIONS = [
    ("two's complement keeps the carry", ".drop(twos && word_last)", ".drop(1'b0)"),
    ('carry ignored', ".carry(carry)", ".carry(1'b0)"),
    ('no fold', "assign value = additive ? folded : crc;", "assign value = crc;"),
    ('emit does not fold', "crc   <= crc_d;",
     "crc   <= (emit_now && !init_now && !absorb_now) ? crc >> 1 : crc_d;"),
    ('init keeps the carry', "carry <= carry_d;\n      if (init_now)",
     "carry <= init_now ? carry : carry_d;\n      if (init_now)"),
    ('word end off by one', "word_last = bit_pos == shape[4:0];",
     "word_last = bit_pos == shape[4:0] - 5'd1;"),
]


def main(sby, build):
    build = pathlib.Path(build)
    source = RTL.read_text()
    failures = []
    for name, before, after in MUTATIONS:
        if source.count(before) != 1:
            failures.append(f'{name}: pattern not found once')
            continue
        work = build / name.replace(' ', '_')
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        (work / 'crc_pe.v').write_text(source.replace(before, after))
        shutil.copy(HERE / 'crc_pe_additive_properties.sv', work)
        shutil.copy(HERE / 'crc_pe_properties.sv', work)
        sby_text = (HERE / 'crc_pe.sby').read_text().replace(
            '../../src/crc_pe.v', 'crc_pe.v')
        (work / 't.sby').write_text(sby_text)
        subprocess.run([sby, '-f', '-d', 'run', 't.sby', 'add_prove'], cwd=work,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        log = (work / 'run' / 'logfile.txt').read_text()
        status = 'FAIL' if 'DONE (FAIL' in log else 'PASS' if 'DONE (PASS' in log else 'OTHER'
        print(f'{name}: proof {status}')
        if status != 'FAIL':
            failures.append(f'{name}: proof {status}, expected a counterexample')
    if failures:
        sys.exit('CRC additive mutation check failed:\n  ' + '\n  '.join(failures))
    print(f'CRC additive: all {len(MUTATIONS)} mutations caught')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
