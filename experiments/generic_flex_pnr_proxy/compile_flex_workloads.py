#!/usr/bin/env python3
"""Build per-image timer/logic modes for the generic FLEX PE experiment."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

COMPILER = Path(os.environ['COMPILER_ROOT']).resolve()
OUT = Path(os.environ['FLEX_BUILD_OUT']).resolve()
sys.path[:0] = [str(COMPILER / 'backend'),
                str(COMPILER / 'experiments/arch_study')]

from hardware.architecture import make_contract, PAD_TO_SAMPLE
from hardware.targets import logic_meshes
from build import build
from lowering.frontend import LowerError
from mapping.router import MapError, hexfile
from sweep import PROGRAMS, source

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = [[0, 1, 5, 6], [1, 2, 6, 7], [2, 3, 7, 8], [3, 4, 8, 9],
           [5, 6, 10, 11], [6, 7, 11, 12], [7, 8, 12, 13], [8, 9, 13, 14]]
P10_KINDS = ['logic', 'logic', 'logic', 'timer', 'timer',
             'timer', 'crc', 'shifter', 'io', 'shifter',
             'shifter', 'io', 'timer', 'shifter', 'timer']
COMBOS = ['combo_srx16_srx64_stx23', 'combo_stx23_stx16_srx37',
          'combo_srx64_stx64_srx16', 'combo_srx37_spi1h8_stx37']
FLEX_CONTRACT = 'mesh_3x5_flex_pe3_sh4tc5_win'
MODE_BIT = 3 * 512 + 30 * 8


def p10_contract():
    c = make_contract(3, 5, P10_KINDS, [1] * 15, 6,
                      'mesh_3x5_P10_sh4tc5_win', actor=True, merged_tc=True,
                      group={'w': 2, 'h': 2, 'T': 2, 'split': 1,
                             'overlap': True, 'cells': WINDOWS})
    c['latency'] = dict(c['latency'], pad_to_sample=PAD_TO_SAMPLE)
    c['host'] = {'held_status': True}
    c['layout'] = dict(c['layout'],
                       actor=dict(c['layout']['actor'], registered=True))
    return c


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p10 = p10_contract()
    four_logic = next(c for c in logic_meshes()
                      if c['name'] == 'mesh_3x5_sh4tc4lg4_win')
    workloads = [(name, source(name), 'named') for name in PROGRAMS]
    combo_dir = COMPILER / 'experiments/arch_study/combos3'
    workloads += [(name, combo_dir / f'{name}.spt', 'concurrent_stress')
                  for name in COMBOS]
    records, failures = {}, {}

    for name, src, category in workloads:
        built = None
        errors = {}
        for contract, mode in ((p10, 'timer'), (four_logic, 'logic')):
            try:
                built = (*build(contract, src), contract, mode)
                break
            except (LowerError, MapError) as exc:
                errors[contract['name']] = f'{type(exc).__name__}: {exc}'
        if built is None:
            failures[name] = {'category': category, 'source': str(src),
                              'reasons': errors}
            print(f'UNMAPPED {name}: {errors}', flush=True)
            continue

        bits, plan, interface, result, contract, mode = built
        if mode == 'logic':
            bits |= 1 << MODE_BIT
        interface = dict(interface)
        interface['contract'] = FLEX_CONTRACT
        interface['flex_mode_cell3'] = mode
        stem = OUT / f'{name}.{FLEX_CONTRACT}'
        Path(str(stem) + '.hex').write_text(hexfile(contract, bits))
        Path(str(stem) + '.plan.json').write_text(json.dumps(plan, indent=2) + '\n')
        Path(str(stem) + '.mesh.json').write_text(json.dumps(interface, indent=2) + '\n')
        records[name] = {
            'category': category, 'source': str(src), 'source_sha256': sha(src),
            'mapped_from_profile': contract['name'], 'flex_mode': mode,
            'binding': result['binding'], 'max_hops': result['max_hops'],
            'wirelength': result['wirelength'], 'tries': result['tried'],
            'hex_sha256': sha(str(stem) + '.hex'),
        }
        print(f'MAPPED {name} mode={mode} profile={contract["name"]}', flush=True)

    key_files = ['backend/build.py', 'backend/hardware/targets.py',
                 'backend/hardware/architecture.py', 'backend/mapping/router.py',
                 'backend/lowering/frontend.py',
                 'experiments/arch_study/sweep.py']
    head = subprocess.check_output(['git', '-C', str(COMPILER), 'rev-parse',
                                    'HEAD'], text=True).strip()
    dirty = subprocess.check_output(['git', '-C', str(COMPILER), 'status',
                                     '--porcelain'], text=True).splitlines()
    summary = {
        'purpose': 'actual compiler image build using timer or logic mode at generic PE 3',
        'flex_contract': FLEX_CONTRACT, 'mode_bit': MODE_BIT,
        'coverage': {'mapped': len(records), 'required_named_mapped': sum(
            r['category'] == 'named' for r in records.values()),
            'concurrent_stress_mapped': sum(
                r['category'] == 'concurrent_stress' for r in records.values()),
            'total': len(workloads), 'unmapped': sorted(failures)},
        'workloads': records, 'failures': failures,
        'compiler_head': head, 'compiler_worktree_dirty': bool(dirty),
        'compiler_dirty_paths': dirty,
        'compiler_source_sha256': {f: sha(COMPILER / f) for f in key_files},
        'mapping_contracts': [p10['name'], four_logic['name']],
        'method': 'try P10 timer map first; on a compiler mapping failure try the 4L/4T map; set PE3 byte 30 bit 0 only for the logic map',
    }
    (OUT / 'flex_workload_build_summary.json').write_text(
        json.dumps(summary, indent=2) + '\n')
    print('SUMMARY', json.dumps(summary['coverage']), flush=True)


if __name__ == '__main__':
    main()
