#!/usr/bin/env python3
"""Works for sim/versus.py: makes the pictures of a scene, or runs one version on them. Started by it, one job per line on stdin.

  run_worker.py scene TREE bench,guard_bench       run_worker.py follow TREE ENTRY,..

Scenes come from the benches themselves (sim/rebuild/bench.py, guard_bench.py, exposure_bench.py): their jobs run with the place where
the follower would start replaced by one that writes down what it is given. So a scene here is the scene there, to the last bit.
The follower's modules are not even loaded for that (LEFT_OUT), so a change in them leaves the pictures valid.
"""
import dataclasses, importlib.util, json, os, sys, sysconfig, time, traceback, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_cache
import numpy as np

LEFT_OUT = 'guard', 'variants', 'anchor', 'score', 'exposure_match', 'small'

class LeftOut(types.ModuleType):
    """Has only what the benches need while they are loaded; anything else is an error, not a silent dependency."""
    def __getattr__(s, name):
        raise AttributeError(f'{s.__name__}.{name}: {s.__name__} is not part of making a scene (sim/run_worker.py)')

def leave_out():
    import chase
    for name in LEFT_OUT:
        sys.modules[name] = LeftOut(name)
    vars(sys.modules['guard']).update(ALL=(), MOVE=(), PARTS=(), chase=chase, GuardedCamera=object)
    vars(sys.modules['variants']).update(Movement=object, PROTOTYPES={})
    vars(sys.modules['exposure_match']).update(VERSIONS={})

# --- scenes ----------------------------------------------------------------------------------------

def table(readings, times):
    """What the focus measurement gives at every one of these times."""
    return None if readings is None else {t: readings(t) for t in times}

def plain(x):
    """Without numpy's own number types, so equal values are written alike."""
    if isinstance(x, np.generic):
        return x.item()
    if isinstance(x, dict):
        return {plain(k): plain(v) for k, v in x.items()}
    return type(x)(map(plain, x)) if isinstance(x, (tuple, list)) else x

def exact_scene(kind, job):
    """A scene of bench.py: every version starts on this pixel, guard gets the readings."""
    import bench
    got = []
    bench.trace = lambda who, frames, start, picture='3:2', readings=None: got.append((frames, start, picture, readings))
    if kind == 'rendered':
        import scene3d
        job = [os.path.join(scene3d.CACHE, job[0]), *job[1:]]
    label, _ = (bench.synthetic if kind == 'bench' else bench.rendered)((*job, ['guard']))
    (frames, start, picture, readings), = got
    readings = readings if isinstance(readings, dict) else {'guard': readings}
    return frames, [dict(how='exact', label=label, start=start, picture=picture,
                         readings={k: table(r, [f.time for f in frames]) for k, r in readings.items()})]

def loop_scene(kind, job, model):
    """A scene of guard_bench.py: every version starts on a focus point, in a loop with the choice of the next one."""
    import guard_bench as gb
    gb.MODEL, runs, truth = model, [], []
    def run(version, point, frames, times, readings, picture=gb.PICTURE, scan=None, focal=gb.pc.FOCAL):
        runs.append((frames, dict(how='loop', point=point, picture=picture, scan=scan, focal=focal, times=list(times), readings=table(readings, times))))
        return frames, None
    def judge(frames, spot, true, picture=gb.PICTURE):
        truth.append(dict(spots=[spot(f) for f in frames], true=[true(f.time) for f in frames]))
    gb.run, gb.judge = run, judge
    label, out = (gb.scene_job if kind == 'scene' else gb.turn_job)((*job, ['-']) if kind == 'scene' else (kind, *job, ['-']))
    if isinstance(out, str):
        return out, []
    labels = [label] if kind == 'scene' else [l for l, _ in out]
    return runs[0][0], [dict(p, label=l, **t) for (_, p), t, l in zip(runs, truth, labels, strict=True)]

