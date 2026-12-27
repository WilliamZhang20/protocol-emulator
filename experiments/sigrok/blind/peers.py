"""Pin-only digital peer transactions. Schedule a reply from a verified first capture."""

from itertools import groupby, pairwise

from grade import check_decoder, decode, edges, require
from sim import Host
from vectors import bits, crc7, vector


def level(host, clocks, low=0):
    """Pull selected physical uio pins low, releasing all others."""
    host.commands.append(f"{clocks} 1 0 {225 & ~low} 1\n")


def capture(host, cycles):
    require(host.rate == 50_000_000, "wrong chip clock")
    runs = host.capture(cycles)
    host.compare_gates(runs)
    return runs


def channel(runs, mask):
    return [
        (sum(n for n, _ in group), value)
        for value, group in groupby(runs, lambda r: r[1] & mask)
    ]


def prefix(runs, count):
    result = []
    for duration, value in runs:
        if count <= 0:
            break
        result.append((min(count, duration), value))
        count -= duration
    require(count <= 0, "short capture")
    return result


def tx(name, *lanes):
    h = Host("x_" + name)
    h.start(*lanes)
    return h


def sd(index, rng):
    lanes, request, _ = vector("sdcard_sd", index)
    initial = capture(tx("sd", *lanes), 8000)
    check_decoder("sdcard_sd", decode("sdcard_sd", 50_000_000, initial), request)
    clock = list(edges(initial, 1))
    require(all(b[0] - a[0] == 64 for a, b in pairwise(clock)), "SD clock")
    expected = []
    previous = "1"
    for i, value in enumerate(bits(request)):
        if value != previous:
            # Registered output qualification takes two clocks. Final release
            # also crosses the registered trailer counter.
            t = clock[2 * i + 1][0] + 6 + int(i == 47)
            expected.append((t, int(value) << 1))
        previous = value
    require(list(edges(initial, 2)) == expected, "unexpected SD CMD edge")
    require(not any(p & 12 for _, p in initial), "phantom response")
    start = clock[2 * (49 + rng.randrange(1, 9)) - 1][0]
    body = bytes([17]) + rng.randbytes(4)
    response = bits(body + bytes([2 * crc7(body) + 1]))
    mode = index % 4 if index < 64 else 4
    if mode in (1, 2, 4):
        k = rng.randrange(8, 40) if mode == 1 else rng.randrange(40, 47)
        if mode == 4:
            k = index - 64 + 1
        response = response[:k] + str(1 - int(response[k])) + response[k + 1 :]
    elif mode == 3:
        response = response[: rng.randrange(8, 32)]
    h = tx("sd", *lanes)
    h.wait(start - h.recorded_cycles)
    for bit in response:
        level(h, 128, 32 if bit == "0" else 0)
    runs = capture(h, 512)
    require(prefix(runs, start) == prefix(initial, start), "changed command")
    t = 0
    complete = []
    for n, p in runs:
        if t + n > start:
            require(not p & (32 << 4), "CMD contention")
        if p & 4:
            complete.append((t, n))
        t += n
    if mode == 3:
        require(not complete, "premature completion")
    else:
        require(
            complete == [(start + 46 * 128 + 67, 1)],
            f"completion {complete} at {start}",
        )
        require(bool(runs[-1][1] & 8) == (mode != 0), "wrong CRC7 verdict")


def cec(index, rng):
    header = rng.choice([0x10, 0x40, 0x50, 0x80])
    h = tx("cec", bytes([header]))
    mode = index % 3
    # The competing initiator extends one released one to a dominant zero.
    slot = f"{header:08b}".index("1") if mode == 2 else 9
    begin = 245002 + 120000 * slot
    if mode != 0:
        h.wait(begin - h.recorded_cycles + rng.randrange(2000, 16000))
        offset = h.recorded_cycles - begin
        level(h, 75000 - offset, 1)
    elapsed = h.recorded_cycles
    runs = capture(h, 1550000 - elapsed)
    pulses = channel(runs, 1)
    require(abs(pulses[1][0] - 180000) <= 4 and pulses[2][0] == 60002, "CEC start")
    require(all(not (p & 1 and p & 16) for n, p in runs), "driven high")
    if mode == 2:
        require(
            len(pulses) == 5 + 2 * slot and runs[-1][1] & 7 == 5,
            "failed arbitration release",
        )
        require(not any(p & 16 for n, p in runs if p & 4), "drive after loss")
    else:
        require(len(pulses) == 23, "extra CEC transition")
        require(runs[-1][1] & 7 == 1 + 2 * mode, "ACK status")
        check_decoder("cec", decode("cec", h.rate, runs), header)
    for i in range(slot + 1):
        want = 75000 if (i == slot and mode) or (f"{header:08b}11"[i] == "0") else 30000
        require(abs(pulses[3 + 2 * i][0] - want) <= 5, "CEC low length")


def peripheral(name, index, rng):
    lanes, expected, cycles = vector(name, index)
    if name == "iec":
        cycles *= 50
    request = capture(tx(name, *lanes), cycles)
    check_decoder(name, decode(name, 50_000_000, request), expected)
    require(not any(p & 4 for _, p in request), "false peer detection")
    reject = index % 3 == 2
    if name == "iec":
        end = list(edges(request, 2))[-1][0]
        delay = rng.randint(4100, 6000) if reject else rng.randint(100, 900)
        reply = [(2500, 1)]
    else:
        end = list(edges(request, 3))[-1][0]
        delay = rng.randint(50, 400)
        reply = [(12, 1)] + [(12, 33), (12, 1)] * (3 if reject else 4)
    start = end + delay
    h = tx(name, *lanes)
    h.wait(start - h.recorded_cycles)
    for n, low in reply:
        level(h, n, low)
    runs = capture(h, 500)
    require(prefix(runs, start) == prefix(request, start), "peer timing")
    require(bool(runs[-1][1] & 4) != reject, "incorrect peer response verdict")
    t = 0
    for n, p in runs:
        if t + n > start:
            require(not p & 16, "data contention")
        t += n
