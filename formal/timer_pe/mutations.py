#!/usr/bin/env python3
"""The timer proof must fail on each of these RTL mutations.

Each mutation is applied to a copy of src/timer_pe.v and the
k-induction proof is rerun; a mutation that still passes means the proof
lost its teeth.
"""
import pathlib, re, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
RTL = HERE.parents[1] / 'src' / 'timer_pe.v'
# Restrict edits to the 8-bit instance used by both independent models.
MUTATIONS = [
    ('live write cuts the running period', '(_GEN_N ? q_next_period : q_period)', '(live_we ? live_period : q_period)'),
    ('hold ignored', '.aux(aux)', ".aux(mode[1:0] == 0 ? 1'b0 : aux)"),
    ('count mode steps on clocks', '.aux(aux)', ".aux(mode[1:0] == 1 ? 1'b1 : aux)"),
    ('capture does not restart its count', "aux ? 8'h1", "aux ? q_elapsed"),
    ('resync double-samples a late edge', "+ {1'h0, q_period}", ""),
    ('resync wraps instead of saturating', "_GEN_N[8] ? 8'hFF : ", ""),
    ('resync ignores its limit', 'bounded & (|', "1'b0 & (|"),
    ('zero period accepted', ' & (|cfg_period)', ''),
    ('shadow kept after reload', 'q_pending & ~_GEN_N', 'q_pending'),
    ('reserved mode bits accepted', " & mode[7:3] == 5'h0", ''),
    ('counter: equal-bits restart at 0', 'q_first : q_remaining;', "q_first + 8'h1 : q_remaining;", 'counter_prove'),
    ('counter: ones rule inverted', '.stop(stop)', ".stop(mode[1:0] == 1 ? !stop : stop)", 'counter_prove'),
    ('counter: clear loses to step', 'aux ? q_first', 'aux & ~start ? q_first', 'counter_prove'),
    ('counter: reached pulses again', ' & (|q_remaining)', '', 'counter_prove'),
    ('counter: count does not saturate', "_GEN_N == 8'h0 ? 8'h0 : ", '', 'counter_prove'),
]


def main(sby, build):
    build = pathlib.Path(build)
    source = RTL.read_text()
    # Pin mutations belong to the W=8 wrapper branch. Other edits belong
    # to its core. Numbering of CIRCT-generated temporaries can change.
    wrapper = source.index('begin: width_8')
    core = source.index('module timer_8(')
    failures = []
    for name, before, after, *task in MUTATIONS:
        task = task[0] if task else 'prove'
        start = wrapper if before.startswith('.') else core
        end = source.index(');', start) if start == wrapper else source.index('endmodule', start)
        pattern = re.escape(before).replace('_GEN_N', r'_GEN_\d+')
        changed, count = re.subn(pattern, after, source[start:end])
        if count != 1:
            failures.append(f'{name}: pattern not found once')
            continue
        work = build / name.replace(' ', '_')
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        (work / 'timer_pe.v').write_text(source[:start] + changed + source[end:])
        shutil.copy(HERE / 'timer_pe_properties.sv', work)
        shutil.copy(HERE / 'timer_pe_counter_properties.sv', work)
        shutil.copy(RTL.parent / 'config_bank.v', work)
        shutil.copy(HERE / 'fabric_counter.v', work)
        sby_text = (HERE / 'timer_pe.sby').read_text().replace(
            '../../src/timer_pe.v', 'timer_pe.v').replace(
            '../../src/config_bank.v', 'config_bank.v')
        (work / 't.sby').write_text(sby_text)
        subprocess.run([sby, '-f', '-d', 'run', 't.sby', task], cwd=work,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        log = (work / 'run' / 'logfile.txt').read_text()
        status = 'FAIL' if 'DONE (FAIL' in log else 'PASS' if 'DONE (PASS' in log else 'OTHER'
        print(f'{name}: proof {status}')
        if status != 'FAIL':
            failures.append(f'{name}: proof {status}, expected a counterexample')
    if failures:
        sys.exit('timer mutation check failed:\n  ' + '\n  '.join(failures))
    print(f'Timer: all {len(MUTATIONS)} mutations caught')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