def exposure_scene(job, model):
    """A turn of exposure_bench.py, here in the loop with the choice of points too."""
    import exposure_bench as eb, guard_bench as gb
    gb.MODEL, develop, plain_follow, clean, parts = model, eb.develop, eb.follow, [], []
    def both(p, light, ev, first=0., noise=2., seed=0):
        clean[:] = develop(p, light, ev, first, 0., seed)
        return develop(p, light, ev, first, noise, seed)
    def follow(version, point, frames, path, depth):
        times, dots = [f.time for f in frames], gb.DepthReadings([f.time for f in frames], depth, job[3], 35)
        near = [dots.position(z) for _, _, z in path]
        r = gb.modelled(times, [f.image[..., 0] for f in clean], [gb.rd.from_metres(d, 35) for d in depth], job[3], near[0],
                        lambda t: [np.interp(t, times, [q[c] for q in path]) for c in (0, 1)])
        spots = [(u, v, bool(np.nanmedian(d[int(v) - 4:int(v) + 5, int(u) - 4:int(u) + 5]) > .9 * z)) for d, (u, v, z) in zip(depth, path)]
        parts.append((frames, dict(how='loop', point=point, picture=eb.PICTURE, scan=None, focal=35, times=times, readings=table(r, times), spots=spots, true=near)))
        return LAST
    @dataclasses.dataclass
    class Nothing: pass
    LAST = Nothing()
    eb.develop, eb.follow = both, follow
    try:
        out = eb.job((*job, ['-']))
    finally:                            # or the next scene would wrap the wrapper
        eb.develop, eb.follow = develop, plain_follow
    if not out:
        return 'the hand leaves the still', []
    return parts[0][0], [dict(p, label=f'exposure {row[0]} {row[1]} {row[2].rsplit(" ", 1)[0]}|{row[2].rsplit(" ", 1)[1]}') for (_, p), row in zip(parts, out, strict=True)]

def make(scene):
    """scene: [kind, model of the readings, job]. (images, what is stored about it)"""
    kind, model, job = scene
    frames, parts = (exact_scene(kind, job) if kind in ('bench', 'rendered') else exposure_scene(job, model) if kind == 'exposure' else loop_scene(kind, job, model))
    if isinstance(frames, str):
        return None, dict(skipped=frames, parts=[], cost=0)
    images = np.stack([f.image for f in frames])
    look = run_cache.digest(memoryview(images).cast('B'), images.shape, str(images.dtype))
    meta = plain([(f.time, f.x, f.y, f.size, f.visible) for f in frames])
    parts = [plain(p) for p in parts]
    for p in parts:                     # `label`, `spots` and `true` are only for the marks: a version never sees them
        p['hash'] = run_cache.digest(look, repr((meta, sorted((k, v) for k, v in p.items() if k not in ('label', 'spots', 'true')))).encode())
    return images, dict(skipped=None, frames=meta, parts=parts)

# --- versions --------------------------------------------------------------------------------------

def follow(who, frames, part):
    """What this version (a name without its commit) reports: exact: bench.follow(); loop: (x, y, found, chosen) per frame."""
    if who == 'rebuild':
        import anchor, session
        band = {'3:2': 27, '16:9': 60, '4:3': 0}[part['picture']]
        t = anchor.Tracker(tuple(part['start']) if part['how'] == 'exact' else tuple(int(round(v)) for v in session.point_xy(part['point'])), band=band)
        rs = [t.step(f.image, f.time) for f in frames]
        state = [{anchor.LOCKED: 1, anchor.ANCHORED: 2}.get(r.state, 0) for r in rs]
        return [(r.x, r.y, k, r.instructions) if part['how'] == 'exact' else (r.x, r.y, k == 1, None) for r, k in zip(rs, state)]
    import inspect
    import bench, guard_bench
    if part['how'] == 'exact':
        name = who
        if who.startswith('guard=') and "partition('=')" not in inspect.getsource(bench.follow):
            if who != 'guard=all+move':
                raise ValueError(f'{who}: this commit only knows guard=all+move here')
            name = 'guard'
        return bench.follow(name, frames, part['start'], part['picture'], {k: r and r.__getitem__ for k, r in part['readings'].items()})
    records, _ = guard_bench.run(who.removeprefix('guard='), part['point'], frames, part['times'], part['readings'].__getitem__, part['picture'], part['scan'], part['focal'])
    return [(r.result.x, r.result.y, not r.result.lost, r.chosen) for r in records]

def load(store, key, info):
    import chase
    images = np.load(store.frames(key), mmap_mode='r')      # read only: a version that writes into them fails
    return [chase.Frame(np.asarray(i), *m) for i, m in zip(images, info['frames'])]

# --- jobs ------------------------------------------------------------------------------------------

def foreign(tree, known):
    """Loaded modules of the tree that the key does not cover."""
    ours = tuple(os.path.join(os.path.realpath(tree), d) + os.sep for d in ('sim', 'scene'))
    return sorted(n for n, m in list(sys.modules.items()) if (getattr(m, '__file__', None) or '').startswith(ours) and n not in known and not n.startswith('__'))

