#!/usr/bin/env python3
"""Measure first-feasible placement/routing proxies for the 34 named rows."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

compiler = Path(os.environ.get('PROTOCOL_EMULATOR_COMPILER', '/workspace'))
sys.path.insert(0, str(compiler / 'backend'))
sys.path.insert(0, str(compiler / 'experiments/arch_study'))
from sweep import designs, combo_designs, candidates
from hardware.architecture import make_contract, PAD_TO_SAMPLE
from groups_rrg import GroupsRRG
from mapping.router import Netlist, Placement, Problem, route, route_hops, MapError

variant = os.environ.get('LOCALITY_VARIANT', '17active')
kind_maps = {
    '16active': ['logic','timer','timer','timer','timer','none','timer','crc','shifter',
                 'timer','shifter','io','io','shifter','none','logic','timer','logic'],
    '17active': ['logic','timer','timer','timer','timer','shifter','timer','crc','shifter',
                 'timer','shifter','io','io','shifter','none','logic','timer','logic'],
    # Same 16-active multiset; move CRC/word port beside SRAM/read control.
    '16active_crc12': ['logic','timer','timer','timer','timer','none','timer','io','shifter',
                       'timer','shifter','io','crc','shifter','none','logic','timer','logic'],
    # Alternative CRC relocation onto the other IO slot, beside shifter 10.
    '16active_crc11': ['logic','timer','timer','timer','timer','none','timer','io','shifter',
                       'timer','shifter','crc','io','shifter','none','logic','timer','logic'],
}
if variant not in kind_maps:
    raise SystemExit(f'unknown LOCALITY_VARIANT={variant!r}; choose {", ".join(kind_maps)}')
kinds = kind_maps[variant]
crc_cell = kinds.index('crc')
windows = [[r*6+c,r*6+c+1,(r+1)*6+c,(r+1)*6+c+1]
           for r in range(2) for c in range(5)]
contract = make_contract(3,6,kinds,[1]*18,crc_cell,
    f'mesh_3x6_{"sh3" if kinds.count("shifter") == 3 else "sh4"}tc7_io2_logic3_crc{crc_cell}_none_T2', actor=True, merged_tc=True,
    group={'w':2,'h':2,'T':2,'split':1,'overlap':True,'cells':windows})
contract['latency'] = dict(contract['latency'], pad_to_sample=PAD_TO_SAMPLE)
contract['host'] = {'held_status': True}
contract['layout'] = dict(contract['layout'], actor=dict(contract['layout']['actor'], registered=True))
rrg = GroupsRRG(contract, windows, 2, 1, name=contract['name'])

required = [
 'crc_link_trace','ethernet_rx','ethernet_tx_coded','i2c_target','i2c_target_rw',
 'i2c_uart_tx','i3c_sdr_target','jtag','loopback','memory_bandwidth',
 'memory_bandwidth_bit2','memory_bandwidth_fast','protocol_control',
 'protocol_control_controller','protocol_control_extended_actor',
 'protocol_control_extended_actor_fast','ps2','ps2_host','spi','spi_target',
 'stored_bytes','swd','uart','uart_pair_rx','uart_pair_tx','uart_trio','usb',
 'usb_device','usb_device_in','usb_device_rx',
 'combo_srx16_srx64_stx23','combo_stx23_stx16_srx37',
 'combo_srx64_stx64_srx16','combo_srx37_spi1h8_stx37']
started = time.time()
all_designs = designs()
all_designs.update(combo_designs(1000,13,'3',fit_resources=False))
results = {}
for name in required:
    design = all_designs[name]
    nl = Netlist([design])
    pl = Placement(rrg, nl)
    last = None
    for trial, (binding, wl, how) in enumerate(candidates(pl,20,4000,3000),1):
        if trial > 400:
            break
        try:
            prob = Problem(rrg,nl,pl,binding)
            routed = route(rrg, prob)
        except MapError as e:
            last = e
            if e.cls == 'resources':
                break
            continue
        used = {b for es in routed['trees'].values() for _,b in es if b[0] == 'track'}
        hops, critical = route_hops(routed)
        def endpoint_cell(node):
            if node[0] in ('xsrc','feed'):
                return prob.fsm_cell[node[1]]
            return rrg.cell_of(node)
        communication = []
        for net in prob.nets:
            src = endpoint_cell(net['source'])
            for sink in net['sinks']:
                dst = endpoint_cell(sink)
                if src is not None and dst is not None:
                    src_regions = {g for g, cells in enumerate(windows) if src in cells}
                    dst_regions = {g for g, cells in enumerate(windows) if dst in cells}
                    communication.append({'net':net['name'],'source_cell':src,
                                          'sink_cell':dst,'shared_region':bool(src_regions & dst_regions)})
        results[name] = {'mapped':True,'trials':trial,'track_wires':len(used),
                         'critical_hops':hops,'critical_net':critical,
                         'binding':binding,'communication_edges':communication}
        break
    else:
        results[name] = {'mapped':False,'trials':min(trial,400),
                         'reason':str(last)[:160] if last else 'no candidate placement'}
    if name not in results:
        results[name] = {'mapped':False,'trials':min(trial,400),
                         'reason':str(last)[:160] if last else 'no candidate placement'}
    print(name, results[name].get('mapped'), results[name].get('trials'), flush=True)

mapped = [v for v in results.values() if v['mapped']]
obj = {
 'experiment':f'candidate4-native 3x6 {variant} named placement/locality screen',
 'variant':variant,
 'target':contract['name'],'kind_map_row_major':kinds,
 'workloads':required,'result':{'mapped':len(mapped),'total':len(required)},
 'summary':{
  'mean_critical_hops':sum(v['critical_hops'] for v in mapped)/len(mapped) if mapped else None,
  'max_critical_hops':max((v['critical_hops'] for v in mapped),default=None),
  'mean_track_wires':sum(v['track_wires'] for v in mapped)/len(mapped) if mapped else None,
  'max_track_wires':max((v['track_wires'] for v in mapped),default=None)},
 'results':results,'elapsed_seconds':round(time.time()-started,1),
 'compiler_git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=compiler,text=True).strip(),
 'compiler_worktree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],cwd=compiler,text=True).strip()),
 'compiler_sources':{},
 'interpretation':'First-feasible compiler placement and routed-track proxies only; not physical locality, timing, PPA, or signoff.'}
for rel in ('backend/mapping/router.py','backend/hardware/architecture.py',
            'experiments/arch_study/sweep.py','experiments/arch_study/groups_rrg.py'):
    p=compiler/rel
    obj['compiler_sources'][rel]=hashlib.sha256(p.read_bytes()).hexdigest()
obj['runner_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
out=Path(os.environ.get('LOCALITY_OUTPUT',
    '/scratch/wzhang20/eda/candidate4_3x6_named_locality.json'))
out.write_text(json.dumps(obj,indent=2)+'\n')
print('RESULT',obj['result'],obj['summary'],'OUT',out,flush=True)
