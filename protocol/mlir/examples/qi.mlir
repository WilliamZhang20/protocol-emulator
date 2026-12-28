protocol.process "tx" {
  protocol.phase "frame" {
    protocol.biphase "body" to "line" half 250000 ns preamble 14 parity 1 checksum "xor8"
  }
}
