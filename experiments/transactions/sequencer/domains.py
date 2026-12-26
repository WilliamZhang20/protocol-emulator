"""Install the two local DMA domains and nearest-neighbor CRC switch ports."""
from uniform import HERE, replace


def local_crc(mesh):
    start = mesh.index('  // A transmitter may also send restart')
    end = mesh.index('  wire [31:0] unused_crc;', start)
    mesh = mesh[:start] + """  // Both engines use only their own switch's source bundle.
  sink_mux #(.SINKS(5)) cb_inputs(.sel({23'd0,cb_cfg[24:0]}), .narrow(1'b1),
    .source(cells_source[owner(CRC_SITE)]), .sinks(ci));
""" + mesh[end:]
    mesh = replace(mesh, '  // The main engine also taps the northbound channel from switch 11.\n', '')
    mesh = replace(mesh, '.MASK(PRESENT & ~HORIZ)',
                   ".MASK(PRESENT & (~HORIZ | (sg==6 ? (SIZE*8)'('h888) : '0)))")
    return replace(mesh, "forward=ss<3 ? {7'd0,east}", """forward=ss<3 ? (sg==6 ? {3'd0,north,east} : {7'd0,east})""")


def install_memory(src):
    (src/'stream_memory.v').write_text((HERE/'domain_memory.v').read_text())
    path = src/'mesh_soc.v'
    soc = path.read_text()
    start = soc.index('  // Host bank route,')
    end = soc.index('  // Memory ports:', start)
    soc = soc[:start] + soc[end:]
    start = soc.index('  stream_memory #')
    end = soc.index('    .wdata(', start)
    soc = soc[:start] + """  domain_memory memory(
    .clk(clk), .rst_n(rst_n), .host_we(host_we),
    .req({wr2_req, rd2_req, wr_req, rd_req, host_req}),
    .addr({wr2_addr, rd2_addr, wr_addr, rd_addr, host_addr}),
""" + soc[end:]
    path.write_text(replace(soc, 'Address bit 10 selects the bank. Changing banks disarms the\n'
                            '//            memory for one clock while its route is rewritten; the request\n'
                            '//            waits until the route matches.', 'Bit 9 selects the physical bank directly.'))


def local_streams(mesh):
    # Only one page gets a grant per cycle. Merge the two byte buses at
    # the sending side so two remote pages share one secondary crossing.
    a = mesh.index('    wire [9:0] reply [0:N-1];')
    b = mesh.index('    for (ep=0;',a)
    mesh = mesh[:a]+mesh[b:]
    a = mesh.index('      assign reply[ep]')
    b = mesh.index('  // Byte 329',a)
    mesh = mesh[:a]+"""    end
  end endgenerate

""" + mesh[b:]
    a = mesh.index('  reg [7:0] other;')
    b = mesh.index('  wire secondary_ready',a)
    mesh = mesh[:a]+"""  wire [1:0] page_ack;
  // A6/A7 serve the west. A9/A10/A13 serve the east.
  localparam [14:0] WEST_GROUP = 15'h00c0, EAST_GROUP = 15'h2600;
  wire [9:0] primary_bus [0:1];
  wire [7:0] secondary_bus [0:1];
  wire [9:0] tx_lane [0:1][0:1];
  wire [1:0] rx_pending [0:1], tx_take [0:1];
  wire [14:0] send_secondary = !page_mode ? take_rx[1] :
      page_ack[1] ? extra : take_rx[1];
  for (genvar side=0; side<2; side=side+1) begin: stream_domain
    localparam [14:0] MEMBERS = side==0 ? WEST_GROUP : EAST_GROUP;
    reg [9:0] packet;
    reg [7:0] raw;
    always @* begin
      packet = 0;
      raw = 0;
      for (integer e=0; e<15; e=e+1) begin
        if (MEMBERS[e] && take_rx[0][e])
          packet = packet | {rx_err[e],rx_eop[e],rx_byte[e]};
        if (MEMBERS[e] && send_secondary[e]) raw = raw | rx_byte[e];
      end
    end
    assign primary_bus[side] = packet;
    assign secondary_bus[side] = raw;
    for (genvar lane=0; lane<2; lane=lane+1) begin: dma_lane
      wire [9:0] payload = lane==0 ? {wn_tx_valid,wn_tx[8:0]} : {rd2_valid,rd2_data};
      // Isolate the bridge when the reader only serves its home domain.
      assign tx_lane[side][lane] = side==lane || |(take_tx[lane] & MEMBERS) ? payload : 0;
      assign rx_pending[side][lane] = |(take_rx[lane] & MEMBERS & rx_req);
      assign tx_take[side][lane] = |(take_tx[lane] & MEMBERS & tx_req);
    end
  end
  assign stream_rx[0] = primary_bus[0] | primary_bus[1];
  assign stream_rx[1] = {2'b0,secondary_bus[0] | secondary_bus[1]};
  assign stream_valid = rx_pending[0] | rx_pending[1];
  assign stream_ready = tx_take[0] | tx_take[1];
""" + mesh[b:]
    mesh = replace(mesh, '.bytes({other,stream_rx[1][7:0]})', '.bytes({2{stream_rx[1][7:0]}})')
    return mesh
