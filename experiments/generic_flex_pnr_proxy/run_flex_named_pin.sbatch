#!/bin/bash
#SBATCH --partition=compute
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --time=02:00:00
#SBATCH --job-name=flex-pin-named
#SBATCH --output=/scratch/wzhang20/eda/flex_named_pin_20261204/slurm-%j.log
set -euo pipefail
SOURCE=/home/wzhang20/Documents/protocol-emulator-flex-physical
RUN=/scratch/wzhang20/eda/flex_named_pin_20261204/run
IMAGES=/scratch/wzhang20/eda/flex_workload_build_20261204/images
NAMED_IMAGES=/scratch/wzhang20/eda/flex_named_pin_20261204/named_images
mkdir -p "$RUN" "$RUN/ccache" "$NAMED_IMAGES"
python3 - "$IMAGES" "$NAMED_IMAGES" <<'PYBUILD'
import json
import pathlib
import shutil
import sys
source = pathlib.Path(sys.argv[1])
dest = pathlib.Path(sys.argv[2])
manifest = json.loads((source / "flex_workload_build_summary.json").read_text())
contract = manifest["flex_contract"]
names = [name for name, item in manifest["workloads"].items()
         if item["category"] == "named"]
for name in names:
    for suffix in ("hex", "mesh.json", "plan.json"):
        filename = f"{name}.{contract}.{suffix}"
        shutil.copy2(source / filename, dest / filename)
print(f"staged_named_images={len(names)} contract={contract}")
PYBUILD
export CCACHE_DIR="$RUN/ccache"
rsync -a --exclude='.git/' --exclude='test/sim_build/' --exclude='test/results.xml' \
  --exclude='build/' --exclude='.tools/' --exclude='.venv/' "$SOURCE/" "$RUN/"
cd "$RUN"
printf 'source_commit=' > source.sha256
git -C "$SOURCE" rev-parse HEAD >> source.sha256
sha256sum src/mesh.v src/tile_flex.v src/word_network.v \
  test/cocotb_tests/test_chip.py test/cocotb_tests/test_mesh_compiled.py \
  test/peers/i3c.py test/peers/i3c_controller.py >> source.sha256
export PATH=/home/wzhang20/.local/verilator-5.050/bin:/home/wzhang20/Documents/protocol-emulator/.venv/bin:$PATH
export COCOTB_CONFIG=/home/wzhang20/Documents/protocol-emulator/.venv/bin/cocotb-config
export PYTHONPATH=/home/wzhang20/Documents/protocol-emulator/.venv/lib/python3.12/site-packages
export CHIP_CONTRACT=mesh_3x5_flex_pe3_sh4tc5_win
export CHIP_COMPILED_DIR="$NAMED_IMAGES"
set +e
make -C test SIM=verilator SIM_BUILD="$RUN/sim_build" > "$RUN/pin.log" 2>&1
status=$?
set -e
printf 'make_exit=%s\n' "$status" | tee -a "$RUN/source.sha256"
exit "$status"
