#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
area=$(realpath "$1")
export LIBERTY=$(realpath "$2")
echo 'variant,setup_slack_ns' > "$area/slow.csv"
for f in "$area"/*.v; do
    export NETLIST=$f
    apptainer exec --bind /scratch,/home "$STA_SIF" sta -no_splash -exit "$here/sta.tcl" > "${f%.v}.sta" 2>&1
    slack=$(awk '/worst slack/{print $NF}' "${f%.v}.sta")
    [[ "$slack" =~ ^-?[0-9]+\.[0-9]+$ ]] || exit 1
    echo "$(basename "$f" .v),$slack" >> "$area/slow.csv"
done
