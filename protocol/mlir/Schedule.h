// Lower independent stream processes after SSA normalization.
#pragma once
#include "Logic.h"

namespace {
class GridActor : public Op<GridActor, OpTrait::ZeroOperands,
                            OpTrait::ZeroResults, OpTrait::ZeroRegions> {
public:
  using Op::Op;
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(GridActor)
  static StringRef getOperationName() { return "grid12.actor"; }
  static ArrayRef<StringRef> getAttributeNames() { return {}; }
};

class GridRow : public Op<GridRow, OpTrait::ZeroOperands,
                          OpTrait::ZeroResults, OpTrait::ZeroRegions> {
public:
  using Op::Op;
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(GridRow)
  static StringRef getOperationName() { return "grid12.row"; }
  static ArrayRef<StringRef> getAttributeNames() { return {}; }
};

class GridDialect : public Dialect {
public:
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(GridDialect)
  static StringRef getDialectNamespace() { return "grid12"; }
  explicit GridDialect(MLIRContext *ctx)
      : Dialect(getDialectNamespace(), ctx, TypeID::get<GridDialect>()) {
    addOperations<GridActor, GridRow>();
  }
};

struct Schedule : PassWrapper<Schedule, OperationPass<ModuleOp>> {
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(Schedule)
  explicit Schedule(uint64_t hz) : hz(hz) {}
  StringRef getArgument() const final { return "protocol-schedule-grid12"; }
  uint64_t hz;

  FailureOr<int64_t> interval(Operation *op, uint64_t ns, uint64_t min,
                              uint64_t max) {
    auto product = static_cast<__uint128_t>(ns) * hz;
    auto ticks = product / 1000000000;
    if (product % 1000000000 || ticks < min || ticks > max) {
      op->emitError("timing: expected an exact interval of ")
          << min << ".." << max << " clocks";
      return failure();
    }
    return static_cast<int64_t>(ticks);
  }

