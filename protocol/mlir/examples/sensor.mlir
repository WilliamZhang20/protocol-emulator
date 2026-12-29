// Open-drain AM230x reply. Supply four raw humidity and temperature bytes.
protocol.process "sensor" {
  protocol.phase "request" {
    %body = protocol.payload "reading"
    %frame = protocol.append %body "sum8"
    protocol.pulse_reply %frame on "sda" qualify 750000 ns low 50000 ns zero 28000 ns one 70000 ns
  }
}
