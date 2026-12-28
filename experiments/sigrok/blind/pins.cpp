#include "Vtt_um_protocol_emulator.h"
#include <cstdio>
#include <cstdlib>

// Input runs specify clocks, reset, host data, shared inputs and capture enable.
// Output is run-length encoded resolved GPIO, with pull-ups on released pins.
int main() {
    Verilated::threadContextp()->threads(1);
    Vtt_um_protocol_emulator chip;
    chip.ena = 1;
    int n, reset, data, io, record, prev = -1, count = 0;
    while (scanf("%d%d%d%d%d", &n, &reset, &data, &io, &record) == 5) {
        chip.rst_n = reset;
        chip.ui_in = data;
        chip.uio_in = io;
        while (n-- > 0) {
            chip.clk = 0;
            chip.uio_in = (chip.uio_out & chip.uio_oe) | (~chip.uio_oe & io);
            chip.eval();
            chip.clk = 1;
            chip.eval();
            if (!record) continue;
            int pins = (chip.uio_out & chip.uio_oe) | (~chip.uio_oe & io);
            int sample = (pins & 1) | ((pins >> 4) & 14) | (chip.uio_oe << 4);
            if (record == 2) sample = chip.uo_out & 15;
            if (record == 3) sample = chip.uo_out;
            if (sample != prev && count) {
                printf("%d %d\n", count, prev);
                count = 0;
            }
            prev = sample;
            ++count;
        }
    }
    if (count) printf("%d %d\n", count, prev);
    chip.final();
}
