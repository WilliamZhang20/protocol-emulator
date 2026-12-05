# CRC11 synthesis-netlist gate-level attempts

Attempt 3016260 failed at runner setup because the script looked for the netlist in the RTL-only scratch tree instead of the physical PNR tree. No simulation compiled or ran; this is not GL design evidence. Corrected runner now separates RTL/compiled-image paths from the PNR synthesis-netlist path.
