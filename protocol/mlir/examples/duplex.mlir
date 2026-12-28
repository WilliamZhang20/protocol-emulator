protocol.process "tx" {
  protocol.phase "send" {
    %fall = protocol.edge "sck" to 0
    protocol.serialize "out" to "mosi" count 8 on %fall
  }
}
protocol.process "rx" {
  protocol.phase "receive" {
    %rise = protocol.edge "sck" to 1
    %bit = protocol.sample "miso" on %rise
    %byte = protocol.collect %bit : i8
    protocol.write %byte to "in" : i8
  }
}
protocol.process "transaction" {
  protocol.phase "join" {
    protocol.join ["tx", "rx"]
  }
}
