"""Bind frozen bare images to rebuilt native artifacts before replay."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from tools.spatial.importer import emit
from tools.spatial.spatial_input import NATIVE
from architecture.memory.survey import audit_image
from tools.spatial.importer import lower


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def contract(path):
    # Source locations differ between equivalent implementations.
    return json.loads(path.read_text(), object_hook=lambda obj:
                      {k:v for k,v in obj.items() if k != 'line'})


def recover(images, targets, out, implementations=()):
    # A common basename can denote different parity in different families.
    # Never take a plan from another build or pair by basename alone.
    index = {}
    for family, directory in enumerate(targets):
        for path in sorted(directory.glob(f'*.{NATIVE}.hex')):
            key = (family, path.name.split('.')[0], digest(path))
            if key in index:
                for ext in ('.mesh.json', '.plan.json'):
                    if digest(index[key].with_suffix(ext)) != digest(path.with_suffix(ext)):
                        raise ValueError(f'ambiguous metadata for {path}')
            index[key] = path
    alternatives = {}
    for profile in implementations:
        native = profile.with_name(profile.name.removesuffix('.temporal.json') + f'.{NATIVE}.hex')
        plan = contract(native.with_suffix('.plan.json'))
        if not plan.get('tests'):
            raise ValueError(f'empty implementation contract in {profile}')
        alternatives[profile] = (native, plan)
    results = {}
    out.mkdir(parents=True, exist_ok=False)
    for image in sorted(images.glob('*.hex')):
        ident, name = image.stem.split('-', 1)
        # Frozen image IDs retain gaps from rejected input builds.
        family = sum(int(ident) >= first for first in (76, 166, 376))
        key = (family, name, digest(image))
        if key not in index:
            raise ValueError(f'no matching native build for {image}')
        path = index[key]
        plan = contract(path.with_suffix('.plan.json'))
        if not plan.get('tests'):
            raise ValueError(f'no executable test in {path}')
        # Only an explicitly supplied alternate with the same complete pin
        # contract may replace a native mapping. Keep both image identities.
        matches = [p for p, (_, expected) in alternatives.items() if plan == expected]
        if len(matches) > 1:
            raise ValueError(f'ambiguous implementation for {image}')
        profile = None
        if matches:
            chosen, = matches
            path, _ = alternatives.pop(chosen)
            profile = json.loads(chosen.read_text())
        interface = path.with_suffix(".mesh.json")
        words = path.read_text().split()
        assert len(words) == 277
        value = sum(int(w,16) << (32*i) for i,w in enumerate(words))
        meta = (json.loads(interface.read_text()) if interface.exists() else
                dict(contract=NATIVE, logic_format='lut30-paired-v2', fabric={}))
        image, meta = lower(value, meta, profile)
        report = audit_image(image, meta)
        if matches:
            report.update(implementation=digest(path), profile=digest(chosen))
        report.update(tests=len(plan['tests']), image=key[2], interface=digest(path.with_suffix('.mesh.json')),
                      plan_hash=digest(path.with_suffix('.plan.json')))
        emit(path, out/ident, profile)
        results[image.stem] = report
    if alternatives:
        raise ValueError(f'unmatched implementation contracts: {list(alternatives)}')
    if len(results) != 1354:
        raise ValueError(f'incomplete frozen corpus ({len(results)}/1354)')
    (out/'manifest.json').write_text(json.dumps(results, indent=2)+'\n')
    print(f'{len(results)} matched images with plans')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('base', type=Path)
    for family in ('combos','combos2','combos3'):
        parser.add_argument(family, type=Path)
    parser.add_argument('--implementation', type=Path, action='append', default=[],
                        help='explicit .temporal.json beside an alternate native build')
    args = parser.parse_args()
    recover(args.images, [args.base, args.combos, args.combos2, args.combos3], args.out, args.implementation)