  LogicalResult lower(ProcessOp process, OpBuilder &builder) {
    auto &body = process.getBody().front();
    if (llvm::any_of(body.getOps<PhaseOp>(), dataflow)) {
      OperationState logic(process.getLoc(), GridActor::getOperationName());
      logic.addAttribute("name", process.getLabelAttr());
      if (failed(synthesize(process, builder, logic)))
        return failure();
      builder.create(logic);
      return success();
    }
    if (!isa<PhaseOp>(body.front()))
      return process.emitError("unsupported: unused state in stream region");
    auto first = cast<PhaseOp>(body.front());
    auto last = cast<PhaseOp>(body.back());
    auto &action = last.getBody().front().back();
    OperationState state(process.getLoc(), GridActor::getOperationName());
    auto put = [&](StringRef key, Attribute attr) {
      state.addAttribute(key, attr);
    };
    auto text = [&](StringRef key, StringRef value) {
      put(key, builder.getStringAttr(value));
    };
    auto number = [&](StringRef key, int64_t value) {
      put(key, builder.getI64IntegerAttr(value));
    };
    text("name", process.getLabel());
    for (auto phase : body.getOps<PhaseOp>())
      if (phase->hasAttr("timeout_ns") || phase->hasAttr("invalid"))
        return phase.emitError("unsupported: conditional stream exits");
    if (body.getOperations().size() > 2)
      return process.emitError(
          "unsupported: expected a stream or wait/stream loop");
    if (first != last) {
      // A two-phase capture loop shares one shifter per bank. Both rows
      // observe the same clock, with a different statically routed data pin.
      auto capture = dyn_cast<CaptureOp>(first.getBody().front().back());
      if (capture && isa<CaptureOp>(action)) {
        auto other = cast<CaptureOp>(action);
        auto a = capture.getEvent().getDefiningOp<EdgeOp>();
        auto b = other.getEvent().getDefiningOp<EdgeOp>();
        if (!a || !b || a.getPin() != b.getPin() || a.getLevel() != b.getLevel() ||
            capture.getPin() == other.getPin() || capture.getBuffer() != other.getBuffer() ||
            capture.getCount() != 8 || other.getCount() != 8 ||
            first->getAttr("then") != last.getLabelAttr() ||
            last->getAttr("then") != first.getLabelAttr())
          return process.emitError("expected alternating bytes on one clock into one buffer");
        text("role", "shift");
        text("step_pin", a.getPin());
        number("step_level", a.getLevel());
        text("buffer", capture.getBuffer());
        text("data", capture.getPin());
        text("alternate_data", other.getPin());
        builder.create(state);
        return success();
      }
      auto wait = dyn_cast<WaitOp>(first.getBody().front().back());
      if (!wait || first->getAttr("then") != last.getLabelAttr() ||
          last->getAttr("then") != first.getLabelAttr() ||
          !isa<CaptureOp>(action))
        return process.emitError(
            "unsupported: expected a repeating edge-armed capture");
      auto edge = wait.getEvent().getDefiningOp<EdgeOp>();
      text("start_pin", edge.getPin());
      number("start_level", edge.getLevel());
    } else if (last->hasAttr("then"))
      return process.emitError(
          "unsupported: explicit loop requires a start edge");

    if (isa<AlternatingOp, PulseReplyOp>(action)) {
      auto check = action.getOperand(0).getDefiningOp<AppendOp>();
      auto payload = check.getBody().getDefiningOp<PayloadOp>();
      text("role", action.getName().stripDialect());
      text("buffer", payload.getBuffer());
      text("checksum", check.getChecksum());
      for (auto attr : action.getAttrs())
        put(attr.getName().getValue(), attr.getValue());
      if (auto pair = dyn_cast<AlternatingOp>(action)) {
        if (check.getChecksum() != "xor8" || hz != 50000000 || pair.getHalfNs() != 240)
          return action.emitError("alternating sender requires xor8, 50 MHz and 240 ns");
      } else {
        auto sensor = cast<PulseReplyOp>(action);
        if (check.getChecksum() != "sum8" || hz != 1000000 ||
            sensor.getQualifyNs() != 750000 || sensor.getLowNs() != 50000 ||
            sensor.getZeroNs() != 28000 || sensor.getOneNs() != 70000)
          return action.emitError("unsupported sensor timing or checksum");
      }
    } else if (isa<CaptureOp, SerializeOp>(action)) {
      bool rx = isa<CaptureOp>(action);
      text("role", rx ? "shift" : "xfer");
      if (action.getAttrOfType<IntegerAttr>("count").getInt() != 8)
        return action.emitError(
            "unsupported: DMA word must contain eight bits");
      put("data", action.getAttr("pin"));
      put("buffer", action.getAttr("buffer"));
      auto *trigger = action.getOperand(0).getDefiningOp();
      if (auto edge = dyn_cast<EdgeOp>(trigger)) {
        if (first != last)
          return edge.emitError(
              "unsupported: overlapping launch and external step");
        text("step_pin", edge.getPin());
        number("step_level", edge.getLevel());
      } else {
        if (first == last)
          return trigger->emitError(
              "unsupported: periodic stream requires a start edge");
        auto ns = cast<PeriodicOp>(trigger).getPeriodNs();
        auto ticks = interval(trigger, ns, 1, 255);
        if (failed(ticks))
          return failure();
        number("period", *ticks);
      }
    } else if (auto join = dyn_cast<JoinOp>(action)) {
      text("role", "join");
      put("sources", join.getSources());
    } else if (isa<BiphaseOp, PulsePairOp>(action)) {
      if (auto b = dyn_cast<BiphaseOp>(action)) {
        auto ticks = interval(b, b.getHalfNs(), 8, 65535);
        if (failed(ticks))
          return failure();
        number("half_period", *ticks);
      }
      text("role", action.getName().stripDialect());
      for (auto attr : action.getAttrs())
        put(attr.getName().getValue(), attr.getValue());
    } else
      return action.emitError("unsupported: no matching stream actor");
    builder.create(state);
    return success();
  }

  void runOnOperation() override {
    OpBuilder builder(getOperation().getBodyRegion());
    builder.setInsertionPointToEnd(getOperation().getBody());
    for (auto process :
         llvm::make_early_inc_range(getOperation().getOps<ProcessOp>())) {
      if (failed(lower(process, builder)))
        return signalPassFailure();
      process.erase();
    }
  }
};
} // namespace
