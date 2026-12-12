"""Generate experimental RTL from the production core without editing it."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def core(compact=True, shared=False):
    text = (ROOT/'src/logic_pe.v').read_text()
    text = '`default_nettype none\n' + text[text.index('module logic_pe'):]
    before, rest = text.split('`ifdef COMPACT_LOGIC')
    packed, rest = rest.split('`else', 1)
    legacy, after = rest.split('`endif', 1)
    text = before + (packed if compact else legacy) + after
    if shared:
        text = text.replace('  genvar k;', '  wire [7:0] actor_next;\n  genvar k;')
        text = text.replace('if (!rst_n || !run)         q[k]', 'if (cfg[343]) q[k] <= actor_next[k];\n      else if (!rst_n || !run) q[k]')
        text = text.replace('reg  [1:0]  state;', 'wire [1:0] state = q[5:4];')
        text = text[:text.index('  always @(posedge clk)\n    if (!rst_n || !run || !cfg')] + """  assign actor_next[7:6] = 2'b0;
  assign actor_next[5:4] = !rst_n || !run ? 2'd0 :
                            hit0 ? rows[5:4] : hit1 ? rows[11:10] : state;
  wire [15:0] selects = state_outs[state];
  genvar j;
  generate for (j=0; j<4; j=j+1) begin: outputs
    assign actor_next[j] = rst_n && selects[4*j +: 4] < 4'd10 && pick[selects[4*j +: 4]];
  end endgenerate
  assign loc = q[3:0];
endmodule
`default_nettype wire
"""
    return text


if __name__ == '__main__':
    print(core())
