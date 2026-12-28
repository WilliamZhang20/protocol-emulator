protocol.process "decode" {
  protocol.state "last" init 0 : i1
  protocol.phase "symbol" attributes {then = "symbol"} {
    %clock = protocol.edge "clock" to 1
    %now = protocol.sample "line" on %clock
    %old = protocol.read "last" : i1
    %bit = arith.cmpi eq, %old, %now : i1
    protocol.update "last" = %now : i1
    protocol.drive "decoded" = %bit
    protocol.commit %clock
  }
}
