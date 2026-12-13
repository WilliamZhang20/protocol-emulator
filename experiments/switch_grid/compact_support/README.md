# Switch-grid support logic experiments

The support logic optimizations are enabled by default and preserve the firmware format. The physical runs below also use the separate, opt-in `COMPACT_LOGIC` encoding, which requires LUT36 firmware conversion.

## RTL changes and isolated mapping

The three blocks were synthesized separately with Yosys 0.66 using IHP sg13cmos5l typical 1.20 V 25 C cells. The results exclude physical buffers and routing. Mapping the whole design can change how logic is shared.

| Block | Original µm² | Compact µm² | Reduction |
|---|---:|---:|---:|
| Three edge I/O units | 19,498 | 17,517 | 10.2% |
| Host plus configuration staging | 24,184 | 22,496 | 7.0% |
| Edge configuration block | 6,719 | 6,643 | 1.1% |

* **Edge I/O** selects one of four 16-bit banks, then one of 16 bits. The pad index is decoded once for both enable and value. In isolation the mapped 4:1 mux count fell from 237 to 135. The 48 mapped registers and synchronizer structure are unchanged.
* **RX readback** uses the same one-hot byte select for the read mux and the destructive read pulse. The invalid index at 0x3F still reads zero and pops nothing. This alone reduced the host pair from 24,184 to 23,924 µm².
* **Host payload reuse** removes 19 flops from the mapped host/store pair (248 to 229). A configuration write captures the pre-increment address and byte in the payload registers used for SRAM requests. Memory requests and configuration strobes are mutually exclusive. The busy handshake holds the payload during stalls and throughout staging, pulse and settling. The original store still generates strobe and latch reset. Its unused payload registers disappear in synthesis. Outside an active request the SRAM payload can change, and SRAM traffic can now toggle the configuration bus with closed latches. Dynamic power and physical timing need checking.
* **Address decode** shares a page comparison before the four low address bits. The latch count, data, reset and strobe protocol are unchanged. The reduction is small and depends on mapping.

## Reproduction

Run `./check.sh OUT_DIR IHP_TYP_LIB` here with Yosys on PATH or set YOSYS to a wrapper executable. The comparison reads the original RTL from git commit e6e9f42, which must be present locally. The script runs the selected mappings and proofs.

The host SAT check compares the two host/store pairs after reset and proves preservation of equality in one step with arbitrary inputs. The relation includes control state and the store phase, memory payload during requests and configuration payload throughout busy. The edge check uses Yosys equivalence on three units. The decode check observes each latch enable over bytes 960 through 1105 with all mask bits present and arbitrary 11-bit addresses. None of these proofs models analog effects or timing.

For black-box simulation use `make -C test SIM=verilator`. With `COMPACT_LOGIC=1`, point CHIP_COMPILED at the corresponding [converted images](../compact_logic/README.md).

## Whole-chip results

The matched LibreLane runs use the e6e9f42 packed logic PE and both DMA pairs. The comparison uses the committed shifter on both sides to isolate support logic changes. This excludes the pending late-sample shifter changes. The synthesis step reported 36,979 instances and 506,164 µm² before the support changes, then 36,625 and 502,708 µm² after. The net change was −354 instances and −3,456 µm² (0.68%). The project power stripe extension verified VPWR and VGND connectivity after the initial PDN warning.

The current workspace shifter with both compact options passed ten pin-level cocotb cases across dma2_rx, dma2_tx, uart (including host bit-banging and register checks), spi, spi_8mhz, spi_12mhz, i2c_target and i3c_sdr_target. The fast SPI image returned zeros with the committed shifter in both the base and compact support builds. These images require the pending late-sampling work for fast SPI. Do not extrapolate the physical results to that shifter without a fresh synthesis and route. No gate-level chip replay was performed here.

## Placement methodology

Follow [the packed LUT replay](../dma_placement/SWITCHES.md#reproduction-and-interpretation). In the sandbox apply groups.patch after restore.patch. Run groups.py on the config directory after refine.py, then balance.py after groups.py. Use e6e9f42 as the baseline and regenerate the synthesized checkpoint with the current support RTL. Run score.py at stage 22 and rsta.sh for the global route estimates. report.py takes the two sandbox roots named packed and support.

Base uses e6e9f42 and New uses the optimized support RTL. Both use the compact logic PE. All variants retain the original switch targets and symmetric FIFO guides. The ten reference has one freely seeded pin group. Other cases split it into edge I/O, host and configuration store, with separate upper bounds on the number of sequential anchors held through global placement. These are sampling limits, not hard fences. In edge/host/store order they are 0/0/0 for seed3, 40/0/0 for edge3, 0/40/0 for host3, 0/0/24 for store3, 32/20/8 for soft3 and 80/40/16 for mid3. decode3 holds all host/store sequential cells and hard3 holds all three groups. The final variants keep all groups held during global placement. guide changes the number of anchors per PE from ten to six or eight. even reallocates width according to the edge and host areas. swap puts the host first, then the store and edge I/O. The numeric suffix gives the number of guides per PE.

Counts below track the origins of 95 distinct flops driving named nets and 228 edge configuration latches in the top strip (y ≥ 620 µm). Combinational logic and unnamed flops can move outside it. DMA counts refer to the 124 named registers in the bottom strip. Mean and maximum switch offsets are measured from the four neighboring PE centroids. Overflow, wire length and slow setup / fast hold slacks are estimates at the first global route, before repair. No detailed route, extracted timing or GDS signoff was run.

## Decision after repair

[Initial placement and global routing table](placement.md) includes the earlier packed ten-guide control and 22 new runs. Compare the two packed netlists directly. Both reported routing capacity 613,567 in this replay. The prior CI checkpoint reported 603,749, so overflow comparisons to that checkpoint also include a capacity difference.

The best combination for the perimeter requirement was guide8. Keep the switch targets, symmetric DMA FIFO anchors and eight temporary anchors per PE. Place edge I/O in x 160–440 µm, host in 440–645 and the store in 645–700, all at y 620–707. Hold their sequential cells through global placement only. The edge group includes edge configuration latches. The store handles the staged write path. Configuration bits belonging to tiles and switches remain distributed.

| After global route repair | PE ρ | Mean / max offset µm | Named flops in strip | Edge latches in strip | DMA in bottom strip | Last overflow | Setup ns | Hold ns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| guide8 | 0.7303 | 84 / 135 | 95/95 | 228/228 | 64/124 | 87 | +0.5565 | +0.1895 |
| guide6 | 0.6396 | 83 / 149 | 95/95 | 228/228 | 65/124 | 41 | +1.4218 | +0.2409 |
| store3 | 0.7664 | 100 / 167 | 28/95 | 79/228 | 72/124 | 57 | +2.4137 | +0.1960 |

For this table continue from the initial route with OpenROAD.CheckAntennas through OpenROAD.ResizerTimingPostGRT. The first debug allocation expired during the final step of guide8 and store3. Both completed on restart from the saved Project.PostAntennaDesignRepair checkpoints. Score the last DEF and run STA against its ODB using the original stage 21 corner environment. The table uses the last global router overflow line of that repair step. All six independent corner checks for guide8 returned positive slack. OpenROAD also warned of incomplete setup repair, remaining congestion, relaxed clock routing rules and missing pin routes during estimation. The estimates are provisional. Keep this option experimental pending detailed routing and extracted signoff with the intended shifter.
