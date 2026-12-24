"""Map isolated GRID15 datapath variants. Run make crc-check for legacy equivalence."""
from pathlib import Path
import argparse
import json
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / 'build/datapath_area'
TOOLS = ROOT / '.tools/oss-cad-suite/bin'


def map_tile(name, rtl, liberty, kind="crc", tile=None):
    src = WORK/'src'
    if tile is None:
        tile = (src/'tile_crc.v').read_text()
        # Slot 6 is at the southwest corner. W and S arrivals are absent.
        tile = tile.replace('.narrow(narrow)', ".narrow(1'b1)").replace(
            '.source(source)', ".source({30'd0,source[29:18],4'd0,source[13:10],3'd0,source[6:0]})")
    (src/'candidate.v').write_text(rtl + '\n' + tile)
    script = f'''
        read_liberty -lib -ignore_miss_func {liberty}
        read_verilog -DSYNTHESIS -DGRID15 -DLUT_CASCADE cell_config.v config_latch.v config_bank.v sink_mux.v fabric_tap.v candidate.v
        synth -flatten -top tile_{kind} -noabc
        check -assert
        dfflibmap -liberty {liberty}
        abc -liberty {liberty}
        stat -liberty {liberty}
        write_verilog -noattr -noexpr {name}.mapped.v
    '''
    log = subprocess.check_output([TOOLS/'yosys', '-p', script], cwd=src, text=True)
    (WORK/(name+'.log')).write_text(log)
    return float(re.findall(r'Chip area for module .*?: ([\d.]+)', log)[-1])


def map_chip(name, liberty, netlist=None):
    sources = (ROOT/'Makefile').read_text().split('RTL_SOURCES :=', 1)[1].split('\n\n', 1)[0]
    files = ' '.join(sources.replace(chr(92), '').split())
    if name == 'mixed':
        for filename in ('mesh.v', 'tile_shifter.v', 'shifter_pe.v'):
            files = files.replace('src/'+filename, str(WORK/'mixed'/filename))
    if name == 'eight_bits':
        files = files.replace('src/shifter_pe.v', str(WORK/'src/eight_bits.v'))
    if name == 'original':
        files = files.replace('src/crc_pe.v', str(WORK/'src/original.v'))
    script = f"""
        read_liberty -lib -ignore_miss_func {liberty}
        read_verilog -sv -DSYNTHESIS -DLUT_CASCADE -DGRID15 {files} src/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
        synth -flatten -top tt_um_protocol_emulator -noabc
        check -assert
        dfflibmap -liberty {liberty}
        abc -liberty {liberty}
        stat -liberty {liberty}
    """
    if netlist is not None:
        script += f'\nwrite_verilog -noattr -noexpr {netlist}\n'
    log = subprocess.check_output([TOOLS/'yosys', '-p', script], cwd=ROOT, text=True)
    (WORK/(name+'_chip.log')).write_text(log)
    return float(re.findall(r'Chip area for module .*?: ([\d.]+)', log)[-1])


