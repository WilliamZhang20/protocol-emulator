# Workload contract draft v0

**Status: draft, not product-ratified.** This is the reviewable starting
contract for choosing a 3x5 spatial-fabric candidate. It does not claim that a
mapped image is a supported protocol implementation. The 3x6 architecture is
excluded. Hardware additions must remain protocol-agnostic; no I3C-specific
RTL is in scope.

## Workload classes

### Required standalone baseline

Each of these 30 named images must compile, map on the selected 3x5 fabric,
and pass its applicable top-level pin-level RTL and gate-level checks:

`crc_link_trace`, `ethernet_rx`, `ethernet_tx_coded`, `i2c_target`,
`i2c_target_rw`, `i2c_uart_tx`, `i3c_sdr_target`, `jtag`, `loopback`,
`memory_bandwidth`, `memory_bandwidth_bit2`, `memory_bandwidth_fast`,
`protocol_control`, `protocol_control_controller`,
`protocol_control_extended_actor`, `protocol_control_extended_actor_fast`,
`ps2`, `ps2_host`, `spi`, `spi_target`, `stored_bytes`, `swd`, `uart`,
`uart_pair_rx`, `uart_pair_tx`, `uart_trio`, `usb`, `usb_device`,
`usb_device_in`, `usb_device_rx`.

I3C is proposed as a workload for generic capabilities, but its product
requirement is not ratified. If required, minimum pin acceptance is full ENTDAA
identity capture (8/8 bytes), address assignment, open-drain ownership and
turnaround, and private read/write framing, then the same checks at gates. The
matching 4L/4T RTL image passes these four I3C cases at 625 kHz, but that mix
fails the existing named-workload screen for `spi`, `usb_device`, and
`usb_device_in`. A fresh compiler fit against the 3L/5T P10 contract fails
with four logic blocks required and three available. The earlier 5/8 ENTDAA
trace and subsequent NACK used an image with a resource map that did not match
the tested RTL, so that result is withdrawn. No matching 3L/5T I3C pin result
exists. See [`i3c_pin_result.md`](../experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/i3c_pin_result.md).
No I3C-specific RTL is permitted.

### Flexibility score, not product use cases

These four generated mixtures are reported separately as concurrency stress;
they are not customer requirements without product evidence:

- `combo_srx16_srx64_stx23`
- `combo_stx23_stx16_srx37`
- `combo_srx64_stx64_srx16`
- `combo_srx37_spi1h8_stx37`

### Held-out fuzz score

The 1,000 generated programs remain unweighted held-out compiler stress data.
They do not count as 1,000 protocols or as product requirements. Report mapping
coverage and resource-shortage classes separately from the 30 named images.
The full 1,030 corpus is the 30 named images plus these 1,000 generated cases;
the four concurrency mixes above are a separate 34-row regression-derived
screen and must not be added to that count.

## Acceptance and measurement rules

- Preserve the 3x5 spatial architecture and fixed die/core geometry. Report
  actual mapped stdcell and macro area; no product-approved area margin is
  currently specified.
- Evaluate all candidates on the same compiler version, workloads, RTL,
  PDK, floorplan, timing constraints, and physical-flow settings. A compiler
  mapping pass is not pin behavior; pin behavior is not physical signoff.
- Required protocol sequences must pass at top-level pins in RTL and gate-level
  simulation. Shared cocotb tests must use only top-level ports at gates.
- Freeze operating rates, duty cycles, stream lengths/concurrency, host service
  intervals, and data-loss tolerance before claiming a maximum supported rate.
  Existing 2.500, 3.125, 3.571, and 4.167 Mbaud points are observations only.
- Physical promotion requires the goal's zero-unresolved-violation gate on the
  exact final GDS: area, timing, routing/congestion, fanout/slew/capacitance,
  antenna, DRC, LVS, PDN/IR/EM, and applicable manufacturing/electrical checks.
  No disabled check or unexplained waiver counts as zero violations.
- Keep the Pareto record for required workload coverage, flexibility score,
  area, timing, congestion, routed locality, region utilization/regularity, and
  all physical exceptions. Reject any candidate failing a hard gate before
  trading flexibility against it.

## Evidence provenance

This draft is derived from compiler `PRODUCT_SCREEN_V0` input inventory
SHA-256 `6c2767d73f16125c504a69d3e57ca2f7046a8bb8d0c86118984530d7396adc04`
and result SHA-256
`9999e4bb7197d63b56875c5e5e5939fc7c66f172c4ef95c4eef623cc1e0f07a4`.
The source `product_screen_v0.json` reports 34 rows (30 standalone plus four
concurrent mixes). The separate `resource_failure_classification.json`
reports a 1,030-program corpus and 651 candidate-4 resource-capacity failures;
that corpus is 30 named standalone programs plus 1,000 generated cases.
Those historical results show candidate 4 maps 33/34 rows of the 30+4 screen;
its only resource failure needs six timers and seven merged timer/counter
resources versus five available. This is compiler-only evidence. The report
that all 30 named standalone images map is not currently reproducible for I3C:
the fresh matched 3L/5T compile fails its logic-resource count, while the
passing I3C simulation uses the 4L/4T map. Do not treat the 30-image set as
fully mapped on one exact candidate until the complete list is rebuilt against
the same current compiler and contract.

Open items before treating this as frozen are product approval of the named
required protocols, whether I3C must meet the full sequence above, and the
numeric rate/host-service/loss-tolerance contract. Until those inputs are
confirmed, retain this as the explicit engineering baseline proposal, not a
product claim.
