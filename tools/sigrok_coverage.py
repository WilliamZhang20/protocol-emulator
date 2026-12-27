"""Inventory direct logic decoders, or grade a pin-only WS281x capture."""
import argparse
from collections import Counter
import csv
from itertools import groupby
from pathlib import Path
import re
import subprocess
import sys

# Evidence includes the standard fixtures, recovered GRID12 images and host 1-Wire.
GROUPS = {
    'existing': 'can i2c jtag onewire_link ps2 sdcard_sd spi swd uart usb_signalling',
    'existing subset': 'cec qi',
    'instrument': 'counter graycode guess_bitrate jitter ook parallel pwm seven_segment signature stepper_motor timing',
    'processor bus': 'aud mcs48 z80',
    'pin budget': 'gpib ieee488',
    'clock budget': 'ac97 lpc',
    'SPI peripheral': 'st7735',
    'pulse timing': 'am230x dcf77 ir_nec ir_rc5 ir_rc6 morse rc_encode wiegand',
    'clocked': 'i2s mdio microwire sda2506 tdm_audio tlc5620',
    'line coding': 'dali dsi em4100 em4305 miller rgb_led_ws281x spdif t55xx usb_power_delivery',
    'asynchronous': 'avr_pdi dmx512 flexray iec maple_bus swim',
}
CANDIDATES = {'pulse timing', 'clocked', 'line coding', 'asynchronous'}


def catalog(cli):
    listing = subprocess.check_output([cli, '-L'], text=True)
    ids = re.findall(r'^  (\w+)\s+', listing.split('Supported protocol decoders:')[1], re.M)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError('invalid decoder inventory')
    groups = {n: k for k, names in GROUPS.items() for n in names.split()}
    counts = Counter()
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['decoder', 'required_channels', 'classification', 'candidate'])
    for name in sorted(ids):
        # Debian 0.5.3 can crash in --show for cc1101. Its pd.py declares SPI input.
        if name == 'cc1101':
            counts['stacked'] += 1
            continue
        info = subprocess.check_output([cli, '--show', '-P', name], text=True)
        inputs = info.split('Possible decoder input IDs:\n')[1].split('Possible decoder output IDs:')[0]
        if '- logic' not in inputs.splitlines():
            counts['stacked'] += 1
            continue
        required = info.split('Required channels:\n')[1].split('Optional channels:')[0]
        pins = len(re.findall(r'^- ', required, re.M))
        group = groups.get(name, 'needs review')
        candidate = group in CANDIDATES and 1 <= pins <= 4
        writer.writerow([name, pins, group, int(candidate)])
        counts['candidate' if candidate else 'excluded'] += 1
    print(len(ids), dict(counts), file=sys.stderr)


def grade(cli, capture):
    samples = capture.read_bytes()
    if set(samples) != {0, 1}:
        raise ValueError('expected one binary sample per 50 MHz clock')
    result = subprocess.check_output([
        cli, '-i', str(capture), '-I', 'binary:numchannels=1:samplerate=50000000',
        '-P', 'rgb_led_ws281x:din=0', '-A', 'rgb_led_ws281x=rgb'], text=True)
    if re.findall(r'#[0-9a-fA-F]{6}', result.lower()) != ['#a534c7']:
        raise ValueError(result)
    # A decoder alone may accept a badly mistimed waveform.
    runs = [(bit, len(list(g))) for bit, g in groupby(samples)]
    frames = [runs[i+1:i+49] for i, (bit, n) in enumerate(runs)
              if not bit and n >= 2500 and i+48 < len(runs) and runs[i+48][1] >= 2500]
    frame, = frames
    for i, bit in enumerate(f'{0x34A5C7:024b}'):
        high, low = (r[1] for r in frame[2*i:2*i+2])
        if abs(high - (40 if bit == '1' else 20)) > 3 or (i < 23 and not 60 <= high+low <= 63):
            raise ValueError(f'bad pulse {i}: {high} high, {low} low')
    print(result.strip(), '24 timed bits, reset gap verified')
    if len(runs) != 49:
        print('PARTIAL: extra activity outside the reset-delimited frame', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', default='sigrok-cli')
    parser.add_argument('--capture', type=Path)
    args = parser.parse_args()
    if args.capture:
        sys.exit(grade(args.cli, args.capture))
    catalog(args.cli)
