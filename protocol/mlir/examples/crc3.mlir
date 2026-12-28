// MSB-first polynomial x^3 + x + 1. Expose the running zero-residue flag.
protocol.process "residue" {
  protocol.state "crc" init 0 : i3
  protocol.phase "fold" attributes {then = "fold"} {
    %tick = protocol.edge "clock" to 1
    %b = protocol.sample "line" on %tick
    %r = protocol.read "crc" : i3
    %next = protocol.crc %r, %b poly 3 : i3, i1 -> i3
    %zero = arith.constant 0 : i3
    %ok = arith.cmpi eq, %next, %zero : i3
    protocol.update "crc" = %next : i3
    protocol.drive "valid" = %ok
    protocol.commit %tick
  }
}
