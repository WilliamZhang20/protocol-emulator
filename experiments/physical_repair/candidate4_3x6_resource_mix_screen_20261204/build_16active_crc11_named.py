#!/usr/bin/env python3
"""Build the proposed standalone pin suite for the generic 16-active CRC11 3x6 map."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

compiler = Path('/workspace')
sys.path.insert(0, str(compiler / 'backend'))
from build import write
from hardware.architecture import make_contract, PAD_TO_SAMPLE

kinds = ['logic','timer','timer','timer','timer','none','timer','io','shifter',
         'timer','shifter','crc','io','shifter','none','logic','timer','logic']
windows = [[r*6+c, r*6+c+1, (r+1)*6+c, (r+1)*6+c+1]
           for r in range(2) for c in range(5)]
contract = make_contract(3, 6, kinds, [1]*18, 11,
    'mesh_3x6_sh3tc7_io2_logic3_crc11_T2', actor=True, merged_tc=True,
    group={'w':2,'h':2,'T':2,'split':1,'overlap':True,'cells':windows})
contract['latency'] = dict(contract['latency'], pad_to_sample=PAD_TO_SAMPLE)
contract['host'] = {'held_status': True}
contract['layout'] = dict(contract['layout'],
    actor=dict(contract['layout']['actor'], registered=True))

report = json.loads(Path('/scratch/wzhang20/eda/candidate4_3x6_17active_none/pincheck/named_build_report.json').read_text())
examples = compiler / 'examples'
outdir = Path('/scratch/wzhang20/eda/candidate4_3x6_16active_crc11/pincheck/compiled_crc11')
outdir.mkdir(parents=True, exist_ok=True)
records = []
for item in report['standalone_programs']:
    name = item['name']
    matches = list(examples.rglob(name + '.spt'))
    if len(matches) != 1:
        raise SystemExit(f'{name}: expected one source file, found {matches}')
    stem = outdir / f'{name}.{contract["name"]}'
    result = write(contract, matches[0], stem)
    records.append({'name':name,'source':str(matches[0]),'placement_trials':result['tried'],
                    'tracks':result['tracks_used'],'max_hops':result['max_hops']})
    print(f'{len(records)}/{len(report["standalone_programs"])} {name}: '
          f'{result["tracks_used"]} tracks, {result["max_hops"]} hops', flush=True)

summary = {
    'contract':contract['name'], 'kind_map_row_major':kinds,
    'standalone_programs':records, 'count':len(records),
    'compiler_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=compiler,text=True).strip(),
    'compiler_dirty':bool(subprocess.check_output(['git','status','--porcelain'],cwd=compiler,text=True).strip()),
    'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'scope':'compiler build only; RTL pin simulation is a separate result'
}
outdir.parent.joinpath('named_build_report.json').write_text(json.dumps(summary,indent=2)+'\n')
print('SUMMARY',json.dumps({'contract':contract['name'],'count':len(records)},sort_keys=True),flush=True)
