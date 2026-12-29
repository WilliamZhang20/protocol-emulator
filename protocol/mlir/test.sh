#!/usr/bin/env bash
set -euo pipefail
tool=${PROTOCOL_OPT:-build/protocol-opt}
examples=$(dirname "$0")/examples
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT

reject() {
  local reason=$1
  shift
  if "$tool" "$@" >"$tmp/out" 2>"$tmp/error"; then
    echo "unexpected success: $*" >&2
    exit 1
  fi
  grep -Fq "$reason" "$tmp/error" || { cat "$tmp/error" >&2; exit 1; }
}

for file in "$examples"/*.mlir; do
  "$tool" "$file" >"$tmp/normalized"
  "$tool" "$tmp/normalized" >"$tmp/again"
  diff -u "$tmp/normalized" "$tmp/again"
done
rx="$examples/receiver.mlir"
spi="$examples/duplex.mlir"
"$tool" "$rx" --run "$examples/receiver.json" | jq -e '
  .trace == [{kind:"write", name:"samples", ns:8010, process:"rx", value:255}]
  and .blocked == {rx:"wait"}' >/dev/null
"$tool" "$spi" --analyze | jq -e '
  .states == 5 and any(.interference[]; . == [["rx","receive"],["tx","send"]])
  and .blocked_joins == []' >/dev/null
"$tool" "$rx" --grid12 50000000 | grep -q 'period = 50'
"$tool" "$rx" --grid12 1000000 | grep -q 'period = 1'
sed 's/1000 ns/1001 ns/' "$rx" >"$tmp/unaligned"
"$tool" "$tmp/unaligned" --analyze >/dev/null
reject timing: "$tmp/unaligned" --grid12 50000000
sed 's/i8/i7/g' "$rx" >"$tmp/width"
reject 'eight bits' "$tmp/width" --grid12 50000000
sed 's/then = "wait"/then = "missing"/' "$rx" >"$tmp/branch"
reject 'undefined phase' "$tmp/branch"
sed 's/collect %bit/collect %tick/' "$rx" >"$tmp/uses"
reject 'type' "$tmp/uses"
sed 's/write %byte/write %bit/' "$rx" >"$tmp/type"
reject 'type' "$tmp/type"
sed 's/to 0/to 2/' "$rx" >"$tmp/level"
reject 'level' "$tmp/level"
sed 's/\["tx", "rx"\]/["tx", "missing"]/' "$spi" >"$tmp/join"
reject 'invalid join' "$tmp/join"
reject 'distinct GPIOs' "$spi" --grid12 50000000 --emit spi '{"sck":0,"miso":1,"mosi":1,"done":3}' 1

edge="$examples/edge_rx.mlir"
"$tool" "$edge" --grid12 50000000 --emit raw '{"sck":0,"miso":1}' 1 |
  jq -e '.program.islands.west.rx_capture == 20 and .program.operation.actors == []' >/dev/null
"$tool" "$edge" --grid12 50000000 --emit checked \
  '{"sck":0,"miso":1,"crc_data":2,"crc_pending":3}' 1 --bank east --crc writer crc32c |
  jq -e '.program.islands.east.crc.phases[0].alternate and
    .interface.streams.received.port == "writer2"' >/dev/null
reject "matching DMA stream" "$edge" --grid12 50000000 --emit bad '{}' 1 --crc reader crc8
reject "unsupported CRC profile" "$edge" --grid12 50000000 --emit bad '{}' 1 --crc writer custom

cat >"$tmp/cycle" <<'EOF'
protocol.process "a" { protocol.phase "wait" { protocol.join ["b"] } }
protocol.process "b" { protocol.phase "wait" { protocol.join ["a"] } }
EOF
reject 'cyclic completion' "$tmp/cycle"
sed '2s/"wait"/"wait" attributes {timeout_ns = 12 : i64}/' "$tmp/cycle" >"$tmp/timed"
echo '{"initial":{},"peer":[],"buffers":{},"until_ns":12}' |
  "$tool" "$tmp/timed" --run - | jq -e '.blocked == {} and .trace[0].kind == "timeout"' >/dev/null

cat >"$tmp/deadline" <<'EOF'
protocol.process "rx" {
  protocol.phase "start" attributes {timeout_ns = 100 : i64} {
    %e = protocol.edge "pin" to 0
    protocol.wait %e
  }
}
EOF
jq -nc '[99,100,101] | map({initial:{pin:1},peer:[[.,{pin:0}]],buffers:{},until_ns:105})' |
  "$tool" "$tmp/deadline" --run - |
  jq -e '[.[].trace[0].kind] == ["done","done","timeout"]' >/dev/null
reject 'conditional stream exits' "$tmp/deadline" --grid12 50000000

# Mode 3 peer inverts each bit between launch and capture.
jq -nc '{initial:{sck:1,miso:0},buffers:{out:"5a"},until_ns:800,
  peer:[range(1;17) | [50*.,{sck:(1-.%2)}]],
  react:{mosi:{pin:"miso",delay_ns:25,invert:true}}}' >"$tmp/peer"
"$tool" "$spi" --run "$tmp/peer" | jq -e '
  .blocked == {} and [.trace[]|select(.kind=="write").value] == [165]
  and [.trace[]|select(.kind=="done").ns] == [750,800,800]' >/dev/null
jq '.react.mosi.delay_ns=0' "$tmp/peer" >"$tmp/bad"
reject 'causal' "$spi" --run "$tmp/bad"
jq '.until_ns=750' "$tmp/peer" | "$tool" "$spi" --run - |
  jq -e '.blocked == {rx:"receive",transaction:"join"}' >/dev/null
echo "PASS native MLIR round trips, rejection cases, timing, joins and reactive peer"

"$tool" "$examples/checked.mlir" --analyze | jq -e '
  [.liveness[]|select(.live_in!=[])|.phase] == ["trailer"]' >/dev/null
sed 's/receive "octets" : i8/receive "octets" : i7/;s/%zero, %byte poly 7 : i8, i8/%zero, %byte poly 7 : i8, i7/;s/%r, %byte : i8/%r, %r : i8/' "$examples/checked.mlir" >"$tmp/mismatch"
reject 'channel width mismatch' "$tmp/mismatch" --analyze

# CRC-8(0xa5) = 0x72. During recovery one byte queues and one stalls.
jq -nc '{initial:{clock:0,line:0,sync:0},buffers:{},until_ns:12000,
  peer:[("10100101011100111010010101110010"|split("")|to_entries[])|
  [10*.key+1,{clock:1,line:(.value|tonumber)}],[10*.key+5,{clock:0}]]}' |
  "$tool" "$examples/checked.mlir" --run - | jq -e '
  [.trace[]|select(.kind=="drive").value]==[0,1] and
  [.trace[]|select(.kind=="write").ns]==[71,151,231,10151]' >/dev/null

# Incorrect parity, bad stop, truncated frame, then 0x1c with odd parity.
jq -nc 'def frame($t;$bits): ($bits|split("")|to_entries[])|
  [$t+80000*.key,{clk:0,data:(.value|tonumber)}],[$t+80000*.key+40000,{clk:1}];
  {initial:{clk:1,data:1},buffers:{},until_ns:5100000,
   peer:[frame(1;"00011100011"),frame(1000001;"00011100000"),
         frame(2000001;"0001"),frame(4000001;"00011100001")]}' |
  "$tool" "$examples/ps2.mlir" --run - | jq -e '
  [.trace[]|select(.kind=="write").value]==[28] and
  [.trace[]|select(.kind=="drive").value]==[0,0,1] and
  ([.trace[]|select(.kind=="timeout")]|length)==1' >/dev/null

# NEC pulse-distance subset. Jitter, corrupt inverse address, partial frame,
# then address 0x12 and command 0x34 after timeout.
jq -nc 'def pulse($t): [$t,{ir:0}],[$t+500000,{ir:1}];
  def packet($t;$bits): pulse($t),pulse($t+13500000),
    (foreach ($bits|split("")|to_entries[]) as $b ($t+13500000;
       .+(if $b.value=="1" then 2250000 else 1125000 end)+($b.key%3-1)*50000;
       pulse(.)));
  {initial:{ir:1},buffers:{},until_ns:330000000,
   peer:[packet(1;"01001000001101110010110011010011"),
         packet(110000001;"0100"),
         packet(220000001;"01001000101101110010110011010011")]}' |
  "$tool" "$examples/nec.mlir" --run - | jq -e '
  [.trace[]|select(.kind=="write").value]==[3407890] and
  [.trace[]|select(.kind=="drive").value]==[0,1] and
  ([.trace[]|select(.kind=="timeout")]|length)==1' >/dev/null
echo "PASS channel stalls, CRC recovery, PS/2 parity and NEC pulse-distance framing"

"$tool" "$examples/alternate.mlir" --grid12 50000000 >"$tmp/packed"
grep -q 'state_bits = 5 : i64' "$tmp/packed"
sed '/protocol.update/p' "$examples/alternate.mlir" >"$tmp/double"
reject 'duplicate state update' "$tmp/double"
reject 'unsupported:' "$examples/nec.mlir" --grid12 50000000

# Two consumers waiting for one another with empty queues.
for name in a b; do
  other=a
  if [ "$name" = a ]; then other=b; fi
  cat >>"$tmp/channel-cycle" <<EOF2
protocol.process "$name" {
  protocol.phase "wait" attributes {then = "wait"} {
    %x, %ready = protocol.receive "$other" : i8
    protocol.send %x to "$name" : i8
    protocol.commit %ready
  }
}
EOF2
done
"$tool" "$tmp/channel-cycle" --analyze | jq -e '.blocked_joins==[{a:"wait",b:"wait"}]' >/dev/null
echo "PASS phase storage reuse, rejected updates and circular channel waits"

pins='{"sck":0,"miso":1,"mosi":2,"crc_fault":3}'
stream="$examples/spi_stream.mlir"
target=(--grid12 50000000 --ping-pong "$tmp/banks")
"$tool" "$stream" "${target[@]}" "$pins" 512
test "$(wc -c < "$tmp/banks.bin")" -eq 896
grep -q 'bases = array<i32: 512, 1536>' "$tmp/banks.mlir"
"$tool" "$examples/edge_tx.mlir" "${target[@]}" "$pins" 1024
"$tool" "$examples/edge_rx.mlir" "${target[@]}" "$pins" 1
reject 'must fit' "$stream" "${target[@]}" "$pins" 513
reject 'must fit' "$examples/edge_rx.mlir" "${target[@]}" "$pins" 1025
reject 'must fit' "$stream" "${target[@]}" "$pins" 0
reject 'independent edge' "$rx" "${target[@]}" "$pins" 4
reject 'independent edge' "$examples/duplex.mlir" "${target[@]}" "$pins" 4
reject 'distinct GPIOs' "$stream" "${target[@]}" '{"sck":0,"mosi":1,"miso":1}' 8
reject 'matching DMA' "$examples/edge_rx.mlir" "${target[@]}" "$pins" 8 --crc reader crc8
reject 'unsupported CRC' "$stream" "${target[@]}" "$pins" 8 --crc writer unknown
echo "PASS native bank allocation, capacity, pin and CRC diagnostics"
reject 'whole byte pairs' "$examples/alternating_adc.mlir" "${target[@]}" '{"sck":0,"miso":1,"aux":2}' 7
reject 'requires --ping-pong' "$examples/alternating_adc.mlir" --grid12 50000000 --emit pair '{"sck":0,"miso":1,"aux":2}' 8
cat "$examples/edge_tx.mlir" "$examples/alternating_adc.mlir" | sed 's/"aux"/"mosi"/' >"$tmp/alias.mlir"
reject 'ambiguous peer pin mosi' "$tmp/alias.mlir" "${target[@]}" "$pins" 8
echo "PASS temporal capture pairing and pin ownership"

pages="$examples/grid12/pages.mlir"
"$tool" "$pages" --pages "$tmp/host" | jq -e '.pages == 2 and .sram == false' >/dev/null
test "$(wc -c < "$tmp/host.pages")" -eq 16
sed 's/grid12.site/grid12.sram, grid12.payload_bytes=1008:i64, grid12.site/' "$pages" >"$tmp/fit.mlir"
"$tool" "$tmp/fit.mlir" --pages "$tmp/fit" "$tmp/banks.bin" | jq -e '.base == 1008' >/dev/null
sed 's/1008/1009/' "$tmp/fit.mlir" >"$tmp/overlap.mlir"
reject 'overlap payload' "$tmp/overlap.mlir" --pages "$tmp/bad"
sed 's/yes="b"/yes="done"/' "$pages" >"$tmp/far.mlir"
reject 'next page' "$tmp/far.mlir" --pages "$tmp/bad"
sed 's/, idle//g' "$pages" >"$tmp/unsafe.mlir"
reject 'stallable idle' "$tmp/unsafe.mlir" --pages "$tmp/bad"
sed 's/site = 4/site = 0/' "$pages" >"$tmp/logic.mlir"
reject 'logic site' "$tmp/logic.mlir" --pages "$tmp/bad"
sed 's/yes="c"/yes="missing"/' "$pages" >"$tmp/missing.mlir"
reject 'undefined row' "$tmp/missing.mlir" --pages "$tmp/bad"
echo "PASS page labels, boundaries, local allocation and overlap diagnostics"

"$tool" "$stream" "${target[@]}" "$pins" 496 --pages "$examples/grid12/prefetch.mlir" | jq -e '.base == 992' >/dev/null
reject 'overlap payload' "$stream" "${target[@]}" "$pins" 497 --pages "$examples/grid12/prefetch.mlir"
reject 'capture PE' "$examples/alternating_adc.mlir" "${target[@]}" '{"sck":0,"miso":1,"aux":2}' 8 --pages "$pages"
echo "PASS combined page and ping-pong allocation"

sensor="$examples/sensor.mlir"
dual="$examples/dual.mlir"
reject 'four bytes' "$sensor" --grid12 1000000 --emit sensor '{"sda":0}' 5
reject 'GPIO 0 and 1' "$dual" --grid12 50000000 --emit dual '{"a":1,"b":0}' 64
reject '50 MHz' "$dual" --grid12 1000000
sed 's/sum8/xor8/' "$sensor" >"$tmp/wrong.mlir"
reject 'sensor timing or checksum' "$tmp/wrong.mlir" --grid12 1000000
sed 's/%frame on/%body on/' "$sensor" >"$tmp/disconnected.mlir"
reject 'single-use' "$tmp/disconnected.mlir"
echo "PASS raw sender graph connectivity, checksums, pin and timing constraints"
