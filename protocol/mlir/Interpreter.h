#pragma once
#include "Analysis.h"
#include <limits>
#include <optional>

namespace {
using Time = int64_t;
constexpr Time Never = std::numeric_limits<Time>::max();
Time after(Time t, Time dt) {
  require(dt >= 0 && t < Never - dt, "invalid or overflowing timestamp");
  return t + dt;
}

int64_t integer(const json::Object &o, StringRef key) {
  auto value = o.getInteger(key);
  require(value.has_value(), "expected integer " + key.str());
  return *value;
}
const json::Object &object(const json::Value &v) {
  auto *o = v.getAsObject();
  require(o, "expected JSON object");
  return *o;
}
Pins readPins(const json::Object &o) {
  Pins pins;
  for (auto &item : o) {
    auto value = item.second.getAsInteger();
    require(value && (*value == 0 || *value == 1), "expected binary pin");
    pins[item.first.str()] = *value;
  }
  return pins;
}

struct Local {
  PhaseOp phase;
  Time tick = Never, deadline = Never;
  uint64_t bits = 0, index = 0;
  bool collision = false, invalid = false;
  std::vector<Time> edges;
  Time entered = 0;
  Accumulation group;
  std::optional<Effects> pending;
};

struct Simulation {
  const Graph &graph;
  Time now = 0, until;
  Pins pins, previous;
  std::map<Time, Pins> peer;
  std::map<Key, Key> buffers;
  std::map<Key, Local> locals;
  Marking active;
  std::map<Key, Words> state;
  Words channels;
  json::Array trace;
  const json::Object *reactions;

  void schedule(Time t, const Pins &updates) {
    require(t >= 0 && t < Never, "invalid peer time");
    for (auto &[pin, value] : updates) {
      require(pins.count(pin), "unknown peer input " + pin);
      require(peer[t].emplace(pin, value).second,
              "two peer writes at the same instant");
    }
  }

  Simulation(const Graph &graph, const json::Object &request)
      : graph(graph), until(integer(request, "until_ns")),
        reactions(request.getObject("react")) {
    require(until >= 0 && until < Never, "invalid horizon");
    auto *initial = request.getObject("initial");
    auto *data = request.getObject("buffers");
    auto *stimulus = request.getArray("peer");
    require(initial && data && stimulus, "expected initial, buffers and peer");
    pins = readPins(*initial);
    require(pins.size() == graph.inputs.size() &&
                data->size() == graph.reads.size(),
            "unexpected ports");
    for (auto &p : graph.inputs)
      require(pins.count(p), "missing pin " + p);
    for (auto &key : graph.reads) {
      auto text = data->getString(key);
      require(text && !text->empty() && text->size() % 2 == 0,
              "expected hex bytes for " + key);
      for (size_t i = 0; i < text->size(); i += 2) {
        unsigned byte;
        require(!text->substr(i, 2).getAsInteger(16, byte), "invalid hex byte");
        buffers[key].push_back(static_cast<char>(byte));
      }
    }
    for (auto &event : *stimulus) {
      auto *pair = event.getAsArray();
      require(pair && pair->size() == 2 && (*pair)[0].getAsInteger(),
              "expected [ns, pins]");
      schedule(*(*pair)[0].getAsInteger(), readPins(object((*pair)[1])));
    }
    state = graph.initial;
    for (auto &[name, label] : graph.entry)
      enter(name, label);
  }

  void emit(const Key &name, StringRef kind, StringRef port, int64_t value) {
    trace.push_back(json::Object{{"ns", now},
                                 {"process", name},
                                 {"kind", kind.str()},
                                 {"name", port.str()},
                                 {"value", value}});
    if (kind != "drive" || !reactions)
      return;
    if (auto *reply = reactions->getObject(port)) {
      auto delay = integer(*reply, "delay_ns");
      auto input = reply->getString("pin");
      require(delay > 0 && input, "expected causal peer response");
      schedule(
          after(now, delay),
          {{input->str(),
            int(value) ^ int(reply->getBoolean("invert").value_or(false))}});
    }
  }

