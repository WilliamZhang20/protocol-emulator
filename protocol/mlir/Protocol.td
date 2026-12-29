include "mlir/IR/OpBase.td"

def ProtocolDialect : Dialect {
  let name = "protocol";
  let cppNamespace = "::protocol";
  let useDefaultTypePrinterParser = 1;
}

def EventType : TypeDef<ProtocolDialect, "Event"> { let mnemonic = "event"; let assemblyFormat = ""; }

class Action<string name> : Op<ProtocolDialect, name>;
class Scope<string name> : Op<ProtocolDialect, name, [SingleBlock, NoTerminator]> {
  let arguments = (ins StrAttr:$label);
  let regions = (region SizedRegion<1>:$body);
  let assemblyFormat = "$label attr-dict-with-keyword $body";
}

def ProcessOp : Scope<"process">;
def PhaseOp : Scope<"phase">;

// Variable-length octet streams are fused into a single hardware sender.
def OctetsType : TypeDef<ProtocolDialect, "Octets"> { let mnemonic = "octets"; let assemblyFormat = ""; }
def PayloadOp : Action<"payload"> {
  let arguments = (ins StrAttr:$buffer);
  let results = (outs OctetsType:$bytes);
  let assemblyFormat = "$buffer attr-dict";
}
def AppendOp : Action<"append"> {
  let arguments = (ins OctetsType:$body, StrAttr:$checksum);
  let results = (outs OctetsType:$frame);
  let assemblyFormat = "$body $checksum attr-dict";
}
def AlternatingOp : Action<"alternating"> {
  let arguments = (ins OctetsType:$frame, StrAttr:$first, StrAttr:$second, I64Attr:$half_ns);
  let assemblyFormat = "$frame `to` $first $second `half` $half_ns `ns` attr-dict";
}
def PulseReplyOp : Action<"pulse_reply"> {
  let arguments = (ins OctetsType:$frame, StrAttr:$pin, I64Attr:$qualify_ns,
                       I64Attr:$low_ns, I64Attr:$zero_ns, I64Attr:$one_ns);
  let assemblyFormat = "$frame `on` $pin `qualify` $qualify_ns `ns` `low` $low_ns `ns` `zero` $zero_ns `ns` `one` $one_ns `ns` attr-dict";
}

def EdgeOp : Action<"edge"> {
  let arguments = (ins StrAttr:$pin, I64Attr:$level);
  let results = (outs EventType:$event);
  let assemblyFormat = "$pin `to` $level attr-dict";
}
def PeriodicOp : Action<"periodic"> {
  let arguments = (ins I64Attr:$period_ns);
  let results = (outs EventType:$event);
  let assemblyFormat = "$period_ns `ns` attr-dict";
}
def WaitOp : Action<"wait"> {
  let arguments = (ins EventType:$event);
  let assemblyFormat = "$event attr-dict";
}
def SampleOp : Action<"sample"> {
  let arguments = (ins StrAttr:$pin, EventType:$event);
  let results = (outs I1:$bit);
  let assemblyFormat = "$pin `on` $event attr-dict";
}
def CollectOp : Action<"collect"> {
  let arguments = (ins I1:$bit, UnitAttr:$lsb_first);
  let results = (outs AnySignlessInteger:$word);
  let assemblyFormat = "$bit (`lsb_first` $lsb_first^)? attr-dict `:` type($word)";
}
def WriteOp : Action<"write"> {
  let arguments = (ins AnySignlessInteger:$word, StrAttr:$buffer);
  let assemblyFormat = "$word `to` $buffer attr-dict `:` type($word)";
}
def SerializeOp : Action<"serialize"> {
  let arguments = (ins StrAttr:$buffer, StrAttr:$pin, I64Attr:$count, EventType:$event);
  let assemblyFormat = "$buffer `to` $pin `count` $count `on` $event attr-dict";
}
def JoinOp : Action<"join"> {
  let arguments = (ins StrArrayAttr:$sources);
  let assemblyFormat = "$sources attr-dict";
}
def PulsePairOp : Action<"pulse_pair"> {
  let arguments = (ins StrAttr:$zero, StrAttr:$one, I64Attr:$even, I64Attr:$odd);
  let assemblyFormat = "$zero $one `even` $even `odd` $odd attr-dict";
}
def BiphaseOp : Action<"biphase"> {
  let arguments = (ins StrAttr:$buffer, StrAttr:$pin, I64Attr:$half_ns,
                       I64Attr:$preamble, I64Attr:$parity, StrAttr:$checksum);
  let assemblyFormat = "$buffer `to` $pin `half` $half_ns `ns` `preamble` $preamble `parity` $parity `checksum` $checksum attr-dict";
}

