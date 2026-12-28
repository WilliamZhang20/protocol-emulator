#pragma once
#include <cstdint>
#include <stdexcept>
#include "Connections.h"

namespace grid12 {
// One writer serves all eight temporal sites. A completed page belongs to
// its PE, so the host can service another PE while the first is executing.
template<class Bus> class Program {
  Bus &bus;
  unsigned site;
public:
  enum { Enabled=1, Upper=2, Full=4, Parked=8, Automatic=16,
         Reading=32, Fault=64, Armed=128 };
  Program(Bus &bus, unsigned site) : bus(bus), site(site) {
    if (site >= 12 || layout[site] == 'L') throw std::invalid_argument("invalid program site");
  }
  uint8_t status() {
    bus.address(0x2060);
    return bus.get();
  }
  void select() {
    bus.address(0x2060);
    bus.put(site);
  }
  // Requires RUN. Explicit selection also recovers an interrupted transfer.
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
  // Records are staged before RUN, separate from live payload allocations.
  void stage(unsigned base, const uint8_t *records, unsigned count) {
    bounds(base,count);
    bus.address(base);
    for (unsigned i=0; i<8*count; ++i) bus.put(records[i]);
  }
  void play(unsigned base, unsigned count) {
    bounds(base,count);
    if (status() & (Automatic | Reading)) throw std::logic_error("page reader busy");
    select();
    bus.address(0x2066);
    bus.put(base/8);
    bus.put(base/8+count-1);
    if (status() & Fault) throw std::runtime_error("invalid page range");
  }
private:
  void bounds(unsigned base, unsigned count) {
    if (!count || count>128 || base%8 || base/1024 != (site%4)/2 ||
        (base%1024)+8*count > 1024)
      throw std::invalid_argument("invalid local page extent");
  }
};
}