  void frame(Local &s, BiphaseOp op) {
    auto bytes = buffers.at(op.getBuffer().str());
    uint8_t check = 0;
    for (uint8_t b : bytes)
      check = op.getChecksum() == "xor8" ? check ^ b : check + b;
    bytes.push_back(static_cast<char>(check));
    Time t = now;
    auto symbol = [&](bool one) {
      s.edges.push_back(t);
      t = after(t, op.getHalfNs());
      if (one)
        s.edges.push_back(t);
      t = after(t, op.getHalfNs());
    };
    for (uint64_t i = 0; i < op.getPreamble() && t <= until; ++i)
      symbol(true);
    for (uint8_t byte : bytes) {
      if (t > until)
        break;
      symbol(false);
      for (int bit = 0; bit < 8; ++bit)
        symbol((byte >> bit) & 1);
      symbol(op.getParity() ^ __builtin_parity(byte));
      symbol(true);
    }
    s.edges.push_back(t);
    s.tick = now;
  }

  void enter(const Key &name, const Key &label) {
    if (label.empty()) {
      active.erase(name);
      locals.erase(name);
      emit(name, "done", name, 1);
      return;
    }
    active[name] = label;
    auto q = graph.phases.at({name, label});
    Local s{q};
    s.entered = now;
    if (auto n = q->getAttrOfType<IntegerAttr>("timeout_ns"))
      s.deadline = after(now, n.getInt());
    if (dataflow(q)) {
      if (auto p = dyn_cast<PeriodicOp>(q.getBody().front().front()))
        s.tick = after(now, p.getPeriodNs());
      locals[name] = std::move(s);
      return;
    }
    auto *a = action(q);
    if (auto op = dyn_cast<BiphaseOp>(a))
      frame(s, op);
    if (a->getNumOperands()) {
      if (auto p = a->getOperand(0).getDefiningOp<PeriodicOp>())
        s.tick = after(now, p.getPeriodNs());
      if (auto tx = dyn_cast<SerializeOp>(a))
        require(tx.getCount() <= buffers.at(tx.getBuffer().str()).size() * 8,
                "short serializer input");
      if (auto rx = dyn_cast<CaptureOp>(a))
        require(rx.getCount() <= 63, "capture exceeds trace integer width");
    }
    locals[name] = std::move(s);
  }

  bool edge(StringRef pin, int level) const {
    return pins.at(pin.str()) == level && previous.at(pin.str()) != level;
  }

  bool advance(const Key &name, Local &s) {
    auto *a = action(s.phase);
    if (auto pair = dyn_cast<PulsePairOp>(a)) {
      bool zero = edge(pair.getZero(), 0), one = edge(pair.getOne(), 0);
      if (!zero && !one)
        return false;
      s.collision |= zero && one;
      s.bits ^= one;
      ++s.index;
      if (s.index == pair.getEven()) {
        s.invalid = s.bits;
        s.bits = 0;
      }
      if (s.index != pair.getEven() + pair.getOdd())
        return false;
      s.invalid |= s.collision || !s.bits;
      emit(name, "valid", s.phase.getLabel(), !s.invalid);
      return true;
    }
    if (auto b = dyn_cast<BiphaseOp>(a)) {
      if (s.tick != now)
        return false;
      emit(name, "drive", b.getPin(), 1 - (s.index & 1));
      if (++s.index == s.edges.size())
        return true;
      s.tick = s.edges[s.index];
      return false;
    }
    auto *trigger = a->getOperand(0).getDefiningOp();
    if (auto e = dyn_cast<EdgeOp>(trigger)) {
      if (!edge(e.getPin(), e.getLevel()))
        return false;
    } else {
      if (s.tick != now)
        return false;
      s.tick = after(now, cast<PeriodicOp>(trigger).getPeriodNs());
    }
    if (isa<WaitOp>(a))
      return true;
    if (auto rx = dyn_cast<CaptureOp>(a)) {
      s.bits = s.bits * 2 + pins.at(rx.getPin().str());
      if (++s.index != rx.getCount())
        return false;
      emit(name, "write", rx.getBuffer(), s.bits);
      return true;
    }
    auto tx = cast<SerializeOp>(a);
    uint8_t byte = buffers.at(tx.getBuffer().str())[s.index / 8];
    emit(name, "drive", tx.getPin(), (byte >> (7 - s.index % 8)) & 1);
    return ++s.index == tx.getCount();
  }

