#!/usr/bin/env python3
"""UltraTrack's building blocks as camera code (ultratrack/follow/ultra*.c, built by ultratrack/follow/build.sh) in Unicorn, beside the Python they were made from.

While a scene is followed by the Python (anchor.py), Beside does every call of a block a second time with the ARM code and compares the results: they have to be
equal. The Python gets the pictures as the camera has them, in 4:2:2.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/ultra_arm.py [cases ...] [--first 0] [--seeds 1] [--kind neon|plain] [--jobs 3] [--equal]

Per block: calls that were compared, instructions at the most and on average (thousands), and what cost.py says for the same calls.
"""
import argparse, collections, dataclasses, os, re, struct, sys
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import anchor, blob, chase, follow_arm, grown, press, shown, tracker, ultra
from unicorn import UC_HOOK_BLOCK
from unicorn import arm_const as A

WIDTHS = 320, 160, 80, 40
ROOM = follow_arm.Direct.ROOM
STACK_ROOM = 0x4000                             # of the simulated stack, filled with 0xa5 to see how much is used
SHAPES = {(60, 0): 1, (27, 0): 2, (27, anchor.SIDE): 3}
CASES = ['turn:hard:200', 'reversal:hard:80', 'runner:hard:50', 'walkhidden:hard:800', 'nodetail:0', 'flat:plain:10', 'smallwalk:hard:16+press', 'crossing:hard:15',
         'dullwalk:plain:3', 'bird:clear:25:0.5+press', 'bird:trees:45+press', 'bird:cloud:25', 'bird:pair:25', 'bird:tones:45', 'bird:clear:215', 'photo:belfast_farmhouse.0:120+press', 'photo:suburban_football_field.3:60']

def as_camera(levels):
    """The reduced pictures as the camera has them: two pixels share their colour."""
    return {w: follow_arm.unpack422(chase.pack422(a.astype(np.uint8)), w) for w, a in levels.items()}

class Ultra(follow_arm.Direct):
    def __init__(s, kind='neon', count=False):
        super().__init__(kind)
        s.instructions, s.lowest = 0, 1 << 32
        s.uc.mem_write(tracker.STACK + tracker.STACK_LEN - 0x100 - STACK_ROOM, b'\xa5' * STACK_ROOM)
        # rubbish in all our memory: nothing may rely on what a press before left there. But the camera clears it once at the start, and `nothing` (two_rows) stays 0
        s.uc.mem_write(s.sym['ULTRA'], np.random.default_rng(1).integers(0, 256, s.sym['ULTRA_END'] - s.sym['ULTRA']).astype(np.uint8).tobytes())
        for n in s.sym:
            if n.startswith('nothing'):
                s.uc.mem_write(s.sym[n], bytes(1344))
        s.before = s.others()
        if count:
            s.uc.hook_add(UC_HOOK_BLOCK, s._count)

    def _count(s, uc, addr, size, _):
        s.instructions += chase.instructions(uc, addr, size)
        s.lowest = min(s.lowest, uc.reg_read(A.UC_ARM_REG_SP))

    def others(s):
        """Our code and all memory of ours that isn't UltraTrack's: its blocks may not change a byte of it but the side of the square, which is handed over there."""
        low, end, side = s.sym['ULTRA'], s.sym['ULTRA_END'], s.sym['square_side']
        return [bytes(s.uc.mem_read(a, n)) for a, n in ((follow_arm.LOW, side - follow_arm.LOW), (side + 4, follow_arm.LOW + follow_arm.LOW_LEN - side - 4), (follow_arm.STATE, low - follow_arm.STATE), (end, follow_arm.STATE + follow_arm.STATE_LEN - end))]

    def stack(s):
        """Bytes of stack written to so far, without counting anything: down to the last byte that is not as __init__ left it."""
        top = tracker.STACK + tracker.STACK_LEN - 0x100
        used = np.flatnonzero(s.array(top - STACK_ROOM, (STACK_ROOM,), 'u1') != 0xa5)
        return STACK_ROOM - int(used[0])

    def run(s, name, *args):
        """(result as a signed number, instructions)."""
        s.instructions = 0
        r = s.call_with(s.sym[name], *map(int, args)) if len(args) > 4 else s(name, *map(int, args))
        return r - (r >> 31 << 32), s.instructions

    def open(s, pyramid):
        """anchor.Pyramid of as_camera() pictures."""
        for k, w in enumerate(WIDTHS):
            at = chase.IMAGES + chase.IMAGE_LEN * (k + 1)
            s.uc.mem_write(at, chase.pack422(pyramid.level[w].astype(np.uint8)))
            s.put(ROOM + 4 * k, at)
        s.run('open_pyramid', ROOM, SHAPES[pyramid.band, pyramid.side])

    def put(s, at, *v):
        s.uc.mem_write(at if isinstance(at, int) else s.sym[at], struct.pack(f'<{len(v)}i', *map(int, v)))

    def ints(s, at, n):
        """n words from an address or the start of a variable on."""
        return struct.unpack(f'<{n}i', s.uc.mem_read(at if isinstance(at, int) else s.sym[at], 4 * n))

    def read_distance(s, count, near, lens, depth):
        """The last of so many readings of the subject's distance, from infinity on, as wait.c tells them, and where the lens is."""
        if not count:
            return
        assert s.others() == s.before
        table, shared = s.read(tracker.CFG_PTR, 'I'), s.sym['shared']
        for at, v in (0x1d0348c, 3), (table + 0x1a0317 + 2 * 3, 500), (0x11830a6, 500 + (near if lens is None else lens)):                              # the zoom's step; the lens's place for infinity there, as in size_arm.py
            s.uc.mem_write(at, struct.pack('<h', v))
        s.put(shared + READ_COUNT, count)
        for k, v in (1, 500 + near), (2, depth):
            s.put(shared + READ_COUNT + 4 + 12 * ((count - 1) % 32) + 4 * k, v)
        s.before = s.others()

    def array(s, at, shape, kind):
        d = np.dtype(kind)
        return np.frombuffer(bytes(s.uc.mem_read(at, int(np.prod(shape)) * d.itemsize)), d).reshape(shape)

