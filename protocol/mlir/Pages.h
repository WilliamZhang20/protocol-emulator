#pragma once
#include <array>
#include <fstream>

namespace {
// Each pair is linked at its physical parity. Cross-page branches consume
// exactly the next record, independently of the number of local iterations.
void emitPages(ModuleOp module, StringRef prefix, StringRef base) {
  auto field = [](Operation *op, StringRef name, unsigned limit, int fallback = -1) {
    if (!op->hasAttr(name) && fallback >= 0) return unsigned(fallback);
    auto attr = op->getAttrOfType<IntegerAttr>(name);
    require(attr && attr.getValue().getActiveBits() <= 32 &&
            attr.getValue().getZExtValue() < limit, "missing or out of range " + name.str());
    return unsigned(attr.getValue().getZExtValue());
  };
  auto label = [](Operation *op, StringRef key) {
    auto s = op->getAttrOfType<StringAttr>(key);
    require(s && !s.empty(), "missing string " + key.str());
    return s.str();
  };
  const unsigned site = field(module, "grid12.site", 12);
  const char kind = grid12::layout[site];
  require(kind != 'L', "logic site has no instruction store");
  std::vector<Operation *> rows;
  std::map<std::string, unsigned> labels;
  for (Operation &op : module.getBody()->getOperations()) {
    require(isa<GridRow>(op), "expected grid12.row");
    for (NamedAttribute attr : op.getAttrs()) {
      static const std::set<std::string> fields = {
          "op","label","start","step","pred","param","tag","yes","no","idle"};
      require(fields.count(attr.getName().str()), "unknown row attribute");
    }
    require(labels.emplace(label(&op, "label"), rows.size()).second, "duplicate row label");
    rows.push_back(&op);
  }
  require(rows.size() > 2, "stream requires at least two pages");
  const unsigned pages = (rows.size()-1)/2;
  const bool sram = module->hasAttr("grid12.sram");
  require(!sram || isa<UnitAttr>(module->getAttr("grid12.sram")), "expected unit grid12.sram");
  std::vector<uint8_t> image(896), records(8 * pages);
  if (!base.empty()) {
    auto input = llvm::MemoryBuffer::getFile(base);
    require(input && (*input)->getBufferSize() == image.size(), "expected 896-byte base image");
    std::copy_n((*input)->getBufferStart(), image.size(), image.begin());
  }
  unsigned pcBase = 64*site;
  if (module->hasAttr("grid12.params")) {
    auto params = module->getAttrOfType<DenseI64ArrayAttr>("grid12.params");
    require(bool(params), "expected grid12.params as array<i64>");
    require(params.size() <= 3, "only three resident constants");
    unsigned addr = pcBase + 48;
    for (int64_t n : params.asArrayRef()) {
      require(n >= 0 && n < 65536, "invalid resident constant");
      image[addr++] = n;
      image[addr++] = n >> 8;
    }
  }
  if (base.empty()) {
    image[pcBase+31] = 0x21;
    image[pcBase+32] = 0x43;
  }
  image[pcBase+16] = 1;
  std::fill_n(image.begin()+pcBase, 10, 0);
  const std::array<StringRef,8> ops = {"WAIT","DELAY","COUNT","STREAK","CLOCK","TIMEOUT","SHIFT","XFER"};
  for (unsigned i=0; i<rows.size(); ++i) {
    Operation *row = rows[i];
    std::string op = label(row, "op");
    unsigned opcode = std::find(ops.begin(),ops.end(),StringRef(op)) - ops.begin();
    require(opcode < (kind == 'S' ? 8u : 6u), "unsupported operation at site");
    unsigned start = field(row,"start",8,1), step = field(row,"step",8,1);
    unsigned pred = field(row,"pred",8,1), param = field(row,"param",4,0);
    unsigned tag = field(row,"tag",4,0);
    require(opcode != 5 || pred >= 2, "TIMEOUT requires a routed predicate");
    if (param < 3 && opcode) {
      auto p = pcBase + 48 + 2*param;
      unsigned value = image[p] | (image[p+1] << 8);
      if (opcode == 1 || opcode == 4 || opcode == 5) require(value, "zero timer interval");
      if (opcode >= 6) require((value & 31) && (value & 31) <= 16, "invalid serial width");
    }
    auto target = [&](StringRef key) {
      if (!row->hasAttr(key)) return i%4;
      auto it = labels.find(label(row,key));
      require(it != labels.end(), "undefined row label");
      unsigned dest = it->second;
      if (dest/2 != i/2) {
        require(dest/2 == i/2+1, "branch must stay local or consume the next page");
        require(row->getAttrOfType<UnitAttr>("idle") && opcode != 4,
                "cross-page exit requires a stallable idle boundary");
      }
      return dest%4;
    };
    unsigned word = tag | param<<2 | target("no")<<4 | target("yes")<<6 |
                    pred<<8 | step<<11 | start<<14 | opcode<<17;
    uint8_t *out = i < 2 ? image.data()+pcBase : records.data()+8*(i/2-1);
    for (unsigned b=0;b<20;++b) {
      unsigned bit = (i%2)*20+b;
      out[bit/8] |= ((word>>b)&1) << (bit%8);
    }
  }
  // Require the live data high-water mark when using an existing image.
  unsigned addr = sram ? codeBase(site,pages,field(module,"grid12.payload_bytes",1025,
                                                  base.empty()?0:-1)) : 0;
  auto write = [&](StringRef suffix, const std::vector<uint8_t> &bytes) {
    std::ofstream file((prefix+suffix).str(),std::ios::binary);
    file.write(reinterpret_cast<const char *>(bytes.data()),bytes.size());
    require(bool(file),"cannot write page artifact");
  };
  write(".bin", image);
  write(".pages", records);
  llvm::outs() << json::Value(json::Object{{"site",site},{"pages",pages},
                                          {"sram",sram},{"base",addr}}) << "\n";
}
}
