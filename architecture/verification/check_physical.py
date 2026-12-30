"""Exercise GRID12 anchor checks without launching placement."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from architecture.placement.profile import ROOT, audit_anchors, audit_reset, profile
from architecture.placement.connectivity import audit_fanout, audit_hold, audit_reset_chain, audit_ties


def check_ties(run):
    before, after = run/'before.def', run/'after.def'
    template = """
COMPONENTS 4 ;
    - a sg13cmos5l_dlhrq_1 + PLACED ( 1200 3780 ) N ;
    - b sg13cmos5l_dfrbpq_1 ;
    - hi sg13cmos5l_tiehi ;
    - spare sg13cmos5l_tiehi ;
END COMPONENTS
NETS 3 ;
    - data ( a Q ) ( b D ) ;
    - one ( hi L_HI ) ( a RESET_B ) ;
    - two ( spare L_HI ) ( b RESET_B ) ;
END NETS
"""
    before.write_text(template)
    paired = template.replace('COMPONENTS 4', 'COMPONENTS 3').replace('NETS 3', 'NETS 2')
    paired = paired.replace('    - spare sg13cmos5l_tiehi ;\n', '')
    paired = paired.replace(' ;\n    - two ( spare L_HI )', '')
    after.write_text(paired)
    audit_ties(before, after)
    for bad in (paired.replace('b RESET_B', 'a RESET_B'),
                paired.replace('b D', 'b CLK'),
                paired.replace('1200 3780', '2400 3780'),
                paired.replace('b RESET_B', 'b RESET_B ) ( c RESET_B'),
                paired.replace('sg13cmos5l_tiehi', 'sg13cmos5l_tielo'),
                paired.replace('dfrbpq_1', 'dfrbpq_2')):
        after.write_text(bad)
        try:
            audit_ties(before, after)
        except ValueError:
            continue
        raise AssertionError('unsafe tie edit accepted')


def check_fanout(run):
    before, after = run/'before.def', run/'after.def'
    base = """
COMPONENTS 4 ;
    - src sg13cmos5l_dfrbpq_1 ;
    - fanout0 sg13cmos5l_buf_1 ;
    - fanout1 sg13cmos5l_buf_1 ;
    - target sg13cmos5l_and2_1 ;
END COMPONENTS
NETS 3 ;
    - launch ( src Q ) ( fanout0 A ) ;
    - mid ( fanout0 X ) ( fanout1 A ) ( target A ) ;
    - sink ( fanout1 X ) ( target B ) ;
END NETS
"""
    merged = """
COMPONENTS 2 ;
    - src sg13cmos5l_dfrbpq_1 ;
    - target sg13cmos5l_and2_1 ;
END COMPONENTS
NETS 1 ;
    - launch ( src Q ) ( target A ) ( target B ) ;
END NETS
"""
    before.write_text(base)
    after.write_text(merged)
    audit_fanout(before, after)
    for old, new, limit in [(base, merged, 1), (base, merged.replace("target A", "target B"), 8),
                            (base.replace("buf_1", "inv_1"), merged, 8)]:
        before.write_text(old)
        after.write_text(new)
        try:
            audit_fanout(before, after, limit)
        except ValueError:
            continue
        raise AssertionError("unsafe fanout edit accepted")


def check_hold(run):
    before, after = run/'before.def', run/'after.def'
    base = """
COMPONENTS 3 ;
    - src sg13cmos5l_dfrbpq_1 ;
    - sink sg13cmos5l_dfrbpq_1 ;
    - hold1 sg13cmos5l_dlygate4sd3_1 ;
END COMPONENTS
NETS 2 ;
    - launch ( src Q ) ( hold1 A ) ;
    - capture ( hold1 X ) ( sink D ) ;
