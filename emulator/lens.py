"""A made-up 35 mm f/2 for the whole camera in the emulator, which itself has a mount but no lens that focuses.

Lens(c) writes the lens data that the original reads (its adjustments from 0x1a0000 on) and stands in for the motor: the orders to the
lens's own task (0x40) are answered here, in run(). Everything above them, the scan's task and the AF task, is the original.
Positions are in the lens's own units, larger is nearer; one depth of field at f/2 is 40, or LENS_DEPTH of the environment: 5, as a 35 mm f/2 has.
Everything else is the same in the picture then."""
import json, os, struct

DEPTH = int(os.environ.get('LENS_DEPTH') or 40)
units = lambda n: round(n * DEPTH / 40)         # places and ways are written for 40

DATA, SIZE = 0x1a0000, 0x15d00                  # adjustments; the pointer to them is camera.CONFIGURATION
POSITION = 0x11830a6                            # where the original keeps the present position
FAR, INFINITY, NEAR, END = map(units, (0, 500, 9500, 10000))
SEND = 0xcef910                                 # the kernel's 'send a message'
FASTEST = 60 * DEPTH / 40                             # a jump, units per ms
# A scan's order is in units per s, planned for a picture every `INTERVAL` us; the emulator makes one every 18.3 ms. The lens goes slower by as
# much, so that the steps are the planned ones: times of a scan have to be multiplied by INTERVAL / 18300.
INTERVAL, PICTURE = 0x1b48178, 18300
# The statistics' order: pointers to sums of high frequencies, how many, their value at the best focus. The emulator has none for the AF window.
SUMS = (8, 196, 20_000_000), (0xc, 10, 400_000_000), (0x10, 392, 20_000_000)         # 49 blocks by filter; whole window and its parts; 49 blocks
ACCELERATIONS = [0x145a, 0x14c5, 0x146b, 0x147c, 0x14d6, 0x14e7, 0x148d, 0x149e, 0x14f8, 0x1509, *range(0x166c, 0x17ad, 0x50), *range(0x189c, 0x19dd, 0x50)]
FOCAL, WIDEST, UNIT = 350, 200, round(1720 / DEPTH)           # tenths of mm, hundredths, hundredths of a um in the picture per position unit

