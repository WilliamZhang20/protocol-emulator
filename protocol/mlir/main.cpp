#include "mlir/Dialect/Arith/IR/Arith.h"
#include "mlir/IR/DialectImplementation.h"
#include "llvm/ADT/TypeSwitch.h"
#include "mlir/IR/Builders.h"
#include "mlir/IR/BuiltinOps.h"
#include "mlir/IR/OpImplementation.h"
#include "mlir/Parser/Parser.h"
#include "mlir/Pass/Pass.h"
#include "mlir/Pass/PassManager.h"
#include "llvm/Support/JSON.h"
#include "llvm/Support/MemoryBuffer.h"
#include <functional>
#include <set>
#include <string>
#include <vector>

#include "dialect-decls.inc"

#define GET_TYPEDEF_CLASSES
#include "typedef-decls.inc"

#define GET_OP_CLASSES
#include "op-decls.inc"

#include "dialect-defs.inc"

#define GET_TYPEDEF_CLASSES
#include "typedef-defs.inc"

#define GET_OP_CLASSES
#include "op-defs.inc"

using namespace mlir;
using namespace protocol;

void ProtocolDialect::initialize() {
  addTypes<EventType, OctetsType>();
  addOperations<
#define GET_OP_LIST
#include "op-defs.inc"
      >();
}

