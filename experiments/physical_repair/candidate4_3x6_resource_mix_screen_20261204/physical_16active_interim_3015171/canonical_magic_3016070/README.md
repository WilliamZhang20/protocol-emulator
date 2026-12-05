# Canonical Magic integration DRC, job 3016070

This is the canonical project Magic LEF/DEF integration check (`MAGIC_DRC_USE_GDS=0`) on the exact routed DEF from original 16-active PNR job `3015171` (CRC/word port at cell 7). It is **not** a Magic result for the later CRC11 relocation variant.

Result: two M3.f violations at `[82.440,80.540,96.860,80.740]` and `[1653.960,80.540,1686.140,80.740]` µm. KLayout DRC and LVS for the original PNR were zero/matching; its independent slow setup and antenna failures remain. The report, XML, Magic log, process statistics, and exact route-DEF SHA-256 are archived here.