SCENE = 'last', 'key', 'kx', 'ky', 'set', 'x', 'y', 'frames', 'skipped', 'places', 'noise', 'rich', 'sparse', 'torn', 'quality'      # words of struct scene
SET = 160 * 106 + 16 + 4 * 4 + 4          # bytes of struct detail; the last word points to its smaller pictures

READ_COUNT = 288                    # in struct shared, follow.h; behind it the readings
LOOKS, LOOK_BYTES = tracker.STACK + 0x10000, 44 + 3 * (14 ** 2 + 22 ** 2 + 11 ** 2) + 1 + 2 * 2 * 34 + 2 * 4 * 3 + 2 * 3 + 6 + 1024      # struct appearance: x, y, light, kept[2], scale[3][2], samples, stayed, made, sum, least, greatest, packed
AREAS = 0, 2 * (33 * 33 * 9 + 8), 0                   # bytes in union scratch where surface() leaves the costs of the three areas

SPOT = 'r', 'mass', 'dx', 'dy', 'even', 'every', 'rough', 'tone', 'tone_cb', 'tone_cr', 'toned', 'light', 'mate_x', 'mate_y', 'mate_time', 'mate_vx', 'mate_vy', 'mate_count'     # words of struct blob, the last six only if not FLOCK
TRACKER = ('x', 'y', 'state', 'px', 'py', 'vx', 'vy', 'ux', 'uy', 'steady_x', 'steady_y', 'course_x', 'course_y', 'ahead_x', 'ahead_y', 'ahead_set', 'ghost_x', 'ghost_y', 'ghost_set', 'trial_x', 'trial_y', 'trial_set',
           'time', 'dt', 'gap', 'lit_at', 'lit_x', 'lit_y', 'lit_seen', 'middle', 'agreed', 'still', 'walked', 'part', 'whole', 'adrift', 'known', 'unseen', 'seen_at', 'pressed', 'tried', 'gone', 'sure_at', 'own', 'turned', 'renewed', 'changed', 'kept_for', 'slow',
           'shift_x', 'shift_y', 'plain')            # words of struct tracker
