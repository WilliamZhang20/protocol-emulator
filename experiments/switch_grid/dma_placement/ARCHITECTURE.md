# DMA architecture and grid locality at 6deefde

## Where the wires go

The [single-job GDS build](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/50381567537) finished with PE Spearman ρ = 0.7225 over 105 PE pairs. Mean switch displacement was 69 µm, maximum 111 µm. Spearman measures relative PE distances. It says nothing about which cells share that space.

The final routed DEF shows that the bottom FIFO anchors worked. Active address state and host-programmed descriptors remain distributed. Moving all four FIFO payloads out of the grid leaves 40 of 44 address registers and 18 of 20 arbitration registers inside.

| Named state | Registers | In grid | Output wire µm | In grid µm |
|---|---:|---:|---:|---:|
| Base and length descriptors | 88 | 39 | 24,875 | 13,092 |
| Active addresses and bank bits | 44 | 40 | 6,843 | 6,575 |
| Arbitration and returns | 20 | 18 | 2,532 | 2,048 |
| FIFO payloads | 64 | 0 | 6,188 | 0 |
| Remaining lengths | 44 | 20 | 1,336 | 535 |
| Reader and writer local control | 12 | 12 | 309 | 309 |
| Progress | 51 | 27 | 4,508 | 2,672 |
| Skid | 22 | 22 | 898 | 898 |
| Packet | 64 | 64 | 2,401 | 2,401 |

Run `python3 state_paths.py FINAL.def` here. The grid rectangle spans x 153–1571 and y 124–620 µm, including space between tiles. Counts use cell origins. Lengths follow named register outputs through buffers and delay cells up to their logic loads, counting each net once. They exclude vias, downstream logic and unnamed state. The usual 120-register placement metric covers only FIFO, remaining and local control. Synthesis aliases active addresses under `fabric.memory`.

## What changes throughput

Each of the two single-port 1024 × 8 SRAM banks arbitrates independently among the host, two readers and two writers. Each reader reserves space for both buffered and in-flight bytes. The existing return pipeline needs four credits to sustain one byte per clock with a continuously ready consumer. Reusing a slot on the same edge as a pop reduces that requirement to three.

| Reader | Slots per reader | Mapped area µm² | Single read | Two banks | Shared bank |
|---|---:|---:|---:|---:|---:|
| Countdown (current) | 2 | 33,205 | 515 | 515 | 516 |
| Exclusive end | 2 | 33,467 | 515 | 515 | 516 |
| Countdown with same-cycle reuse | 2 | 33,183 | 388 | 388 | 516 |
| Countdown | 3 | 34,961 | 346 | 346 | 516 |
| Exclusive end | 3 | 35,272 | 346 | 346 | 516 |
| Countdown with same-cycle reuse | 3 | 34,907 | 261 | 261 | 516 |
| Countdown | 4 | 36,656 | 261 | 261 | 516 |
| Exclusive end | 4 | 36,949 | 261 | 261 | 516 |

Cycles include startup for 256 bytes per stream. Writes took 258, 258 and 514 cycles respectively in every variant. Area is an isolated Yosys IHP typical-corner estimate for mesh_soc with mesh and SRAM wrappers black-boxed. The mesh stub always accepts data in this benchmark. Serial line rates and host traffic can hide the entire benefit.

All eight variants passed the six cycle checks, a stalled two-reader simulation checking every byte and end tag across address 1024 (including an exclusive end at 2048), and the flattened full-chip Yosys structural check. Run from the repository root with the IHP typical Liberty file.

```sh
D=experiments/switch_grid/dma_placement
python3 "$D/readers.py" --structural "$LIBERTY"
```

Keep the countdown. For a workload that demonstrably stalls on reads, evaluate three slots with same-cycle reuse against four slots with registered credit accounting. Three slots with reuse add about 5.1% to isolated area versus 10.4% for four. The second reader feeds back shifter readiness from `mesh.v` through pop and request to bank arbitration. The structural check detected no loop. Timing on that path still needs physical verification. For two independent transfers, placing their buffers in different banks is the first scheduling choice.

## Architecture direction

