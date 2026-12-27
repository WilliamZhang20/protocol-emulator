// Inserted only into a temporary RTL copy for the instrumented replay.
integer fd, cycle=0;
string file_name;
initial begin
  if (!$value$plusargs("traffic=%s",file_name)) $fatal;
  fd=$fopen(file_name,"w");
  if (fd==0) $fatal;
end
always @(posedge clk) begin
  cycle<=cycle+1;
  if (enabled && (|(available & take) || |offer || page_valid || |page_grant ||
      |(rx_valid & ~rx_ready) || |memory.island[0].bank.ready || |memory.island[1].bank.ready))
    $fdisplay(fd,"%0d %h %h %h %h %h %h %h",cycle,available & take,offer & accept,
      page_grant,rx_valid & ~rx_ready,bindings,memory.island[0].bank.ready,memory.island[1].bank.ready);
end
final $fclose(fd);
