#pragma once
#include "Connections.h"
#include "llvm/ADT/APInt.h"
#include "llvm/ADT/StringExtras.h"
#include "llvm/Support/Path.h"
#include "llvm/Support/FileSystem.h"

namespace {
// Payload allocations grow from the bottom of each island, pages from the top.
unsigned codeBase(unsigned site, unsigned pages, unsigned payload) {
  require(pages <= 128 && payload <= 1024 - pages * 8,
          "instruction pages overlap payload or exceed local SRAM");
  return 1024 * (1 + ((site % 4) / 2)) - 8 * pages;
}

// A streaming invocation repeats the scheduled byte graph. Both descriptors
// are live at entry, so even opposite directions cannot alias within a bank.
struct AllocateBanks : PassWrapper<AllocateBanks, OperationPass<ModuleOp>> {
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(AllocateBanks)
  unsigned bytes;
  explicit AllocateBanks(unsigned bytes) : bytes(bytes) {}
  StringRef getArgument() const final { return "grid12-allocate-ping-pong"; }
  void runOnOperation() override {
    Builder b(&getContext());
    std::map<Key, GridActor> streams;
    for (auto a : getOperation().getOps<GridActor>()) {
      auto role = text(a, "role");
      if ((role != "shift" && role != "xfer") || !a->hasAttr("step_pin") ||
          a->hasAttr("start_pin") || !streams.emplace(role, a).second) {
        a.emitError("ping-pong requires independent edge streams, one per direction");
        return signalPassFailure();
      }
    }
    auto tx = streams["xfer"], rx = streams["shift"];
    if ((!tx && !rx) || !bytes || bytes > (tx && rx ? 512u : 1024u)) {
      getOperation().emitError("stream buffers must fit in each 1024-byte bank");
      return signalPassFailure();
    }
    if (tx && rx && (text(tx,"step_pin") != text(rx,"step_pin") ||
                     text(tx,"data") == text(rx,"data") ||
                     (rx->hasAttr("alternate_data") &&
                      text(tx,"data") == text(rx,"alternate_data")) ||
                     text(tx,"buffer") == text(rx,"buffer"))) {
      rx.emitError("duplex requires a common clock and distinct data pins and buffers");
      return signalPassFailure();
    }
    int offset = 0;
    for (auto a : {tx, rx}) {
      if (!a) continue;
      if (a->hasAttr("alternate_data")) {
        if (bytes % 2) {
          a.emitError("alternating capture requires whole byte pairs per block");
          return signalPassFailure();
        }
        a->setAttr("shifters", b.getDenseI32ArrayAttr({4,7}));
        a->setAttr("din_by_pc", b.getDenseI32ArrayAttr({0,2}));
      }
      a->setAttr("bases", b.getDenseI32ArrayAttr({offset, 1024 + offset}));
      a->setAttr("bytes", b.getI32IntegerAttr(bytes));
      a->setAttr("switches", b.getDenseI32ArrayAttr({4,7}));
      a->setAttr("descriptors", a == tx ? b.getDenseI32ArrayAttr({0x2002,0x2040})
                                        : b.getDenseI32ArrayAttr({0x2008,0x2048}));
      a->setAttr("done", a == tx ? b.getDenseI32ArrayAttr({42,43})
                                 : b.getDenseI32ArrayAttr({44,45}));
      offset += bytes;
    }
  }
};

// Fixed placement for the PEak GRID12 edge DMA target. Bit offsets follow
// tile_logic, temporal_grid and temporal_soc. Reject overlapping assignments.
struct StreamImage {
  llvm::APInt bits{896*8,0}, occupied{896*8,0};
  void field(unsigned byte, unsigned bit, unsigned width, uint64_t value) {
    unsigned pos = byte*8 + bit;
    require(pos+width <= bits.getBitWidth() && (value >> width) == 0 &&
            occupied.extractBitsAsZExtValue(width,pos) == 0, "invalid GRID12 field");
    occupied.setBits(pos,pos+width);
    bits.insertBits(llvm::APInt(width,value),pos);
  }
  void lane(int site, int track, int sel) { field(768+7*site,4*track,4,sel); }
  std::map<int,std::map<int,int>> inputs;
  void input(int site, int k, int sel) {
    require(inputs[site].emplace(k,sel).second,"duplicate PE input");
  }
  void bindInputs() {
    for (auto &[site, sinks] : inputs) {
      std::set<int> sources;
      for (auto [k,s] : sinks) sources.insert(s);
      grid12::Connections cb(site,sources,sinks);
      field(cb.offset,0,18,cb.code);
      if (!cb.gpio.empty()) field(64*site+(cb.logic ? 3 : 14),0,16,cb.gpioCode);
      for (auto [k,s] : sinks) field(64*site+24,6*k,4,cb.pin(k,s));
    }
  }
  // LUTs 0..4 span the first two noncontiguous config slices.
  void lut(int site, int k, unsigned instruction) {
    unsigned pos = 30*k, n = std::min(30u,144-pos);
    field(64*site+46,pos,n,instruction & ((1u<<n)-1));
    if (n<30) field(64*site+6,0,30-n,instruction>>n);
  }
  void controller(int site, GridActor a, int edge) {
    auto done = a->getAttrOfType<DenseI32ArrayAttr>("done");
    input(site,0,done[0]);
    input(site,1,done[1]);
    input(site,7,edge);
    // A=q4, B=west done, C=east done. Hold the bank until DMA drains.
    lut(site,4, (1u<<16) | 0x0e0e);
    // D=in7. Exactly one DMA receives each advance/capture pulse.
    lut(site,0, (7u<<23) | (1u<<16) | 0x5500);
    lut(site,1, (7u<<23) | (1u<<16) | 0xaa00);
  }
  void receive(GridActor rx, unsigned clk, unsigned pin, int alternate) {
    field(856,0,10,clk | (number(rx,"step_level") ? 8 : 16));
    field(856,10,10,pin);
    controller(0,rx,20);
    input(0,2,21);
    lut(0,2,0xff00); // register data alongside the two strobes
    lane(0,10,1); lane(0,11,3); // S0 -> S4
    lane(0,0,2); lane(0,1,3);   // Turn at SB3 for S7 or the direct DMA port on SB7
    int turn = 3;
    for (int s = 1; s <= turn; ++s) {
      int first = s == turn ? 10 : 0;
      lane(s,first,5); lane(s,first+1,6);
    }
    if (alternate >= 0) {
      field(856,30,10,alternate);
      input(0,3,23);
      lut(0,3,0xff00);
      lane(0,12,4); lane(0,2,4);
      lane(1,2,7); lane(2,2,7); lane(3,12,7);
      auto rows = rx->getAttrOfType<DenseI32ArrayAttr>("din_by_pc");
      auto sites = rx->getAttrOfType<DenseI32ArrayAttr>("shifters");
      for (int b : {0,1}) {
        int site = sites[b];
        input(site,3,16); // selected bank's beat
        input(site,1,18); // alternate data
        input(site,7,17); // default data
        field(852+2*b+1,0,4,site+1);
        field(64*site+48,0,16,8);
        for (int pc : {0,1}) {
          // SHIFT, launch always, advance on event 3, toggle PC.
          unsigned shift = (6u<<17) | (1u<<14) | (5u<<11) | (1u<<8);
          field(64*site,20*pc,20,shift | ((1-pc)<<6));
          field(64*site+13,2*pc,2,rows[pc]);
        }
      }
      return;
    }
    for (int s : {8,11}) {
      field(64*s+47,7,1,1);
      field(64*s+54,4,8,0xfe);
    }
  }
  void transmit(GridActor tx, unsigned clk, unsigned pin) {
    field(856,20,10,clk | (number(tx,"step_level") ? 8 : 16));
    lane(1,7,2); lane(1,11,15); // I/O event 2 -> S5
    controller(5,tx,17);
    input(5,2,17);
    input(5,4,7); input(5,5,10);
    // q2 samples A ? C : B on the edge, before DMA advances.
    lut(5,2,(3u<<26) | (1u<<16) | 0xe4e4);
    lane(5,3,1); lane(5,0,2); lane(6,0,5);
    lane(4,1,5); lane(7,4,5); lane(6,4,6);
    for (int s : {8,11}) {
      field(64*s+47,6,1,1);
      field(64*s+54,0,4,s == 8 ? 9 : 6);
    }
    field(856,40,6,17 | (pin<<1));
    field(856,52,6,2+4*5+2);
    field(856,58,6,1);
  }
  void integrity(bool writer, StringRef profile, unsigned fault) {
    static const std::map<Key,unsigned> op = {
      {"crc7",0},{"crc8",7},{"crc16",1},{"crc32",2},{"crc32c",2}};
    require(op.count(profile.str()),"unsupported CRC profile");
    for (int site : {8,11}) {
      field(64*site+38,0,11,op.at(profile.str()) | (1<<9)); // zero residue
      field(64*site+38,44,1,profile=="crc32c");
      field(64*site+44,20,4,1); // acknowledge each block
      field(64*site+47,4,2,writer ? 3 : 1);
    }
    // S10 retains either island's fault until RUN is cleared.
    lane(8,0,7); lane(9,0,5); lane(11,3,7);
    input(10,1,6); input(10,2,9);
    lut(10,0,(2u<<20) | 0xfefe); // in1 | in2 | q0
    field(856,46,6,17 | (fault<<1));
    field(856,64,6,2+4*10);
    field(856,70,6,1);
  }
};

void emitStream(ModuleOp module, StringRef prefix, const json::Object &bindings,
                StringRef port, StringRef profile) {
  StreamImage image;
  std::set<int64_t> used;
  std::map<Key,int> pins;
  auto pin = [&](Key name) {
    auto n = bindings.getInteger(name);
    require(n && *n >= 0 && *n < 4, "missing or invalid GPIO " + name);
    if (pins.emplace(name,*n).second)
      require(used.insert(*n).second,"expected distinct GPIOs");
    return int(*n);
  };
  // Distinct streams can have byte-identical plans. GCC may coalesce
  // pragma-once files with matching timestamps even across namespaces.
  const std::string guard = "GRID12_PLAN_" + llvm::toHex(llvm::sys::path::filename(prefix)) + "_H";
  std::string header = "#ifndef " + guard + "\n#define " + guard +
                       "\n#include \"Stream.h\"\nconstexpr grid12::Plan streamPlan{\n";
  bool checked = false;
  for (auto a : module.getOps<GridActor>()) {
    require(port.empty() || (text(a,"step_pin") != "crc_fault" && text(a,"data") != "crc_fault"),
            "crc_fault is reserved");
    int clk = pin(text(a,"step_pin")), data = pin(text(a,"data"));
    require(clk != data,"clock and data must be distinct");
    bool tx = text(a,"role") == "xfer";
    if (port == (tx ? "reader" : "writer")) {
      image.integrity(!tx,profile,pin("crc_fault"));
      a->setAttr("crc",StringAttr::get(module.getContext(),profile));
      checked = true;
    }
    if (tx) image.transmit(a,clk,data);
    else {
      int alternate = -1;
      if (a->hasAttr("alternate_data")) {
        auto id = text(a,"alternate_data");
        require(port.empty() || id != "crc_fault","crc_fault is reserved");
        alternate = pin(id);
        require(alternate != clk && alternate != data,"invalid alternate data pin");
      }
      image.receive(a,clk,data,alternate);
    }
    auto bases = a->getAttrOfType<DenseI32ArrayAttr>("bases");
    auto desc = a->getAttrOfType<DenseI32ArrayAttr>("descriptors");
    header += "  {" + std::to_string(tx) + ", " + std::to_string(number(a,"bytes")) +
              ", {" + std::to_string(bases[0]) + ", " + std::to_string(bases[1]) +
              "}, {" + std::to_string(desc[0]) + ", " + std::to_string(desc[1]) + "}},\n";
  }
  require(checked || (port.empty() && profile.empty()),"CRC requires a matching DMA stream");
  image.bindInputs();
  auto write = [&](StringRef suffix, auto emit) {
    std::error_code error;
    llvm::raw_fd_ostream out((prefix+suffix).str(),error);
    require(!error,"cannot create stream artifact: "+error.message());
    emit(out);
    out.close();
    require(!out.has_error(),"failed writing stream artifact");
  };
  write(".mlir",[&](auto &out){ module.print(out); });
  write(".h",[&](auto &out){ out << header << "};\n#endif\n"; });
  write(".bin",[&](auto &out){
    for (unsigned i=0;i<896;++i) out << char(image.bits.extractBitsAsZExtValue(8,i*8));
  });
}
} // namespace
