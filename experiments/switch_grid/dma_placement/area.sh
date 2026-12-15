#!/usr/bin/env bash
# Compare only mesh_soc and its stream engines. Pass an IHP standard-cell
# liberty and optionally a git revision. No revision measures the worktree.
set -eu
lib=$(realpath "${1:?pass the IHP standard-cell liberty file}")
root=$(git rev-parse --show-toplevel)
cd "$root"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for f in mesh mesh_soc stream_bank stream_memory stream_reader stream_writer sram_wrapper; do
    if [[ -n ${2:-} ]]; then
        git show "$2:src/$f.v" > "$work/$f.v"
    else
        cp "src/$f.v" "$work/"
    fi
done
cd "$work"
# Stub only the fabric ports. Reading its implementation would include
# unrelated PE configuration and switch logic in the experiment.
sed -n '/^module mesh (/,/^);/p' mesh.v > ports.v
echo endmodule >> ports.v
"${YOSYS:-$root/.tools/oss-cad-suite/bin/yosys}" -Q -p "
    read_verilog -sv -lib ports.v sram_wrapper.v
    read_verilog -sv -nosynthesis mesh_soc.v stream*.v
    synth -top mesh_soc -flatten -noabc
    dfflibmap -liberty \"$lib\"
    abc -liberty \"$lib\"
    clean
    stat -liberty \"$lib\"
"