def table():
    """{offset: values, 16 bits each, or bytes}, one zoom step."""
    span, travel = NEAR - INFINITY, END - FAR
    t = {0x0f80: b'\x01', 0x0f82: bytes([19]), 0x1213: b'\x01', 0x232d: bytes([18]), 0x2134: [FOCAL], 0x21fd: [FOCAL * 3 // 2], 0x2640: [1000],
         0x22c8: [WIDEST], 0x2530: [round(200 * 2 ** (k / 6)) for k in range(19)], 0x14600: bytes(range(19)) + b'\xff' * 12,
         0x12400: [(6 + k) * 1000 // 3 for k in range(19)] + [0] * 12, 0x0317: [INFINITY], 0x0a6b: [FAR], 0x09a2: [END], 0x15a6: [0x7ffe] * 2,
         0x11b00: [UNIT] * 11, 0x2643: [span // 20], 0x0c000: [span * k // 6 for k in range(1, 7)],
         0x0b100: [35 + 315 * 19 // k for k in range(1, 20)]}
    for a, part in zip((0x3e0, 0x4a9, 0x572, 0x63b, 0x704, 0x7cd), (span // 8, span // 2, span * 17 // 18, span, span, span)):
        t[a] = [part]
    for a in (0x7f7, 0x8c0, 0x989):
        t[a] = [span * 17 // 18]
    for a in (0xcd2, 0xd9b, 0xb40, 0xc09):
        t[a] = [travel // 80]
    for a in range(0x1674, 0x1a85, 0x50):
        t[a] = [travel * 3 // 2]
    for a in ACCELERATIONS:                 # units per s per s, 32 bits
        t[a] = struct.pack('<I', units(6_000_000))
    return {a: v if isinstance(v, bytes) else struct.pack(f'<{len(v)}H', *v) for a, v in t.items()}

class Lens:
    debug = False
    """contrast: function of the position, 1 at its best, for the camera's contrast statistics; None: left as they are.
    blocks: function of the position that gives a value for each of the 7 x 7 blocks, by rows, of which Wide/Tracking uses the first 5 x 5, one for each focus point; or None, and all are the same.
    log: list of (ms, what, value) of all orders."""
    blocks = None
    def __init__(s, c, position=2000, contrast=None):
        import camera
        s.c, base = c, c.word(camera.CONFIGURATION) + DATA
        c.write(base, bytes(SIZE))
        for a, b in table().items():
            c.write(base + a, b)
        s.contrast, s.log, s.due, s.back, s.asked, s.sample = contrast, [], None, None, None, None
        s.step = 0
        s.path = (c.ms, position, position, 1)             # since, from, to, units per ms
        s.position = position
        s.stops = {0xd49634: s.scan, 0xd493f4: s.go, 0xd49324: s.go, 0xd497c0: s.stop, 0xd49744: s.faster, 0xd4bfd4: s.read, 0xd4c9d0: s.keep, 0x183f854: s.statistics}

    # ---- the motor ----
    def now(s):
        since, a, b, speed = s.path
        way = min(abs(b - a), (s.c.ms - since) * speed)
        return a + (way if b > a else -way)

    def move(s, to, speed, call, what):
        at = s.now()
        s.path = (s.c.ms, at, min(max(to, FAR), END), speed)
        s.due = (s.c.ms + max(abs(s.path[2] - at) / speed, 1), call)
        s.log.append((s.c.ms, what, to))

    def pace(s, ordered):
        s.step = ordered * s.c.word(INTERVAL) // 1000000
        return ordered * s.c.word(INTERVAL) / PICTURE / 1e3 or FASTEST

    def answer(s, core, value=0):
        """The function is not run, `value` is returned."""
        s.set(core, 0, value)
        s.jump(core, s.c.reg(core, 'lr'))

    def set(s, core, r, value):
        s.c.b.reg_write(core, json.dumps({'Arm32': {'R': r}}), value & 0xffffffff)

    def jump(s, core, to):
        s.set(core, 15, to)

    def signed(s, core, r):
        return (s.c.reg(core, r) & 0xffff ^ 0x8000) - 0x8000

    def scan(s, core):              # d49634(done, way, ., speed)
        s.move(s.now() + s.signed(core, 'r1'), s.pace(s.c.reg(core, 'r3')), s.c.reg(core, 'r0'), 'scan')
        s.answer(core)

    def go(s, core):                # d493f4(done, to, .), d49324(done, way, .)
        way = s.signed(core, 'r1')
        s.move(way + s.now() * (s.c.reg(core, 'pc') == 0xd49324), FASTEST, s.c.reg(core, 'r0'), 'go')
        s.answer(core)

    def stop(s, core):
        if s.due:
            s.move(round(s.now()), 1, s.due[1], 'stop')
        s.answer(core)

    def faster(s, core):
        if s.due:
            s.move(s.path[2], s.pace(s.c.reg(core, 'r0')), s.due[1], 'speed')
            s.log[-1] = (s.c.ms, 'speed', s.c.reg(core, 'r0'))
        s.answer(core)

    def read(s, core):              # d4bfd4(error, position): the lens has answered
        s.set(core, 1, round(s.now()))

    def keep(s, core):
        s.position = round(s.now())

    # ---- the contrast ----
    def statistics(s, core):        # 183f854(order): copies them for the AF task, with the lens's position at the exposure
        if s.contrast:
            order = s.c.reg(core, 'r0')
            s.asked = (s.c.reg(core, 'sp'), order, s.c.reg(core, 'lr'))
            s.stops[s.asked[2]] = s.scale

    def scale(s, core):
        if s.asked and s.c.reg(core, 'sp') == s.asked[0]:
            order, s.asked = s.asked[1], None
            if s.c.reg(core, 'r0') != 1:
                return
            at = s.c.word(order + 2, 'h')
            way = s.path[2] - s.path[1]
            at += round((way > 0) - (way < 0)) * s.step // 2      # the original counts its pictures half a step further
            ks = s.blocks and s.blocks(at)
            k = sum(ks[7 * r + c] for r in range(5) for c in range(5)) / 25 if ks else s.contrast(at)
            s.sample = (at, k)
            if s.debug: print([(hex(p), s.c.read(p, 80).hex(' ', 4)) for p in (s.c.word(order + 4 * i) for i in range(1, 7)) if p])
            for offset, n, full in SUMS:
                a = s.c.word(order + offset)
                if a:
                    s.c.write(a, struct.pack(f'<{n}I', *(round(full * v) for v in (ks if ks and n % 49 == 0 else [k]) * (n // 49 if ks and n % 49 == 0 else n))))

    # ---- calling the original back ----
    def inject(s, core):
        """At the entry of the kernel's 'send a message': the due function runs first, then the call goes on."""
        sp = s.c.reg(core, 'sp')
        if s.back:
            if s.back[0] == (core, sp):
                for r, v in s.back[1].items():
                    s.set(core, r, v)
                s.back = None
            return
        if s.due and s.c.ms >= s.due[0]:
            s.back = ((core, sp), {r: s.c.reg(core, f'r{r}') for r in (0, 1, 2, 3, 12, 14)})
            call, s.due = s.due[1], None
            s.log.append((s.c.ms, 'there', round(s.now())))
            if call:
                s.set(core, 0, 0)
                s.set(core, 14, SEND)
                s.jump(core, call)

    def run(s, ms, stops=None):
        """Like Camera.run, with the lens."""
        c, end = s.c, s.c.b.now + int(ms * 48000)
        stops, set_now = stops or {}, None
        def points():
            nonlocal set_now
            waits = s.due and c.ms < s.due[0]
            here = set(s.stops) | set(stops) | ({SEND} if s.back or s.due and not waits else set())
            if here != set_now:
                set_now = here
                for core in (0, 1):
                    c.b.instruction_points(core, list(here))
            return min(end, int(s.due[0] * 48000) + 1) if waits else end
        while c.b.now < end:
            c.b.run_window(sum(c.b.instructions) + 10 ** 12, c.b.boot_quantum, pause_at_tick=points())
            event = c.b.instruction_event()
            if event:
                core, pc = event
                if pc in stops:
                    stops[pc](core)
                if pc in s.stops:
                    s.stops[pc](core)
                if pc == SEND:
                    s.inject(core)
                points()
                c.b.instruction_resume(core, pc)
        for core in (0, 1):
            c.b.instruction_points(core, [])

    @property
    def position(s):
        return s.c.word(POSITION, 'h')

    @position.setter
    def position(s, value):
        s.c.write(POSITION, struct.pack('<h', int(value)))
