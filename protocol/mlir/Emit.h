#pragma once
#include "Schedule.h"
#include "Pack.h"
// Serialize scheduled hardware operands for the existing PEak assembler.
namespace {
Key text(GridActor a, StringRef key) {
  return a->getAttrOfType<StringAttr>(key).str();
}
int64_t number(GridActor a, StringRef key) {
  return a->getAttrOfType<IntegerAttr>(key).getInt();
}

json::Object emitProgram(ModuleOp module, StringRef name,
                         const json::Object &bindings, int64_t hz,
                         unsigned capacity, StringRef bank, StringRef crcPort, StringRef crcOp) {
  require(!name.empty() && name.find_first_not_of(
                               "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTU"
                               "VWXYZ0123456789_-") == StringRef::npos,
          "invalid image name");
  std::map<Key, GridActor> nodes;
  Names names, ports;
  std::vector<GridActor> logic;
  std::set<int64_t> used;
  for (auto actor : module.getOps<GridActor>()) {
    if (text(actor, "role") == "logic")
      logic.push_back(actor);
    else
      require(nodes.emplace(text(actor, "role"), actor).second,
              "unsupported: duplicate stream role");
    names.insert(text(actor, "name"));
  }
  require(logic.empty() ||
              (!nodes.count("biphase") && !nodes.count("pulse_pair")),
          "unsupported: standalone framing mixed with logic");
  auto pin = [&](Key id) {
    auto n = bindings.getInteger(id);
    require(n && *n >= 0 && *n < 4, "missing or invalid GPIO " + id);
    if (ports.insert(id).second)
      require(used.insert(*n).second, "expected distinct GPIOs");
    return int(*n);
  };
  json::Object streams, buffers, operation, island;
  bool east = bank == "east";
  require(!east || nodes.count("xfer") || nodes.count("shift"),
          "east bank requires a DMA stream");
  if (!crcPort.empty()) {
    require((crcPort == "reader" && nodes.count("xfer")) ||
                (crcPort == "writer" && nodes.count("shift")),
            "CRC requires a matching DMA stream");
    require(crcOp == "crc7" || crcOp == "crc8" || crcOp == "crc16" ||
                crcOp == "crc32" || crcOp == "crc32c", "unsupported CRC profile");
  }
  auto dma = [&](StringRef key, StringRef port, int bytes, int base,
                 Key cell = "") {
    std::string physical = port.str() + (east ? "2" : "");
    json::Object entry{{"port", physical}};
    if (!cell.empty())
      entry["cell"] = cell;
    streams[key] = std::move(entry);
    buffers[physical] = json::Object{{"base", base + 1024 * east}, {"bytes", bytes}};
  };
  if (nodes.count("alternating") || nodes.count("pulse_reply")) {
    require(nodes.size() == 1 && logic.empty(), "framed sender requires exclusive fabric");
    if (nodes.count("alternating")) {
      auto a = nodes.at("alternating");
      require(pin(text(a,"first")) == 0 && pin(text(a,"second")) == 1,
              "alternating sender requires GPIO 0 and 1");
      operation = json::Object{{"op", "alternating_tx"}};
    } else {
      auto a = nodes.at("pulse_reply");
      require(pin(text(a,"pin")) == 0 && capacity == 4,
              "sensor requires GPIO 0 and four bytes");
      operation = json::Object{{"op", "pulse_width_tx"}};
    }
    dma("payload", "reader", capacity, 0);
  } else if (nodes.count("pulse_pair")) {
    auto a = nodes.at("pulse_pair");
    require(nodes.size() == 1 && text(a, "zero") != "done" &&
                text(a, "one") != "done" && text(a, "zero") != "valid" &&
                text(a, "one") != "valid",
            "unsupported pulse pair binding");
    operation = json::Object{
        {"op", "pulse_pair_rx"},
        {"first", number(a, "even")},
        {"second", number(a, "odd")},
        {"pins", json::Array{pin(text(a, "zero")), pin(text(a, "one")),
                             pin("done"), pin("valid")}}};
  } else if (nodes.count("biphase")) {
    require(nodes.size() == 1, "unsupported concurrent biphase stream");
    auto a = nodes.at("biphase");
    operation = json::Object{{"op", "biphase_tx"},
                             {"pin", pin(text(a, "pin"))},
                             {"half_period", number(a, "half_period")},
                             {"preamble", number(a, "preamble")},
                             {"parity", number(a, "parity") ? "odd" : "even"},
                             {"checksum", text(a, "checksum")}};
    dma("payload", "reader", capacity, 0);
  } else {
    json::Array actors, pads, endpoints{nullptr, nullptr, nullptr, nullptr};
    json::Object formats;
    // The first 40 bits describe inputs, followed by two pad source pairs.
    uint64_t inputs[4] = {}, outputs[4] = {};
    std::map<int, int> routes;
    auto event = [&](int gpio, int mode = 0) {
      int field = gpio | (mode << 3);
      auto [it, inserted] = routes.emplace(field, routes.size());
      require(routes.size() <= 16, "too many distinct edge events");
      if (inserted)
        inputs[it->second / 4] |= uint64_t(field) << (10 * (it->second % 4));
      return (it->second < 12 ? 20 : 40) + it->second;
    };
    auto drive = [&](int gpio, Key cell, int index) {
      unsigned unit = pads.size() / 2, slot = pads.size() % 2;
      require(unit < 4, "too many pad drivers");
      outputs[unit] |= uint64_t(17 | (gpio << 1)) << (6 * slot);
      outputs[unit] |= uint64_t(1) << (18 + 12 * slot);
      pads.push_back(json::Array{int(80 * unit + 52 + 12 * slot), cell, index});
    };
    auto lut = [](int truth, StringRef c, StringRef d,
                  StringRef enable = "always") {
      return json::Object{{"truth", truth},
                          {"pins", json::Array{"in1", "in2", c.str(), d.str()}},
                          {"enable", enable.str()}};
    };
    for (auto a : logic) {
      LutPack pack(a);
      auto samples = a->getAttrOfType<ArrayAttr>("inputs");
      auto outputs = a->getAttrOfType<ArrayAttr>("outputs");
      auto taps = a->getAttrOfType<ArrayAttr>("taps");
      for (auto sample : samples)
        pin(cast<StringAttr>(sample).str());
      json::Array sources;
      for (int var : pack.inputs) {
        if (var == -2)
          sources.push_back(
              event(pin(text(a, "step_pin")), 2 - number(a, "step_level")));
        else if (var < 0)
          sources.push_back(0);
        else
          sources.push_back(event(pin(cast<StringAttr>(samples[var]).str())));
      }
      actors.push_back(
          json::Object{{"role", "L"},
                       {"name", text(a, "name")},
                       {"inputs", std::move(sources)},
                       {"luts", pack.instructions(number(a, "initial"))}});
      for (unsigned i = 0; i < outputs.size(); ++i)
        drive(pin(cast<StringAttr>(outputs[i]).str()), text(a, "name"),
              pack.positions[cast<IntegerAttr>(taps[i]).getInt()]);
    }
    for (Key role : {"xfer", "shift"}) {
      if (!nodes.count(role))
        continue;
      bool rx = role == "shift";
      auto a = nodes.at(role);
      require(!a->hasAttr("alternate_data"),"alternating capture requires --ping-pong");
      auto cell = text(a, "name");
      bool periodic = a->hasAttr("period");
      int start = 1, beat = 1, parameter = 8;
      json::Array code;
      if (periodic) {
        start = event(pin(text(a, "start_pin")), 2 - number(a, "start_level"));
        parameter |= number(a, "period") << 8;
        // Same-PC SHIFT may reload on the final sample. Alternate PCs to
        // consume that edge once and rearm on the very next cycle.
        for (int i = 0; i < 2; ++i)
          code.push_back(json::Object{{"name", i ? "b" : "a"},
                                      {"op", "SHIFT"},
                                      {"start", "start"},
                                      {"yes", i ? "a" : "b"}});
      } else {
        beat = event(pin(text(a, "step_pin")), 2 - number(a, "step_level"));
        code.push_back(json::Object{{"name", "word"},
                                    {"op", rx ? "SHIFT" : "XFER"},
                                    {"start", "start"},
                                    {"step", "beat"},
                                    {"yes", "idle"}});
        code.push_back(
            json::Object{{"name", "idle"}, {"op", "WAIT"}, {"start", "never"}});
      }
      int gpio = pin(text(a, "data"));
      // Direct ports transfer MSB first. Joins need the PE completion pulse,
      // and periodic capture needs a timer to schedule individual samples.
      bool direct = !periodic && !nodes.count("join");
      if (direct) {
        if (rx) {
          island["rx_capture"] = beat;
          island["rx_data"] = event(gpio);
        } else {
          island["tx_advance"] = beat;
        }
      } else {
        actors.push_back(
            json::Object{{"name", cell},
                         {"role", "S"},
                         {"island", int(east)},
                         {"data", rx ? event(gpio) : 0},
                         {"constants", json::Array{parameter}},
                         {"program", std::move(code)},
                         {"events", json::Array{json::Array{"start", start},
                                                json::Array{"beat", beat}}},
                         {"exports", json::Array{"pulse0", "serial", "active"}}});
        formats[cell] = rx ? 0 : 64;
        endpoints[2 * east + int(rx)] = cell;
      }
      if (rx)
        dma("received", "writer", periodic ? capacity : 1,
            nodes.count("xfer") ? 1 : 0, direct ? "" : cell);
      else {
        dma("payload", "reader", 1, 0, direct ? "" : cell);
        Key latch = cell + ".pin";
        while (names.count(latch))
          latch += ".";
        // Snapshot serial before advancing. Hold the last bit after idle.
        json::Array signals = direct
            ? json::Array{beat, bank.str() + ".tx_data", bank.str() + ".tx_valid"}
            : json::Array{beat, json::Array{cell, 1}, json::Array{cell, 2}};
        actors.push_back(json::Object{
            {"name", latch},
            {"role", "L"},
            {"inputs", std::move(signals)},
            {"luts", json::Array{lut(0xb8b8, "q0", "in0", "in0")}}});
        drive(gpio, latch, 0);
      }
    }
    if (nodes.count("join")) {
      auto a = nodes.at("join");
      require(nodes.size() == 3 && !nodes.at("shift")->hasAttr("period") &&
                  a->getAttrOfType<ArrayAttr>("sources").size() == 2 &&
                  !ports.count("done"),
              "join requires two terminating streams and a free done output");
      // Sticky local completion bits followed by a registered AND.
      actors.push_back(json::Object{
          {"name", text(a, "name")},
          {"role", "L"},
          {"inputs",
           json::Array{0, json::Array{text(nodes.at("xfer"), "name"), 0},
                       json::Array{text(nodes.at("shift"), "name"), 0}}},
          {"luts",
           json::Array{lut(0xfafa, "q0", "in0"), lut(0xfafa, "q1", "in0"),
                       lut(0xf000, "q0", "q1")}}});
      drive(pin("done"), text(a, "name"), 2);
    }
    if (!crcPort.empty()) {
      require(!names.count("crc.result"), "reserved CRC result actor name");
      json::Object phase{{"op", crcOp == "crc32c" ? "crc32" : crcOp.str()},
                         {"alternate", crcOp == "crc32c"}, {"success", 0}};
      island["crc"] = json::Object{
          {"observe", crcPort == "reader" ? "read" : "write"},
          {"phases", json::Array{std::move(phase)}}, {"shift", 1}};
      actors.push_back(json::Object{
          {"name", "crc.result"}, {"role", "L"},
          {"inputs", json::Array{bank.str() + ".crc_data", bank.str() + ".crc_pending"}},
          {"luts", json::Array{lut(0xff00, "q0", "in0"), lut(0xff00, "q0", "in0")}}});
      drive(pin("crc_data"), "crc.result", 0);
      drive(pin("crc_pending"), "crc.result", 1);
    }
    json::Array units;
    for (unsigned i = 0; i < 4; ++i)
      units.push_back(json::Array{int64_t(inputs[i]), int64_t(outputs[i])});
    operation =
        json::Object{{"op", "actors"},
                     {"actors", std::move(actors)},
                     {"pads", std::move(pads)},
                     {"endpoints", std::move(endpoints)},
                     {"formats", std::move(formats)},
                     {"io", std::move(units)}};
  }
  require(ports.size() == bindings.size(), "unexpected GPIO binding");
  json::Object interface{{"clock_hz", hz},
                         {"fabric", json::Object{}},
                         {"streams", std::move(streams)},
                         {"dma_buffers", std::move(buffers)}};
  json::Object program{{"operation", std::move(operation)}};
  if (!island.empty())
    program["islands"] = json::Object{{bank.str(), std::move(island)}};
  return json::Object{
      {"name", name.str()},
      {"program", std::move(program)},
      {"interface", std::move(interface)}};
}
} // namespace