  void trigger(const Key &name, Local &s) {
    if (s.pending)
      return;
    auto &source = s.phase.getBody().front().front();
    if (auto e = dyn_cast<EdgeOp>(source)) {
      if (!edge(e.getPin(), e.getLevel()))
        return;
    } else if (auto c = dyn_cast<ChangeOp>(source)) {
      if (!edge(c.getPin(), pins.at(c.getPin().str())))
        return;
    } else if (auto p = dyn_cast<PeriodicOp>(source)) {
      if (s.tick != now)
        return;
      s.tick = after(now, p.getPeriodNs());
    } else
      return; // Receives fire when their token and all output slots are
              // available.
    Effects effects;
    if (evaluate(s.phase, state[name], pins, now - s.entered, 0, s.group,
                 effects)) {
      s.pending = std::move(effects);
      s.tick = Never;
    }
  }

  bool space(PhaseOp phase) const {
    for (auto send : phase.getBody().front().getOps<SendOp>())
      if (channels.count(send.getChannel().str()))
        return false;
    return true;
  }

  void commit(const Key &name, Effects effects) {
    for (auto &[key, value] : effects.updates)
      state[name][key] = value;
    for (auto &[channel, value] : effects.sends)
      channels.emplace(channel, value);
    for (auto &[pin, value] : effects.drives)
      emit(name, "drive", pin, value);
    for (auto &[buffer, value] : effects.writes)
      emit(name, "write", buffer, value);
    enter(name, effects.next);
  }

  void settle() {
    // No physical edge is re-issued during delta steps. A full output stalls
    // the whole transaction, including any state updates and input consume.
    for (unsigned round = 0; round < 10000; ++round) {
      std::vector<LocationKey> expired;
      std::map<Key, Effects> ready;
      for (auto &[name, s] : locals) {
        auto q = s.phase;
        if (auto join = dyn_cast<JoinOp>(action(q))) {
          if (!waiting(join, active))
            ready[name].next = target(q);
        } else if (dataflow(q) && space(q)) {
          if (s.pending)
            ready[name] = std::move(*s.pending);
          else if (auto rx = dyn_cast<ReceiveOp>(q.getBody().front().front())) {
            auto it = channels.find(rx.getChannel().str());
            if (it != channels.end())
              evaluate(q, state[name], pins, now - s.entered, it->second,
                       s.group, ready[name]);
          }
        }
        if (s.deadline == now)
          expired.emplace_back(name, q.getLabel().str());
      }
      if (!ready.empty()) {
        for (auto &[name, effects] : ready) {
          auto q = locals.at(name).phase;
          if (auto rx = dyn_cast<ReceiveOp>(q.getBody().front().front()))
            channels.erase(rx.getChannel().str());
          commit(name, std::move(effects));
        }
      } else if (!expired.empty()) {
        for (auto &[name, label] : expired) {
          emit(name, "timeout", label, 1);
          enter(name, target(locals.at(name).phase, "expired"));
        }
      } else
        return;
    }
    throw std::runtime_error("zero-time transition budget exhausted");
  }

  json::Object run() {
    while (!active.empty() && now <= until) {
      previous = pins;
      if (peer.count(now)) {
        for (auto &[pin, value] : peer.at(now))
          pins[pin] = value;
        peer.erase(now);
      }
      auto snapshot = active;
      for (auto &[name, label] : snapshot) {
        auto &s = locals.at(name);
        if (dataflow(s.phase)) {
          trigger(name, s);
          continue;
        }
        if (isa<JoinOp>(action(s.phase)))
          continue;
        if (advance(name, s))
          enter(name, target(s.phase, s.invalid && s.phase->hasAttr("invalid")
                                          ? "invalid"
                                          : "then"));
        else if (s.deadline == now) {
          emit(name, "timeout", label, 1);
          enter(name, target(s.phase, "expired"));
        }
      }
      settle();
      now = peer.empty() ? Never : peer.begin()->first;
      for (auto &[_, s] : locals)
        now = std::min({now, s.tick, s.deadline});
    }
    json::Object blocked;
    for (auto &[name, label] : active)
      blocked[name] = label;
    return json::Object{{"trace", std::move(trace)},
                        {"blocked", std::move(blocked)}};
  }
};
} // namespace
