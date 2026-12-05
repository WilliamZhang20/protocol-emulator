# Exact-map CRC11 placement RTL pin regression, job 3016066

The generic 16-active 3x6 variant relocates the CRC/word-port function to cell 11. Cocotb aggregate test `chip_compiled_programs` ran against 30 freshly compiled workload images using contract `mesh_3x6_sh3tc7_io2_logic3_crc11_T2` under Verilator RTL simulation.

Result: `TESTS=1 PASS=1 FAIL=0 SKIP=0`, exit 0. This is RTL pin-level evidence; it is not gate-level or physical evidence. The run log is archived here.