SIZE = 'total', 'rate', 'base', 'taken', 'detail', 'mean', 'time', 'missed', 'steady', 'wants', 'cost', 'fits'
BLURRED = 'soft', 'behind', 'again', 'near', 'heard', 'tried', 'detail in full', 'its mean', *('found of the search',) * 4          # words of struct blurred
SPOTS, SPOT_BYTES = tracker.STACK + 0x18000, 4 * 18
FLOCK_BYTES = 4 * (6 * 7 + 2)           # struct flock

def same(what, a, b):
    """The same for arrays."""
    if a.shape != b.shape or (a != b).any():
        at = np.argwhere(a != b) if a.shape == b.shape else []
        raise AssertionError(f'{what}: {len(at)} of {a.size} differ, first at {tuple(map(int, at[0])) if len(at) else (a.shape, b.shape)}: Python {a[tuple(at[0])] if len(at) else ""}, ARM code {b[tuple(at[0])] if len(at) else ""}')

def equal(what, a, b):
    if a != b:
        raise AssertionError(f'{what}: Python {a}, ARM code {b}')

class Beside:
    """with Beside(): each block of the Python that is called is also run as ARM code, and the results compared."""
    def __init__(s, kind='neon', count=False, only=None):
        s.how = kind, count
        s.arm, s.only, s.old, s.pyramid, s.whole = Ultra(kind, count), only, [], None, None
        s.depth = s.spent = 0
        s.after_blur = kind.startswith('near')          # these are built with it, ultratrack/follow/build.sh
        s.calls = collections.defaultdict(list)         # block: [(instructions, cost.py's number)]

    def __enter__(s):
        s.was, grown.AFTER_BLUR, blob.FLOCK = (grown.AFTER_BLUR, blob.FLOCK), s.after_blur, s.after_blur
        for name in dir(s):
            if name.startswith('of_') and (s.only is None or name[3:].split('_')[0] in s.only):
                getattr(s, name)()
        return s

    def __exit__(s, *_):
        grown.AFTER_BLUR, blob.FLOCK = s.was
        for of, name, f in reversed(s.old):
            setattr(of, name, f)
        s.old.clear()

    def put_beside(s, of, name, second):
        """second(result, cost.py's number or None, *arguments) runs after the original."""
        f = of.__dict__[name] if isinstance(of, type) else getattr(of, name)
        s.old.append((of, name, f))
        def both(*a, **kw):
            s.depth += 1
            r = f(*a, **kw)
            s.depth -= 1
            second(r, *a, **kw)
            return r
        setattr(of, name, both)

    def shadow(s, of, name, before, second):
        """The same with what before(*arguments) returned as the first argument of second."""
        f = of.__dict__[name]
        s.old.append((of, name, f))
        def both(*a, **kw):
            b = before(*a, **kw)
            s.depth += 1
            r = f(*a, **kw)
            s.depth -= 1
            second(b, r, *a, **kw)
            return r
        setattr(of, name, both)

    def run(s, block, name, *args, cost=0):
        r, n = s.arm.run(name, *args)
        s.calls[block].append((n, cost))
        s.spent += n * (not s.depth)            # what is called inside of another block is in that one already
        return r

    def open(s, pyramid):
        if pyramid is not s.pyramid:
            s.arm.open(pyramid)
            s.pyramid = pyramid

    # the scene's shift --------------------------------------------------------------------------------
    def of_scene(s):
        arm = s.arm
        def begun(_, m):
            arm.run('begin_scene')
        def moved(r, m, pyramid, at=None, bridge=False):
            s.open(pyramid)
            arm.put(arm.sym['scene'] + 4 * SCENE.index('places'), s.places)
            if at:
                arm.put(ROOM + 32, *at)
            s.run('scene', 'move_scene', ROOM + 32 if at else 0, bridge, ROOM + 48, cost=m.ops)
            equal('shift', tuple(map(int, r)), arm.ints(ROOM + 48, 3))
            compare(m)
        def compare(m):
            c = dict(zip(SCENE, arm.ints('scene', len(SCENE))))
            for n in ('skipped', 'noise', 'rich', 'torn', 'kx', 'ky') + ('sparse',) * hasattr(m, 'sparse') + ('quality',) * hasattr(m, 'quality'):
                equal(n, int(getattr(m, n)), c[n])
            equal('before', tuple(map(int, m.before[1:])) if m.before else None, (c['x'], c['y'], c['frames']) if c['set'] else None)
            for what, number, sets in ('last', c['last'], m.last), ('before', c['set'], m.before and m.before[0]), ('key', c['key'], {160: m.key}):
                own = arm.sym['kept'] + (number - 1) * SET
                for (w, at) in ((160, 0), (80, 0), (40, 80 * 52)):
                    if sets and sets.get(w) is not None:
                        same(f'{what} {w}', sets[w], arm.array(own if w == 160 else arm.ints(own + SET - 4, 1)[0] + at, sets[w].shape, 'i1'))
        def before(m, *a, **kw):
            s.places = m.places
            return step(m, *a, **kw)
        step = anchor.SceneMotion.step
        s.put_beside(anchor.SceneMotion, '__init__', begun)
        s.old.append((anchor.SceneMotion, 'step', step))
        anchor.SceneMotion.step = before
        s.put_beside(anchor.SceneMotion, 'step', moved)
        def relit(_, m, k):
            arm.run('relight_scene', k)
            compare(m)
        s.put_beside(anchor.SceneMotion, 'relit', relit)

    # the looks ----------------------------------------------------------------------------------------
    def put_look(s, slot, look):
        """The look as the ARM code took it, at a place of the test's."""
        at = LOOKS + LOOK_BYTES * slot
        if look.at_frame is not s.pyramid:
            look.at_frame, look.arm = s.pyramid, struct.pack('<2i', look.x, look.y) + look.arm[8:12] + bytes(8) + look.arm[20:]        # as carry_look() does
        s.arm.uc.mem_write(at, look.arm)
        return at

    def got_look(s, slot, look):
        look.at_frame = s.pyramid
        look.arm = bytes(s.arm.uc.mem_read(LOOKS + LOOK_BYTES * slot, LOOK_BYTES))

    def of_looks(s):
        arm, T, spent = s.arm, anchor.Tracker, lambda t, *_, **kw: sum(t.spent.values())
        def taken(_, look, pyramid, x, y, light=anchor.ONE):
            s.open(pyramid)
            s.run('take', 'take_look', LOOKS, x, y, light)
            s.got_look(0, look)
            equal('look', look.arm[:12] + look.arm[20:44], struct.pack('<9i', x, y, light, *(v for w in (320, 160, 80) for v in look.scale[w])))
            at = 44
            for w in (320, 160, 80):
                a = look.wide[w]
                equal(f'samples {w}', a.transpose(2, 0, 1).astype(np.uint8).tobytes(), look.arm[at:at + a.size])
                at += a.size
        s.put_beside(anchor.Look, '__init__', taken)
        def ready(t):
            s.open(t.pyramid)
            arm.put('picture_light', t.light)
            arm.put(arm.sym['scene'] + 4 * SCENE.index('noise'), t.scene.noise)
        def expected(t):
            prior = t.t.prior if t.gap < 80 or t.tones.r else t.t.prior // 2
            arm.put('expected', t.ex, t.ey, t.vx, t.vy, prior, t.doubt)
        def surface(_, r, t, look, scale, x, y, rx, ry, loose=False):
            ready(t)
            area = (anchor.INNER, anchor.OUTER, anchor.WIDE).index(scale)
            arm.run('surface', s.put_look(0, look), area, x, y, rx, ry, loose, ROOM + 32)
            left, top, n = *arm.ints(ROOM + 32, 2), r[0].shape[2]
            c = arm.array(arm.sym['scratch'] + AREAS[area], (2 * ry + 1, 2 * rx + 1, n), '<u2')
            equal('corner', r[1:], (left, top))
            same('costs', c, r[0])
        if s.only and 'looks' in s.only:                # else inside of what follows
            s.shadow(T, 'surface', lambda *_, **kw: 0, surface)
        def joint(before, r, t, look, x, y, reach, loose=False):
            ready(t)
            n = 2 * reach + 1
            s.run('joint loose' if loose else 'joint', 'joint', s.put_look(0, look), x, y, reach, loose, ROOM + 0x1000, ROOM + 32, cost=spent(t) - before)
            s.got_look(0, look)
            equal('joint corner', r[1:], arm.ints(ROOM + 32, 2))
            same('joint', r[0], arm.array(ROOM + 0x1000, (n, n), '<u2'))
        s.shadow(T, 'joint', spent, joint)
        def around(before, r, t, x, y, reach):
            before, doubt = before
            ready(t)
            doubt, t.doubt = t.doubt, doubt
            expected(t)
            t.doubt = doubt
            a = s.put_look(0, t.first)
            b = a if t.recent is t.first else s.put_look(1, t.recent)
            s.run('look_around', 'look_around', a, b, x, y, reach, ROOM + 32, cost=spent(t) - before)
            equal('look_around', tuple(map(int, r)) + (int(t.doubt),), arm.ints(ROOM + 32, 5) + arm.ints(arm.sym['expected'] + 20, 1))
        s.shadow(T, 'look_around', lambda t, *_: (spent(t), t.doubt), around)
        def far(before, r, t, wide):
            ready(t)
            expected(t)
            a = s.put_look(0, t.first)
            b = a if t.recent is t.first else s.put_look(1, t.recent)
            side = t.unseen % 3 if t.gap >= t.t.search_after or t.adrift else 0
            n = s.run('far_places', 'far_places', a, b, *wide, side, t.adrift, ROOM + 32, cost=spent(t) - before)
            equal('far_places', tuple(v for o in r for v in o), arm.ints(ROOM + 32, 2 * n))
        s.shadow(T, 'far_places', spent, far)
        def partly(before, r, t, look, x, y, reach, strips=True):
            ready(t)
            s.run('partly', 'partly', s.put_look(0, look), x, y, reach, strips, *t.course, t.time - t.whole <= t.t.briefly, ROOM + 32, cost=spent(t) - before)
            equal('partly', tuple(map(int, r)), arm.ints(ROOM + 32, 4))
        s.shadow(T, 'partly', spent, partly)
        def slipped(before, r, t, near, seen):
            ready(t)
            found = s.run('slipped', 'slipped', s.put_look(0, t.first), *near[1:2], *near[3:], seen, ROOM + 32, cost=spent(t) - before)
            equal('slipped', tuple(map(int, r)) if r else None, arm.ints(ROOM + 32, 5) if found else None)
        s.shadow(T, 'slipped', spent, slipped)
        def left(before, r, t):
            ready(t)
            equal('left', bool(r), bool(s.run('left', 'left_behind', s.put_look(0, t.origin), t.px, t.py, cost=spent(t) - before)))
        s.shadow(T, 'left', spent, left)
        def unlike(before, r, t, x, y):
            ready(t)
            equal('unlike_first', r, s.run('unlike', 'unlike_look', s.put_look(0, t.first), x, y, cost=spent(t) - before))
        s.shadow(T, 'unlike_first', spent, unlike)

    # the spots ----------------------------------------------------------------------------------------
    def put_spot(s, slot, b):
        """The spot (or the tones) as the ARM code has it, at a place of the test's. What the tracker writes into it is taken over."""
        at = SPOTS + SPOT_BYTES * slot
        v = list(struct.unpack('<18i', b.arm))
        v[0], v[2], v[3], v[11] = b.r, b.dx if b.r else v[2], b.dy if b.r else v[3], anchor.ONE
        s.arm.uc.mem_write(at, struct.pack('<18i', *v))
        s.arm.put('picture_light', b.lit)
        if blob.FLOCK and type(b) is blob.Blob and b.r:
            f = [int(v) for m in b.mates for v in dataclasses.astuple(m)]
            s.arm.put('flock', *f, *[0] * (42 - len(f)), len(b.mates), int(b.least))
        arm_tones = getattr(b, 'arm_tones', None)
        if arm_tones:
            s.arm.uc.mem_write(s.arm.sym['tones'], arm_tones)
        return at

    def got_spot(s, slot, b):
        b.arm = bytes(s.arm.uc.mem_read(SPOTS + SPOT_BYTES * slot, SPOT_BYTES))
        if isinstance(b, blob.Tones):
            b.arm_tones = bytes(s.arm.uc.mem_read(s.arm.sym['tones'], 6 * 1024))
        v = dict(zip(SPOT, struct.unpack('<18i', b.arm)))
        equal('r', int(b.r), v['r'])
        if not b.r:
            return
        for n in ('mass', 'dx', 'dy', 'even') + ('every',) * (type(b) is blob.Blob):
            equal(n, int(getattr(b, n)), v[n])
        equal('rough', -1 if b.rough is None else int(b.rough), v['rough'])
        if type(b) is blob.Blob:
            equal('tone', [int(t) for t in b.tone], [v['tone'], v['tone_cb'], v['tone_cr']])
            if not blob.FLOCK:
                m = b.mate
                equal('mate', tuple(map(int, dataclasses.astuple(m)[:6])) if m else 0, tuple(v[n] for n in SPOT[12:]) if m else v['mate_count'])
                return
            f = s.arm.ints('flock', FLOCK_BYTES // 4)
            equal('the others', [tuple(map(int, dataclasses.astuple(m))) for m in b.mates], [tuple(f[7 * k:7 * k + 7]) for k in range(f[42])])
            equal('least', int(b.least), f[43])
        else:
            for k, a in enumerate((b.own, b.other, b.table)):
                same('tones', np.asarray(a), np.frombuffer(b.arm_tones, '<u2')[k * 1024:][:1024])

    def of_spots(s):
        arm, B, T = s.arm, blob.Blob, blob.Tones
        def made(before, _, b, pyramid, x, y, most=blob.SIZES[-1]):
            s.open(pyramid)
            arm.put('picture_light', anchor.ONE)
            s.run('Blob', 'new_blob', SPOTS, x, y, most, cost=b.ops)
            if blob.FLOCK:
                arm.run('begin_flock', SPOTS)
            s.got_spot(0, b)
        s.shadow(B, '__init__', lambda *_, **kw: 0, made)
        def toned(before, _, t, pyramid, x, y, b):
            s.open(pyramid)
            s.run('Tones', 'new_tones', SPOTS + SPOT_BYTES, x, y, s.put_spot(0, b), cost=t.ops)
            s.got_spot(1, t)
        s.shadow(T, '__init__', lambda *_: 0, toned)
        def ready(b, pyramid, *_):
            s.put_spot(int(isinstance(b, T)), b)
            return b.ops
        def found(before, r, b, pyramid, x, y, reach, *also):
            s.open(pyramid)
            k = int(isinstance(b, T))
            if not k and blob.FLOCK:
                arm.put(arm.sym['scene'] + 4 * 11, int(bool(b.rich)))
            ok = s.run(type(b).__name__ + '.find', 'find_spot', SPOTS + SPOT_BYTES * k, x, y, reach, *(also or (x, y)), b.time or 0, ROOM + 32, cost=b.ops - before)
            equal('found', bool(r), bool(ok))
            if r:
                equal('spot', tuple(map(int, (r.x, r.y, r.mass, r.ring, *r.core) + (r.merged,) * blob.FLOCK)), arm.ints(ROOM + 32, 6 + blob.FLOCK))
            s.got_spot(k, b)
        s.shadow(B, 'find', ready, found)
        def there(before, r, b, pyramid, x, y):
            s.open(pyramid)
            equal('there', bool(r), bool(s.run('there', 'spot_there', SPOTS + SPOT_BYTES * int(isinstance(b, T)), x, y, cost=b.ops - before)))
        s.shadow(B, 'there', ready, there)
        def learnt(before, _, t, pyramid, x, y, seen):
            s.open(pyramid)
            s.run('learn', 'learn_tones', SPOTS + SPOT_BYTES, x, y, seen, cost=t.ops - before)
            s.got_spot(1, t)
        s.shadow(T, 'learn', ready, learnt)
        def took(before, _, b, spot):
            k = int(isinstance(b, T))
            arm.put(ROOM + 32, spot.x, spot.y, spot.mass, spot.ring, *spot.core, int(spot.merged))
            if not k and blob.FLOCK:
                arm.put(arm.sym['scene'] + 4 * 11, int(bool(b.rich)))
            s.run('took', 'took_spot', SPOTS + SPOT_BYTES * k, ROOM + 32)
            s.got_spot(k, b)
        s.shadow(B, 'took', lambda b, _: s.put_spot(int(isinstance(b, T)), b), took)

    # the half press -----------------------------------------------------------------------------------
    def of_press(s):
        arm = s.arm
        def meant(r, pyramid, x, y):
            s.open(pyramid)
            b, u, v, g = r
            arm.put(ROOM + 32, x, y)
            arm.put('picture_light', anchor.ONE)
            s.run('press', 'press_spot', SPOTS, ROOM + 64, ROOM + 32, cost=b.ops)
            equal('meant', (u, v), arm.ints(ROOM + 32, 2))
            equal('grain', tuple(map(int, (g.r, g.usual, g.x, g.y, g.dx, g.dy))) if g else 0, arm.ints(ROOM + 64, 6) if g else arm.ints(ROOM + 64, 1)[0])
            if blob.FLOCK:
                arm.run('begin_flock', SPOTS)
            s.got_spot(0, b)
        s.put_beside(press, 'spot', meant)
        def found(before, r, g, pyramid, x, y, reach, least=5):
            s.open(pyramid)
            arm.put(ROOM + 64, g.r, g.usual, g.x, g.y, g.dx, g.dy)
            ok = s.run('Grain.find', 'find_grain', ROOM + 64, x, y, reach, least, ROOM + 32, cost=g.ops - before)
            equal('grain found', tuple(map(int, r)) if r else None, arm.ints(ROOM + 32, 2) if ok else None)
        s.shadow(press.Grain, 'find', lambda g, *_: g.ops, found)

    # all of it together, a second time, with pictures and memory of its own ---------------------------
    def of_step(s):
        s.whole, T = Ultra(*s.how), anchor.Tracker
        def words(t):
            v = {n: getattr(t, n) for n in TRACKER if hasattr(t, n)}
            for n in 'steady', 'course', 'ahead', 'ghost', 'trial', 'shift':
                a = getattr(t, n, None)
                v |= {n + '_x': a and a[0], n + '_y': a and a[1], n + '_set': a is not None}
            return v
        def made(_, t, start, *a, **kw):
            s.whole.run('begin_tracker', t.px, t.py)
        def stepped(r, t, pyramid, time):
            s.whole.open(pyramid)
            s.whole.read_distance(*t.read, t.lens, t.depth)
            _, n = s.whole.run('step_tracker', time)
            s.calls['step'].append((n, r.instructions))
            c = dict(zip(TRACKER, s.whole.ints('tracker', len(TRACKER))))
            equal('place and state', (r.x * 16, r.y * 16, r.state), (c['x'], c['y'], c['state']))
            if t.first is None:                 # waits for a picture that shows something
                return
            for n, v in words(t).items():
                if n in c and v is not None:
                    equal(n, int(v), c[n])
            z = t.size
            c = s.whole.ints(s.whole.sym['tracker'] + s.whole.read(s.whole.sym['ultratrack'] + 20, 'I') - 4 * (len(SIZE) + 4), len(SIZE) + 4)
            if s.after_blur and z.detail:
                c_ = s.whole.ints('blurred', len(BLURRED))
                equal('behind a blur', {n: int(getattr(z, n)) for n in BLURRED if hasattr(z, n)}, {n: v for n, v in zip(BLURRED, c_) if hasattr(z, n)})
            equal('size', {'learned': t.learned, 'known_at': t.known_at, 'off': tuple(map(int, z.off))} | {n: int(getattr(z, n)) for n in SIZE if hasattr(z, n) and (z.detail or n in ('total', 'detail', 'rate', 'steady', 'wants', 'time'))},
                  {'learned': c[0], 'known_at': c[1], 'off': tuple(c[-2:])} | {n: v for n, v in zip(SIZE, c[2:]) if hasattr(z, n) and (z.detail or n in ('total', 'detail', 'rate', 'steady', 'wants', 'time'))})
            equal('square', (r.drawn.x * 256, r.drawn.y * 256, t.square.wide), tuple(s.whole.ints('square', 3)[k] for k in (1, 2, 0)))
            equal('light', int(t.light), s.whole.ints('picture_light', 1)[0])
            word = s.whole.read(s.whole.sym['square_side'], 'I')
            equal('for the hook', (r.drawn.side // 2, not r.drawn.seen, *(min(max(int(v * 256) >> 7, 1), most) for v, most in ((r.drawn.ahead_x, 1279), (r.drawn.ahead_y, 959)))), (word & 255, bool(word & 256), word >> 10 & 2047, word >> 21))
        s.put_beside(T, '__init__', made)
        s.put_beside(T, 'step', stepped)

    # the square ---------------------------------------------------------------------------------------
    def of_square(s):
        arm, words = s.arm, ('wide', 'x', 'y', 'vx', 'vy', 'time')
        def made(_, q, side=shown.USUAL):
            arm.run('begin_square', side)
            equal('side', int(q.wide), arm.ints('square', 1)[0])
            equal('side for the hook', int(q.side) // 2, arm.read(arm.sym['square_side'], 'B'))
        s.put_beside(shown.Square, '__init__', made)
        def moved(_, q, time, x, y, seen, dx, dy, size=4096):
            arm.put(ROOM + 32, x, y, dx, dy)
            s.run('square', 'move_square', time, ROOM + 32, ROOM + 40, seen, size)
            equal('square', tuple(int(getattr(q, w)) for w in words), arm.ints('square', len(words)))
            equal('its movement', (int(q.ux), int(q.uy)), tuple(arm.ints('square', 9)[7:]))
        s.put_beside(shown.Square, 'step', moved)
        s.put_beside(shown, 'size', lambda r, *a: equal('size', r, s.run('size', 'square_size', *a, *(0,) * (2 - len(a)))))

def scene(case, number):
    """(pyramids as the camera has them, times, start)."""
    case, _, beside = case.partition('+')
    sc = ultra.scene(case, number)
    start = sc['start']
    if beside:
        import bench
        start = np.add(start, bench.press_beside(number))
    band = int(sc['band'])
    def pyramids():
        for k in range(len(sc['truth'])):
            p = anchor.Pyramid.of(as_camera({w: sc[str(w)][k] for w in WIDTHS}), band)
            yield p
    return pyramids(), [int(t[0]) for t in sc['truth']], tuple(map(int, start)), band

def follow(case, number, frames=None, spoil=None, side=0, **kw):
    """Beside after one scene. spoil(k, pyramid) may change a picture. side: as Tracker's."""
    pyramids, times, start, band = scene(case, number)
    with Beside(**kw) as b:
        t = anchor.Tracker(start, band=band, side=side)
        for k, (p, time) in enumerate(zip(pyramids, times)):
            if frames is not None and k >= frames:
                break
            if spoil:
                p = spoil(k, p)
            b.spent = 0
            r = t.step(p, time)
            b.last_scene = t.scene
            b.frames = k + 1
            b.calls['press frame' if not k else 'later frame'].append((b.spent, r.instructions))
    return b

def job(a):
    case, number, kind, count = a
    try:
        b = follow(case, number, kind=kind, count=count)
        assert all(e.others() == e.before for e in (b.arm, b.whole)), 'something was written outside of its memory'
    except (AssertionError, tracker.EmuError) as e:         # another result; a crash, no end, or memory that isn't there
        return a, f'{type(e).__name__}: {e}', 0, {}
    return a, None, max(b.arm.stack(), b.whole.stack()), dict(b.calls)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cases', nargs='*'); ap.add_argument('--first', type=int, default=0); ap.add_argument('--seeds', type=int, default=1)
    ap.add_argument('--kind', default='neon'); ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--equal', action='store_true', help='only compare, no instructions: about 50 times as fast')
    a = ap.parse_args()
    import fast
    all_, stack, bad = collections.defaultdict(list), 0, 0
    with Pool(a.jobs, fast.enable) as pool:
        for (case, n, *_), wrong, used, calls in pool.imap_unordered(job, [(c, n, a.kind, not a.equal) for c in a.cases or CASES for n in range(a.first, a.first + a.seeds)]):
            print(f'{case} {n}: {wrong or "equal"}', flush=True)
            stack, bad = max(stack, used), bad + bool(wrong)
            for k, v in calls.items():
                all_[k] += v
    if a.equal:
        print('calls compared: ' + ', '.join(f'{k} {len(v)}' for k, v in all_.items()))
    else:
        print(f'{"block":12} {"calls":>8} {"most":>8} {"mean":>8} | cost.py: {"most":>8} {"mean":>8}')
        for k, v in all_.items():
            v = np.array(v) / 1000
            print(f'{k:12} {len(v):8} {v[:, 0].max():8.1f} {v[:, 0].mean():8.1f} |          {v[:, 1].max():8.1f} {v[:, 1].mean():8.1f}')
    print('stack', stack)
    sys.exit(bad > 0)

if __name__ == '__main__':
    main()
