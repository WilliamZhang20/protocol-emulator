"""Lower an LSB-first byte stream to a framed differential biphase transmitter."""
from architecture.compiler.mapping import Actor, logic
from architecture.logic.isa import PIN_BANKS, encode, truth_table
from architecture.pe.isa import Step


def octet_fold(polynomial=None):
    """Rotate one position per payload bit. Drain oldest bit first during the tail."""
    if polynomial:
        first = encode(0xAAAA, pins=("in6", "in2", "in3", "in0"), enable="in0")
    else:
        first = encode(truth_table(lambda data, valid, old, carry: old ^ (valid & (data ^ carry))),
                       pins=("in6", "in2", "q7", "in7"), enable="in0")
    words = [first]
    for i in range(7):
        source = f"q{i}"
        # Keep A free for polynomial feedback, including when routing Q4.
        bank = next(j for j in range(1, 4) if source in PIN_BANKS[j])
        pins = [b[0] for b in PIN_BANKS]
        pins[bank] = source
        if polynomial and polynomial & (1 << (6-i)):
            pins[0] = "in6"
            truth = truth_table(lambda *args: args[bank] ^ args[0])
        else:
            truth = truth_table(lambda *args: args[bank])
        words.append(encode(truth, pins=pins, enable="in0"))
    return words


def transmitter(half_period, preamble=14, checksum="xor8", parity="odd", polynomial=None):
    if checksum not in ("xor8", "sum8", "crc8") or parity not in ("even", "odd"):
        raise ValueError("unsupported framed stream")
    if checksum == "crc8":
        if type(polynomial) is not int or not 128 <= polynomial <= 255:
            raise ValueError("expected a reflected CRC8 polynomial with bit 7 set")
    elif polynomial is not None:
        raise ValueError("only CRC8 uses a polynomial")
    if type(half_period) is not int or type(preamble) is not int:
        raise ValueError("framing intervals must be integers")
    if not 8 <= half_period <= 65535 or not 1 <= preamble <= 65535:
        raise ValueError("invalid biphase timing")
    boundary, middle = ("clock", 0), ("clock", 1)
    active, serial, last = ("payload", 3), ("payload", 2), ("payload", 1)
    low, high = ("phase", 0), ("phase", 1)
    shift, parity_enable = ("sample", 0), ("sample", 1)
    yield Actor("clock", "T", (Step("tick", "CLOCK", "begin"),), (half_period,),
                (("begin", active),), clear=("finish", 0), exports=("rise", "fall"))
    # After the last payload bit, finish parity and stop, then one 11-bit trailer.
    for name, start, duration in (("prefix", 1, preamble), ("finish", last, 13)):
        yield Actor(name, "T", (Step("count", "DELAY", "begin", "edge", yes="hold"),
                                Step("hold", "WAIT", "never")), (duration,),
                    (("begin", start), ("edge", boundary)), exports=("pc0",))
    # PC 0 supplies both the preamble ones and the inter-byte stop bit.
    yield Actor("phase", "T", (
        Step("stop", "DELAY", "ready", "edge", yes="start"),
        Step("start", "DELAY", step="edge", yes="data"),
        Step("data", "DELAY", step="edge", param=1, yes="parity"),
        Step("parity", "DELAY", step="edge", yes="stop")),
        (1, 8), (("ready", ("prefix", 0)), ("edge", boundary)), exports=("pc0", "pc1"))
    yield Actor("payload", "S", (Step("send", "XFER", step="advance"),),
                (8, 0, 0x8200), (("advance", shift),),
                exports=("pulse0", "pulse1", "serial", "active"), island=0)
    sample_inputs = [0, high, low, boundary]
    sample_words = [
        encode(truth_table(lambda hi, lo, edge, _: hi & (1-lo) & edge)),
        encode(truth_table(lambda lo, edge, c, d: (1-lo) & edge))]
    fold_input, carry = serial, 0
    if checksum == "sum8":
        # The stop edge discards carry out, giving addition modulo 256.
        sample_inputs[0] = ("checksum", 3)
        sample_inputs.extend([parity_enable, 0, serial, high])
        sample_words.append(encode(
            truth_table(lambda a, b, c, data_phase: data_phase & int(a+b+c >= 2)),
            pins=("in6", "in4", "q2", "in7"), enable="in4"))
        carry = ("sample", 2)
    elif polynomial:
        # The feedback bit settles before the registered shift strobe.
        # Zero feedback drains the remainder without folding the trailer.
        sample_inputs.extend([active, 0, serial, ("checksum", 3)])
        sample_words.append(encode(
            truth_table(lambda data, valid, _, old: valid & (data ^ old)),
            pins=("in6", "in2", "in3", "in7")))
        fold_input = ("sample", 2)
    yield logic("sample", sample_inputs, sample_words)
    yield logic("checksum", [shift, 0, active, 0, 0, 0, fold_input, carry], octet_fold(polynomial), upper=8)
    seed = int(parity == "odd")
    yield logic("frame", [high, ("checksum", 3), active, serial, parity_enable, high, low], [
        encode(truth_table(lambda tail, valid, data, _: data if valid else tail)),
        encode(truth_table(lambda _, hi, bit, parity: parity ^ bit if hi else seed),
               pins=("in1", "in4", "q0", "q1"), enable="in4", initial=seed),
        encode(truth_table(lambda lo, hi, bit, parity: (parity if lo else bit) if hi else 1-lo),
               pins=("in6", "in4", "q0", "q1"), initial=1)])
    yield logic("line", [("frame", 2), boundary, middle], [
        encode(truth_table(lambda edge, mid, prev, bit: prev ^ edge ^ (mid & bit)),
               pins=("in1", "in2", "q0", "in0"))])
