#!/usr/bin/env python3
"""ultratrack/follow/ultra_size.c (built by ultratrack/follow/build.sh) in Unicorn beside the Python it was made from, size_signal.py: after each frame all it keeps and all it says has to be equal.

  size_arm.py tracking [CASE ...] [--seeds 1] [--jobs 5]       does UltraTrack's tracking stay the same to the last bit with it? On the cases of ultra_arm.py
  size_arm.py FOLDER [--every N] [--count] [--jobs 5]          on every Nth of the runs of size_scenes.py: the pictures as far as they were kept, and where the tracker was
"""
import argparse, collections, glob, os, struct, sys
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import anchor, chase, follow_arm, size_signal, tracker, ultra_arm
KEPT, LOOK = '<IIII5B6B2b', 29           # what it keeps, struct size in ultra_size.c, and behind it the look
WORDS = 'key', 'next', 'asked_at', 'detail', 'mean', 'k', 'index', 'patience', 'alike'
CHANGES = 'height', 'before'
PRESSED, HELD, SEARCHED, ASKED, ASKED_COUNT, CHANGED = 0, 676, 680, 684, 688, 700        # struct shared, follow.h; the last one in kind straight only
STATE, AT, SHIFT = (4 * ultra_arm.TRACKER.index(n) for n in ('state', 'px', 'shift_x'))
DT = 4 * ultra_arm.TRACKER.index('dt')
READ_COUNT, READ = 288, 292                                                 # and its readings: time, distance, depth of field
LENS, ZOOM, STEP, INFINITY = 0x11830a6, 0x1d0348c, 3, 500                     # where the original has the lens's place and the zoom's step; what the lens says of itself:
INFINITIES, FOCAL_LENGTHS = 0x1a0317, 0x1a2134                              # its place for infinity, its focal length in 1/10 mm, of each step
STEPS, UNITS, SCALE = 0x1a0f80, 0x1b1b00, 0x1a2640                          # how many steps; how far a unit goes in the picture, 1/100 um, 11 places for each step; that times this / 1000
PICTURE = chase.IMAGES + 2 * chase.IMAGE_LEN

