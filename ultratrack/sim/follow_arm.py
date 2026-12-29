#!/usr/bin/env python3
"""The improved Wide/Tracking as ARM code (ultratrack/follow/, built by ultratrack/follow/build.sh) in the unpacked 4.41 image, in memory only. See docs/port.md.

  patches()   {address: bytes} for session.Camera
  Camera      session.Camera with it; .added: instructions of the added code per live frame
  Reference   the Python prototype it was made from, on the same 4:2:2 pictures
  Direct      its C functions called one by one
"""
import glob, os, struct, sys, types
import numpy as np
from unicorn import UC_HOOK_BLOCK, UC_HOOK_CODE
from unicorn import arm_const as A
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arm_movement, chase, point_choice, session, tracker

BUILT, SOURCE = os.path.join(tracker.W, 'follow'), os.path.join(tracker.W, '..', 'ultratrack', 'follow')
LOW, LOW_LEN = 0x21000, 0x1f000                 # up to 0x40000: where all/ puts our code
STATE, STATE_LEN = 0x170000, 0x70000
SHAPES = {'16:9': 1, '3:2': 2, '1:1': 3}
WIDE, SMALL = chase.IMAGES + chase.IMAGE_LEN, chase.IMAGES + 2 * chase.IMAGE_LEN
KIND = os.environ.get('FOLLOW', 'plain')        # or neon; neon-0, neon-1: that entry of the menu is Fuji's own

def reference():
    """ultratrack/sim/guard.py, the prototype this was made from, as a module of its own."""
    if 'guard_reference' not in sys.modules:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'guard.py')) as f:
            code = f.read()
        m = sys.modules['guard_reference'] = types.ModuleType('guard_reference')
        m.__file__ = os.path.abspath(__file__)
        exec(compile(code, 'guard.py', 'exec'), m.__dict__)
    return sys.modules['guard_reference']

def read(name):
    with open(os.path.join(BUILT, name), 'rb') as f:
        return f.read()

def symbols(kind=KIND):
    return {n: int(a, 16) for a, _, n in map(str.split, read(kind + '.sym').decode().splitlines())}

def check_build():
    made = {n: h for h, n in map(str.split, read('follow.sha256').decode().splitlines())}
    paths = [os.path.join(BUILT, f'{k}.{e}') for k in ('plain', 'neon', 'neon-0', 'neon-1', 'measure', 'near', 'near-plain', 'near-measure', 'straight') for e in ('bin', 'sym')] + [os.path.join(SOURCE, n) for n in os.listdir(SOURCE)] + glob.glob(os.path.join(tracker.W, '..', 'measure', '*.c'))
    now = {os.path.basename(p): arm_movement.hashlib.sha256(open(p, 'rb').read()).hexdigest() for p in paths}
    if made != now:
        raise ValueError('the built code does not belong to the sources, run ultratrack/follow/build.sh')

def unpack422(b, w):
    b = np.frombuffer(b, np.uint8).reshape(-1, w * 2)
    out = np.empty((len(b), w, 3), np.uint8)
    out[:, 0::2, 0], out[:, 1::2, 0] = b[:, 0::4], b[:, 1::4]
    out[..., 1], out[..., 2] = np.repeat(b[:, 2::4], 2, 1), np.repeat(b[:, 3::4], 2, 1)
    return out

def as_camera(image, band=0):
    """(320 wide, 160 wide) float pictures as the camera's 4:2:2 format has them: two pixels share their colour."""
    img = chase.add_bands(image, 0, band)
    return tuple(unpack422(chase.pack422(chase.scale_image(img, w)), w).astype(np.float32) for w in (320, 160))

HOOKS = {0x189d91c: (0xe5d58000, 'hook_search', False), 0x189e1e0: (0xe59b9008, 'hook_searched', False), 0x1894648: (0xebd16cb0, 'hook_result', True),
         0x18936b8: (0xebfffc7c, 'on_start', True), 0x1885260: (0xebffbff0, 'on_press', True), 0x18853bc: (0xebffbf99, 'hook_rescan', True)}
