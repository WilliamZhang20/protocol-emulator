// Falling edges delimit the leader and each pulse-distance symbol.
protocol.process "infrared" {
  protocol.phase "idle" attributes {then = "leader"} {
    %start = protocol.edge "ir" to 0
    protocol.wait %start
  }
  protocol.phase "leader" attributes {timeout_ns = 15000000 : i64, expired = "idle"} {
    %edge = protocol.edge "ir" to 0
    %t = protocol.elapsed %edge
    %lo = arith.constant 12500000 : i64
    %hi = arith.constant 14500000 : i64
    %a = arith.cmpi uge, %t, %lo : i64
    %b = arith.cmpi ule, %t, %hi : i64
    %ok = arith.andi %a, %b : i1
    protocol.branch %ok to "bits" else "leader"
  }
  protocol.phase "bits" attributes {then = "idle", timeout_ns = 80000000 : i64, expired = "idle"} {
    %edge = protocol.edge "ir" to 0
    %duration = protocol.interval %edge
    %threshold = arith.constant 1687500 : i64
    %bit = arith.cmpi uge, %duration, %threshold : i64
    %word = protocol.collect %bit lsb_first : i32
    %shift = arith.constant 8 : i32
    %mask = arith.constant 16711935 : i32
    %other = arith.shrui %word, %shift : i32
    %diff = arith.xori %word, %other : i32
    %check = arith.andi %diff, %mask : i32
    %ok = arith.cmpi eq, %check, %mask : i32
    %data = arith.andi %word, %mask : i32
    protocol.write_if %data to "frames" when %ok : i32
    protocol.drive "valid" = %ok
    protocol.commit %edge
  }
}
