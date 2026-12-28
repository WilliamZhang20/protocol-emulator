protocol.process "receive" {
  protocol.phase "octet" attributes {then = "octet"} {
    %clock = protocol.edge "clock" to 1
    %bit = protocol.sample "line" on %clock
    %byte = protocol.collect %bit : i8
    protocol.send %byte to "octets" : i8
    protocol.write %byte to "raw" : i8
    protocol.commit %clock
  }
}
protocol.process "check" {
  protocol.state "sum" init 0 : i8
  protocol.phase "payload" attributes {then = "trailer"} {
    %byte, %ready = protocol.receive "octets" : i8
    %zero = arith.constant 0 : i8
    %r = protocol.crc %zero, %byte poly 7 : i8, i8 -> i8
    protocol.update "sum" = %r : i8
    protocol.commit %ready
  }
  protocol.phase "trailer" {
    %byte, %ready = protocol.receive "octets" : i8
    %r = protocol.read "sum" : i8
    %ok = arith.cmpi eq, %r, %byte : i8
    protocol.drive "valid" = %ok
    protocol.branch %ok to "payload" else "recover"
  }
  protocol.phase "recover" attributes {then = "payload", timeout_ns = 10000 : i64, expired = "payload"} {
    %sync = protocol.edge "sync" to 1
    protocol.wait %sync
  }
}
