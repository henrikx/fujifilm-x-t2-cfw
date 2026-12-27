#!/usr/bin/env python3
"""The follower on rendered frames of a 3D scene (ultratrack/scene/recompose.py): how fast a recompose does it survive?

By default the frames of a turn are made from one wide still per scene, subject and lens (ultratrack/sim/turn.py), rendered once
with Blender into work/scene3d/. Turns are hand-held (ultratrack/scene/hand.py) unless --shake 0. With --full every frame is rendered, with camera translation (parallax); slow, for a final
check. The original follower runs on them, once as shipped and once more with the --set overrides on the identical frames. The images are
rendered, not camera images.

  work/venv/bin/python -I ultratrack/sim/scene3d.py [--focal 35] [--speeds 30,60,120,240] [--set ID=BYTE] ...
"""
import argparse, functools, itertools, json, os, shutil, subprocess, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'scene')]
import chase, pan, recompose as rc, turn

CACHE = os.path.join(ROOT, '..', 'work', 'scene3d')
OUTDOOR_FPS = 60
BLENDER = 'org.blender.Blender'

def have_blender():
    return subprocess.run(['flatpak', 'info', BLENDER], capture_output=True).returncode == 0

def folder(p):
    return os.path.join(CACHE, rc.cache_name(p))

def blender(jobs):
    """Run recompose.py on [(directory, params, still)] in one Blender process."""
    for _, p, _ in jobs:
        if p.scene == 'classroom' and not os.path.exists(rc.CLASSROOM):
            raise RuntimeError('scene missing: run work/venv/bin/python -I ultratrack/scene/fetch_scene.py')
        if p.scene == 'outdoor' and not os.path.isdir(rc.OUTDOOR):
            raise RuntimeError('models missing: run work/venv/bin/python -I ultratrack/scene/fetch_outdoor.py')
    os.makedirs(CACHE, exist_ok=True)
    listing, log = (os.path.join(CACHE, f'{n}-{os.getpid()}') for n in ('jobs', 'blender'))
    with open(listing, 'w') as f:
        json.dump([dict(out=out, params=rc.dataclasses.asdict(p), still=still) for out, p, still in jobs], f)
    for out, *_ in jobs:
        shutil.rmtree(out, ignore_errors=True)
    with open(log, 'w') as f:
        r = subprocess.run(['nice', 'flatpak', 'run', BLENDER, '--background', '--factory-startup', '--disable-autoexec', '-t', '8',
                            '--python-exit-code', '1', '--python', os.path.join(ROOT, 'scene', 'recompose.py'),
                            '--', listing], stdout=f, stderr=subprocess.STDOUT)
    if r.returncode or not all(os.path.exists(os.path.join(o, 'still.npz' if still else 'truth.json')) for o, _, still in jobs):
        raise RuntimeError(f'Blender failed, see {log}')
    os.remove(listing)
    os.remove(log)

def render(params):
    """Render the sequences that are not cached, frame by frame. Returns their number."""
    todo = {folder(p): p for p in params if not os.path.exists(os.path.join(folder(p), 'truth.json'))}
    for p in todo.values():
        rc.shutter_fraction(p.exposure, p.fps, p.rolling)      # fail before starting Blender
    if todo:
        blender([(out, p, False) for out, p in todo.items()])
    return len(todo)

def still_path(p):
    return os.path.join(CACHE, rc.still_name(p))

def render_stills(params):
    """Render the wide stills (one per scene, subject and lens) that are not cached. Returns their number."""
    todo = {still_path(p): p for p in params if not os.path.exists(os.path.join(still_path(p), 'still.npz'))}
    if todo:
        blender([(out, p, True) for out, p in todo.items()])
    return len(todo)

@functools.lru_cache(maxsize=2)
def read_still(path):
    with np.load(os.path.join(path, 'still.npz')) as d:
        return dict(rgb=d['rgb'], depth=d['depth'].astype(np.float32))

def load_still(p):
    render_stills([p])
    return read_still(still_path(p))

@functools.lru_cache(maxsize=1)
def turn_of(p):
    return turn.make(p, load_still(p))

