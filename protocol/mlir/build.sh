#!/bin/sh
set -eu
: "${CIRCT_PREFIX:?Set CIRCT_PREFIX to the extracted CIRCT shared distribution}"
root=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
out=${1:-build/protocol-opt}
mkdir -p "$(dirname "$out")"
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT
for kind in dialect-decls dialect-defs typedef-decls typedef-defs op-decls op-defs; do
  "$CIRCT_PREFIX/bin/mlir-tblgen" -I "$CIRCT_PREFIX/include" -gen-"$kind" \
    "$root/Protocol.td" -o "$tmp/$kind.inc"
done
"${CXX:-c++}" -std=c++17 -O1 -fno-rtti -isystem "$tmp" -isystem "$CIRCT_PREFIX/include" \
  "$root/main.cpp" -L"$CIRCT_PREFIX/lib" -Wl,-rpath,"$CIRCT_PREFIX/lib" \
  -Wl,--allow-shlib-undefined -lMLIRArithDialect -lMLIRPass -lMLIRParser -lMLIRIR -lMLIRSupport -lLLVMSupport -o "$out"