#include "Dataflow.h"
namespace {

LogicalResult normalize(PhaseOp phase, const Names &labels,
                        const Names &processes) {
  auto &body = phase.getBody().front();
  if (body.empty() || body.getNumArguments())
    return phase.emitError("expected a nonempty phase without block arguments");
  for (auto attr : phase->getAttrs()) {
    auto key = attr.getName().getValue();
    if (key == "label")
      continue;
    if (key == "timeout_ns") {
      auto t = dyn_cast<IntegerAttr>(attr.getValue());
      if (!t || !t.getType().isInteger(64) || t.getInt() <= 0)
        return phase.emitError("timeout_ns requires a positive i64");
      continue;
    }
    if (key != "then" && key != "expired" && key != "invalid")
      return phase.emitError("unknown phase attribute ") << key;
    auto dest = dyn_cast<StringAttr>(attr.getValue());
    if (!dest || !labels.count(dest.str()))
      return phase.emitError("undefined phase target ") << attr.getValue();
  }
  if (phase->hasAttr("expired") && !phase->hasAttr("timeout_ns"))
    return phase.emitError("expired requires timeout_ns");
  if (phase->hasAttr("invalid") && !isa<PulsePairOp>(body.back()))
    return phase.emitError("invalid requires a parity verdict");

  if (dataflow(phase))
    return checkFlow(phase, labels);
  // Require a local single-use SSA path before collapsing the three actions.
  for (auto &op : body) {
    if (!isa<EdgeOp, PeriodicOp, WaitOp, SampleOp, CollectOp, WriteOp,
             CaptureOp, SerializeOp, JoinOp, PulsePairOp, BiphaseOp, PayloadOp,
             AppendOp, AlternatingOp, PulseReplyOp>(op))
      return op.emitError("expected a protocol action");
    if (!op.getDiscardableAttrs().empty())
      return op.emitError("unexpected action attribute");
    if (op.getNumRegions() || op.getNumSuccessors())
      return op.emitError("unexpected nested control flow");
    for (auto v : op.getOperands())
      if (!v.getDefiningOp() || v.getDefiningOp()->getBlock() != &body ||
          !v.hasOneUse())
        return op.emitError("expected a single-use phase-local value");
  }
  if (auto write = dyn_cast<WriteOp>(body.back())) {
    auto collect = write.getWord().getDefiningOp<CollectOp>();
    if (collect && collect.getLsbFirst())
      return collect.emitError("lsb_first requires explicit commit or branch");
    auto sample =
        collect ? collect.getBit().getDefiningOp<SampleOp>() : SampleOp();
    if (!sample)
      return write.emitError("expected sample -> collect -> write");
    auto width = cast<IntegerType>(collect.getWord().getType()).getWidth();
    OpBuilder builder(write);
    CaptureOp::create(builder, write.getLoc(), sample.getPinAttr(),
                      write.getBufferAttr(), builder.getI64IntegerAttr(width),
                      sample.getEvent());
    write.erase();
    collect.erase();
    sample.erase();
  }
  Operation &sink = body.back();
  if (!isa<CaptureOp, WaitOp, SerializeOp, JoinOp, PulsePairOp, BiphaseOp,
           AlternatingOp, PulseReplyOp>(sink))
    return sink.emitError("expected one terminal action");
  bool framed = isa<AlternatingOp, PulseReplyOp>(sink);
  if (framed) {
    auto check = sink.getOperand(0).getDefiningOp<AppendOp>();
    if (!check || !check.getBody().getDefiningOp<PayloadOp>() ||
        body.getOperations().size() != 3)
      return sink.emitError("expected payload -> append -> transmitter");
    if (check.getChecksum() != "xor8" && check.getChecksum() != "sum8")
      return check.emitError("unsupported checksum");
    if (auto pair = dyn_cast<AlternatingOp>(sink);
        pair && pair.getFirst() == pair.getSecond())
      return pair.emitError("alternating pins must be distinct");
  } else if (body.getOperations().size() != 1 + sink.getNumOperands())
    return phase.emitError("unexpected or disconnected operations");
  if (!framed && sink.getNumOperands()) {
    auto *trigger = sink.getOperand(0).getDefiningOp();
    if (!isa<EdgeOp, PeriodicOp>(trigger) ||
        (isa<WaitOp>(sink) && !isa<EdgeOp>(trigger)))
      return sink.emitError("unsupported trigger");
    if (auto edge = dyn_cast<EdgeOp>(trigger); edge && edge.getLevel() > 1)
      return edge.emitError("edge level must be 0 or 1");
  }
  for (auto &op : body) {
    for (auto attr : op.getAttrs()) {
      auto name = attr.getName().getValue();
      if (auto value = dyn_cast<IntegerAttr>(attr.getValue())) {
        if (name == "parity" || name == "level") {
          if (value.getInt() < 0 || value.getInt() > 1)
            return op.emitError("expected binary ") << name;
        } else if (value.getInt() <= 0)
          return op.emitError("expected positive ") << name;
      }
      if (auto str = dyn_cast<StringAttr>(attr.getValue());
          str && str.getValue().empty())
        return op.emitError("empty name");
    }
  }
  if (auto join = dyn_cast<JoinOp>(sink)) {
    Names seen;
    if (join.getSources().empty())
      return join.emitError("empty join");
    for (auto item : join.getSources()) {
      auto src = cast<StringAttr>(item).str();
      if (!processes.count(src) ||
          src == phase->getParentOfType<ProcessOp>().getLabel() ||
          !seen.insert(src).second)
        return join.emitError("invalid join input ") << src;
    }
  }
  if (auto pair = dyn_cast<PulsePairOp>(sink);
      pair && pair.getZero() == pair.getOne())
    return pair.emitError("pulse inputs must be distinct");
  if (auto b = dyn_cast<BiphaseOp>(sink);
      b && b.getChecksum() != "xor8" && b.getChecksum() != "sum8")
    return b.emitError("unsupported checksum");
  return success();
}

struct Normalize : PassWrapper<Normalize, OperationPass<ModuleOp>> {
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(Normalize)
  StringRef getArgument() const final { return "protocol-normalize"; }
  void runOnOperation() override {
    Names processes;
    for (auto &op : *getOperation().getBody()) {
      auto process = dyn_cast<ProcessOp>(op);
      if (!process || !op.getDiscardableAttrs().empty() ||
          process.getLabel().empty() ||
          !processes.insert(process.getLabel().str()).second) {
        op.emitError("expected distinct named protocol processes");
        return signalPassFailure();
      }
    }
    if (processes.empty()) {
      getOperation().emitError("empty protocol");
      return signalPassFailure();
    }
    for (auto process : getOperation().getOps<ProcessOp>()) {
      Names labels;
      auto &body = process.getBody().front();
      if (body.empty() || body.getNumArguments()) {
        process.emitError("expected phases without block arguments");
        return signalPassFailure();
      }
      Names fields;
      for (auto &op : body) {
        if (auto s = dyn_cast<StateOp>(op)) {
          if (!labels.empty() || s.getKey().empty() ||
              !fields.insert(s.getKey().str()).second ||
              s.getInitial() > mask(width(s.getElement())) ||
              !s->getDiscardableAttrs().empty()) {
            op.emitError("state declarations must be distinct, fit their width "
                         "and precede phases");
            return signalPassFailure();
          }
          continue;
        }
        auto phase = dyn_cast<PhaseOp>(op);
        if (!phase || phase.getLabel().empty() ||
            !labels.insert(phase.getLabel().str()).second) {
          op.emitError("expected distinct named phases");
          return signalPassFailure();
        }
      }
      if (labels.empty()) {
        process.emitError("missing entry phase");
        return signalPassFailure();
      }
      for (auto phase : body.getOps<PhaseOp>())
        if (failed(normalize(phase, labels, processes)))
          return signalPassFailure();
    }
  }
};

namespace json = llvm::json;
json::Value parseJSON(StringRef text) {
  auto parsed = json::parse(text);
  if (!parsed)
    throw std::runtime_error(llvm::toString(parsed.takeError()));
  return std::move(*parsed);
}
} // namespace

#include "Analysis.h"
#include "Emit.h"
#include "Banking.h"
#include "Pages.h"
#include "Interpreter.h"