def ycc(rgb):
    """sRGB-encoded floats -> BT.601 full range Y, Cb, Cr (uint8)."""
    m = np.array([[0.299, 0.587, 0.114], [-0.168736, -0.331264, 0.5], [0.5, -0.418688, -0.081312]])
    return np.clip(rgb @ m.T + (0, 128, 128) + 0.5, 0, 255).astype(np.uint8)

def rendered(p):
    """(parameters to render, step): outdoor sequences are rendered at 60 fps, lower rates leave frames out."""
    step = round(OUTDOOR_FPS / p.fps)
    if p.scene != 'outdoor' or step == 1:
        return p, 1
    if abs(OUTDOOR_FPS / p.fps - step) > 1e-6:
        raise ValueError(f'outdoor: {p.fps:g} fps is not {OUTDOOR_FPS} divided by a whole number')
    return rc.dataclasses.replace(p, fps=float(OUTDOOR_FPS)), step

def load(path, noise=2.0, seed=0, step=1, start=0):
    """A rendered folder as a list of chase.Frame; noise: sensor noise added here, sigma in 8-bit levels.
    By default every frame, evenly timed at the rendered rate; step, start: only frames start, start + step, ..."""
    with open(os.path.join(path, 'truth.json')) as f:
        d = json.load(f)
    return as_frames(np.load(os.path.join(path, 'frames.npz'))['rgb'], d['frames'],
                     d.get('params', {}).get('scene') == 'outdoor', noise, seed, step, start)

def turned(p, noise=2.0, seed=0, step=1, start=0):
    """As load(), but made from the scene's wide still (ultratrack/sim/turn.py): p.hand must be 0. Renders the still if needed.
    turn_of(p)[1] is the depth of all its frames, as load_depth()."""
    rgb, _ = turn_of(p)
    return as_frames(rgb, [rc.truth(p, i) for i in range(len(rgb))], p.scene == 'outdoor', noise, seed, step, start)

def as_frames(rgb, truth, banded, noise, seed, step, start):
    rgb, truth = rgb[start::step], truth[start::step]
    top = (rc.H - rc.PICTURE) // 2 if banded else 0
    rng = np.random.default_rng(seed)
    out = []
    for img, t in zip(rgb, truth):
        a = img.astype(np.float32)
        if noise:
            a = np.clip(a + rng.normal(0, noise, a.shape), 0, 255)
            a[:top] = a[rc.H - top:] = 0       # nothing is imaged there
        out.append(chase.Frame(ycc(a), t['time_ms'], t['x'], t['y'], t['size'], t['visible']))
    return out

def load_depth(path, step=1, start=0):
    """Depth of an outdoor folder's frames, lined up with load(): N x 480 x 640 float32, distance along the optical
    axis in metres; inf = sky, NaN = the rows above and below the picture."""
    depth = np.load(os.path.join(path, 'depth.npz'))['depth'][start::step]
    return np.stack([rc.letterbox(d.astype(np.float32), np.nan) for d in depth])

