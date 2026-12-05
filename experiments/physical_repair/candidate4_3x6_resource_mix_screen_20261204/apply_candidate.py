#!/usr/bin/env python3
"""Create the isolated 17-active 3x6 RTL candidate from the measured native 3x6 tree."""
import hashlib
import json
import shutil
from pathlib import Path

BASE = Path('/scratch/wzhang20/eda/candidate4_3x6_native')
DEST = Path('/scratch/wzhang20/eda/candidate4_3x6_17active_none')
EXPECTED = {
    'project.v': 'bf0704b4d05370156f728be2d6d87ae8604dc8da6ef8dd75f4de3467973796cd',
    'mesh_soc.v': '3dd1e06b1ead644e9b1ed816196587042d2dbce7cd2296f307a3355d8f48c02a',
    'mesh.v': '93472c07cd66ac3a1f5b716eddb03d3e03c90726f05c45eea51b806b525315d9',
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if DEST.exists():
    raise SystemExit(f'refusing to overwrite existing candidate tree: {DEST}')
for name, expected in EXPECTED.items():
    got = sha(BASE / 'src' / name)
    if got != expected:
        raise SystemExit(f'baseline mismatch for {name}: {got} != {expected}')

shutil.copytree(BASE, DEST, ignore=shutil.ignore_patterns(
    'magic_drc_eco', 'out.def', 'physical*.log', 'antenna_eco*.log'))

p = DEST / 'src' / 'mesh.v'
s = p.read_text()
s = s.replace('module mesh (', 'module mesh #(\n  parameter [35:0] KINDS = 36\'d4968601940,\n  parameter [17:0] LOGIC_MASK = 18\'d163841,\n  parameter [17:0] NONE_MASK = 18\'d16384\n) (', 1)
s = s.replace('  localparam IO = 0, TIMER = 1, SHIFTER = 2, CRC = 3, LOGIC = 4;\n\n  function integer kind(input integer c);\n    case (c)\n      5, 11, 12:           kind = IO;\n      1, 2, 3, 4, 6, 9, 16: kind = TIMER;\n      8, 10, 13, 14:       kind = SHIFTER;\n      7:                   kind = CRC;\n      default:             kind = LOGIC; // 0, 15, 17\n    endcase\n  endfunction', '''  localparam IO = 0, TIMER = 1, SHIFTER = 2, CRC = 3, LOGIC = 4, NONE = 5;

  // The compiler-selected resource type is a compile-time fabric parameter.
  // NONE removes a PE while leaving the overlapping switch fabric intact.
  function integer kind(input integer c);
    begin
      if (NONE_MASK[c]) kind = NONE;
      else if (LOGIC_MASK[c]) kind = LOGIC;
      else kind = {30'd0, KINDS[2*c+:2]};
    end
  endfunction''', 1)
needle='''    wire [59:0] source = source_flat[60*c +: 60];

    if (kind(c) == IO) begin: io'''
replacement='''    wire [59:0] source = source_flat[60*c +: 60];

    if (kind(c) == NONE) begin: switch_only
      assign local_out[c] = 4'b0;
      assign seen[4*c +: 4] = 4'b0;
    end

    if (kind(c) == IO) begin: io'''
if needle not in s:
    raise SystemExit('could not locate PE generate insertion point in mesh.v')
s = s.replace(needle, replacement, 1)
if 'NONE_MASK[c]' not in s or 'switch_only' not in s:
    raise SystemExit('NONE implementation patch did not apply')
p.write_text(s)

p = DEST / 'src' / 'mesh_soc.v'
s = p.read_text().replace('module mesh_soc (', '''module mesh_soc #(
  parameter [35:0] KINDS = 36'd4968601940,
  parameter [17:0] LOGIC_MASK = 18'd163841,
  parameter [17:0] NONE_MASK = 18'd16384
) (''', 1)
s = s.replace('  mesh fabric(\n', '  mesh #(.KINDS(KINDS), .LOGIC_MASK(LOGIC_MASK), .NONE_MASK(NONE_MASK)) fabric(\n', 1)
p.write_text(s)

p = DEST / 'src' / 'project.v'
s = p.read_text()
s = s.replace('  mesh_soc fabric(\n', '''  localparam [35:0] KINDS = 36'd4968601940;
  localparam [17:0] LOGIC_MASK = 18'd163841;
  localparam [17:0] NONE_MASK = 18'd16384;

  mesh_soc #(.KINDS(KINDS), .LOGIC_MASK(LOGIC_MASK), .NONE_MASK(NONE_MASK)) fabric(
''', 1)
p.write_text(s)

manifest = {
 'base_tree': str(BASE), 'candidate_tree': str(DEST),
 'base_sha256': EXPECTED,
 'resource_map': ['logic','timer','timer','timer','timer','shifter','timer','crc','shifter','timer','shifter','io','io','shifter','none','logic','timer','logic'],
 'parameters': {'KINDS':4968601940,'LOGIC_MASK':163841,'NONE_MASK':16384},
 'changed_files': {},
 'scope': 'generic resource-kind parameters and switch-only cell support; no protocol-specific logic'
}
for name in ('project.v','mesh_soc.v','mesh.v'):
    manifest['changed_files'][name] = sha(DEST/'src'/name)
(DEST/'resource_mix_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(manifest,indent=2))
