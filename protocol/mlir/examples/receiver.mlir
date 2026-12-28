protocol.process "rx" {
  protocol.phase "wait" attributes {then = "receive"} {
    %start = protocol.edge "data" to 0
    protocol.wait %start
  }
  protocol.phase "receive" attributes {then = "wait"} {
    %tick = protocol.periodic 1000 ns
    %bit = protocol.sample "data" on %tick
    %byte = protocol.collect %bit : i8
    protocol.write %byte to "samples" : i8
  }
}