def width_subset(rtl, widths):
    # Only legal width-minus-one values need to decode. Unused codes alias
    # a supported width, so these synthesis studies require compiler checks.
    def mux(key, emit):
        expr = emit(widths[-1])
        for width in reversed(widths[:-1]):
            expr = f"{key} == 5'd{width-1} ? {emit(width)} : {expr}"
        return '(' + expr + ')'

    mask = "32'hffffffff >> (5'd31 - shape[4:0])"
    assert mask in rtl and 'crc_d[width_next]' in rtl
    return rtl.replace(mask, mux('shape[4:0]', lambda n: f"32'h{(1<<n)-1:x}")).replace(
        'crc_d[width_next]', mux('width_next', lambda n: f'crc_d[{n-1}]'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('liberty', type=Path)
    parser.add_argument('--chip', action='store_true')
    args = parser.parse_args()
    src = WORK/'src'
    src.mkdir(parents=True, exist_ok=True)
    for f in ('tile_crc', 'cell_config', 'config_latch', 'config_bank', 'sink_mux', 'fabric_tap'):
        shutil.copy(ROOT/'src'/(f+'.v'), src)
    rtl = (ROOT/'src/crc_pe.v').read_text()
    (src/'crc_pe.v').write_text(rtl)
    original = rtl.replace("mask & ~(mask >> 1)", "32'd1 << shape[4:0]").replace(
        "!crc_d[width_next]", "!(|(crc_d & (32'd1 << width_next)))")
    (src/'original.v').write_text(original)
    # Preserve the existing width-minus-one encodings for 7, 8, 16 and 32.
    limited = rtl
    limited = limited.replace("32'hffffffff >> (5'd31 - shape[4:0])",
                              "shape[4] ? 32'hffffffff : shape[3] ? 32'hffff : shape[0] ? 32'hff : 32'h7f")
    limited = limited.replace("crc_d[width_next]", "(width_next[4] ? crc_d[31] : width_next[3] ? crc_d[15] : width_next[0] ? crc_d[7] : crc_d[6])")
    assert limited != rtl and "crc_d[width_next]" not in limited
    results = {}
    for name, widths in [('protocol_widths', [1, 5, 7, 8, 15, 16, 32]),
                         ('byte_widths', [8, 16, 24, 32])]:
        results[name] = map_tile(name, width_subset(rtl, widths), args.liberty.resolve())
        print(name, results[name], flush=True)
    for name, candidate in [('original', original), ('feedback', rtl), ('four_widths', limited)]:
        if args.chip and name != 'four_widths':
            results[name+'_chip'] = map_chip(name, args.liberty.resolve())
        for lean in (False, True):
            label = name + ('_no_sum' if lean else '')
            text = candidate
            if lean:
                text = text.replace('shape[8]', "1'b0").replace('cfg_data[8] : additive', "1'b0 : additive")
            results[label] = map_tile(label, text, args.liberty.resolve())
            print(label, results[label], flush=True)

    sh = (ROOT/'src/shifter_pe.v').read_text()
    tile = (ROOT/'src/tile_shifter.v').read_text().replace('.narrow(narrow)', ".narrow(1'b1)").replace(
        '.source(source)', ".source({30'd0,source[29:0]})")
    dual = tile.replace("wire      rx_wr_ptr = rx_rd_ptr ^ rx_count[0];", "reg rx_wr_ptr;").replace(
        "rx_rd_ptr <= 0;", "rx_rd_ptr <= 0; rx_wr_ptr <= 0;").replace(
        "if (rx_wr_ptr)", "rx_wr_ptr <= ~rx_wr_ptr; if (rx_wr_ptr)")
    dual = dual.replace('|rx_count', 'rx_count != 0').replace('!rx_count[1]', 'rx_count != 2').replace(
        "{rx_count[0], !rx_count[0]}", "rx_count + 1'b1").replace("{1'b0, rx_count[1]}", "rx_count - 1'b1")
    narrow = sh.replace('.data(cfg_data)', ".data({cfg_data[15:4],1'b0,cfg_data[2:0]})", 1)
    assert narrow != sh and dual != tile
    (src/'eight_bits.v').write_text(narrow)
    if args.chip:
        results['eight_bits_chip'] = map_chip('eight_bits', args.liberty.resolve())
    no_tail = sh.replace("tail_n     = coder[14:9]", "tail_n     = 6'd0")
    no_late = sh.replace("late_rx = step[12]", "late_rx = 1'b0")
    no_coder = sh.replace(".value(coder)", ".value()").replace(".value(coder2)", ".value()")
    no_coder = no_coder.replace("wire [15:0] coder;", "wire [15:0] coder = 0;").replace(
        "wire [13:0] coder2;", "wire [13:0] coder2 = 0;")
    assert all(v != sh for v in [no_tail, no_late, no_coder])
    for name, core, wrapper in [('dual_pointer', sh, dual), ('derived', sh, tile),
                                ('eight_bits', narrow, tile), ('no_tail', no_tail, tile),
                                ('no_late', no_late, tile), ('no_coder', no_coder, tile)]:
        results[name] = map_tile(name, core, args.liberty.resolve(), 'shifter', wrapper)
        print(name, results[name], flush=True)
    (WORK/'area.json').write_text(json.dumps(results, indent=2)+'\n')


if __name__ == '__main__':
    main()
