protocol.process "tx" {
  protocol.phase "send" {
    %fall = protocol.edge "sck" to 0
    protocol.serialize "out" to "mosi" count 8 on %fall
  }
}
