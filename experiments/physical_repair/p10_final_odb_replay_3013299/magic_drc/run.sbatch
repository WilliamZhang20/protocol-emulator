#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=1
#SBATCH --time=02:00:00
#SBATCH --job-name=p10-magic-drc
#SBATCH --output=/scratch/wzhang20/eda/p10_exact_magic_drc_20261203/magic_drc_full/slurm.log
set -euo pipefail
cd /scratch/wzhang20/eda/p10_exact_magic_drc_20261203/magic_drc_full
mkdir -p reports
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --env _TCL_ENV_IN=/scratch/wzhang20/eda/p10_exact_magic_drc_20261203/magic_drc_full/env.tcl \
  --env _MAGIC_SCRIPT=/nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts/magic/drc.tcl \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  magic -dnull -noconsole -rcfile /home/runner/pdk/ihp-sg13cmos5l/libs.tech/magic/ihp-sg13cmos5l.magicrc \
  /nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts/magic/wrapper.tcl
