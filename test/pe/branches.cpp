// Independent, cycle-by-cycle oracle for the generated PE's public ports.
#include "Vtemporal_pe.h"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <iostream>
#include <random>

enum Op { WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT, XFER };

static void tick(Vtemporal_pe &pe) {
    pe.clk = 1;
    pe.eval();
    pe.clk = 0;
    pe.eval();
}

static void configure(Vtemporal_pe &pe, int pc, unsigned word, unsigned length) {
    pe.policy = 0;
    pe.paging = pe.next_owner = pe.next_full = 0;
    pe.run = pe.rst_n = pe.cfg_rn = 0;
    pe.events = pe.late_din = pe.din = pe.sample = pe.parked = pe.tx_valid = pe.rx_ready = 0;
    pe.param_we = pe.param_data = pe.clear = pe.refill = pe.cfg_strobe = 0;
    pe.clk = 0;
    pe.eval();
    tick(pe);
    pe.cfg_rn = 1;
    // Row zero jumps to the row under test on the first running edge.
    unsigned __int128 code = static_cast<unsigned __int128>(word) << (20 * pc);
    if (pc) code |= (1u << 14) | (pc << 4);
    for (int i = 0; i <= 10; ++i) {
        pe.cfg_addr = i == 10 ? 48 : i;
        pe.cfg_data = pe.operand_data = i == 10 ? length : (code >> (8*i)) & 255;
        pe.cfg_strobe = 1;
        pe.eval();
        pe.cfg_strobe = 0;
        pe.eval();
    }
    tick(pe);
    pe.run = pe.rst_n = 1;
    if (pc) tick(pe);
}

static void exercise(Vtemporal_pe &pe, std::mt19937 &rng, int op, int pc,
                     int target, bool taken, int length) {
    std::array<int, 6> wires{0, 1, 2, 3, 4, 5};
    std::shuffle(wires.begin(), wires.end(), rng);
    int start = wires[0], step = wires[1], pred = wires[2];
    int other = (target + 1 + rng()%3) % 4;
    int tag = rng()%4;
    unsigned word = op << 17 | (start+2) << 14 | (step+2) << 11 | (pred+2) << 8 |
                    (taken ? target : other) << 6 | (taken ? other : target) << 4 | tag;
    pe.tx_data = rng();
    configure(pe, pc, word, length);
    int cycle = 0, received = 0;
    auto check = [&](bool ok) {
        if (ok) return;
        std::cerr << "op=" << op << " pc=" << pc << " target=" << target
                  << " taken=" << taken << " length=" << length << " cycle=" << cycle
                  << " got pc=" << +pe.pc_out << " pulse=" << +pe.pulse
                  << " active=" << +pe.active << " rx=" << +pe.rx_data << std::endl;
        std::exit(1);
    };
    auto edge = [&](bool launch, bool advance, bool predicate, bool active, bool done) {
        ++cycle;
        int noise = rng() & 63 & ~((1 << start) | (1 << step) | (1 << pred));
        pe.events = noise | launch << start | advance << step | predicate << pred;
        pe.eval();
        check(pe.tx_ready == (op == XFER && launch && !pe.parked));
        tick(pe);
        check(pe.pc_out == (done ? target : pc) && pe.pulse == (done ? 1 << tag : 0));
        check(pe.active == active && !pe.fault && pe.rx_valid == (done && op >= SHIFT));
        if (pe.rx_valid) check(pe.rx_data == received);
    };
    pe.parked = 1;
    edge(true, true, taken, false, false);
    pe.parked = 0;
    edge(false, true, taken, false, false);
    if (op == XFER) edge(true, false, taken, false, false);
    pe.tx_valid = 1;
    bool immediate = op == WAIT || (op == TIMEOUT && taken && length == 1);
    edge(true, false, immediate ? taken : op != TIMEOUT && !taken, !immediate, immediate);
    if (immediate) return;

    // Hold the opposite predicate until retirement. TIMEOUT watches it continuously.
    bool early = op != TIMEOUT && !taken;
    if (op == TIMEOUT && taken) {
        int elapsed = rng() % length;
        for (int i = 0; i < elapsed; ++i) edge(false, true, false, true, false);
        edge(false, false, true, false, true);
        return;
    }
    for (int i = 0; i < length; ++i) {
        bool last = i == length-1;
        pe.late_din = pe.din = 1;
        pe.sample = 0;
        for (int stall = rng()%4; stall > 0; --stall)
            edge(false, op == CLOCK, early, true, false);
        if (op == STREAK && i == 0) {
            pe.late_din = pe.din = 0;
            edge(false, true, early, true, false);
        }
        pe.late_din = pe.din = op >= SHIFT ? rng()%2 : op == STREAK;
        pe.sample = op == XFER;
        if (op >= SHIFT) {
            if (op == XFER) check(pe.serial == ((pe.tx_data >> (15-i)) & 1));
            received = received*2 + pe.din;
        }
        bool repeat = target == pc && (op == CLOCK || op == COUNT || op == STREAK);
        edge(false, true, last ? taken : early, !last || repeat, last);
    }
    if (op >= SHIFT) {
        pe.parked = 1;
        pe.rx_ready = 1;
        tick(pe);
        check(pe.pc_out == target && !pe.pulse && !pe.rx_valid && !pe.active);
    }
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    int role = std::atoi(argv[1]);
    std::mt19937 rng(std::strtoul(argv[2], nullptr, 0));
    Vtemporal_pe pe;
    int bins = 0;
    std::cout << "role=" << role << " seed=" << argv[2] << std::endl;
    for (int op = WAIT; op <= (role ? XFER : TIMEOUT); ++op)
        for (int pc = 0; pc < 4; ++pc)
            for (int target = 0; target < 4; ++target)
                for (bool taken : {false, true}) {
                    for (int n : {1, 16, int(1 + rng()%16)})
                        exercise(pe, rng, op, pc, target, taken, n);
                    ++bins;
                }
    std::cout << bins << " opcode/source/destination/outcome bins passed\n";
}
