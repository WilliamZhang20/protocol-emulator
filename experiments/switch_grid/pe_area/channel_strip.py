"""Add a temporary inter-row CRC guide to a generated GRID15 LibreLane config."""
import argparse
import json
from pathlib import Path

# Southwest die origin, in micrometres. The 8x4 die is 1724.16 um wide.
STRIDES = {'quarter': 4, 'third': 3, 'half': 2}
BOX = [612.08, 204, 1112.08, 284]
MATCH = r'^fabric\.fabric\.(?:shared_crc\.|cb_config\.|cb_inputs\.|crc_outputs\[|cb_cfg\[|ci\[)'


def guide(config, anchor='seq'):
    zones = json.loads(config['MESH_SEED_ZONES'])
    if any(z['name'] == 'crc_strip' for z in zones):
        raise ValueError('CRC guide already present')
    if not all(config[key] for key in ('MESH_REGIONS', 'MESH_REGION_GUIDANCE',
                                       'MESH_SEED_PLACEMENT')):
        raise ValueError('the placement flow must enable mesh seeding')
    if len(zones) != 8:
        raise ValueError('expected the eight production GRID15 support zones')
    if anchor != 'free':
        zone = dict(name='crc_strip', match=MATCH, box=BOX, anchor=anchor)
        if anchor in STRIDES:
            zone.update(anchor='all', gate_stride=STRIDES[anchor])
        zones.append(zone)
        config['MESH_SEED_ZONES'] = json.dumps(zones)
    return config


def audit_plugin(source, destination):
    """Instrument a private plugin copy without changing its placement decisions."""
    code = source.read_text()
    marker = '        for cell in range(n):'
    idx = code.index(marker, code.index('        slot = {}'))
    extra = """        from pathlib import Path
        with Path(__file__).with_name('strip-members.tsv').open('w') as audit:
            for group, cells in members.items():
                for inst in cells:
                    m = inst.getMaster()
                    print(group, inst.getName(), m.getWidth()/dbu, m.getHeight()/dbu,
                          sep='\\t', file=audit)
        print('CRC audit boundary', slot[6][1])
"""
    if source.resolve() == destination.resolve():
        raise ValueError('use a separate plugin copy for the experiment')
    destination.write_text(code[:idx] + extra + code[idx:])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('anchor', nargs='?', default='seq', help='CRC anchors (default: registers only)', choices=['free', 'seq', 'all', *STRIDES])
    parser.add_argument('--audit-plugin', type=Path, nargs=2, metavar=('SOURCE', 'COPY'),
                        help='write an instrumented odb_mesh_regions.py in a private plugin directory')
    args = parser.parse_args()
    if args.audit_plugin:
        audit_plugin(*args.audit_plugin)
    if args.config.resolve() == args.out.resolve():
        parser.error('use a separate experimental output config')
    config = guide(json.loads(args.config.read_text()), args.anchor)
    args.out.write_text(json.dumps(config, indent=2) + '\n')
