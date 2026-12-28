#pragma once
#include <algorithm>
#include <vector>
#include <map>
#include <set>
#include <stdexcept>

namespace grid12 {
inline constexpr char layout[] = "LTLTSLTSSTLS";
// Physical selectors are those of the switch return pool. Only the PE receives
// this compact encoding. Neither DMA nor CRC pays for another mux stage.
struct Connections {
  std::map<int,int> pins;
  unsigned code = 0;
  unsigned offset;
  bool logic;
  std::map<int,int> gpio;
  unsigned gpioCode = 0;

  const std::vector<int> &rowFor(unsigned k) const {
    static const std::vector<int> rows[] = {
#define EVENT(...) {__VA_ARGS__},
#define LOGIC EVENT
#define CLEAR EVENT
#define DATA EVENT
#define SAMPLE EVENT
#include "../../architecture/interconnect/pins.def"
#undef SAMPLE
#undef DATA
#undef CLEAR
#undef LOGIC
#undef EVENT
    };
    if (k >= (logic ? 8u : 9u)) throw std::invalid_argument("invalid input pin");
    return rows[(logic ? 9 : 0)+k];
  }

  unsigned pin(unsigned k, int source) const {
    const auto &row = rowFor(k);
    if (gpio.count(source)) return gpio.at(source);
    auto it = std::find(row.begin(), row.end(), pins.at(source));
    if (it == row.end()) throw std::invalid_argument("unreachable GRID12 pin");
    return it-row.begin();
  }

  Connections(int site, const std::set<int> &sources,
              const std::map<int,int> &sinks = {}) {
    if (site < 0 || site >= 12) throw std::invalid_argument("invalid GRID12 site");
    logic = layout[site] == 'L';
    offset = 64*site + (logic ? 0 : 10);
    pins = {{6,10}, {9,11}, {site<8 ? 12 : 16,12},
            {site<4 ? 13 : site<8 ? 16 : 17,13}};
    std::set<int> tracks;
    static const std::vector<int> banks[] = {
#define WEST_LOGIC(...) {__VA_ARGS__},
#define EAST_LOGIC WEST_LOGIC
#define WEST_TIME WEST_LOGIC
#define EAST_TIME WEST_LOGIC
#include "../../architecture/interconnect/services.def"
#undef EAST_TIME
#undef WEST_TIME
#undef EAST_LOGIC
#undef WEST_LOGIC
    };
    const auto *rows = banks + (logic ? 0 : 4) + (site%4 < 2 ? 0 : 2);
    bool used[2] = {};
    for (int s : sources) {
      if (s < 0 || s > 58) throw std::invalid_argument("invalid GRID12 source");
      if (s < 6) pins[s] = s;
      else if (s < 20) {
        if (!pins.count(s)) tracks.insert(s);
      } else if (s < 32 || (s >= 52 && s < 56)) {
        if (site != 0 && site != 1 && site != 4)
          throw std::invalid_argument("remote GPIO requires a mesh route");
        pins[s] = s < 32 ? s-4 : s-24;
        unsigned slot = gpio.size();
        if (slot >= 4) throw std::invalid_argument("GPIO pin capacity exceeded");
        gpioCode |= unsigned(pins[s]-16) << (4*slot);
        gpio[s] = 12+slot;
      } else {
        for (int k=0; k<2; ++k) {
          auto it = std::find(rows[k].begin(), rows[k].end(), s);
          if (it == rows[k].end() || used[k]) continue;
          used[k] = true;
          pins[s] = 14+k;
          code |= unsigned(it-rows[k].begin()) << (8+5*k);
          break;
        }
        if (!pins.count(s)) throw std::invalid_argument("unreachable local service");
      }
    }
    if (!match(tracks.begin(),tracks.end(),0,sinks))
      throw std::invalid_argument("connection block capacity exceeded");
  }
private:
  using It = std::set<int>::const_iterator;
  bool match(It it, It end, int used, const std::map<int,int> &sinks) {
    static constexpr int lanes[4][4] = {
      {7,8,10,11}, {7,10,11,8}, {13,14,15,18}, {14,17,18,19}};
    if (it == end) return true;
    for (int k=0; k<4; ++k) {
      if (used & (1<<k)) continue;
      bool legal = true;
      for (auto [pin, src] : sinks) {
        if (src != *it) continue;
        const auto &row = rowFor(pin);
        if (std::find(row.begin(),row.end(),6+k) == row.end()) legal = false;
      }
      if (!legal) continue;
      for (int j=0; j<4; ++j) {
        if (lanes[k][j] != *it) continue;
        auto next = it;
        if (match(++next,end,used | (1<<k),sinks)) {
          pins[*it] = 6+k;
          code |= unsigned(j) << (2*k);
          return true;
        }
      }
    }
    return false;
  }
};
} // namespace grid12
