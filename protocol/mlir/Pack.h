#pragma once
// Per-tile truth tables use logical state bits first, then sampled input bits.
// Bind only variables that actually affect each result.
namespace {
struct LutPack {
  struct Row {
    std::string table;
    std::vector<int> support;
    int bank[4] = {-1, -1, -1, -1};
    std::string pin[4] = {"in1", "in2", "in3", "in0"};
  };
  std::vector<Row> rows;
  int stateBits;
  int positions[8] = {0, 1, 2, 3, 4, 5, 6, 7};
  int inputs[8] = {-2, -1, -1, -1, -1, -1, -1, -1};
  std::set<int> outputs;
  unsigned visits = 0;

  explicit LutPack(GridActor a) {
    stateBits = a->getAttrOfType<IntegerAttr>("state_bits").getInt();
    for (auto t : a->getAttrOfType<ArrayAttr>("taps"))
      outputs.insert(cast<IntegerAttr>(t).getInt());
    for (auto f : a->getAttrOfType<ArrayAttr>("functions")) {
      Row row;
      row.table = cast<StringAttr>(f).str();
      for (unsigned i = 0; (1u << i) < row.table.size(); ++i)
        for (unsigned k = 0; k < row.table.size(); ++k)
          if (row.table[k] != row.table[k ^ (1u << i)]) {
            row.support.push_back(i);
            break;
          }
      require(row.support.size() <= 4,
              "unsupported: next bit needs LUT decomposition");
      rows.push_back(std::move(row));
    }
    require(place(0, 0), "unsupported: no legal LUT feedback assignment");
  }

  bool place(unsigned i, int used) {
    if (i == rows.size())
      return bind(0, 0);
    for (int pos = 0; pos < (outputs.count(i) ? 4 : 8); ++pos) {
      if (used & (1 << pos))
        continue;
      positions[i] = pos;
      if (place(i + 1, used | (1 << pos)))
        return true;
    }
    return false;
  }

  bool bind(unsigned i, unsigned k) {
    if (i == rows.size())
      return true;
    require(++visits <= 500000, "LUT binding search budget exhausted");
    Row &row = rows[i];
    if (k == row.support.size())
      return bind(i + 1, 0);
    int var = row.support[k];
    // Positive values name input selectors, negative values encode -(Q+1).
    static const std::vector<int> selectors[] = {{6, 1, -5},
                                                 {2, 4, -4, -6},
                                                 {3, 5, -1, -2, -3, -6, -8},
                                                 {7, 0, -2, -5, -7}};
    for (int b = 0; b < 4; ++b) {
      if (row.bank[b] >= 0)
        continue;
      for (int s : selectors[b]) {
        int index = s < 0 ? -1 : (s < 6 ? (s + positions[i]) % 6 : s);
        if (var < stateBits) {
          if (s != -positions[var] - 1)
            continue;
        } else if (s < 0 ||
                   (inputs[index] != -1 && inputs[index] != var - stateBits))
          continue;
        int prev = index < 0 ? -1 : inputs[index];
        if (index >= 0)
          inputs[index] = var - stateBits;
        row.bank[b] = var;
        row.pin[b] =
            s < 0 ? "q" + std::to_string(-s - 1) : "in" + std::to_string(s);
        if (bind(i, k + 1))
          return true;
        row.bank[b] = -1;
        if (index >= 0)
          inputs[index] = prev;
      }
    }
    return false;
  }

  json::Array instructions(unsigned initial) const {
    json::Array result;
    for (int i = 0; i < 8; ++i)
      result.push_back(json::Object{{"truth", 0}});
    for (unsigned i = 0; i < rows.size(); ++i) {
      auto &row = rows[i];
      int truth = 0;
      for (int addr = 0; addr < 16; ++addr) {
        int index = 0;
        for (int b = 0; b < 4; ++b)
          if (row.bank[b] >= 0 && (addr & (1 << b)))
            index |= 1 << row.bank[b];
        if (row.table[index] == '1')
          truth |= 1 << addr;
      }
      json::Array pins;
      for (auto &pin : row.pin)
        pins.push_back(pin);
      result[positions[i]] = json::Object{{"truth", truth},
                                          {"pins", std::move(pins)},
                                          {"enable", "in0"},
                                          {"initial", int((initial >> i) & 1)}};
    }
    return result;
  }
};
} // namespace
