#pragma once
#include <cstdint>
#include <stdexcept>

namespace grid12 {
// Slots in the aligned format are absolute. Compact slots are bank-relative.
struct Playback {
  unsigned base, count, stride = 8, loopPages = 0, repeats = 0;
  unsigned first(unsigned site) const {
    const unsigned bank = (site % 4)/2;
    const unsigned offset = base%1024;
    if ((stride != 5 && stride != 8) || base/1024 != bank || !count ||
        count > (1024-offset)/stride || (1024-offset)%stride)
      throw std::invalid_argument("invalid local page extent");
    if (repeats > 255 || bool(loopPages) != bool(repeats) ||
        loopPages%2 || loopPages > count)
      throw std::invalid_argument("invalid page replay");
    return stride == 8 ? base/8 : (offset-4)/5;
  }
};

template<class Bus> class Program {
  Bus &bus;
  unsigned site;
  void write(unsigned reg, unsigned value) {
    bus.address(reg);
    bus.put(value);
  }
public:
  enum { Enabled=1, Upper=2, Full=4, Parked=8, Automatic=16,
         Reading=32, Fault=64, Armed=128 };
  Program(Bus &bus, unsigned site) : bus(bus), site(site) {
    if (site >= 12 || "LTLTSLTSSTLS"[site] == 'L') throw std::invalid_argument("invalid program site");
  }
  uint8_t status() {
    write(0x2069,site);
    bus.address(0x2060);
    return bus.get();
  }
  void select() { write(0x2060,site); }
  bool refill(const uint8_t *record) {
    if (status() & (Automatic | Reading)) return false;
    select();
    unsigned state = status();
    if (!(state & Enabled)) throw std::logic_error("paging disabled");
    if (state & Full) return false;
    bus.address(0x2061);
    for (unsigned i=0; i<5; ++i) bus.put(record[i]);
    if (status() & (Fault | Armed)) throw std::runtime_error("page not committed");
    return true;
  }
  void stage(Playback plan, const uint8_t *records) {
    plan.first(site);
    bus.address(plan.base);
    for (unsigned i=0; i<plan.stride*plan.count; ++i) bus.put(records[i]);
  }
  void stage(unsigned base, const uint8_t *records, unsigned count) {
    stage({base,count},records);
  }
  void play(Playback plan) {
    unsigned first = plan.first(site);
    if (status() & (Automatic | Reading)) throw std::runtime_error("page reader busy");
    select();
    write(0x2066,first);
    if (plan.repeats) {
      write(0x206b,first+plan.loopPages-1);
      write(0x2068,plan.repeats);
    }
    write(plan.stride == 8 ? 0x2067 : 0x206a,first+plan.count-1);
    if (status() & Fault) throw std::runtime_error("invalid page range");
  }
  void play(unsigned base, unsigned count) { play({base,count}); }
};
}
