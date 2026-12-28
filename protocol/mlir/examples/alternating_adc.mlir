// Two byte-wide sensor channels alternate on the same external sample clock.
protocol.process "samples" {
  protocol.phase "left" attributes {then = "right"} {
    %rise = protocol.edge "sck" to 1
    %bit = protocol.sample "miso" on %rise
    %byte = protocol.collect %bit : i8
    protocol.write %byte to "samples" : i8
  }
  protocol.phase "right" attributes {then = "left"} {
    %rise = protocol.edge "sck" to 1
    %bit = protocol.sample "aux" on %rise
    %byte = protocol.collect %bit : i8
    protocol.write %byte to "samples" : i8
  }
}