CHOICES = {0x18b14d4: (0xe92d4ff0, 'hook_choose', False), 0x18ae18c: (0xeb0029e1, 'on_track', True),
           0x17aee20: (0xeb003e86, 'on_window', True), 0x17728a4: (0xebffdc66, 'on_result', True), 0x176db0c: (0xebffefcc, 'on_result', True), 0x17b72f0: (0xeb014718, 'on_plan', True)}    # in the AF task: which points may be used
AT_INFINITY = 0xd1ce48
IN_LENS_UNITS = 0xd1f0b0    # from the record's units, which are those of the present aperture
PUBLISH = 0x1769a44         # gives a request's result to the camera
BOXES = {0x1769eb8: (0xebd5e5c9, 'hook_one_box', True), 0x1787bb8: (0xebd56e89, 'hook_one_box', True), 0x17af4dc: (0xebd4d040, 'hook_one_box', True),
         0x17af558: (0xebd4d021, 'hook_one_box', True), 0x17af59c: (0xebd4d010, 'hook_one_box', True)}       # one box or a group
MEASURED = {0x1893230: (0xe12fff33, 'hook_handler', True), 0x188422c: (0xe12fff33, 'hook_event', True),
            0x1770444: (0xebffe0c0, 'on_request', True)}         # kind measure
CHOICE, DRIVE, MOVIE_VIEW = 0x119357c, 0x119f25c, 0x1cfb269
SHARED, TOLD = ('pressed', 'rescanned', 'missed', 'sure', 'active', 'choice', 'followed', 'told_count', 'told'), 64          # words of struct shared (follow.h)
READS = 32
MEASURE = ('marked', 'count', 'ticks', 'is_frame', 'is_start', 'press', 'frames', 'most', 'sum', 'ours', 'began', 'start', 'dropped_before', 'dropped', 'missed',
           'half', 'records', 'first', 'last', 'refused', 'held')                                                                   # words of m in measure/measure.c, before its texts
SEARCHES = ('held', 'searched', 'asked', 'asked_count', 'clock', 'size')        # the words behind the readings
SEARCHES = ('held', 'searched', 'asked', 'asked_count', 'clock', 'size', 'changed')        # the words behind the readings; `changed` in kind straight only
OURS = {'look', 'distance', 'restart', 'movement', 'near', 'take', 'unseen', 'speed', 'centre', 'peak'}      # the parts of guard that are in the C code

def patches(kind=KIND):
    check_build()
    sym, (base, d) = symbols(kind), arm_movement.image()
    if arm_movement.hashlib.sha256(d).hexdigest() != arm_movement.IMAGE_SHA256:
        raise ValueError('the image is not firmware 4.41')
    out = {sym['CODE']: read(kind + '.bin')}
    for at, (old, name, link) in (HOOKS | CHOICES | BOXES | (MEASURED if kind.endswith('measure') else {})).items():
        if struct.unpack_from('<I', d, at - base)[0] != old:
            raise ValueError(f'unexpected instruction at {at:#x}')
        out[at] = arm_movement.jump(at, sym[name], link)
    return out