class Size:
    """The two of them, for one tracking after the other."""
    def __init__(s, kind='neon', count=False, band=chase.BAND, side=0, rule=None):
        s.arm, s.python = ultra_arm.Ultra(kind, count), size_signal.Signal(rule or size_signal.Rule(both=not kind.startswith('near')))
        s.arm.uc.mem_write(s.arm.sym['size_kept'], bytes(LOOK + 560))                  # as the camera clears it at the start
        s.straight = kind == 'straight'                 # only that one sees the zoom turned
        s.open(band, side)
        s.asks, s.spent = 0, []

    def open(s, band, side):
        p = anchor.Pyramid.of({w: np.zeros((w * 3 // 4, w, 3), np.uint8) for w in ultra_arm.WIDTHS}, band, side)
        s.arm.open(p)
        s.rows, s.cols = p.rows[160], p.cols[160]

    def frame(s, picture, time, at, dt=33, state=0, shift=(0, 0), held=1, searched=0, pressed=1, way=0, depth=0, focal=350, infinity=INFINITY, reads=1, unit=size_signal.UNIT, zoom=STEP):
        """picture: brightness, 120 x 160; at, shift: 1/16 pixel of 640; way: of the lens from infinity. The Python's answer."""
        a = np.full((120, 80, 4), 128, np.uint8)
        a[..., 0], a[..., 1] = picture[:, ::2], picture[:, 1::2]
        arm, t, shared = s.arm, s.arm.sym['tracker'], s.arm.sym['shared']
        arm.uc.mem_write(PICTURE, a.tobytes())
        arm.put(t + STATE, state); arm.put(t + AT, *at); arm.put(t + SHIFT, *shift); arm.put(t + DT, dt)
        arm.put(shared + PRESSED, pressed); arm.put(shared + HELD, held, searched)
        s.lens(way, depth, focal, infinity, reads, unit, zoom)
        crop = anchor.cut(np.asarray(picture), 160, 64, *at, s.rows, s.cols).astype(np.int32)
        return s.beside(crop, time, dt, state, shift, held, searched, pressed, way, depth, focal, unit, zoom if s.straight else 0)

    def lens(s, way, depth, focal, infinity, reads, unit=size_signal.UNIT, zoom=STEP):
        uc, shared = s.arm.uc, s.arm.sym['shared']
        table = struct.unpack('<I', uc.mem_read(tracker.CFG_PTR, 4))[0]
        for at, v in (LENS, infinity + way), (ZOOM, zoom), (table + INFINITIES + 2 * zoom, infinity), (table + FOCAL_LENGTHS + 2 * zoom, focal), (table + STEPS, zoom + 1), (table + SCALE, 1000), *((table + UNITS + 22 * zoom + 2 * k, unit) for k in range(11)):
            uc.mem_write(at, struct.pack('<H', v & 0xffff))
        s.arm.put(shared + READ_COUNT, reads)
        s.arm.put(shared + READ + 12 * ((reads - 1) % 32) + 8, depth)

    def beside(s, crop, time, *rest):
        arm = s.arm
        sign = s.python.step(crop, time, *rest)
        s.spent.append(arm.run('size_signal', time)[1])
        p, c = s.python, struct.unpack(KEPT, arm.uc.mem_read(arm.sym['size_kept'], LOOK))
        ultra_arm.equal('what it keeps', {n: int(getattr(p, n)) for n in WORDS} | {'cost': tuple(p.cost)} | {n: int(getattr(p, n)) for n in CHANGES}, dict(zip(WORDS, c)) | {'cost': c[len(WORDS):-2]} | dict(zip(CHANGES, c[-2:])))
        if p.detail:
            ultra_arm.same('look', p.look, arm.array(arm.sym['size_kept'] + LOOK, (20, 28), 'u1').astype(np.int32))
        pressed = rest[5]
        s.asks += bool(sign)
        asked, count = arm.ints(arm.sym['shared'] + ASKED, 2)
        ultra_arm.equal('asks', s.asks, count)
        if sign:
            ultra_arm.equal('asked', pressed, asked)
        return sign

def beside_the_tracking(case, number, frames=None):
    """UltraTrack in two cameras, one with the signal after each frame: after every step all of its memory has to be the same but the signal's own and the working memory, which means
    nothing after a frame, and is filled with rubbish in the second. How many sizes were read."""
    pyramids, times, start, _ = ultra_arm.scene(case, number)
    plain, both = arms = [ultra_arm.Ultra(), ultra_arm.Ultra()]
    sym, sizes, rubbish = plain.sym, 0, np.random.default_rng(1)
    all_ = sorted({(int(a, 16), n) for a, _, n in map(str.split, follow_arm.read('neon.sym').decode().splitlines())})
    after = lambda v: min(w for w, _ in all_ if w > v)
    behind = after(sym['scratch'])
    columns = [v for v, n in all_ if n.startswith('column.')]                       # working memory too, sums of a row at a time: what lies behind the last one is anything
    gaps = sorted([(sym['ULTRA'],) * 2, (sym['scratch'], behind), *((c, after(c)) for c in columns if sym['ULTRA'] <= c < sym['ULTRA_END']), (sym['size_kept'], after(sym['size_kept'])), (sym['MARK_3'],) * 2])
    parts = [(end, low) for (_, end), (low, _) in zip(gaps, gaps[1:]) if end < low]
    for a in arms:
        a.put('size_kept', *[0] * ((LOOK + 560 + 3) // 4))
        a.put('shared', 1); a.put(sym['shared'] + HELD, 1, 0)
        a.run('begin_tracker', *(16 * v for v in start))
    for k, (p, t) in enumerate(zip(pyramids, times)):
        if k == frames:
            break
        for a in arms:
            a.open(p)
            a.run('step_tracker', t)
        for low, end in parts:
            assert plain.uc.mem_read(low, end - low) == both.uc.mem_read(low, end - low), f'{case} {number}, frame {k}: the tracking is another one'
        before = [both.uc.mem_read(low, end - low) for low, end in parts]
        both.uc.mem_write(sym['scratch'], rubbish.integers(0, 256, behind - sym['scratch']).astype(np.uint8).tobytes())
        both.run('size_signal', t)
        sizes += both.read(sym['size_kept'] + 18, 'B') > 0
        assert before == [both.uc.mem_read(low, end - low) for low, end in parts], f'{case} {number}, frame {k}: written into the tracking'
    return sizes

def tracking_job(a):
    try:
        return a, beside_the_tracking(*a), None
    except AssertionError as e:
        return a, 0, str(e)

def job(a):
    name, count = a
    z, crops = size_signal.load(name)
    s, way = Size(count=count), size_signal.way_of(z['d0'])
    signs, searched, last, before = [], 0, 0, int(z['rest']) - 33
    try:
        for r, crop in zip(z['rows'], crops):
            if r[0] < z['rest']:
                continue
            at, picture = (int(r[1]), int(r[2])), np.zeros((120, 160), np.uint8)
            i, j = anchor.corner(160, 64, *at)
            x, y = np.arange(max(i, 0), min(i + 64, 160)), np.arange(max(j, s.rows[0]), min(j + 64, s.rows[1]))
            if len(x) and len(y):
                picture[y[0]:y[-1] + 1, x[0]:x[-1] + 1] = crop[y - j][:, x - i]
            if len(signs) > searched and r[0] - last >= s.python.r.search:
                searched += 1
            held = int(abs(at[0] / 16 - 320) > 135)
            sign = s.frame(picture, int(r[0]), at, int(r[0]) - before, int(r[3]), (int(r[4]), int(r[5])), held, searched, 1, way, s.python.r.depth)
            before = int(r[0])
            if sign:
                signs.append(sign)
                last = r[0]
        return name, None, signs, s.spent, s.arm.stack()
    except AssertionError as e:
        return name, str(e), signs, s.spent, 0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder'); ap.add_argument('cases', nargs='*'); ap.add_argument('--seeds', type=int, default=1); ap.add_argument('--every', type=int, default=1); ap.add_argument('--count', action='store_true'); ap.add_argument('--jobs', type=int, default=5)
    a = ap.parse_args()
    if a.folder == 'tracking':
        bad = 0
        with Pool(a.jobs) as pool:
            for what, sizes, wrong in pool.imap_unordered(tracking_job, [(c, n) for c in a.cases or ultra_arm.CASES for n in range(a.seeds)]):
                print(*what, wrong or f'the same, {sizes} sizes read', flush=True)
                bad += bool(wrong)
        sys.exit(bad > 0)
    names = sorted(glob.glob(os.path.join(a.folder, '*.npz')))[::a.every]
    spent, bad, signs, stack = [], 0, collections.Counter(), 0
    with Pool(a.jobs) as pool:
        for name, wrong, said, n, used in pool.imap_unordered(job, [(n, a.count) for n in names], 2):
            if wrong:
                print(name, wrong, flush=True)
            spent += n; bad += bool(wrong); signs.update(said); stack = max(stack, used)
    print(f'{len(names) - bad} of {len(names)} runs equal, {len(spent)} frames, asked nearer {signs[1]}, farther {signs[-1]}, stack {stack}' +
          (f'; instructions a frame: mean {np.mean(spent):.0f}, most {max(spent)}' if a.count else ''))
    sys.exit(bad > 0)

if __name__ == '__main__':
    main()
