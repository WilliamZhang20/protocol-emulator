
## Final full-flow result (2026-12-04 00:56 local)

PNR job `3015171` terminated FAILED at the experimental full-GDS Magic gate
(`MAGIC_DRC_USE_GDS=1`): 116,189 markers. Exact-coordinate containment maps all
116,189 within the two hardened SRAM macro boxes (58,099 in bank 0 and 58,090
in bank 1; zero outside/crossing). This is not the project-canonical top-level
Magic check. KLayout DRC reports zero and Netgen LVS says `Circuits match
uniquely`. The Spice extraction overlap checker reports 22 findings. Independent
hard gates remain: slow setup WNS −1.208250 ns / TNS −13.843528 ns / 30 paths,
and post-repair antenna 2 nets / 2 pins. IR remains unqualified (`VSRC_LOC_FILES`
unset). A canonical Magic LEF/DEF integration run on this exact DEF is job
`3016070` and is still running. Exact GDS hash remains
`f4bdd6a3a8c7fcc6fd2a42f62047ea8d0ef02ced81a1d092139d2afeace3b4bc`.
