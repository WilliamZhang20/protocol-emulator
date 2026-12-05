import hashlib, json, os, subprocess, sys, time
from pathlib import Path

compiler = Path(os.environ.get('PROTOCOL_EMULATOR_COMPILER', '/workspace'))
sys.path.insert(0, str(compiler / 'backend'))
sys.path.insert(0, str(compiler / 'experiments/arch_study'))
from sweep import designs, combo_designs, try_map
from hardware.architecture import make_contract, PAD_TO_SAMPLE
from groups_rrg import GroupsRRG

# Rebalance the 3x6/16-active screen's two switch-only cells: cell 5 becomes
# a fourth shifter; cell 14 remains switch-only. CRC remains at 7 with shifter 8.
kinds = ['logic','timer','timer','timer','timer','shifter',
         'timer','crc','shifter','timer','shifter','io',
         'io','shifter','none','logic','timer','logic']
windows = [[r*6+c, r*6+c+1, (r+1)*6+c, (r+1)*6+c+1]
           for r in range(2) for c in range(5)]
contract = make_contract(3,6,kinds,[1]*18,7,
    'mesh_3x6_sh4tc7_io2_logic3_crc_none_T2', actor=True, merged_tc=True,
    group={'w':2,'h':2,'T':2,'split':1,'overlap':True,'cells':windows})
contract['latency'] = dict(contract['latency'], pad_to_sample=PAD_TO_SAMPLE)
contract['host'] = {'held_status': True}
contract['layout'] = dict(contract['layout'], actor=dict(contract['layout']['actor'], registered=True))
rrg = GroupsRRG(contract, windows, 2, 1, name=contract['name'])

singles = designs()
combos = combo_designs(1000,13,'3',fit_resources=False)
workloads = {**singles, **combos}
started = time.time()
results = {}
for i,(name,design) in enumerate(workloads.items(),1):
    result = try_map(rrg,[design],400)
    results[name] = {'ok':result['ok'],'class':result.get('cls'),
                     'reason':result.get('why'),'tried':result.get('tried',0)}
    if i % 100 == 0 or not result['ok']:
        print(f'{i}/{len(workloads)} {name} {results[name]}',flush=True)

tracked = ['sweep.py','groups_rrg.py','hardware/architecture.py','mapping/router.py']
source_hashes = {}
for relative in tracked:
    path = compiler/'experiments/arch_study'/relative if '/' not in relative else compiler/'backend'/relative
    if relative.startswith('hardware/') or relative.startswith('mapping/'):
        path = compiler/'backend'/relative
    source_hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=compiler,text=True).strip()
worktree_dirty = bool(subprocess.check_output(['git','status','--porcelain'],cwd=compiler,text=True).strip())
obj = {
 'target':contract['name'],'kind_map_row_major':kinds,
 'profile':{'sh':4,'tc':7,'io':2,'logic':3,'crc':1,'none':1},
 'workloads':{'singles':len(singles),'generated':len(combos),'total':len(workloads),
              'combo_seed':13,'fit_resources_filter':False},
 'results':results,
 'result':{'mapped':sum(x['ok'] for x in results.values()),
           'failed':sum(not x['ok'] for x in results.values())},
 'elapsed_seconds':round(time.time()-started,1),
 'compiler_git_head':head,'compiler_worktree_dirty':worktree_dirty,
 'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
 'slurm_job_id':os.environ.get('SLURM_JOB_ID'),
 'compiler_source_sha256':source_hashes,
 'mapping_contract':'3x6, T=2 overlapping 2x2 switch windows, actor registered, pad_to_sample, held host status; 400 placement trials per workload',
 'limitation':'compiler placement/routing only; no RTL equivalence, pin tests, synthesis, or physical results'
}
out=Path('/scratch/wzhang20/eda/candidate4_3x6_17active_census_20261204.json')
out.write_text(json.dumps(obj,indent=2)+'\n')
print('RESULT',json.dumps(obj['result']), 'PATH',out,flush=True)
