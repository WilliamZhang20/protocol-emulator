#pragma once
#include <map>
#include <stdexcept>

namespace {
using Key = std::string;
using Marking = std::map<Key, Key>;
using LocationKey = std::pair<Key, Key>;

Key target(PhaseOp q, StringRef branch = "then") {
  auto name = q->getAttrOfType<StringAttr>(branch);
  return name ? name.str() : "";
}

Operation *action(PhaseOp q) { return &q.getBody().front().back(); }

bool waiting(JoinOp join, const Marking &active) {
  for (auto item : join.getSources())
    if (active.count(cast<StringAttr>(item).str()))
      return true;
  return false;
}

std::vector<Key> exits(PhaseOp q) {
  if (auto b = dyn_cast<BranchOp>(action(q)))
    return {b.getYes().str(), b.getNo().str()};
  std::vector<Key> result{target(q)};
  if (q->hasAttr("invalid"))
    result.push_back(target(q, "invalid"));
  return result;
}

// The index references the normalized MLIR. It owns no instruction copies.
struct Graph {
  std::map<LocationKey, PhaseOp> phases;
  Marking entry;
  Names inputs, outputs, reads, writes;
  std::map<Key, Words> initial;
  std::map<Key, Type> channels;

  explicit Graph(ModuleOp module) {
    Names duplex;
    Marking drivers, writers, senders, receivers;
    auto own = [&](Marking &owners, StringRef port, const Key &name) {
      auto it = owners.emplace(port.str(), name);
      require(it.first->second == name, "multiple writers for " + port.str());
    };
    for (auto process : module.getOps<ProcessOp>()) {
      Key name = process.getLabel().str();
      for (auto s : process.getBody().front().getOps<StateOp>())
        initial[name][s.getKey().str()] = s.getInitial();
      for (auto q : process.getBody().front().getOps<PhaseOp>()) {
        entry.emplace(name, q.getLabel().str());
        phases[{name, q.getLabel().str()}] = q;
        if (dataflow(q)) {
          for (auto &op : q.getBody().front()) {
            if (isa<EdgeOp, ChangeOp, SampleOp>(op))
              inputs.insert(op.getAttrOfType<StringAttr>("pin").str());
            if (auto d = dyn_cast<DriveOp>(op)) {
              outputs.insert(d.getPin().str());
              own(drivers, d.getPin(), name);
            }
            if (isa<WriteOp, WriteIfOp>(op)) {
              auto buffer = op.getAttrOfType<StringAttr>("buffer");
              writes.insert(buffer.str());
              own(writers, buffer, name);
            }
            if (isa<SendOp, ReceiveOp>(op)) {
              auto key = op.getAttrOfType<StringAttr>("channel").str();
              bool send = isa<SendOp>(op);
              own(send ? senders : receivers, key, name);
              auto type =
                  send ? op.getOperand(0).getType() : op.getResult(0).getType();
              require(channels.emplace(key, type).first->second == type,
                      "channel width mismatch: " + key);
            }
          }
          continue;
        }
        auto *a = action(q);
        if (isa<AlternatingOp, PulseReplyOp>(a)) {
          auto check = a->getOperand(0).getDefiningOp<AppendOp>();
          reads.insert(check.getBody().getDefiningOp<PayloadOp>().getBuffer().str());
          auto output = [&](StringRef pin) {
            outputs.insert(pin.str());
            own(drivers, pin, name);
          };
          if (auto pair = dyn_cast<AlternatingOp>(a)) {
            output(pair.getFirst());
            output(pair.getSecond());
          } else {
            // The peer owns the request interval, the sensor owns the reply.
            auto pin = cast<PulseReplyOp>(a).getPin();
            inputs.insert(pin.str());
            own(drivers, pin, name);
            duplex.insert(pin.str());
          }
        } else if (auto c = dyn_cast<CaptureOp>(a)) {
          inputs.insert(c.getPin().str());
          writes.insert(c.getBuffer().str());
          own(writers, c.getBuffer(), name);
        } else if (auto pair = dyn_cast<PulsePairOp>(a)) {
          inputs.insert(pair.getZero().str());
          inputs.insert(pair.getOne().str());
        } else if (isa<SerializeOp, BiphaseOp>(a)) {
          auto pin = a->getAttrOfType<StringAttr>("pin");
          outputs.insert(pin.str());
          own(drivers, pin.getValue(), name);
          reads.insert(a->getAttrOfType<StringAttr>("buffer").str());
        }
        if (a->getNumOperands())
          if (auto edge = a->getOperand(0).getDefiningOp<EdgeOp>())
            inputs.insert(edge.getPin().str());
      }
    }
    for (auto &pin : outputs)
      require(!inputs.count(pin), "ambiguous peer pin " + pin);
    outputs.insert(duplex.begin(), duplex.end());
    for (auto &buffer : writes)
      require(!reads.count(buffer), "ambiguous buffer " + buffer);
    for (auto &[key, _] : channels)
      require(senders.count(key) && receivers.count(key) &&
                  senders.at(key) != receivers.at(key),
              "channel needs distinct producer and consumer: " + key);
    verifyPaths();
  }

