# What should cell 6 do?

Keep one serial integrity engine at the word port. Make it easier to reuse before restricting its modes. The active tile exposes a residue match, a serial bit and predicted tail. It does not expose the 32-bit result as a routable word. The word-port selection and match taps remain useful with CRC disabled. A second simultaneous independent CRC stream would need another state context.

## What runs

The six images with CRC entries in `pe_held` are the same in the 55-image cascade and 62-image regular switch builds. These sets overlap. This is a static inventory of load-time writes. A host can change parameters later.

| Images | Width | Polynomial | Link |
|---|---:|---|---|
| ethernet_rx, ethernet_tx_coded, crc_link_trace | 32 | 0x04c11db7 | Shifter |
| usb_device, usb_device_in | 16 | 0x8005 | Shifter |
| usb | 16 | 0x8005 | Fabric |

None selects additive mode in the load image. The formal suite independently covers additive checksums. A Python peer computing a checksum does not establish that synthesized hardware uses the PE.

## Design precedents

* [AMD Tri-Mode Ethernet MAC](https://docs.amd.com/r/en-US/pg051-tri-mode-eth-mac/FCS) computes a protocol-specific frame check over selected fields. Our linked shifter supplies wire-order events and consumes the predicted tail without a turnaround bubble. A checksum computed over DMA bytes alone would need a way to reproduce the exact framing and bit boundaries.
* [Raspberry Pi Pico SDK](https://pip-assets.raspberrypi.com/categories/609-microcontroller-boards/documents/RP-009085-KB-4-raspberry-pi-pico-c-sdk.pdf#page=143) describes a DMA sniffer with CRC, parity and sum modes. A passive tap makes sense for byte-aligned traffic. The existing width-one polynomial-one feedback can already accumulate parity with zero initialization.
* [STM32F72/F73 reference manual](https://www.st.com/resource/en/reference_manual/dm00305990-stm32f72xxx-and-stm32f73xxx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf#page=271) supports programmable polynomials at selected widths. That is a middle ground between unrestricted widths and a fixed protocol list.

## Synthesized alternatives

Run `python3 experiments/switch_grid/pe_area/crc_profiles.py TYPICAL.lib` from the repository with the native Yosys and the IHP 1.20 V, 25 °C library. Use a checkout containing baseline commit `6deefde`. Each row maps the same 36-source interior tile with its configuration and connection block. Restrictions accumulate through the fifth row. The final row ties off the integrity engine to estimate the rest of the tile. It cannot replace the functioning design.

| Variant | µm² | Reduction |
|---|---:|---:|
| Current | 25,934 | — |
| Decode mask and top from shape | 23,599 | 9.0% |
| Remove additive modes | 20,128 | 22.4% |
| Limit widths to 16 and 32 | 16,862 | 35.0% |
| Hardwire both polynomials | 13,671 | 47.3% |
| Disable the engine | 4,036 | 84.4% |

The decode variant is now active. Run `make crc-check` to compare it against the reference. The narrower variants deliberately remove functionality. Both this proof and all five tasks of `formal/crc_pe/crc_pe.sby` passed in a separate working directory. The current shape selects the update and the bypassed next width selects the registered output. Removing the two derived 32-bit registers preserves that distinction.

At the slow 1.08 V, 125 °C corner with an ideal 20 ns clock, zero I/O delays and no routed loads, register-to-register slack was +13.490 → +14.262 ns. Slack to the predicted tail was +14.058 → +15.453 ns. The first physical comparisons used the registered decode. The combined build uses the smaller decode and the PEak bank arbiter.

The smallest useful extension would expose parity and short CRCs in the compiler, then test a byte-selectable read of the existing state via the host. A read of a running engine needs coherent snapshot semantics. Measure the readback selector and long wire cost before adding it. Avoid a second 32-bit bus through the switch grid.
