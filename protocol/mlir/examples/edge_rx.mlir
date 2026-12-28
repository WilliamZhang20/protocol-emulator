protocol.process "rx" {
  protocol.phase "receive" {
    %rise = protocol.edge "sck" to 1
    %bit = protocol.sample "miso" on %rise
    %byte = protocol.collect %bit : i8
    protocol.write %byte to "in" : i8
  }
}
