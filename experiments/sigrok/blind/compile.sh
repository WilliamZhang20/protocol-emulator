#!/bin/bash
set -eu
out=build/blind
mkdir -p "$out"
work=$(mktemp -d "$out/compile.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
for src in experiments/sigrok/blind/programs/*.spt architecture/grid12/examples/replay/sd_4bit_rx.spt; do
    name=$(basename "$src" .spt)
    cp "$src" "$work/"
    if ! "${SPATIAL:-spatial}" build "$work/$name.spt" >"$out/$name.log" 2>&1; then
        cat "$out/$name.log" >&2
        exit 1
    fi
done
python3 -m architecture.grid12.compiler.corpus --require-all "$work/target" "$work/images"
mkdir -p "$out/images"
cp "$work/images/"* "$out/images/"
