import json, os, sys
from pathlib import Path
COMP=Path('/home/wzhang20/Documents/protocol-emulator-compiler')
ROOT=Path('/home/wzhang20/Documents/protocol-emulator')
sys.path[:0]=[str(COMP/'backend'),str(COMP/'experiments/arch_study')]
from hardware.targets import logic_meshes
from build import build
from mapping.router import hexfile
contract=next(c for c in logic_meshes() if c['name']=='mesh_3x5_sh4tc4lg4_win')
source=COMP/'examples/fabric/i3c_sdr_target.spt'
out=Path(os.environ.get('FLEX_I3C_OUT','/tmp/protocol_emulator_flex_i3c_compiled')); out.mkdir(parents=True,exist_ok=True)
bits, plan, interface, result=build(contract, source)
# PE 3 mode flag: byte 30, bit zero; 1 selects the logic role.
mode_bit=3*512+240
bits |= 1 << mode_bit
stem=out/f'i3c_sdr_target.{contract["name"]}'
Path(str(stem)+'.hex').write_text(hexfile(contract,bits))
Path(str(stem)+'.plan.json').write_text(json.dumps(plan,indent=2)+'\n')
Path(str(stem)+'.mesh.json').write_text(json.dumps(interface,indent=2)+'\n')
print(json.dumps({'hex':str(stem)+'.hex','contract':contract['name'],'mode_bit':mode_bit,'mode':'logic','binding':result['binding'],'max_hops':result['max_hops'],'wirelength':result['wirelength'],'tried':result['tried']}))
