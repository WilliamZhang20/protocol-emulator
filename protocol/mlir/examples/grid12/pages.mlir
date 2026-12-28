// Six rows, two refills. Each page retires a different completion tag.
module attributes {grid12.site = 4 : i64, grid12.params = array<i64: 8>} {
  "grid12.row"() {label="begin", op="DELAY", yes="a"} : () -> ()
  "grid12.row"() {label="a", op="WAIT", yes="b", idle} : () -> ()
  "grid12.row"() {label="b", op="DELAY", tag=1:i64, yes="c"} : () -> ()
  "grid12.row"() {label="c", op="WAIT", tag=1:i64, yes="d", idle} : () -> ()
  "grid12.row"() {label="d", op="DELAY", tag=2:i64, yes="done"} : () -> ()
  "grid12.row"() {label="done", op="WAIT", start=0:i64} : () -> ()
}