class Camera(session.Camera):
    """choice: 1 ULTRATRACK."""
    def __init__(s, point=(6, 3), kind=KIND, measure=False, choice=0, **kw):
        s.added, s.lowest, s.sym, code = [], 1 << 32, symbols(kind), patches(kind)
        super().__init__(point, **kw)
        s.uc.mem_map(LOW, LOW_LEN)
        s.uc.mem_map(STATE, STATE_LEN)
        for a, b in code.items():
            s.uc.mem_write(a, b)
        s.uc.ctl_flush_tb()
        s.choose(choice)
        if measure:
            s.uc.hook_add(UC_HOOK_BLOCK, s._added, begin=s.sym['CODE'], end=s.sym['CODE_END'] - 1)

    def choose(s, entry):
        """In the menu. 1 ULTRATRACK, which is 0 in the settings, 0 WIDE/TRACKING."""
        s.write(CHOICE, 'B', 1 - entry)

    def _added(s, uc, addr, size, _):
        s.added[-1] += chase.instructions(uc, addr, size)
        s.lowest = min(s.lowest, uc.reg_read(A.UC_ARM_REG_SP))

    readings = None, {}                         # as Guard.measured: time, {point: (quality, position)}

    def measured(s, time, points):
        s.readings = time, points

    def live_frame(s, frame):
        s.added.append(0)
        r = super().live_frame(frame)
        s.state = struct.unpack('<5I', s.uc.mem_read(s.sym['shared'], 20))
        time, points = s.readings
        q, d = points.get(session.nearest_point(r.x, r.y), (2, 0)) if time is not None and int(round(time)) == s.now else (2, 0)
        if q < 2 and s.following and not s.missed:                  # what on_choose() in wait.c does with the record of this frame
            at = s.sym['shared'] + 4 * (len(SHARED) - 1 + TOLD)
            n = s.read(at, 'I')
            s.uc.mem_write(at + 4 + 12 * (n % READS), struct.pack('<Iii', int(s.now), d, point_choice.DEPTH))
            s.write(at, 'I', n + 1)
        return r

    @property
    def missed(s): return bool(s.state[2])
    @property
    def sure(s): return bool(s.state[3])

class Reference(reference().Guard):
    """The prototype with the parts that are ported, fed with what the camera's picture format leaves."""
    fixed_band = None           # for frames that have their black rows drawn in
    def new_frame(s, camera, image):
        s.band = chase.BANDS[camera.picture] if s.fixed_band is None else s.fixed_band
        s.image, s.small = as_camera(image, s.band)
        r = reference()                                                             # from here on as in Guard.new_frame
        s.movement = s.movement or r.Moved(s.band)
        s.movement.new_frame(camera, image, s.small)
        light = s.movement.light
        s.pace, s.then = 0. if s.then is None else float(np.hypot(*light.shift)) / max(camera.now - s.then, 1), camera.now
        s.swung = camera.now if s.pace >= r.FAST else s.swung
        s.rivals = [v + light.shift + light.back for v in s.rivals]
        s.shaken = s.shaken or light.trusted is not None or light.empty is not None or any(light.back)
        if s.looks:
            s.looks.lit(s.level())

class ReferenceCamera(reference().GuardedCamera):
    def __init__(s, *a, **kw):
        super().__init__(*a, prototype=Reference(tuple(p for p in reference().PARTS if p in OURS)), **kw)

