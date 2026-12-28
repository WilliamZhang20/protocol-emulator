// Two alternating stages share four bits. Invert each second input.
protocol.process "delay" {
  protocol.state "a" init 9 : i4
  protocol.state "b" init 0 : i4
  protocol.phase "a" attributes {then = "b"} {
    %tick = protocol.edge "clock" to 1
    %bit = protocol.sample "line" on %tick
    %history = protocol.read "a" : i4
    %top = arith.constant 8 : i4
    %out = arith.cmpi uge, %history, %top : i4
    protocol.drive "delayed" = %out
    %one = arith.constant 1 : i4
    %shift = arith.shli %history, %one : i4
    %input = arith.extui %bit : i1 to i4
    %new = arith.ori %shift, %input : i4
    protocol.update "b" = %new : i4
    protocol.commit %tick
  }
  protocol.phase "b" attributes {then = "a"} {
    %tick = protocol.edge "clock" to 1
    %bit = protocol.sample "line" on %tick
    %history = protocol.read "b" : i4
    %top = arith.constant 8 : i4
    %out = arith.cmpi uge, %history, %top : i4
    protocol.drive "delayed" = %out
    %one = arith.constant 1 : i4
    %shift = arith.shli %history, %one : i4
    %input = arith.extui %bit : i1 to i4
    %flip = arith.xori %input, %one : i4
    %new = arith.ori %shift, %flip : i4
    protocol.update "a" = %new : i4
    protocol.commit %tick
  }
}