[Lake's address generator](https://github.com/StanfordAHA/lake/blob/master/lake/modules/addr_gen.py), [register FIFO](https://github.com/StanfordAHA/lake/blob/master/lake/modules/reg_fifo.py) and [read/write arbiter](https://github.com/StanfordAHA/lake/blob/master/lake/modules/rw_arbiter.py) provide useful component boundaries. The current design already separates those responsibilities in stream_reader, stream_writer and stream_bank. Keep unit stride, explicit response ownership and independent per-bank grants. No workload in this study requires a multidimensional address generator.

The next RTL experiment should move the four base/length register pairs and their byte readback mux from host_interface next to their respective stream controllers. Send the decoded register index, byte data and write strobe across the boundary, and return one selected byte. Preserve the existing host register map, read latency, start sampling and ability to program the next descriptor while busy. Keep active address and countdown state separate from the writable descriptor. Avoid adding a second shadow copy. Check synthesized names and connectivity since flattening can erase a module boundary. Measure the new control bus and readback mux together with the descriptor outputs to catch any transfer of wire cost.

This targets the largest measured group of outgoing wires. A reduction is a hypothesis. Packet buffering and edge I/O also occupy the grid and need separate accounting.

## Placement screen

All placement cases use the current two-slot RTL and the same PE and switch guidance. The reader experiments above were independent. Run `python3 controllers.py /path/to/src/config_current.json` on the merged 6deefde LibreLane config in a sandbox. Replay from the same AddRoutingObstructions state through Project.MeshRegions to OpenROAD.GlobalRouting with LibreLane 3.1.0.dev3. Temporary sequential anchors release after global placement. From this directory, score each tag with the relevant LEFs.

```sh
python3 score.py "$RUN" 22 "$OUT" "$TECH_LEF" "$STD_LEF"
python3 interior.py "$RUN"/22-*/*.def "$TECH_LEF" "$STD_LEF" "$MACROS"/*/*.lef
python3 state_paths.py "$RUN"/22-*/*.def
```

Only use register counts from state_paths before detailed routing. Support counts use inferred ownership, excluding unknowns, repair cells and physical-only cells. Overflow is the final total reported by the first global routing step. These local results cannot predict a CI completion time.

| Config | PE ρ | Peak switch offset µm | Bottom /120 | In-grid descriptors /88 | In-grid addresses /44 | Support cells | Overflow | Wire m | NDR warnings | GRT time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current | 0.7194 | 111 | 64 | 39 | 40 | 4637 | 85 | 3.334 | 0 | 00:00:52 |
| pair | 0.6804 | 157 | 120 | 88 | 44 | 4964 | 172 | 3.425 | 1 | 00:02:01 |
| pairbanks | 0.6775 | 153 | 120 | 88 | 28 | 5084 | 149 | 3.445 | 0 | 00:01:02 |
| ports | 0.6775 | 153 | 120 | 88 | 28 | 5084 | 149 | 3.445 | 0 | 00:01:01 |
| banks | 0.6864 | 142 | 68 | 88 | 44 | 5642 | 123 | 3.398 | 1 | 00:01:48 |
| counters | 0.6578 | 177 | 113 | 88 | 44 | 5097 | 100 | 3.33 | 0 | 00:00:55 |
| channels | 0.7193 | 194 | 120 | 88 | 24 | 3635 | 102 | 3.385 | 0 | 00:00:59 |
| compact | 0.6974 | 193 | 120 | 88 | 26 | 4459 | 179 | 3.418 | 5 | 00:06:14 |
| central | 0.7022 | 180 | 120 | 88 | 28 | 4520 | 131 | 3.391 | 2 | 00:02:49 |

`pair` holds all named reader/writer registers in the original pair boxes. `banks` adds bank sequential anchors to the baseline. `pairbanks` combines both. Extra port aliases in `ports` produced identical metrics. `counters` targets FIFO, remaining and next_addr names. `channels` and `compact` give each reader and writer a separate box 220 or 130 µm wide respectively. `central` moves the pairs inward.

GRT time is the router's GRT-0303 measurement. NDR warnings count GRT-0273 events once per net, excluding the flow summary. OpenROAD disabled non-default rules on five clock nets in compact and repeated congestion removal. This explains a local slowdown from 52 to 374 seconds. The test stops before detailed routing, so the effect on end-to-end CI remains unknown.

Keep the baseline anchors. The channels variant reduced estimated in-grid support by 22% and maintained PE correlation, but displaced the worst switch by another 83 µm and raised overflow by 20%. All eight alternatives increased overflow and put every descriptor back inside the grid. Screen a descriptor-local implementation against the baseline using the same PE and switch guides before trying stronger placement constraints.

## Interface row and bank placement

The [Versal AI Engine interface row](https://docs.amd.com/r/en-US/am009-versal-ai-engine/AI-Engine-Array-Interface-Architecture) separates array traffic from the external interfaces and gives columns local connections. The [first TPU](https://cloud.google.com/blog/products/ai-machine-learning/an-in-depth-look-at-googles-first-tensor-processing-unit-tpu) illustrates reuse by local forwarding. The emulator has variable-rate, backpressured streams. A fixed systolic schedule cannot predict an external receive event or a stalled transmitter.

A smaller version of the interface row would use two DMA endpoints shared by the five columns. This is a proposed partition. The current design in `mesh_soc.v` still connects each stream client to both banks.

| Physical location | Candidate state | Contract to preserve |
|---|---|---|
| Host edge | Command decoder, packet queue and status | Four 12-bit entries, simultaneous push/pop, start and overflow semantics |
| Beside each DMA pair | Two 11-bit bases and two 11-bit lengths, address counters and byte queues | Decode byte writes locally, preserve byte reads and starts, including writes during an active stream |
| Above each flipped SRAM | Five-client round-robin arbiter, payload mux and return selection | Any client can cross address 1024. One grant per bank per clock. No backpressure on the two-cycle return |
| At the grid port | Existing primary reader register slice, local word selection | Preserve the primary path's two-entry slice and the secondary shifter's direct handshake |

The first comparison should relocate the descriptors with a shared write bus and local readback. Synthesis flattens module boundaries, so verify the register coordinates and routed wire lengths. A module rename alone cannot demonstrate locality. Moving packet storage requires checking the path from writer acceptance to the packet endpoint and error bit. A registered hop on this path can shift which packet the host sees on a simultaneous pop. Replicating the 16-bit word network in every switch would add selectors and backpressure wiring. Keep only the local endpoint selector in a connection block unless a mapping experiment demonstrates a need for more ports.

Recheck exactly the same workloads, cycle counts, arbitration proofs, setup, hold, routing time and support area in the [fixed physical window](COMPRESSION.md) before changing the default. A reduction in central area with an increase in vertical spread is a tradeoff.