  Names reachable(const Key &name, const Key &skip = "") const {
    Names seen;
    std::vector<Key> work{entry.at(name)};
    while (!work.empty()) {
      auto label = work.back();
      work.pop_back();
      if (!seen.insert(label).second || label.empty())
        continue;
      auto q = phases.at({name, label});
      if (!skip.empty() && !q->hasAttr("timeout_ns"))
        if (auto join = dyn_cast<JoinOp>(action(q));
            join && waiting(join, {{skip, ""}}))
          continue;
      for (auto dest : exits(q))
        work.push_back(dest);
      if (q->hasAttr("timeout_ns"))
        work.push_back(target(q, "expired"));
    }
    return seen;
  }

  void verifyPaths() const {
    std::map<Key, Names> deps;
    for (auto &[name, label] : entry) {
      auto live = reachable(name);
      for (auto &[key, q] : phases)
        if (key.first == name)
          require(live.count(key.second), "unreachable phase " + key.second);
      if (live.count(""))
        for (auto &[src, _] : entry)
          if (!reachable(name, src).count(""))
            deps[name].insert(src);
    }
    Names visiting, visited;
    std::function<void(const Key &)> visit = [&](const Key &name) {
      if (visited.count(name))
        return;
      require(visiting.insert(name).second,
              "cyclic completion dependency at " + name);
      for (auto &s : deps[name])
        visit(s);
      visiting.erase(name);
      visited.insert(name);
    };
    for (auto &[name, _] : entry)
      visit(name);
  }

  // Backward fixed point over local CFGs. A timeout bypasses all writes.
  static std::map<LocationKey, Names>
  liveIns(const std::map<LocationKey, PhaseOp> &phases) {
    std::map<LocationKey, Names> live, defs;
    for (auto [loc, q] : phases) {
      for (auto &op : q.getBody().front()) {
        if (auto r = dyn_cast<ReadOp>(op))
          live[loc].insert(r.getKey().str());
        if (auto u = dyn_cast<UpdateOp>(op))
          defs[loc].insert(u.getKey().str());
      }
    }
    bool changed;
    do {
      changed = false;
      for (auto [loc, q] : phases) {
        auto propagate = [&](Key dest, bool timeout) {
          for (auto &var : live[{loc.first, dest}])
            if (timeout || !defs[loc].count(var))
              changed |= live[loc].insert(var).second;
        };
        for (auto dest : exits(q))
          propagate(dest, false);
        if (q->hasAttr("timeout_ns"))
          propagate(target(q, "expired"), true);
      }
    } while (changed);
    return live;
  }
  json::Array liveness() const {
    auto live = liveIns(phases);
    json::Array report;
    for (auto &[loc, _] : phases) {
      json::Array fields;
      for (auto &key : live[loc])
        fields.push_back(key);
      report.push_back(json::Object{{"process", loc.first},
                                    {"phase", loc.second},
                                    {"live_in", std::move(fields)}});
    }
    return report;
  }

  json::Object analyze() const {
    // A token marks an occupied single-entry channel. Data and timing choices
    // are nondeterministic, giving conservative phase interference.
    using State = std::pair<Marking, Names>;
    std::set<State> seen{{entry, {}}};
    std::vector<State> work{{entry, {}}};
    std::set<std::pair<LocationKey, LocationKey>> conflicts;
    json::Array blocked;
    while (!work.empty()) {
      auto [active, full] = work.back();
      work.pop_back();
      bool progress = false;
      for (auto i = active.begin(); i != active.end(); ++i) {
        for (auto j = std::next(i); j != active.end(); ++j)
          conflicts.emplace(*i, *j);
        auto q = phases.at(*i);
        auto advance = [&](Key dest, const Names &tokens) {
          progress = true;
          Marking next = active;
          if (dest.empty())
            next.erase(i->first);
          else
            next[i->first] = dest;
          if (seen.emplace(next, tokens).second) {
            require(seen.size() <= 10000, "phase analysis budget exhausted");
            work.emplace_back(next, tokens);
          }
        };
        auto join = dyn_cast<JoinOp>(action(q));
        bool ready = !join || !waiting(join, active);
        Names tokens = full;
        for (auto &op : q.getBody().front()) {
          if (auto rx = dyn_cast<ReceiveOp>(op))
            ready &= tokens.erase(rx.getChannel().str()) != 0;
          if (auto tx = dyn_cast<SendOp>(op))
            ready &= tokens.insert(tx.getChannel().str()).second;
        }
        if (ready)
          for (auto dest : exits(q))
            advance(dest, tokens);
        if (q->hasAttr("timeout_ns"))
          advance(target(q, "expired"), full);
      }
      if (!progress && !active.empty()) {
        json::Object stalled;
        for (auto &[p, q] : active)
          stalled[p] = q;
        blocked.push_back(std::move(stalled));
      }
    }
    json::Array overlap;
    for (auto &[a, b] : conflicts)
      overlap.push_back(json::Array{json::Array{a.first, a.second},
                                    json::Array{b.first, b.second}});
    return json::Object{{"states", int64_t(seen.size())},
                        {"interference", std::move(overlap)},
                        {"blocked_joins", std::move(blocked)},
                        {"liveness", liveness()}};
  }
};
} // namespace
