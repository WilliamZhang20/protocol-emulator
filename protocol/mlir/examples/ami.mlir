// Bipolar AMI after line slicing. Idle symbols preserve the expected polarity.
protocol.process "decode" {
  protocol.phase "positive" {
    %tick = protocol.edge "clock" to 1
    %p = protocol.sample "positive" on %tick
    %n = protocol.sample "negative" on %tick
    %mark = arith.xori %p, %n : i1
    %accept = arith.andi %p, %mark : i1
    protocol.drive "bit" = %accept
    protocol.branch %accept to "negative" else "positive"
  }
  protocol.phase "negative" {
    %tick = protocol.edge "clock" to 1
    %p = protocol.sample "positive" on %tick
    %n = protocol.sample "negative" on %tick
    %mark = arith.xori %p, %n : i1
    %accept = arith.andi %n, %mark : i1
    protocol.drive "bit" = %accept
    protocol.branch %accept to "positive" else "negative"
  }
}
