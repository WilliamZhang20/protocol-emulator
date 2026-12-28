#!/bin/sh
# Reuse the sibling compiler's CIRCT environment on hosts with an older glibc.
set -eu
exec "${CIRCT_RUNNER:-../protocol-emulator-compiler/tools/circt_container/run.sh}" build/protocol-opt "$@"
