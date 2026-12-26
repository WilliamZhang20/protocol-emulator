"""Five SRAM attachments. Each star spans at most one physical grid hop."""
from uniform import HERE, LAYOUT, replace

# Endpoint ABI -> (physical adapter location, members in selector order)
GROUPS = {6:(6,(6,8)), 7:(12,(7,12,5)), 9:(9,(9,3,11)),
          10:(10,(10,4)), 13:(13,(13,))}
HUB = {c:h for h,(_,members) in GROUPS.items() for c in members}


def validate_layout():
    clients = [c for _, members in GROUPS.values() for c in members]
    if sorted(clients) != list(range(3,14)):
        raise ValueError('each Q must have one adapter')
    for h,(center, members) in GROUPS.items():
        if h != members[0] or center not in members or len(members) > 3:
            raise ValueError(f'invalid group {h}')
        y,x = divmod(LAYOUT.index(center),5)
        for c in members:
            row,col = divmod(LAYOUT.index(c),5)
            if abs(row-y)+abs(col-x) > 1:
                raise ValueError(f'nonlocal endpoint {h} to Q{c}')


def cluster(h, members):
    side = int(h >= 9)
    def bus(name):
        return '{'+','.join(f'{name}[{i}]' for i in reversed(members))+'}'
    return f"""
  stream_cluster #(.ID({h}), .COUNT({len(members)})) group_{h}(
    .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
    .cfg_strobe(cfg_strobe), .cfg_rn(cfg_rn), .cfg_addr(cfg_addr), .cfg_data(cfg_data),
    .param_we(param_we), .param_cell(param_cell), .param_addr(param_addr), .param_data(param_data),
    .dma_tx(dma_tx[{h}]), .dma_rx(dma_rx[{h}]),
    .tx_valid(take_tx[1][{h}] ? tx_lane[{side}][1][9] : tx_lane[{side}][0][9]),
    .tx_data(take_tx[1][{h}] ? tx_lane[{side}][1][8:0] : tx_lane[{side}][0][8:0]),
    .rx_ready(take_rx[1][{h}] ? secondary_ready :
               page_mode && extra[{h}] ? page_ack[1] : primary_ready),
    .take(tx_req[{h}]), .push(rx_req[{h}]),
    .rx_data({{rx_err[{h}],rx_eop[{h}],rx_byte[{h}]}}),
    .pop(rx_pop[{h}]), .full(rx_full[{h}]), .over(rx_over[{h}]),
    .held_full(held_full[{h}]), .hold_byte(rx_hold[{8*h}+:8]),
    .requests({bus('want')}), .busy({bus('serial_busy')}),
    .replies({bus('reply_word')}), .rx_busy(group_busy[{h}]),
    .grants({bus('grant')}), .accepts({bus('accept_byte')}), .send(send_word[{h}]));
"""


def wire_groups(mesh):
    validate_layout()
    code = """
  function integer endpoint_id(input integer n);
    case (n)
""" + ''.join(f'      {c}: endpoint_id={h};\n' for c,h in sorted(HUB.items())) + """
      default: endpoint_id=-1;
    endcase
  endfunction
  wire [14:0] dma_tx, dma_rx, grant, accept_byte, want, serial_busy, group_busy;
  wire [10:0] reply_word [0:14];
  wire [8:0] send_word [0:14];
"""
    mesh = mesh.replace('  // Both streams use',code+'  // Both streams use')
    mesh = mesh.replace('kind(ep)==SHIFTER &&', 'endpoint_id(ep)==ep &&')
    mesh = replace(mesh,'take_rx[0][rb] && local_out[rb][3]', 'take_rx[0][rb] && group_busy[rb]')
    start = mesh.index('        .is_tx(take_tx')
    end = mesh.index('        .crc_tail(tail_in)',start)
    mesh = mesh[:start]+'''        .is_tx(dma_tx[endpoint_id(c)]), .wn_tx_valid(grant[c]),
        .wn_tx(send_word[endpoint_id(c)]), .wn_rx_ready(accept_byte[c]),
        .tx_req(want[c]), .rx_req(reply_word[c][10]),
        .rx_byte(reply_word[c][7:0]), .rx_eop(reply_word[c][8]), .rx_err(reply_word[c][9]),
'''+mesh[end:]
    mesh = replace(mesh,'    end else begin: no_shifter', '''      assign serial_busy[c] = local_out[c][3];
    end else begin: no_shifter
      assign crc_absorb[c] = 0;
      assign crc_bit[c] = 0;
      assign crc_emit[c] = 0;
    end
    if (endpoint_id(c)==c) begin: attached
      assign dma_tx[c] = take_tx[0][c] || take_tx[1][c];
      assign dma_rx[c] = take_rx[0][c] || take_rx[1][c] || (page_mode && extra[c]);
      assign host_valid[c] = !dma_rx[c] && rx_req[c];
    end else begin: detached
      assign group_busy[c] = 0;''')
    for signal in ('crc_absorb','crc_bit','crc_emit'):
        mesh = ''.join(line for line in mesh.splitlines(True)
                       if not (f'assign {signal}[c]' in line and "1'b0" in line))
    instances = ''.join(cluster(h,members) for h,(_,members) in GROUPS.items())
    mesh = replace(mesh,'  // ----------------------------------------------------------------- cells',
                   instances+'\n  // ----------------------------------------------------------------- cells')
    return mesh+'\n'+(HERE/'stream_cluster.v').read_text()