class Choice(point_choice.Choice):
    """The original choice of the focus point with ultratrack/follow/wait.c in it, for a follower whose results are made up: `sure` for the record's frame."""
    ROOM = tracker.STACK + 0x800
    ENTRY = 0x18ae184                           # all callers of the tracker come through here
    KINDS, PRESENT = 0x1d20c84, 0x1b1d78c       # of the requests, 0x2c bytes each; which one is the present one
    PICK = 0x1d150c0                            # of the sensor stage: its quality (0, 1; 2 none), and behind it the place
    def __init__(s, kind=KIND, **kw):
        super().__init__(**kw)
        uc, s.sym, s.sure, s.told, s.heard = s.e.uc, symbols(kind), True, 0, 1000
        uc.mem_map(LOW, LOW_LEN)
        uc.mem_map(STATE, STATE_LEN)
        for a, b in patches(kind).items():
            uc.mem_write(a, b)
        s.e.stubs[IN_LENS_UNITS] = lambda _: uc.reg_read(A.UC_ARM_REG_R0), ''       # needs a lens's data
        s.e.stub(IN_LENS_UNITS)
        uc.ctl_flush_tb()
        s.press(1000)

    def shared(s, name, value=None):
        word = SHARED.index(name) if name in SHARED else len(SHARED) - 1 + TOLD + 1 + 3 * READS + SEARCHES.index(name)
        at = s.sym['shared'] + 4 * word
        return s.e.read(at, 'I') if value is None else s.e.write(at, 'I', value)

    def infinity(s, place):
        """What the lens says is its place for infinity (0xd1ce48)."""
        s.e.stubs[AT_INFINITY] = place & 0xffffffff, ''
        s.e.stub(AT_INFINITY)
        s.e.uc.ctl_flush_tb()

    def press(s, time, started=True):
        """0x1655, and the start message of the follower."""
        s.shared('pressed', time << 1 | 1)
        s.shared('size', 4096)
        if started:
            s.e.write(session.FOLLOW, 'B', 1)           # the frame task's word for it, until 0x1656
            s.shared('active', 1)
            s.shared('followed', time << 1 | 1)

    def request(s, kind):
        s.e.write(s.KINDS + 0x2c * s.e.read(s.PRESENT, 'B'), 'B', kind)

    def tell(s, time, sure):
        """The follower's result for the frame of this time."""
        s.e.write(s.sym['shared'] + 4 * SHARED.index('told') + 4 * (s.told % TOLD), 'I', time << 1 | sure)
        s.shared('clock', s.shared('clock') + min(time - s.heard, 250))             # choose.c
        s.heard = time
        s.told += 1
        s.shared('told_count', s.told)

    def step(s, time, *a, lost=False, **kw):
        if s.sure is not None:
            s.tell(time, s.sure and not lost)
        return super().step(time, *a, lost=lost, **kw)

    def centre(s, follower):
        """As the code finds it: with the original's rule in it."""
        at = s.ROOM
        s.place(follower)
        s.e.write(at, 'I', follower[0]), s.e.write(at + 4, 'I', follower[1])
        s.e.call(s.sym['on_window'], 0, at)
        return s.e.read(at, 'I'), s.e.read(at + 4, 'I')

    @property
    def in_focus(s):
        at = s.ROOM
        if PUBLISH not in s.e.stubs:
            s.e.stubs[PUBLISH] = 0, ''
            s.e.stub(PUBLISH)
        s.e.write(at, 'I', (0 if s.ok else 2) << 16)
        s.e.call(s.sym['on_result'], at)
        return s.e.read(at + 2, 'B') == 0

    @property
    def refused(s):
        """The points of the last record that the choice might not use."""
        r = s.record()
        return {p for k, p in enumerate(s.window_points(s.args[1])) if s.args[2][p][0] < 2 and s.e.read(r + 0xc4 + k * 0x68, 'B') == 2}

class Direct(tracker.Emulator):
    ROOM = tracker.STACK + 0x1000               # for what the functions are given and give back
    def __init__(s, kind=KIND):
        super().__init__()
        check_build()
        s.uc.mem_map(LOW, LOW_LEN)
        s.uc.mem_map(STATE, STATE_LEN)
        s.uc.mem_map(chase.IMAGES, chase.IMAGE_LEN * 5)
        s.sym = symbols(kind)
        s.uc.mem_write(s.sym['CODE'], read(kind + '.bin'))

    def __call__(s, name, *args):
        r = s.call(s.sym[name], *args, limit=100_000_000)
        return r

    def open(s, image, picture='3:2'):
        img = chase.add_bands(image, 0, chase.BANDS.get(picture, 27))
        for at, w in (WIDE, 320), (SMALL, 160):
            s.uc.mem_write(at, chase.pack422(chase.scale_image(img, w)))
        s('open_picture', WIDE, SMALL, SHAPES[picture])

    def light(s):
        """(there is an older picture, level, shift, shift before, back, unsure)"""
        v = struct.unpack('<II6iI', s.uc.mem_read(s.sym['light'], 36))
        return v[0], v[1] / 65536, v[2:4], v[4:6], v[6:8], bool(v[8])

    def call_with(s, addr, *args):
        """Like call(), also with more than four arguments: the others lie where the stack begins."""
        s.uc.mem_write(tracker.STACK + tracker.STACK_LEN - 0x100, struct.pack(f'<{len(args) - 4}I', *(v & 0xffffffff for v in args[4:])))
        return s.call(addr, *args[:4], limit=100_000_000)
