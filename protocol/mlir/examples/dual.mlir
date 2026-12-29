// Maple Bus packet including the header. The two pins exchange clock roles.
protocol.process "tx" {
  protocol.phase "packet" {
    %body = protocol.payload "packet"
    %frame = protocol.append %body "xor8"
    protocol.alternating %frame to "a" "b" half 240 ns
  }
}
