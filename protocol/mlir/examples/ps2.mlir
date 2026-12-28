protocol.process "keyboard" {
  protocol.phase "idle" {
    %edge = protocol.edge "clk" to 0
    %high = protocol.sample "data" on %edge
    protocol.branch %high to "idle" else "frame"
  }
  protocol.phase "frame" attributes {then = "idle", timeout_ns = 1500000 : i64, expired = "idle"} {
    %edge = protocol.edge "clk" to 0
    %bit = protocol.sample "data" on %edge
    %word = protocol.collect %bit lsb_first : i10
    %byte = arith.trunci %word : i10 to i8
    %protected = arith.trunci %word : i10 to i9
    %zero = arith.constant false
    %odd = protocol.crc %zero, %protected poly 1 : i1, i9 -> i1
    %msb = arith.constant 512 : i10
    %stop = arith.cmpi uge, %word, %msb : i10
    %ok = arith.andi %odd, %stop : i1
    protocol.drive "valid" = %ok
    protocol.write_if %byte to "codes" when %ok : i8
    protocol.commit %edge
  }
}
