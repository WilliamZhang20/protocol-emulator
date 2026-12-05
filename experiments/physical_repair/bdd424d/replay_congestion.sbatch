#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=00:30:00
#SBATCH --job-name=phys-map-cpu
#SBATCH --output=/scratch/wzhang20/eda/physical_bdd/map-cpu.log
set -o pipefail
cd /scratch/wzhang20/eda/physical_bdd
mkdir -p map_grt
apptainer exec --cleanenv --bind /scratch --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk --bind /scratch/wzhang20/eda/physical_bdd:/home/runner/work/protocol-emulator/protocol-emulator --pwd /home/runner/work/protocol-emulator/protocol-emulator /scratch/wzhang20/eda/librelane-3.1.0.dev3 openroad -no_splash -exit /home/runner/work/protocol-emulator/protocol-emulator/map_grt.tcl
