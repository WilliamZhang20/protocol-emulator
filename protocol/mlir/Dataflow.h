#pragma once
#include <map>
#include <stdexcept>

namespace {
using Names = std::set<std::string>;
using Words = std::map<std::string, uint64_t>;
using Pins = std::map<std::string, int>;
void require(bool ok, const std::string &message) {
  if (!ok)
    throw std::runtime_error(message);
}

bool dataflow(PhaseOp phase) {
  return isa<BranchOp, CommitOp>(phase.getBody().front().back());
}

unsigned width(Type type) {
  auto i = dyn_cast<IntegerType>(type);
  require(i && i.isSignless() && i.getWidth() <= 64,
          "expected signless i1..i64");
  return i.getWidth();
}
uint64_t mask(unsigned n) { return n ? ~uint64_t(0) >> (64 - n) : 0; }

LogicalResult checkFlow(PhaseOp phase, const Names &labels) {
  auto &body = phase.getBody().front();
  auto &source = body.front();
  if (!isa<EdgeOp, PeriodicOp, ChangeOp, ReceiveOp>(source))
    return source.emitError("expected a phase event first");
  if (auto e = dyn_cast<EdgeOp>(source); e && e.getLevel() > 1)
    return source.emitError("expected binary edge level");
  if (auto p = dyn_cast<PeriodicOp>(source);
      p && p.getPeriodNsAttr().getInt() <= 0)
    return source.emitError("expected positive period");
  auto process = phase->getParentOfType<ProcessOp>();
  std::map<std::string, Type> states;
  for (auto s : process.getBody().front().getOps<StateOp>())
    states[s.getKey().str()] = s.getElement();
  Names changed, driven, sent;
  unsigned collected = 0;
  for (auto &op : body) {
    if (!op.getDiscardableAttrs().empty())
      return op.emitError("unexpected action attribute");
    for (auto attr : op.getAttrs())
      if (auto text = dyn_cast<StringAttr>(attr.getValue());
          text && text.getValue().empty())
        return op.emitError("empty name");
    for (auto v : op.getOperands())
      if (!v.getDefiningOp() || v.getDefiningOp()->getBlock() != &body)
        return op.emitError(
            "SSA values cannot cross phases, use explicit state");
    for (auto v : op.getResults())
      if (!isa<EventType>(v.getType()))
        width(v.getType());
    if (&op == &source)
      continue;
    if (isa<CommitOp, BranchOp>(op)) {
      if (&op != &body.back())
        return op.emitError("control transfer must end a phase");
      if (auto branch = dyn_cast<BranchOp>(op)) {
        if (phase->hasAttr("then") || !labels.count(branch.getYes().str()) ||
            !labels.count(branch.getNo().str()))
          return op.emitError(
              "branch requires two defined targets and no implicit then");
      }
    } else if (auto read = dyn_cast<ReadOp>(op)) {
      if (states[read.getKey().str()] != read.getValue().getType())
        return op.emitError("unknown state or incorrect read width");
    } else if (auto update = dyn_cast<UpdateOp>(op)) {
      auto key = update.getKey().str();
      if (states[key] != update.getValue().getType() ||
          !changed.insert(key).second)
        return op.emitError("invalid or duplicate state update");
    } else if (auto d = dyn_cast<DriveOp>(op)) {
      if (!driven.insert(d.getPin().str()).second)
        return op.emitError("duplicate drive");
    } else if (auto s = dyn_cast<SendOp>(op)) {
      if (!sent.insert(s.getChannel().str()).second)
        return op.emitError("duplicate send");
    } else if (auto c = dyn_cast<CollectOp>(op)) {
      if (isa<ReceiveOp>(source))
        return op.emitError("collection requires a wire event");
      auto w = width(c.getWord().getType());
      if (collected && collected != w)
        return op.emitError("unequal collection rates");
      collected = w;
    } else if (auto crc = dyn_cast<CrcOp>(op)) {
      if (crc.getSeed().getType() != crc.getValue().getType() ||
          !crc.getPolynomial() ||
          crc.getPolynomial() > mask(width(crc.getSeed().getType())))
        return op.emitError("CRC polynomial or result width mismatch");
    } else if (!isa<SampleOp, ElapsedOp, IntervalOp, WriteOp, WriteIfOp,
                    arith::ConstantOp, arith::AddIOp, arith::SubIOp,
                    arith::AndIOp, arith::OrIOp, arith::XOrIOp, arith::ShLIOp,
                    arith::ShRUIOp, arith::CmpIOp, arith::SelectOp,
                    arith::ExtUIOp, arith::TruncIOp>(op))
      return op.emitError("unsupported dataflow operation");
  }
  return success();
}

struct Effects {
  Words updates, sends;
  Pins drives;
  std::vector<std::pair<std::string, uint64_t>> writes;
  std::string next;
};

struct Accumulation {
  llvm::DenseMap<Value, uint64_t> partial;
  unsigned samples = 0;
  uint64_t previous = 0;
};

// Both the interpreter and truth-table selection use the same pure transition.
// All operands see the old state, including reads after an update.
bool evaluate(PhaseOp phase, const Words &state, const Pins &pins,
              uint64_t elapsed, uint64_t message, Accumulation &group,
              Effects &out) {
  llvm::DenseMap<Value, uint64_t> values;
  unsigned count = 1;
  for (auto &op : phase.getBody().front()) {
    auto get = [&](unsigned i) {
      return values.find(op.getOperand(i))->second;
    };
    auto put = [&](uint64_t x) {
      Value v = op.getResult(0);
      values[v] = x & mask(width(v.getType()));
    };
    if (isa<EdgeOp, PeriodicOp, ChangeOp, CommitOp>(op))
      continue;
    if (auto a = dyn_cast<SampleOp>(op))
      put(pins.at(a.getPin().str()));
    else if (isa<ReceiveOp>(op))
      put(message);
    else if (isa<ElapsedOp>(op))
      put(elapsed);
    else if (isa<IntervalOp>(op))
      put(elapsed - group.previous);
    else if (auto a = dyn_cast<ReadOp>(op))
      put(state.at(a.getKey().str()));
    else if (auto a = dyn_cast<UpdateOp>(op))
      out.updates[a.getKey().str()] = get(0);
    else if (auto a = dyn_cast<DriveOp>(op))
      out.drives[a.getPin().str()] = get(0);
    else if (auto a = dyn_cast<SendOp>(op))
      out.sends[a.getChannel().str()] = get(0);
    else if (auto a = dyn_cast<WriteIfOp>(op)) {
      if (get(1))
        out.writes.emplace_back(a.getBuffer().str(), get(0));
    } else if (auto a = dyn_cast<WriteOp>(op))
      out.writes.emplace_back(a.getBuffer().str(), get(0));
    else if (auto a = dyn_cast<BranchOp>(op))
      out.next = (get(0) ? a.getYes() : a.getNo()).str();
    else if (auto a = dyn_cast<CollectOp>(op)) {
      count = width(a.getWord().getType());
      auto &v = group.partial[a.getWord()];
      v = a.getLsbFirst() ? v | (get(0) << group.samples) : (v << 1) | get(0);
      put(v);
    } else if (auto a = dyn_cast<CrcOp>(op)) {
      auto r = get(0);
      unsigned n = width(a.getSeed().getType());
      for (unsigned i = width(a.getData().getType()); i > 0; --i) {
        bool bit = ((r >> (n - 1)) ^ (get(1) >> (i - 1))) & 1;
        r = (r << 1) ^ (bit ? a.getPolynomial() : 0);
      }
      put(r);
    } else if (auto c = dyn_cast<arith::ConstantOp>(op))
      put(cast<IntegerAttr>(c.getValue()).getValue().getZExtValue());
    else if (isa<arith::AndIOp>(op))
      put(get(0) & get(1));
    else if (isa<arith::OrIOp>(op))
      put(get(0) | get(1));
    else if (isa<arith::XOrIOp>(op))
      put(get(0) ^ get(1));
    else if (isa<arith::AddIOp>(op))
      put(get(0) + get(1));
    else if (isa<arith::SubIOp>(op))
      put(get(0) - get(1));
    else if (isa<arith::ExtUIOp, arith::TruncIOp>(op))
      put(get(0));
    else if (isa<arith::SelectOp>(op))
      put(get(0) ? get(1) : get(2));
    else if (isa<arith::ShLIOp, arith::ShRUIOp>(op)) {
      require(get(1) < width(op.getOperand(0).getType()), "out of range shift");
      put(isa<arith::ShLIOp>(op) ? get(0) << get(1) : get(0) >> get(1));
    } else if (auto c = dyn_cast<arith::CmpIOp>(op)) {
      auto n = width(c.getLhs().getType());
      put(arith::applyCmpPredicate(c.getPredicate(), APInt(n, get(0)),
                                   APInt(n, get(1))));
    } else
      throw std::runtime_error("missing evaluator for " +
                               op.getName().getStringRef().str());
  }
  if (auto next = phase->getAttrOfType<StringAttr>("then"))
    out.next = next.str();
  group.previous = elapsed;
  return ++group.samples == count;
}
} // namespace