int main(int argc, char **argv) try {
  require(argc >= 2, "usage: protocol-opt FILE [--pages PREFIX [BASE_IMAGE] | --analyze | --run PEER | "
                     "--grid12 HZ [--emit NAME PINS CAPACITY [--bank west|east] | "
                     "--ping-pong PREFIX PINS BLOCK_BYTES [--pages FILE]] [--crc PORT PROFILE]]");
  StringRef mode = argc > 2 ? argv[2] : "";
  MLIRContext ctx;
  ctx.getOrLoadDialect<ProtocolDialect>();
  ctx.getOrLoadDialect<arith::ArithDialect>();
  ctx.getOrLoadDialect<GridDialect>();
  auto module = parseSourceFile<ModuleOp>(argv[1], &ctx);
  if (!module)
    return 1;
  if (mode == "--pages") {
    require(argc == 4 || argc == 5, "expected --pages PREFIX [BASE_IMAGE]");
    emitPages(*module, argv[3], argc == 5 ? argv[4] : "");
    return 0;
  }
  PassManager passes(&ctx);
  passes.addPass(std::make_unique<Normalize>());
  if (failed(passes.run(*module)))
    return 1;
  Graph graph(*module);
  if (argc == 3 && mode == "--analyze") {
    llvm::outs() << json::Value(graph.analyze()) << "\n";
  } else if (argc == 4 && mode == "--run") {
    auto file = llvm::MemoryBuffer::getFileOrSTDIN(argv[3]);
    require(bool(file), "cannot open peer stimulus");
    auto request = parseJSON((*file)->getBuffer());
    if (auto *batch = request.getAsArray()) {
      json::Array responses;
      for (auto &r : *batch)
        responses.push_back(Simulation(graph, object(r)).run());
      llvm::outs() << json::Value(std::move(responses)) << "\n";
    } else
      llvm::outs() << json::Value(Simulation(graph, object(request)).run())
                   << "\n";
  } else if ((argc == 4 || argc >= 8) && mode == "--grid12") {
    uint64_t hz = 0;
    require(!StringRef(argv[3]).getAsInteger(10, hz) && hz && hz <= INT64_MAX,
            "invalid clock rate");
    auto analysis = graph.analyze();
    require(analysis.getArray("blocked_joins")->empty(),
            "potentially blocked join or channel");
    PassManager target(&ctx);
    target.addPass(std::make_unique<Schedule>(hz));
    if (failed(target.run(*module)))
      return 1;
    if (argc == 4)
      module->print(llvm::outs());
    else {
      unsigned capacity = 0;
      if (StringRef(argv[4]) == "--ping-pong") {
        bool paging = argc == 10 && StringRef(argv[8]) == "--pages";
        require((argc == 8 || paging || (argc == 11 && StringRef(argv[8]) == "--crc")) &&
                    !StringRef(argv[7]).getAsInteger(10, capacity),
                "expected --ping-pong PREFIX PINS BLOCK_BYTES [--crc PORT PROFILE]");
        PassManager banks(&ctx);
        banks.addPass(std::make_unique<AllocateBanks>(capacity));
        if (failed(banks.run(*module))) return 1;
        OwningOpRef<ModuleOp> program;
        if (paging) {
          program = parseSourceFile<ModuleOp>(argv[9], &ctx);
          if (!program) return 1;
          auto targetSite = (*program)->getAttrOfType<IntegerAttr>("grid12.site");
          require(targetSite && targetSite.getValue().ult(12), "invalid program site");
          unsigned site = targetSite.getValue().getZExtValue();
          unsigned payload = 0;
          for (auto actor : module->getOps<GridActor>()) {
            unsigned bank = (site%4)/2;
            auto bases = actor->getAttrOfType<DenseI32ArrayAttr>("bases");
            payload = std::max(payload,unsigned(bases[bank]-1024*bank+number(actor,"bytes")));
            if (auto sites = actor->getAttrOfType<DenseI32ArrayAttr>("shifters"))
              require(unsigned(sites[bank]) != site, "program conflicts with capture PE");
          }
          (*program)->setAttr("grid12.payload_bytes",Builder(&ctx).getI64IntegerAttr(payload));
        }
        auto bindings = parseJSON(argv[6]);
        emitStream(*module, argv[5], object(bindings),
                   argc == 11 ? argv[9] : "", argc == 11 ? argv[10] : "");
        if (program)
          emitPages(*program,argv[5],std::string(argv[5])+".bin");
        return 0;
      }
      require(StringRef(argv[4]) == "--emit" &&
                  !StringRef(argv[7]).getAsInteger(10, capacity) &&
                  capacity > 0 && capacity <= 1024,
              "expected --emit NAME PINS CAPACITY (1..1024)");
      int next = 8;
      StringRef bank = "west", port, profile;
      if (next + 1 < argc && StringRef(argv[next]) == "--bank") {
        bank = argv[next + 1];
        require(bank == "west" || bank == "east", "expected west or east bank");
        next += 2;
      }
      if (next + 2 < argc && StringRef(argv[next]) == "--crc") {
        port = argv[next + 1];
        profile = argv[next + 2];
        require(!port.empty(), "missing CRC port");
        next += 3;
      }
      require(next == argc, "expected [--bank west|east] [--crc PORT PROFILE]");
      auto bindings = parseJSON(argv[6]);
      llvm::outs() << json::Value(emitProgram(*module, argv[5],
                                              object(bindings), hz, capacity,
                                              bank, port, profile))
                   << "\n";
    }
  } else if (argc == 2)
    module->print(llvm::outs());
  else
    throw std::runtime_error("invalid arguments");
  return 0;
} catch (const std::exception &e) {
  llvm::errs() << "protocol-opt: " << e.what() << "\n";
  return 1;
}