// Single-use sample / collect / write chain after stream fusion.
def CaptureOp : Action<"capture"> {
  let arguments = (ins StrAttr:$pin, StrAttr:$buffer, I64Attr:$count, EventType:$event);
  let assemblyFormat = "$pin `to` $buffer `count` $count `on` $event attr-dict";
}

// One activation evaluates the local SSA graph and commits its effects together.
def StateOp : Action<"state"> {
  let arguments = (ins StrAttr:$key, I64Attr:$initial, TypeAttr:$element);
  let assemblyFormat = "$key `init` $initial `:` $element attr-dict";
}
def ReadOp : Action<"read"> {
  let arguments = (ins StrAttr:$key);
  let results = (outs AnySignlessInteger:$value);
  let assemblyFormat = "$key attr-dict `:` type($value)";
}
def UpdateOp : Action<"update"> {
  let arguments = (ins StrAttr:$key, AnySignlessInteger:$value);
  let assemblyFormat = "$key `=` $value attr-dict `:` type($value)";
}
def ChangeOp : Action<"change"> {
  let arguments = (ins StrAttr:$pin);
  let results = (outs EventType:$event);
  let assemblyFormat = "$pin attr-dict";
}
def ElapsedOp : Action<"elapsed"> {
  let arguments = (ins EventType:$event);
  let results = (outs I64:$ns);
  let assemblyFormat = "$event attr-dict";
}
def DriveOp : Action<"drive"> {
  let arguments = (ins StrAttr:$pin, I1:$value);
  let assemblyFormat = "$pin `=` $value attr-dict";
}
def BranchOp : Action<"branch"> {
  let arguments = (ins I1:$condition, StrAttr:$yes, StrAttr:$no);
  let assemblyFormat = "$condition `to` $yes `else` $no attr-dict";
}
def CommitOp : Action<"commit"> {
  let arguments = (ins EventType:$event);
  let assemblyFormat = "$event attr-dict";
}
def SendOp : Action<"send"> {
  let arguments = (ins AnySignlessInteger:$value, StrAttr:$channel);
  let assemblyFormat = "$value `to` $channel attr-dict `:` type($value)";
}
def ReceiveOp : Action<"receive"> {
  let arguments = (ins StrAttr:$channel);
  let results = (outs AnySignlessInteger:$value, EventType:$event);
  let assemblyFormat = "$channel attr-dict `:` type($value)";
}
def CrcOp : Action<"crc"> {
  let arguments = (ins AnySignlessInteger:$seed, AnySignlessInteger:$data, I64Attr:$polynomial);
  let results = (outs AnySignlessInteger:$value);
  let assemblyFormat = "$seed `,` $data `poly` $polynomial attr-dict `:` type($seed) `,` type($data) `->` type($value)";
}
def WriteIfOp : Action<"write_if"> {
  let arguments = (ins AnySignlessInteger:$word, StrAttr:$buffer, I1:$enable);
  let assemblyFormat = "$word `to` $buffer `when` $enable attr-dict `:` type($word)";
}
def IntervalOp : Action<"interval"> {
  let arguments = (ins EventType:$event);
  let results = (outs I64:$ns);
  let assemblyFormat = "$event attr-dict";
}
