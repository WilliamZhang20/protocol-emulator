"""Compare decoded wire bits only. No delimiter, squelch or DMA checks."""
import argparse
import random
import subprocess
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def frame(seed, amplitude, ppm):
    body = random.Random(seed).randbytes(60)
    wire = b'\x55' * 7 + b'\xd5' + body + zlib.crc32(body).to_bytes(4, 'little')
    bits = ''.join(f'{byte:08b}'[::-1] for byte in wire)
    rng = random.Random(seed)
    samples = ''
    for i, bit in enumerate(bits):
        for second in (0, 1):
            half = 2*i + second + 1
            end = int((half*50*(1 + ppm/1e6) + seed%10 +
                       rng.uniform(-amplitude, amplitude)) // 20)
            level = bit if second else str(1-int(bit))
            samples += level * (end - len(samples))
    return bits, samples + '1'*12


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vote', action='store_true')
    vote = parser.parse_args().vote
    top, source = ('vote_tb', 'frontier.sv') if vote else ('phase_tb', 'link_options.sv')
    seeds = range(16, 32) if vote else range(16)
    amplitudes = (0, 8, 12) if vote else (0,)
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'phase'
        subprocess.run(['iverilog', '-g2012', '-s', top, '-o', exe,
                        source, top + '.sv'], cwd=HERE, check=True)
        for ns, ppm in ([(n, 0) for n in (0, 2, 5, 8, 12, 15)] +
                        [(n, p) for n in amplitudes
                         for p in (-20000, -1000, -200, 200, 1000, 20000)]):
            cases = [frame(seed, ns, ppm) for seed in seeds]
            stimulus = '\n' + ''.join(samples + '\n' for _, samples in cases)
            run = subprocess.run(['vvp', exe], input=stimulus, capture_output=True,
                                 text=True, check=True)
            rows = run.stdout.splitlines()[1:]
            assert len(rows) == len(cases)
            counts = []
            for tag in ('ABCDEFGH' if vote else 'ABC'):
                decoded = [''.join('1' if c.isupper() else '0' for c in row
                                   if c.upper() == tag) for row in rows]
                counts.append(sum(got.startswith(bits) for got, (bits, _) in
                                  zip(decoded, cases)))
            print(ns, ppm, *counts, flush=True)


if __name__ == '__main__':
    main()
