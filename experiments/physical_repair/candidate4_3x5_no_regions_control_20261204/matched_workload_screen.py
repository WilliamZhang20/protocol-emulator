#!/usr/bin/env python3
"""Map the same 30 standalone and four stress workloads on both 3x5 mixes."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

COMPILER = Path('/home/wzhang20/Documents/protocol-emulator-compiler')
ROOT = Path('/home/wzhang20/Documents/protocol-emulator')
sys.path[:0] = [str(COMPILER / 'backend'), str(COMPILER / 'experiments/arch_study')]

from hardware.architecture import make_contract, PAD_TO_SAMPLE
from hardware.targets import logic_meshes
from lowering.frontend import lower
from build import FRONTEND, model_ir, plan
from mapping.router import compile_designs, MapError
from sweep import PROGRAMS, source, try_map
from groups_rrg import GroupsRRG

WINDOWS = [[0, 1, 5, 6], [1, 2, 6, 7], [2, 3, 7, 8], [3, 4, 8, 9],
           [5, 6, 10, 11], [6, 7, 11, 12], [7, 8, 12, 13], [8, 9, 13, 14]]
P10_KINDS = ['logic', 'logic', 'logic', 'timer', 'timer',
             'timer', 'crc', 'shifter', 'io', 'shifter',
             'shifter', 'io', 'timer', 'shifter', 'timer']


def p10_contract():
    contract = make_contract(
        3, 5, P10_KINDS, [1] * 15, 6, 'mesh_3x5_P10_sh4tc5_win',
        actor=True, merged_tc=True,
        group={'w': 2, 'h': 2, 'T': 2, 'split': 1,
               'overlap': True, 'cells': WINDOWS})
    contract['latency'] = dict(contract['latency'], pad_to_sample=PAD_TO_SAMPLE)
    contract['host'] = {'held_status': True}
    contract['layout'] = dict(contract['layout'],
                              actor=dict(contract['layout']['actor'], registered=True))
    return contract


def lower_one(contract, src):
    test_plan = plan(FRONTEND, src)
    ir = model_ir(FRONTEND, src)
    design = lower(ir, src.stem, test_plan['pins'], contract, static_control=True)
    try:
        compile_designs(contract, [design], tries=60, extra_tries=0)
    except MapError:
        design = lower(ir, src.stem, test_plan['pins'], contract,
                       prefer_lut=True, static_control=True)
    return design

COMBO_NAMES = [
    'combo_srx16_srx64_stx23',
    'combo_stx23_stx16_srx37',
    'combo_srx64_stx64_srx16',
    'combo_srx37_spi1h8_stx37',
]
COMBO_DIR = COMPILER / 'experiments/arch_study/combos3'
OUT = Path(os.environ['P10_MAP_SCREEN_OUT'])


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def kind_counts(contract):
    return {kind: sum(cell['kind'] == kind for cell in contract['cells'])
            for kind in sorted({cell['kind'] for cell in contract['cells']})}


def main():
    p10 = p10_contract()
    four_logic = next(c for c in logic_meshes()
                      if c['name'] == 'mesh_3x5_sh4tc4lg4_win')
    combo_sources = {name: COMBO_DIR / f'{name}.spt' for name in COMBO_NAMES}
    missing = [name for name, path in combo_sources.items() if not path.is_file()]
    if missing:
        raise SystemExit(f'missing concurrent design(s): {missing}')

    # Lower named sources for the exact P10 kind map, then map those same
    # lowered designs against both candidate mixes and identical windows.
    workloads = {name: lower_one(p10, source(name)) for name in PROGRAMS}
    workloads.update({name: lower_one(p10, path) for name, path in combo_sources.items()})
    rrg_by_profile = {
        p10['name']: GroupsRRG(p10, WINDOWS, 2, 1, name=p10['name']),
        four_logic['name']: GroupsRRG(four_logic, WINDOWS, 2, 1,
                                     name=four_logic['name']),
    }

    result = {
        'purpose': 'matched compiler coverage screen; not protocol pin or physical signoff evidence',
        'workload_contract': {'standalone': PROGRAMS, 'concurrent_stress': COMBO_NAMES,
                              'total': len(workloads)},
        'profiles': {},
        'lowered_designs': 'All 34 source workloads lowered for the exact P10 kind map; the exact same design IR is mapped on both profiles.',
    }
    for contract in (p10, four_logic):
        profile = contract['name']
        rrg = rrg_by_profile[profile]
        rows = {}
        for index, (name, design) in enumerate(sorted(workloads.items()), start=1):
            mapped = try_map(rrg, [design], 400)
            rows[name] = mapped
            print(profile, index, len(workloads), name, mapped, flush=True)
        counts = {
            'mapped': sum(row['ok'] for row in rows.values()),
            'resource_failures': sum(not row['ok'] and row.get('cls') == 'resources' for row in rows.values()),
            'other_failures': sum(not row['ok'] and row.get('cls') != 'resources' for row in rows.values()),
        }
        result['profiles'][profile] = {
            'resource_counts': kind_counts(contract),
            'coverage': counts,
            'workloads': rows,
        }

    git_head = subprocess.check_output(['git', '-C', str(COMPILER), 'rev-parse', 'HEAD'], text=True).strip()
    git_dirty = bool(subprocess.check_output(['git', '-C', str(COMPILER), 'status', '--porcelain'], text=True).strip())
    result['provenance'] = {
        'compiler_head': git_head,
        'compiler_worktree_dirty': git_dirty,
        'compiler_inputs_sha256': {
            str(path.relative_to(COMPILER)): sha(path) for path in [
                COMPILER / 'backend/hardware/targets.py',
                COMPILER / 'backend/hardware/architecture.py',
                COMPILER / 'backend/mapping/router.py',
                COMPILER / 'backend/lowering/frontend.py',
                COMPILER / 'experiments/arch_study/sweep.py',
                COMPILER / 'experiments/arch_study/groups_rrg.py',
            ]
        },
        'concurrent_source_sha256': {
            name: sha(path) for name, path in combo_sources.items()
        },
        'named_source_sha256': {
            name: sha(source(name)) for name in PROGRAMS
        },
        'physical_p10_mesh_sha256': '9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063',
        'p10_cell_kinds_row_major': P10_KINDS,
        'p10_switch_windows': WINDOWS,
        'p10_tracks_per_direction': 2,
        'method': 'first-feasible placement/router; up to 400 candidates per workload and profile',
    }
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print('WROTE', OUT, flush=True)


if __name__ == '__main__':
    main()
