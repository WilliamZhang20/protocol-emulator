# Working workload contract proposal

This records the engineering boundary used for candidate comparisons. It does
not claim that unstated product rates, service guarantees, or area margins have
been approved.

## Required capability set for the current comparison

- Preserve every named standalone workload in
  [`matched_workload_screen_20261204.json`](../physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen_20261204.json),
  including I2C, I3C SDR, SPI, UART, USB, Ethernet, JTAG, PS/2, SWD, CRC, memory,
  and protocol-control workloads.
- For I3C, the current minimum behavioral evidence is the four top-level-pin
  sequences in `i3c_pin_result.md`: eight-byte ENTDAA identity, dynamic-address
  assignment, private write/read, repeated-START read, and NACK of an unrelated
  address, at the documented 625 kHz test rate. This is a minimum SDR workload,
  not a claim of complete I3C standard coverage.
- Hardware remains protocol-agnostic. Workload-specific behavior comes from
  compiler-programmed generic resources and routes; do not add I3C-specific
  RTL.
- Keep the 3×5 spatial architecture. The rejected 3×6 candidate is excluded
  from selection absent a new, separately justified proposal. Compare resource
  mix, cell adjacency, placement regions, locality, regularity, area, timing,
  congestion, and signoff together.

## Stress evidence, not required product workload

- The four synthetic concurrent designs in the matched screen are flexibility
  objectives and stress cases. Track which map and why each one fails; do not
  silently convert them into mandatory product concurrency.
- The 1,000 generated cases are a generated/fuzz stress corpus. Report its
  coverage and resource-failure classes separately from required named
  workloads. A generated pass count is not a product workload contract.

## Open numeric requirements

No evidence reviewed here establishes approved maximum/minimum rates, payload
and burst sizes, concurrency duration, host service latency, SRAM bandwidth or
drain guarantees, tolerated loss, or required area headroom. Record these as
open inputs. Do not claim a candidate meets a numeric requirement until that
value is supplied and the same workload is exercised through compiler, RTL,
and physical flows.

## Candidate acceptance invariant

A candidate is eligible for selection only if the required named set maps and
passes its specified pin behavior, the 3×5 physical implementation fits its
approved area/timing/routing limits, and every applicable DRC, LVS, antenna,
fanout, electrical, manufacturing, and signoff gate has zero unresolved
findings and no disabled check or exception. This document does not waive any
of those gates.
