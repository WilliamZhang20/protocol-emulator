# Candidate-4-native 3x6 with RX FIFO — job 3008422

The LibreLane 3.1.0.dev3 flow completed with exit 0 after 2:49:30. This is a
completed physical measurement, not a clean signoff or tapeout-ready result.
Reports, final GDS, resolved configuration, flow logs, and source hashes are
archived beside this README.

## Physical result

| Metric | 3x5 + FIFO control | 3x6 + FIFO | Change |
|---|---:|---:|---:|
| Final stdcell area (µm²) | 543,366 | 604,651 | +11.3% |
| SRAM macro area (µm²) | 98,838.5 | 98,838.5 | same |
| GRT overflow | 28 | 40 | +12 |
| GRT wire length (µm) | 2,756,253 | 2,985,494 | +8.3% |
| GRT vias | 282,174 | 318,141 | +12.7% |
| Detailed route wire (µm) | 2,071,094 | 2,218,712 | +7.1% |
| Detailed route vias | 288,917 | 331,783 | +14.8% |
| Slow setup WNS | +1.477 ns | −1.605 ns | −3.082 ns |
| Slow setup violations | 0 | 43 | +43 |
| Fast hold slack / violations | +0.253 ns / 0 | +0.214 ns / 0 | — |
| Max fanout violations | 148 | 157 | +9 |
| Max slew / cap violations | 0 / 0 | 0 / 0 | same |
| Detailed route DRC | 0 | 0 | same |
| KLayout DRC / LVS | 0 / 0 | 0 / 0 | same |
| Residual antenna nets/pins | 2 / 2 | 3 / 3 | +1 |
| PDN findings / gate | 834 / disabled | 834 / disabled | unresolved |
| Magic overlap findings / gate | 22 / disabled | 22 / disabled | unresolved |
| Magic DRC | skipped | skipped | unresolved |

The 3x6 no-FIFO row also fails setup (−2.070 ns, 51 violations), fanout,
slew, antenna, PDN and overlap objectives. The FIFO helps that row's setup by
about 0.465 ns and reduces antenna findings from four to three, but leaves 43
setup violations and increases fanout by four. Relative to the matched 3x5
FIFO control, the 3x6+FIFO design adds area and routing pressure and loses
3.082 ns of slow-corner setup slack. The extra generic capacity does not fit
the current physical constraint set as implemented.

## Signoff state

Detailed routing ended at zero internal DRT violations and `Checker.TrDRC`
passed. KLayout DRC reports zero markers and Netgen LVS reports no differences.
The final antenna report still has three violations:

- `net708`: bank1 SRAM input bit 6 flop pin, Metal3 ratio 439.20 / 200.
- `net869`: bank1 SRAM input bit 20 flop pin, Metal3 ratio 292.85 / 200.
- `net4772`: `_54856_/A`, Metal3 ratio 54.03 / 200.

Slow-corner setup WNS is −1.6049 ns with 43 register-to-register violations.
Fast hold WNS is +0.2138 ns with zero violations. Max fanout count is 157 at
each corner; max slew and capacitance counts are zero. The power-grid checker
reports 834 findings while `ERROR_ON_PDN_VIOLATIONS=0`; Magic reports 22
illegal overlaps while `ERROR_ON_ILLEGAL_OVERLAPS=0`. `RUN_MAGIC_DRC=0`, so
there is no Magic DRC result for this GDS in the PNR flow. Standalone full-rule
Magic DRC job `3008919` is running against this GDS. ECO job `3008905` inserted
three diodes and completed a detailed reroute, but the continuation stopped at
a stale obstruction cleanup step. Continuation job `3008924` is queued from
that saved DRT state, skipping only the cleanup step; it is a separate variant
and must pass timing and all other applicable checks before adoption.

## Product interpretation

Compiler capacity results (911/1,030 stress programs for the 3x6 ABI mix) do
not establish a product benefit. The mapped screen is not product weighted,
and this physical 3x6 implementation fails timing with more congestion than
3x5. The PPA evidence therefore does not justify adopting this resource count
without a placement/topology repair and a demonstrated required-workload gain.
The measured host RX phase sweep separately shows zero SRAM waits/conflicts,
so changing SRAM bandwidth remains unsupported by this workload.
