#!/bin/bash
set -eu
Z=$PWD
M=/home/runner/work/protocol-emulator/protocol-emulator
T=$(awk '{print $NF}' src/runs/$1/*-openroad-stamidpnr-2/COMMANDS)
export APPTAINERENV_SCRIPTS_DIR=${T%/openroad/sta/corner.tcl}
export APPTAINERENV_RUN_TAG="$1"
export APPTAINERENV_STAGE="$2"
apptainer exec --bind /scratch --bind "${PDK_ROOT:?}":/home/runner/pdk --bind "$Z:$M" --pwd "$M" "${LIBRELANE_IMAGE:?}" openroad -exit -threads 4 -no_splash route_sta.tcl > "$1-$2.sta" 2>&1
