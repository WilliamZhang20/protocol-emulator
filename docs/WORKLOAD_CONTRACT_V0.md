# Workload contract v0

**Status: frozen engineering comparison floor; product operating envelope is
not ratified.** This contract governs candidate comparisons for the 3x5
spatial-fabric objective. It does not claim that a mapped image is a supported
protocol implementation. The 3x6 architecture is excluded. Hardware additions
must remain protocol-agnostic; no I3C-specific RTL is in scope.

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

I3C is included in the frozen comparison floor as a generic-fabric workload.
Minimum pin acceptance is full ENTDAA identity capture (8/8 bytes),
address assignment, open-drain ownership and turnaround, and private
read/write framing, then the same checks at gates. This is an SDR workload
floor, not complete I3C-standard coverage or a maximum rate claim. The static
4L/4T RTL image passes these four I3C cases at 625 kHz, but that mix
loses `spi`, `usb_device`, and `usb_device_in` to timer/counter capacity. The
first generic flex-PE prototype also failed the unrelated-address NACK, but
it used a stale `word_network.v` snapshot. The corrected build on the current
shared RTL passes all four I3C sequences at pins, and its exact mode-aware 3x5
regression passes all 30 named images, including I3C (job `3022126`). This is
RTL pin evidence, not gate-level or physical signoff. A
fresh matched compiler screen on the exact P10 3L/5T/4-shifter kind map maps
29/30 standalone programs and 3/4 concurrency stress designs; its only
standalone miss is I3C, which needs four logic blocks when P10 has three. The
only concurrency miss needs six timer/counter resources when P10 has five.
The 4L/4T alternative maps 27/30 standalone and 3/4 concurrency designs: it
maps I3C but loses those three timer-heavy programs. The generic FLEX PE3
candidate instead reuses PE3 as logic for the I3C image and retains the
3L/5T resource mix for other images. Its four-sequence pin result is recorded
in [`i3c_pin_result.md`](../experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/i3c_pin_result.md);
no gate-level I3C result exists. The earlier 5/8 ENTDAA trace and subsequent
NACK used an image whose resource map did not match the tested RTL, so that
result is withdrawn. The exact matched map census is archived in
[`matched_workload_screen_20261204.json`](../experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen_20261204.json).
The two 3x5 maps differ only at PE 3 (P10 timer versus 4L/4T logic). Their
per-workload mapping union covers all 30 named programs and 3/4 stress mixes.
This union is a compiler upper bound, not a single image that runs multiple
roles concurrently. Generic timer/logic mode at PE 3 is implemented and has
the RTL pin evidence above; area, timing, routing, and signoff cost remain
unmeasured.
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
resources versus five available. That run used compiler HEAD `33e9e96` with a
dirty worktree. The fresh matched screen on current compiler HEAD `f937eb0`
maps the exact P10 3L/5T/4-shifter map at 32/34 (29/30 named) and the 4L/4T
alternative at 30/34 (27/30 named). These are compiler placement/routing
screen results, not protocol pin, gate-level or physical signoff evidence.
The per-workload failures, exact P10 RTL hash, compiler input hashes and
reproduction scripts are archived in
[`matched_workload_screen_20261204.json`](../experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen_20261204.json).
Do not use the historical 33/34 figure as current compiler evidence.

Open product-level inputs are formal ratification of the named protocol set,
whether I3C must exceed the SDR floor above, and the numeric
rate/host-service/loss-tolerance contract. Keep these separate from the frozen
engineering comparison floor; do not claim product-level maxima until those
inputs are set.
