#pragma once
#include <numeric>

namespace {
// Enumerate the transition of a small synchronous region. Outputs and state
// share a register when their next values and initial conditions coincide.
LogicalResult synthesize(ProcessOp process, OpBuilder &b,
                         OperationState &actor) {
  auto &body = process.getBody().front();
  std::vector<PhaseOp> phases;
  std::map<Key, unsigned> pc;
  Names inputs, outputs;
  EdgeOp clock;
  for (auto q : body.getOps<PhaseOp>()) {
    auto &ops = q.getBody().front();
    auto e = dyn_cast<EdgeOp>(ops.front());
    if (!dataflow(q) || !e || q->hasAttr("timeout_ns") ||
        (clock &&
         (clock.getPin() != e.getPin() || clock.getLevel() != e.getLevel())))
      return q.emitError(
          "unsupported: LUT region requires one common external edge");
    clock = e;
    Names drives;
    for (auto &op : ops) {
      if (isa<WriteOp, WriteIfOp, SendOp, CollectOp, ElapsedOp, IntervalOp>(op))
        return op.emitError(
            "unsupported: buffered or timed operation in LUT region");
      if (auto sample = dyn_cast<SampleOp>(op))
        inputs.insert(sample.getPin().str());
      if (auto d = dyn_cast<DriveOp>(op))
        drives.insert(d.getPin().str());
    }
    if (!phases.empty() && drives != outputs)
      return q.emitError(
          "unsupported: every phase must drive the same outputs");
    outputs = drives;
    pc[q.getLabel().str()] = phases.size();
    phases.push_back(q);
  }
  if (outputs.empty() || outputs.size() > 2 || inputs.size() > 3)
    return process.emitError("unsupported: LUT region I/O bounds");
  unsigned pcBits = 0;
  while ((1u << pcBits) < phases.size())
    ++pcBits;
  // The local PC identifies the register layout. Pack the successor's live
  // values from the old snapshot and this transition's simultaneous updates.
  std::map<LocationKey, PhaseOp> locations;
  for (auto q : phases)
    locations[{"", q.getLabel().str()}] = q;
  auto live = Graph::liveIns(locations);
  for (auto &[loc, q] : locations)
    live.try_emplace(loc);
  std::map<Key, Words> offsets;
  unsigned bits = pcBits, initial = 0;
  for (auto q : phases) {
    auto label = q.getLabel().str();
    unsigned pos = pcBits;
    for (auto s : body.getOps<StateOp>()) {
      auto key = s.getKey().str();
      if (!live.at({"", label}).count(key))
        continue;
      if (pos + width(s.getElement()) > 8)
        return s.emitError("unsupported: more than eight live local bits");
      offsets[label][key] = pos;
      if (q == phases.front())
        initial |= s.getInitial() << pos;
      pos += width(s.getElement());
    }
    bits = std::max(bits, pos);
  }
  if (bits > 8)
    return process.emitError("unsupported: PC exceeds tile capacity");
  std::vector<Key> functions(bits + outputs.size());
  for (unsigned row = 0; row < (1u << (bits + inputs.size())); ++row) {
    unsigned id = row & mask(pcBits);
    PhaseOp q = phases[id < phases.size() ? id : 0];
    unsigned pos = bits;
    Words state;
    for (auto s : body.getOps<StateOp>()) {
      auto key = s.getKey().str();
      auto &layout = offsets[q.getLabel().str()];
      if (layout.count(key))
        state[key] = (row >> layout.at(key)) & mask(width(s.getElement()));
    }
    Pins pins;
    for (auto &pin : inputs)
      pins[pin] = (row >> pos++) & 1;
    Effects out;
    Accumulation acc;
    evaluate(q, state, pins, 0, 0, acc, out);
    if (out.next.empty())
      return q.emitError("unsupported: terminating LUT region");
    unsigned next = pc.at(out.next);
    pos = bits;
    for (auto &[key, value] : out.updates)
      state[key] = value;
    for (auto &[key, offset] : offsets[out.next])
      next |= state.at(key) << offset;
    for (auto &pin : outputs)
      next |= out.drives.at(pin) << pos++;
    for (unsigned i = 0; i < functions.size(); ++i)
      functions[i] += ((next >> i) & 1) ? '1' : '0';
  }
  SmallVector<Attribute> taps;
  std::vector<Key> distinct(functions.begin(), functions.begin() + bits);
  for (unsigned i = bits; i < functions.size(); ++i) {
    unsigned j = 0;
    while (j < distinct.size() &&
           (distinct[j] != functions[i] || (initial >> j & 1)))
      ++j;
    if (j == distinct.size())
      distinct.push_back(functions[i]);
    taps.push_back(b.getI64IntegerAttr(j));
  }
  if (distinct.size() > 8)
    return process.emitError(
        "unsupported: output registers exceed tile capacity");
  auto names = [&](const auto &items) {
    SmallVector<Attribute> attrs;
    for (auto &item : items)
      attrs.push_back(b.getStringAttr(item));
    return b.getArrayAttr(attrs);
  };
  actor.addAttribute("role", b.getStringAttr("logic"));
  actor.addAttribute("step_pin", clock.getPinAttr());
  actor.addAttribute("step_level", clock.getLevelAttr());
  actor.addAttribute("inputs", names(inputs));
  actor.addAttribute("outputs", names(outputs));
  actor.addAttribute("functions", names(distinct));
  actor.addAttribute("state_bits", b.getI64IntegerAttr(bits));
  actor.addAttribute("initial", b.getI64IntegerAttr(initial));
  actor.addAttribute("taps", b.getArrayAttr(taps));
  return success();
}
} // namespace
