"""Materialize known hardware test inputs without invoking a compiler."""
import argparse
import json
from pathlib import Path
from shutil import copyfile

from architecture.verification.host_load import CONTRACT, load_sequence
from architecture.verification.fixtures import suite


def write(directory, name, image, interface):
    directory.mkdir(parents=True, exist_ok=True)
    stem = name + '.' + CONTRACT
    words = (image[i:i+4][::-1].hex() for i in range(0, len(image), 4))
    (directory / (stem+'.hex')).write_text('\n'.join(words)+'\n')
    for ext, data in [('mesh', interface), ('load', load_sequence(image, interface))]:
        (directory / f'{stem}.{ext}.json').write_text(json.dumps(data)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    for name, (image, interface) in suite(args.source).items():
        write(args.out, name, image, interface)
        plan = args.source / f'{name}.{CONTRACT}.plan.json'
        if plan.exists():
            copyfile(plan, args.out / plan.name)