class Watch:
    """Notes every file that is opened for reading, and every program started, while it is on ("with"). Not seen: files that a C library
    opens by itself, and questions like os.path.exists or a listing of a folder. A hook stays for good, so make only one per process."""
    LIBRARIES = tuple({os.path.realpath(sysconfig.get_path(p)) + os.sep for p in ('stdlib', 'platstdlib', 'purelib', 'platlib')})
    PROGRAMS = 'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'os.fork'

    def __init__(s, allowed=()):
        s.on, s.seen, s.allowed = False, {}, set()
        s.allow(*allowed)
        sys.addaudithook(s.hook)

    def allow(s, *files):
        s.allowed.update(map(os.path.realpath, files))

    def __enter__(s):
        s.on = True

    def __exit__(s, *_):
        s.on = False

    def hook(s, event, args):
        if not s.on:
            return
        if event == 'open':
            path, _, flags = args
            new = flags & os.O_EXCL and flags & os.O_CREAT
            if isinstance(path, int) or path is None or new or flags & (os.O_WRONLY | os.O_RDWR) == os.O_WRONLY:
                return
        elif event in ('ctypes.dlopen', 'sqlite3.connect'):
            path = args[0]
            if not isinstance(path, (str, bytes, os.PathLike)) or os.sep not in os.fsdecode(path):
                return                  # a library of the system by its name
        elif event in s.PROGRAMS:
            s.seen[os.fsdecode(args[0]) if args and isinstance(args[0], (str, bytes, os.PathLike)) else event] = True
            return
        else:
            return
        s.seen[os.path.realpath(os.fsdecode(path))] = False

    def uncovered(s):
        """Also what was opened long ago: a module may still hold what it read."""
        def covered(p):
            return p in s.allowed or p.startswith(s.LIBRARIES) or p.endswith('.pyc') and '__pycache__' in p and importlib.util.source_from_cache(p) in s.allowed
        return [p for p, program in s.seen.items() if program or not covered(p)]

def main():
    what, tree, entries = sys.argv[1:4]
    os.nice(10)
    answers, sys.stdout = sys.stdout, sys.stderr
    import fast
    sys.path.remove(HERE)
    sys.path[:0] = [os.path.join(tree, d) for d in ('sim/rebuild', 'sim', 'scene')]
    if what == 'scene':
        leave_out()
    code = dict(without=LEFT_OUT if what == 'scene' else ())
    known = run_cache.closure(tree, *entries.split(','), **code)
    data = run_cache.declared(tree, known.values())
    store = run_cache.Store()
    watch = Watch([*known.values(), *(os.path.join(tree, f) for f in data), *(os.path.join(run_cache.PROJECT, 'work', f) for f in run_cache.FIRMWARE),
                   *(os.path.join(HERE, f) for f in ('run_worker.py', 'run_cache.py', 'fast.py'))])
    with watch:
        fast.enable([n for n in fast.REPLACED if n.split('.')[0] in known])
    serve(what, tree, known, store, watch, answers, lambda: run_cache.code_hash(tree, *entries.split(','), **code) if data else None)

def serve(what, tree, known, store, watch, answers, code):
    """code(): the hash of the version now, if it has data files, which can change while it runs."""
    for line in sys.stdin:
        job, t = json.loads(line), time.process_time()
        try:
            watch.allow(store.frames(job['key']), *job.get('files', ()))
            with run_cache.slot(), watch:
                if what == 'scene':
                    images, info = make(job['scene'])
                    if images is not None:
                        store.put_frames(job['key'], images)
                    done = [('scenes', job['key'], info)]
                else:
                    info = store.get('scenes', job['key'])
                    frames = load(store, job['key'], info)
                    done = [('runs', key, plain(follow(who, frames, info['parts'][k]))) for who, k, key in job['runs']]
            extra = foreign(tree, {*known, 'fast', 'run_cache'})
            if extra:
                raise RuntimeError(f'the key does not cover {extra}: nothing is stored')
            other = watch.uncovered()
            if other:
                raise RuntimeError(f'nothing is stored: the key does not cover what was read or started here: {", ".join(other)}. A module that reads '
                                   "a data file must say so at its top: DATA_FILES = 'sim/NAME.json', (docs/testing.md)")
            if code() not in (None, job.get('code')):
                raise RuntimeError('nothing is stored: a file in DATA_FILES has changed since the start')
            for d in done:
                store.put(*d)
            answer = dict(cpu=time.process_time() - t)
        except FileNotFoundError as e:
            answer = dict(error=f'{e}', missing=True)
        except Exception:
            answer = dict(error=traceback.format_exc())
        print(json.dumps(answer), file=answers, flush=True)

if __name__ == '__main__':
    main()
