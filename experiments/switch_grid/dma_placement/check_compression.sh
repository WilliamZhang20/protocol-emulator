#!/usr/bin/env bash
# Compare the old and new selectors and both word network variants.
set -eu
cd "$(git rev-parse --show-toplevel)"
Y=${YOSYS:-.tools/oss-cad-suite/bin/yosys}
D=$(mktemp -d)
trap 'rm -rf "$D"' EXIT
rev=${1:-6deefde}

for top in word_network sink_mux; do
  git show "$rev:src/$top.v" > "$D/$top.orig.v"
  for param in 0 1; do
    if test "$top" = word_network; then
      options="chparam -set SLIM $param $top"
    else
      options="chparam -set SINKS $((6+2*param)) $top"
    fi
    # mine and kd are internal, including unreachable routes and idle
    # gate inputs. Compare the state and ports instead of these temporaries.
    prepare="$options; prep -flatten -top $top; memory; opt; rename -hide w:*mine w:kd*"
    "$Y" -Q -p "
      read_verilog -sv -nosynthesis src/fabric_tap.v $D/$top.orig.v
      $prepare; rename $top gold; design -stash gold
      read_verilog -sv -nosynthesis src/fabric_tap.v src/$top.v
      $prepare; rename $top gate; design -stash gate
      design -copy-from gold gold; design -copy-from gate gate
      equiv_make gold gate equiv; hierarchy -top equiv; opt_clean
      equiv_simple -seq 2; equiv_induct -seq 3; equiv_status -assert
    "
  done
done

# Extract both switch equations with unconstrained input wires and selectors.
for version in gold gate; do
  if test "$version" = gold; then
    git show "$rev:src/mesh.v" > "$D/mesh.v"
  else
    cp src/mesh.v "$D/mesh.v"
  fi
  {
    echo "module $version(input [24:0] in, input [4:0] v, output x);"
    sed -n '/wire \[24:0\] in = {arrive, locals, 1.b0};/,/wire mux =/p' "$D/mesh.v" | tail -n +2
    echo 'assign x = mux; endmodule'
  } > "$D/$version.v"
done
"$Y" -Q -p "
  read_verilog -sv -noautowire $D/gold.v $D/gate.v
  proc; opt; miter -equiv -flatten gold gate check
  prep -top check; sat -verify -prove trigger 0
"

"$Y" -Q -p '
  read_verilog -formal -sv experiments/switch_grid/dma_placement/accounting.sv
  prep -top accounting; chformal -lower
  sat -set-assumes -verify -prove-asserts
'