def verify(p):
    """Per frame of a mask render: distance in pixels between the white area's centre and the truth.
    The centre is the centroid for the marker, the bounding box for the subject's silhouette (whole, or the visible part outdoors)."""
    render([p])
    errors = []
    for f in load(folder(p), noise=0):
        ys, xs = np.nonzero(f.image[..., 0] > 127)
        if p.mask != 'marker':
            x, y = (xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2
        else:
            w = f.image[..., 0].astype(float)
            w[w < 8] = 0
            gy, gx = np.mgrid[0:rc.H, 0:rc.W] + 0.5
            x, y = (w * gx).sum() / w.sum(), (w * gy).sum() / w.sum()
        errors.append(float(np.hypot(x - f.x, y - f.y)))
    return errors

def overrides(items):
    """--set ID=BYTE -> {id: byte}. A 16-bit setting is two ids, low byte first."""
    cfg = {int(k, 0): int(v, 0) for k, v in (x.split('=') for x in items)}
    for k, v in cfg.items():
        if not 0 <= v <= 255:
            raise ValueError(f'--set {k:#x}={v:#x}: an id holds one byte; give a 16-bit value as two ids')
    return cfg

LOCK = 20       # px; a follower on its subject stays within about 3 px, so more than this has left its place

def verdict(out):
    """(outcome, frames before the first miss, frames judged, max error) of (frame, result) pairs.
    A miss is an error over LOCK or half the subject's size, whichever is smaller. kept: no miss; back: a miss, but on
    the spot at the end. Else, at the end: lost: reports no match; slip: silent, within half the size of the centre
    (beside the subject or on another part of it); drift: silent and farther away."""
    err = [float(np.hypot(r.x - f.x, r.y - f.y)) for f, r in out]
    off = [e > min(LOCK, f.size / 2) for e, (f, _) in zip(err, out)]
    on = off.index(True) if any(off) else len(off)
    last, result = out[-1]
    outcome = ('kept' if not any(off) else 'back' if not off[-1] else 'lost' if result.lost else
               'slip' if err[-1] <= last.size / 2 else 'drift')
    return outcome, on, len(off), max(err)

def judge(frames, cfg):
    """The verdict on the follower with the overrides cfg on these frames, or 'refused'."""
    try:
        _, out = pan.follow(frames, cfg_overrides=cfg, start_kind=2)
    except ValueError as e:
        if 'refused' not in str(e):
            raise
        return 'refused', 0, len(frames) - 1, 0.0
    return verdict(out)

def summary(results):
    names = [r[0] for r in results]
    bad = ' '.join(f'{names.count(k)} {k}' for k in ('back', 'slip', 'lost', 'drift', 'refused') if k in names)
    on = sum(r[1] for r in results) / sum(r[2] for r in results)
    return f'{names.count("kept")}/{len(names)} {bad or "-":<14} {on:4.0%} {max(r[3] for r in results):4.0f}'

def seconds(text):
    a, _, b = text.partition('/')
    return float(a) / float(b or 1)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    lst = lambda kind: lambda s: [kind(x) for x in s.split(',')]
    ap.add_argument('--set', action='append', default=[], metavar='ID=BYTE', help='override a tuning byte')
    ap.add_argument('--scenes', type=lst(str), default=['plain', 'classroom'])
    ap.add_argument('--focal', type=lst(float), default=[35.0], help='mm, list')
    ap.add_argument('--speeds', type=lst(float), default=[30.0, 60.0, 120.0, 240.0], help='peak degrees per second')
    ap.add_argument('--fps', type=lst(float), default=[30.0], help='list')
    ap.add_argument('--shutter', type=lst(seconds), default=[1 / 150], help='seconds, e.g. 1/150,1/500')
    ap.add_argument('--dirs', type=lst(str), default=['horizontal', 'diagonal'])
    ap.add_argument('--distance', type=float, help='m (default 2 m at 35 mm, in proportion to focal)')
    ap.add_argument('--fnumber', type=float, default=2.8)
    ap.add_argument('--full', action='store_true', help='render every frame, with camera translation (slow: final check)')
    ap.add_argument('--hand', type=float, default=0.0, help='smooth camera translation during the move, m (older renders: 0.02; needs --full)')
    ap.add_argument('--reach', type=float, help='m from the axis the body turns about to the camera, plus sway (default 0.2 with --full and --shake, else 0)')
    ap.add_argument('--first-hand', type=int, default=0, help='number of the first hand movement; 100 and up are kept for final comparisons')
    ap.add_argument('--shake', type=float, default=1.0, help='hand-held rotation: tremor, uneven turn, overshoot (ultratrack/scene/hand.py); 1 = as measured on '
                    "a hand-held camera, 0 = perfectly smooth, only as a control")
    ap.add_argument('--hands', type=int, default=4, help='different hand movements per case')
    ap.add_argument('--rolling', type=float, default=0.0, help='rolling shutter read-out time, s (needs --full)')
    ap.add_argument('--subjects', type=lst(str), default=list(rc.OUTDOOR_WIDTHS), help='outdoor subjects')
    ap.add_argument('--phases', type=lst(float), default=[0.0], help='frame phases to average over, 0..1')
    ap.add_argument('--samples', type=int, help='with --full: default 16 (plain), 8 and denoised (classroom, outdoor); still: 32')
    ap.add_argument('--seeds', type=int, default=3, help='noise seeds per rendered sequence')
    ap.add_argument('--noise', type=float, default=2.0, help='sensor noise, sigma in 8-bit levels')
    ap.add_argument('--verify', action='store_true', help='check the truth on mask renders instead')
    a = ap.parse_args()
    try:
        cfg = overrides(a.set)
    except ValueError as e:
        ap.error(str(e))
    full = a.full or a.verify
    if a.reach is None:
        a.reach = 0.2 if full and a.shake and not a.hand else 0.0
    if not full and (a.hand or a.rolling or a.reach):
        ap.error('--hand, --reach and --rolling need --full')

    def params(scene, focal, fps, shutter, speed, d, **kw):
        return rc.Params(scene, focal, a.distance, speed, fps, shutter, a.fnumber, a.hand, d == 'diagonal',
                         a.rolling, **{**dict(shake=a.shake, reach=a.reach, seed=a.first_hand), **kw})

    scenes = [(s, x) for s in a.scenes for x in (a.subjects if s == 'outdoor' else [''])]
    if a.verify:
        print('scene           mask     focal speed  dir         frames  mean_px  max_px')
        for (scene, sub), mask, focal, speed, d in itertools.product(scenes, ('marker', 'silhouette', 'visible'), a.focal, a.speeds, a.dirs):
            if mask == 'visible' and scene != 'outdoor':
                continue
            e = verify(params(scene, focal, a.fps[0], a.shutter[0], speed, d, samples=8, mask=mask, subject=sub))
            print(f'{scene + " " + sub:15} {mask:10} {focal:3g} {speed:5g}  {d:10} {len(e):6}  {np.mean(e):7.2f} {max(e):7.2f}', flush=True)
        return

    cases = list(itertools.product(scenes, a.focal, a.fps, a.shutter, a.speeds))
    every = {c: [rendered(params(c[0][0], *c[1:], d, subject=c[0][1], phase=ph, seed=h, samples=a.samples or (32 if not full else 16 if c[0][0] == 'plain' else 8)))
                 for d in a.dirs for ph in a.phases for h in range(a.first_hand, a.first_hand + (a.hands if a.shake else 1))] for c in cases}
    t = time.time()
    n = (render if full else render_stills)([p for ps in every.values() for p, _ in ps])
    print(f'# {"full renders" if full else "turns made from wide stills, no camera translation"}; {f"hand-held x {a.shake:g}, hands {a.first_hand}-{a.first_hand + a.hands - 1}, reach {a.reach:g} m" if a.shake else "SMOOTH turns (control)"}; rendered {n} '
          f'{"sequences" if full else "stills"} in {time.time() - t:.0f} s; rendered images, not camera images; kind 2, '
          f'f/{a.fnumber:g}, noise {a.noise:g}; dirs {",".join(a.dirs)} x {len(a.phases)} phases x {a.seeds} noise seeds '
          '(x 2 starts at 30 fps outdoors)')
    print('# per follower: sequences kept, other outcomes, share of frames on the subject before the first miss, '
          'max error px' + (f'; set = {" ".join(a.set)}' if a.set else ''))
    head = 'kept other           on%  max'
    print('scene           focal fps  shutter deg/s px/frame blur_px | ' + f'{"factory: " + head:<35}' +
          (f' | set: {head}' if a.set else ''))
    for case in cases:
        (scene, sub), focal, fps, shutter, speed = case
        seqs = [load(folder(p), a.noise, seed, step, start) if full else turned(p, a.noise, seed, step, start)
                for p, step in every[case] for start in range(step) for seed in range(a.seeds)]
        px = rc.focal_px(focal) * np.radians(speed)
        cols = [summary([judge(s, c) for s in seqs]) for c in ([{}, cfg] if a.set else [{}])]
        print(f'{scene + " " + sub:15} {focal:5g} {fps:3g}  1/{1 / shutter:<5.0f} {speed:5g} {px / fps:8.0f} '
              f'{px * shutter:7.1f} | ' + ' | '.join(f'{c:<35}' for c in cols), flush=True)

if __name__ == '__main__':
    main()
