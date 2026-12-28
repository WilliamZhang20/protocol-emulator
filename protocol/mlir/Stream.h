#pragma once
#include <cstdint>
#include <stdexcept>

namespace grid12 {
struct Channel {
  bool tx;
  unsigned size, base[2], descriptor[2];
};
struct Plan {
  Channel first, second{};
};

// Bus supplies address(uint16_t), put(uint8_t), get(). Each transfer advances
// the chip's host cursor. Caller supplies exactly one block per enabled port.
template<class Bus> class Stream {
  Bus &bus;
  Plan plan;
  bool running = false;
  unsigned next = 0;
  unsigned retired = 0;
  unsigned mask = 0;

  void arm(unsigned bank, const uint8_t *data) {
    for (auto c : {plan.first, plan.second}) {
      if (!c.size) continue;
      if (c.tx) {
        bus.address(c.base[bank]);
        for (unsigned i=0; i<c.size; ++i) bus.put(data[i]);
      }
      bus.address(c.descriptor[bank]);
      bus.put(c.base[bank]);
      bus.put(c.base[bank] >> 8);
      bus.put(c.size);
      bus.put(c.size >> 8);
      bus.put(1);
    }
  }
  unsigned status(unsigned bank) {
    bus.address(bank ? 0x2045 : 0x2001);
    return bus.get();
  }
public:
  Stream(Bus &bus, Plan plan) : bus(bus), plan(plan) {
    for (auto c : {plan.first, plan.second})
      if (c.size) mask |= c.tx ? 0x20 : 8;
  }
  // Image must already be loaded, with RUN clear.
  void start(const uint8_t *west, const uint8_t *east) {
    if (running || retired || ((mask & 32) && (!west || !east)))
      throw std::logic_error("invalid stream start");
    arm(0,west);
    arm(1,east);
    bus.address(0x2000);
    bus.put(1);
    running = true;
  }
  // Never touch SRAM until every channel on this bank has completed.
  // Pause the external clock when the host cannot meet the service deadline.
  bool recycle(uint8_t *received, const uint8_t *replacement) {
    if (retired || ((mask & 32) && !replacement))
      throw std::logic_error("invalid stream refill");
    return service(received,replacement,false);
  }
  // Retire the last two blocks in order. Stop external edges after the last.
  bool drain(uint8_t *received) { return service(received,nullptr,true); }
private:
  bool service(uint8_t *received, const uint8_t *replacement, bool final) {
    if (!running || ((mask & 8) && !received))
      throw std::logic_error("invalid stream service");
    if ((status(next) & mask) != mask) return false;
    if (!final && (status(next^1) & mask)) throw std::runtime_error("stream service overdue");
    for (auto c : {plan.first, plan.second}) {
      if (c.tx || !c.size) continue;
      bus.address(c.base[next]);
      for (unsigned i=0; i<c.size; ++i) received[i] = bus.get();
    }
    if (final) {
      if (++retired == 2) {
        bus.address(0x2000);
        bus.put(0);
        running = false;
      }
    } else {
      arm(next,replacement);
      if (status(next^1) & mask) throw std::runtime_error("stream service overdue");
    }
    next ^= 1;
    return true;
  }
};
} // namespace grid12