END NETS
"""
    before.write_text(base)
    private = base.replace('src', 'reset_meta').replace('sink', 'reset_sync')
    routed = private.replace('( hold1 A ) ;', '( hold1 A ) + ROUTED Metal2 ( 1000 2000 ) ( * 3000 ) ;')
    after.write_text(routed)
    audit_reset_chain(after)
    for bad in (private.replace('hold1 A', 'hold1 A ) ( other D'),
                private.replace('hold1 X', 'hold1 X ) ( other D'),
                private.replace('dlygate4sd3_1', 'inv_1'),
                private.replace('reset_sync D', 'reset_sync RESET_B'),
                private.replace('hold1 X', 'hold1 A')):
        after.write_text(bad)
        try:
            audit_reset_chain(after)
        except ValueError:
            continue
        raise AssertionError('unsafe reset path accepted')
    small = base.replace('dlygate4sd3_1', 'buf_1')
    after.write_text(small)
    audit_hold(before, after)
    for bad in (small.replace('buf_1', 'inv_1'),
                small.replace('sink D', 'sink RESET_B'),
                small.replace('( hold1 A )', ''),
                small.replace('hold1 X', 'hold1 A')):
        after.write_text(bad)
        try:
            audit_hold(before, after)
        except ValueError:
            continue
        raise AssertionError('unsafe hold edit accepted')


def check():
    config = profile(ROOT/'src/config.json')
    columns = json.loads(config['MESH_SEED_PE_INSET'])['columns']
    macros = next(iter(config['MACROS'].values()))['instances']
    west, east = sorted(m['location'][0] for m in macros.values())
    assert west + 146.88 <= columns[0][0] and columns[-1][1] <= east
    assert all(b == c for (_, b), (c, _) in zip(columns, columns[1:]))

    def snapshot(status, x, west_x=196000, reverse=False):
        lines = ['UNITS DISTANCE MICRONS 1000 ;']
        for name, macro in macros.items():
            bx, by = (round(n*1000) for n in macro['location'])
            lines.append(f'- {name} RM_IHPSG13_1P_1024x8_c2_bm_bist + FIXED ( {bx} {by} ) FS ;')
        for kind in ('cell_block', 'grid.site'):
            for i in range(12):
                pos = x if (kind, i) == ('grid.site', 7) else round(sum(columns[i%4])*500)
                y = (100000 + (i//4 if reverse else 2-i//4)*150000)
                lines.append(f'- fabric.array.{kind}[{i}].anchor sg13cmos5l_dlhrq_1 '
                             f'+ {status} ( {pos} {y} ) N ;')
        for side, pos in enumerate((west_x, 1500000)):
            lines.append(f'- fabric.integrity[{side}].program_bits.anchor sg13cmos5l_dlhrq_1 '
                         f'+ {status} ( {pos} 200000 ) N ;')
        return '\n'.join(lines)

    with TemporaryDirectory() as temp:
        run = Path(temp)
        check_ties(run)
        check_fanout(run)
        check_hold(run)
        pair = run/'reset.def'
        sample = ('- reset_meta sg13cmos5l_dfrbpq_1 + PLACED ( 850000 660000 ) N ;\n'
                  '- reset_sync sg13cmos5l_dfrbpq_1 + PLACED ( 850000 656220 ) FS ;\n'
                  '- meta ( reset_sync D ) ( reset_meta Q ) + USE SIGNAL ;\n')
        pair.write_text(sample)
        audit_reset(pair)
        for bad in (sample.replace('656220', '406000'),
                    sample.replace('+ USE', '( extra D ) + USE')):
            pair.write_text(bad)
            try:
                audit_reset(pair)
            except ValueError:
                pass
            else:
                raise AssertionError('unsafe reset placement accepted')
        # Extend this synthetic last column to the macro edge to test contact.
        columns[-1][1] = east
        config['MESH_SEED_PE_INSET'] = json.dumps(dict(columns=columns,owned_latches=True,anchors=1))
        (run/'resolved.json').write_text(json.dumps(config))
        gpl = run/'31-openroad-globalplacement'/'chip.def'
        released = run/'32-project-restoreobstructions'/'chip.def'
        gpl.parent.mkdir()
        released.parent.mkdir()
        # Exact boundary contact is legal. One DBU further overlaps the SRAM
        # even though the anchor origin is still outside the macro.
        limit = round(east*1000) - 7200
        gpl.write_text(snapshot('FIXED', limit))
        released.write_text(snapshot('PLACED', limit))
        audit_anchors(run)
        # A fixed unrelated bit cannot substitute for a logic byte guide.
        gpl.write_text(snapshot('FIXED', limit) +
                       '\n- fabric.array.cell_block[0].paired.tile.config_.byte_q[6].stored.bit_[0] '
                       'sg13cmos5l_dlhrq_1 + PLACED ( 240000 410000 ) N ;')
        try:
            audit_anchors(run)
        except ValueError as error:
            assert 'distinct logic bytes' in str(error)
        else:
            raise AssertionError('unrepresented logic byte accepted')
        gpl.write_text(snapshot('FIXED', limit).replace('cell_block[0].anchor',
                            'cell_block[0].anchor2 sg13cmos5l_dlhrq_1 + FIXED ( 230000 410000 ) N ;\n- fabric.array.cell_block[0].anchor'))
        try:
            audit_anchors(run)
        except ValueError as error:
            assert 'owned anchors' in str(error)
        else:
            raise AssertionError('wrong PE anchor count accepted')
        gpl.write_text(snapshot('FIXED', limit, 1500000))
        try:
            audit_anchors(run)
        except ValueError as error:
            assert 'outside its island' in str(error)
        else:
            raise AssertionError('west checker placed beside east bank')
        for x, reverse, reason in [(limit+1, False, 'intersect SRAM'),
                                   (limit-1, False, 'anchor moved'),
                                   (900000, False, 'outside column'),
                                   (limit, True, 'reverse order')]:
            gpl.write_text(snapshot('FIXED', x, reverse=reverse))
            try:
                audit_anchors(run)
            except ValueError as error:
                assert reason in str(error), error
            else:
                raise AssertionError(reason)


if __name__ == '__main__':
    check()
