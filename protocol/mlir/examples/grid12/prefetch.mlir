// One long delay gives the reader time to publish the next pair before the
// first branch. Subsequent pages intentionally outrun SRAM.
module attributes {grid12.site = 1 : i64, grid12.params = array<i64: 1000>, grid12.sram} {
  "grid12.row"() {label="init", op="DELAY", yes="a"} : () -> ()
  "grid12.row"() {label="a", op="WAIT", yes="b", idle} : () -> ()
  "grid12.row"() {label="b", op="WAIT", tag=1:i64, yes="c"} : () -> ()
  "grid12.row"() {label="c", op="WAIT", tag=1:i64, yes="d", idle} : () -> ()
  "grid12.row"() {label="d", op="WAIT", tag=2:i64, yes="e"} : () -> ()
  "grid12.row"() {label="e", op="WAIT", tag=2:i64, yes="f", idle} : () -> ()
  "grid12.row"() {label="f", op="WAIT", tag=3:i64, yes="g"} : () -> ()
  "grid12.row"() {label="g", op="WAIT", tag=3:i64, yes="h", idle} : () -> ()
  "grid12.row"() {label="h", op="WAIT", tag=3:i64, yes="done"} : () -> ()
  "grid12.row"() {label="done", op="WAIT", start=0:i64} : () -> ()
}
