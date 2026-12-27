#!/usr/bin/env python3
"""Compare versions of the tracking on the same scenes. The one way to run a comparison; results are kept and never made twice.

  nice work/venv/bin/python -I ultratrack/sim/versus.py quick [VERSION ...]                  # under 5 minutes; while working on something
  nice work/venv/bin/python -I ultratrack/sim/versus.py full --first 900 [VERSION ...]       # once per finished change, on seeds nobody has used
  ... [--only hidden,bird] [--minutes 5] [--jobs 8] [--by case]                   # Ctrl-C or --minutes: the table of what is ready

VERSION: stock, movement, new (guard with all its parts), guard=PARTS as in guard_bench.VERSIONS,
rebuild; each also NAME@COMMIT for the code at that git commit.
Without VERSION: stock movement new. The first one is what the others are compared with.
Versions without a commit are the files as they are now; they are copied first, so editing them meanwhile changes nothing.
Every program of the project started this way shares 8 places (ultratrack/sim/run_cache.py).
"""
import argparse, collections, contextlib, dataclasses, json, os, queue, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, 'rebuild'), HERE, os.path.join(HERE, '..', 'scene')]
import run_cache, seeds

NAMES = {'new': 'guard=new'}
USUAL = 'stock', 'movement', 'new'
CHUNK = 48                      # scenes whose pictures are made before the versions run on them
FRESH = 1000                    # QUICK and all tuning use seeds below this
DEAD = 4                        # so many workers ended by themselves one after the other: something is wrong, stop starting them
NOT_FRESH = 'full render, not fresh'
FULL_HANDS = 100                # the hands from here on are all that is rendered in full, whatever --first says
APART = '--- never fresh: the same full renders for every --first, so not in the numbers above ---'
# Our own files that the keys cover: (hash of a file that gives the same results, hash in the keys). Any other content gives new keys.
SAME = {'run_worker.py': ('8fbeed1aed746fb9b92595ff01e1c259cd9064c85f84a4240dae7158c2bc5aad', '4aef4e8cabf691964a267a931e15fee94d8bfced0114d8650f1af9c0dd84fc9c'),
        'run_cache.py': ('dc84d3809cdd17eba30595737d0dc407070951c2982e3fc3eb2bd2c8241491ac', '36eeb1c578ecd4dafd982351ed33dfd4c8c5f1dc8da5d063984c23ef8d57389e')}

# --- what to run -----------------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class Scene:
    group: str                  # row of the table
    kind: str                   # bench, rendered (bench.py); scene, turn, scan, full (guard_bench.py); exposure
    job: str                    # json of the job without the versions
    model: str = 'likely'       # of the focus measurement; bench.py has its own

    @property
    def spec(s):
        return [s.kind, None if s.kind in ('bench', 'rendered') else s.model, json.loads(s.job)]

def scene(group, kind, *job, model='likely'):
    return Scene(group, kind, json.dumps(job, sort_keys=True), model)

SYNTHETIC = ('turn:hard:120 turn:hard:200 turn:plain:120 reversal:hard:80 runner:hard:20 runner:hard:50 runner:hard:90 runner:hard:50@60 runner:hard:90@60 '
             'panwalk:hard:25 lookalike:plain:20 lookalike:hard:60 lookalike:plain:20@60 lookalike:hard:60@60 hidden:hard:300 hidden:hard:800 hidden:hard:300@60 '
             'hidden:hard:800@60 crossing:hard:15 walkhidden:plain:800 walkhidden:hard:800 small:hard:16 small:hard:24 small:hard:40 smallwalk:plain:16 '
             'smallwalk:plain:24 smallwalk:plain:40 smallwalk:hard:16 smallwalk:hard:24 smallwalk:hard:40 dullwalk:plain:3 dullwalk:hard:3 dull:hard:60 '
             'gaps:hard:60 leaves:hard:20 returns:hard:20 flat:plain:10 grows:hard:1.8 morphs:hard:1000 same:0 nodetail:0 covered:95').split()
BIRDS = [f'bird:clear:{v}' for v in (25, 35, 50, 70, 90, 130, 215)] + [f'bird:{k}:90' for k in ('cloud', 'blue', 'trees', 'branch', 'side')] + ['bird:trees:50', 'bird:cloud:50']
EXPOSURE = [(sub, v, 30, case, mode) for sub in ('flowers', 'fern', '') for v in (60, 120) for case, mode in (('bright', 'fast'), ('dark', 'fast'), ('as is', 'press'))]

def full(first, count, old=False):
    """The whole comparison: scenes made for `count` seeds; of the rendered ones what is there. old: drawn scenes as at first."""
    number = (lambda c, s: s) if old else seeds.case_seed
    import guard_bench as gb
    out = [scene(c.split(':')[0], 'bench', c, number(c, first + s)) for c in SYNTHETIC + BIRDS for s in range(count)]
    out += [scene('loop ' + c.split(':')[0], 'scene', c, number(c, first + s)) for c in gb.SCENES for s in range(max(count // 2, 1))]
    for is_full, hands in ((False, max(count // 4, 1)), (True, max(count // 2, 1))):
        for kind, p, step, k, seed, _ in gb.turn_jobs(FULL_HANDS if is_full else first, hands, [], is_full):
            out.append(scene(NOT_FRESH if kind == 'full' else f'{kind} from a still', kind, p, step, k, seed))
    return out + [scene('exposure', 'exposure', sub, v, fps, first + s, [case], [mode]) for sub, v, fps, case, mode in EXPOSURE for s in range(max(count // 4, 1))]

def quick():
    with open(os.path.join(HERE, 'quick_set.json')) as f:
        return [scene(g, kind, *job, model=model) for g, kind, model, job in json.load(f)['scenes']]

def identity(s):
    """What makes it a different scene, for the count in the tables."""
    kind, _, job = s.spec
    if kind in ('bench', 'scene'):
        return seeds.drawn(*job)
    if kind == 'exposure':
        return ('outdoor' if job[0] else 'classroom'), job[0], job[3]
    return ('render', job[0]) if kind == 'rendered' and not isinstance(job[1], dict) else seeds.rendered(job[1] if kind == 'rendered' else job[0])

def data_files(s):
    """Rendered files this scene is made from; None: they are not there."""
    import scene3d
    kind, _, job = s.spec
    if kind in ('bench', 'scene'):
        return []
    if kind in ('full', 'rendered'):
        folder = os.path.join(scene3d.CACHE, job[0]) if kind == 'rendered' else scene3d.folder(scene3d.rc.Params(**job[0]))
        return [os.path.join(folder, f) for f in sorted(os.listdir(folder))] if os.path.isdir(folder) else None
    if kind == 'exposure':
        import exposure_bench
        p = exposure_bench.parameters(*job[:4])
    else:
        p = scene3d.rc.Params(**job[0])
    f = os.path.join(scene3d.still_path(p), 'still.npz')
    return [f] if os.path.exists(f) else None

# --- versions --------------------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class Version:
    name: str                   # as given
    who: str                    # without the commit
    tree: str
    entries: tuple
    code: str

def version(name, here):
    """here: the frozen copy of the files as they are now."""
    who, _, commit = NAMES.get(name, name).partition('@')
    tree = run_cache.checkout(commit) if commit else here
    entries = ('anchor', 'session') if who == 'rebuild' else ('bench', 'guard_bench')
    if who not in ('stock', 'movement', 'rebuild'):
        kind, _, parts = who.partition('=')
        if kind != 'guard' or not parts:
            raise SystemExit(f'unknown version {name}; see --help')
    return Version(name, who, tree, entries, run_cache.code_hash(tree, *entries))

# --- workers ---------------------------------------------------------------------------------------

class Worker:
    def __init__(s, what, tree, entries):
        env = {k: v for k, v in os.environ.items() if k not in ('SMOOTH', 'COUNT')} | {
            'OPENBLAS_NUM_THREADS': '1', 'FUJI_PROJECT': run_cache.PROJECT, 'PYTHONDONTWRITEBYTECODE': '1'}
        s.p = subprocess.Popen([sys.executable, '-I', os.path.join(HERE, 'run_worker.py'), what, tree, ','.join(entries)], env=env,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, start_new_session=True)

    def do(s, job):
        try:
            s.p.stdin.write(json.dumps(job) + '\n')
            s.p.stdin.flush()
            line = s.p.stdout.readline()
        except BrokenPipeError:
            line = ''
        if line.endswith('\n'):
            return json.loads(line)
        s.p.kill()
        return dict(error=f'the worker ended ({s.p.wait()})', died=True)

    def close(s):
        with contextlib.suppress(BrokenPipeError):
            s.p.stdin.close()
        s.p.wait()

def work(kind, jobs, n, stop, on_done):
    """jobs: [job]; kind: arguments of Worker. n workers; returns when all is done or `stop` is set and the running jobs are finished.
    A worker that ends by itself is replaced, and its job tried once more."""
    todo = queue.SimpleQueue()
    for j in jobs:
        todo.put(j)
    def loop():
        w, dead = None, 0
        while not stop.is_set() and dead < DEAD:
            try:
                job = todo.get_nowait()
            except queue.Empty:
                break
            for _ in range(2):
                w = w or Worker(*kind)
                answer = w.do(job)
                if not answer.get('died'):
                    dead = 0
                    break
                w.close()
                w, dead = None, dead + 1
                if stop.is_set():
                    break
            on_done(job, answer)
        if w:
            w.close()
    threads = [threading.Thread(target=loop) for _ in range(min(n, len(jobs)))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    while not stop.is_set() and not todo.empty():
        on_done(todo.get(), dict(error=f'not tried: {DEAD} workers had ended one after the other'))

def own_hash(name):
    h = run_cache.file_hash(os.path.join(HERE, name))
    now, kept = SAME.get(name, (None, None))
    return kept if h == now else h

class Comparison:
    def __init__(s, versions, jobs=run_cache.SLOTS):
        s.here, s.jobs, s.stop, s.lock = HERE and os.path.dirname(HERE), jobs, threading.Event(), threading.Lock()
        s.versions = [version(v, s.here) for v in versions]
        s.engine = run_cache.digest(run_cache.engine(), *(own_hash(f) for f in ('run_worker.py', 'fast.py', 'run_cache.py')))
        s.store, s.codes, s.errors, s.cpu, s.made = run_cache.Store(), {}, [], collections.Counter(), collections.Counter()

    def entries(s, scene):
        return ('exposure_bench', 'bench', 'guard_bench') if scene.kind == 'exposure' else ('bench', 'guard_bench')

    def scene_key(s, scene):
        import run_worker
        e = s.entries(scene)
        if e not in s.codes:
            s.codes[e] = run_cache.code_hash(s.here, *e, without=run_worker.LEFT_OUT)
        files = data_files(scene)
        return None if files is None else run_cache.digest('scene', s.engine, s.codes[e], scene.spec, [(os.path.basename(f), s.store.file_hash(f)) for f in files])

    def run_key(s, v, part):
        return run_cache.digest('run', s.engine, v.code, v.who, part['hash'])

    def _done(s, what):
        def f(job, answer):
            with s.lock:
                if 'error' in answer:
                    s.errors.append((what, job, answer))
                else:
                    s.cpu[what] += answer['cpu']
                    s.made[what] += 1
        return f

    def _missing(s, chunk):
        """[(version, scene key, [(who, part, run key)])] still to run of these [(scene, key)]."""
        out = []
        for _, key in chunk:
            info = s.store.get('scenes', key)
            for v in s.versions:
                runs = [(v.who, k, s.run_key(v, p)) for k, p in enumerate(info['parts'] if info else ())]
                runs = [r for r in runs if s.store.get('runs', r[2]) is None]
                if runs:
                    out.append((v, key, runs))
        return out

    def _make(s, scenes):
        by = collections.defaultdict(list)
        for c, key in scenes:
            by[s.entries(c)].append(dict(scene=c.spec, key=key, files=data_files(c), code=s.codes[s.entries(c)]))
        for e, jobs in by.items():
            work(('scene', s.here, e), jobs, s.jobs, s.stop, s._done('pictures'))

    def run(s, scenes):
        """Everything that is not there yet, in the order of the scenes."""
        keyed = [(c, s.scene_key(c)) for c in scenes]
        s.keyed = keyed
        there = [(c, k) for c, k in keyed if k]
        for i in range(0, len(there), CHUNK):
            chunk = there[i:i + CHUNK]
            s._make([(c, k) for c, k in chunk if s.store.get('scenes', k) is None])
            missing = s._missing(chunk)
            gone = {key for _, key, _ in missing if not s.store.has_frames(key)}
            s._make([(c, k) for c, k in chunk if k in gone])
            for kind in dict.fromkeys((v.tree, v.entries) for v, _, _ in missing):
                jobs = [dict(key=key, runs=runs, code=v.code) for v, key, runs in missing if (v.tree, v.entries) == kind]
                work(('follow', *kind), jobs, s.jobs, s.stop, s._done('runs'))
            s.store.clean()
            if s.stop.is_set():
                break
        return s.results(keyed)

    def results(s, keyed):
        """([(scene, label, {version: Score})], {why: how many scenes are not in it})."""
        out, left = [], collections.Counter()
        failed = {k for _, job, _ in s.errors for k in ([job['key']] if 'scene' in job else [r[2] for r in job['runs']])}
        for c, key in keyed:
            info = key and s.store.get('scenes', key)
            if not info:
                left['not rendered' if key is None else 'failed while the pictures were made' if key in failed else 'not finished'] += 1
                continue
            if info['skipped']:
                left[info['skipped']] += 1
            for p in info['parts']:
                got = {v: s.store.get('runs', s.run_key(v, p)) for v in s.versions}
                if any(r is None for r in got.values()):
                    bad = [v.name for v in s.versions if got[v] is None and s.run_key(v, p) in failed]
                    left['failed with ' + ' and '.join(bad) if bad else 'not finished'] += 1
                    continue
                m = {v.name: marks(info, p, r) for v, r in got.items()}
                if any(x is None for x in m.values()):
                    left['the spot is never inside the picture'] += 1
                else:
                    out.append((c, p['label'], m))
        return out, left

# --- marks and tables ------------------------------------------------------------------------------

def marks(info, part, run):
    """As bench.marks and guard_bench.judge give them, with the present ultratrack/sim/score.py."""
    import bench, guard_bench as gb
    if part['how'] == 'exact':
        frames = [types_frame(*m) for m in info['frames']]
        first, start = frames[0], part['start']
        ox, oy = (start[0] - first.x) / first.size, (start[1] - first.y) / first.size
        truth = [[f.time, f.x + ox * f.size, f.y + oy * f.size, f.size, bool(f.visible)] for f in frames]
        m = bench.marks(dict(band=bench.BANDS[part['picture']], truth=truth, out={'': run}))
        return m and m['']
    spots, true = {}, {}
    records = []
    for m, r, spot, near in zip(info['frames'], run, part['spots'], part['true'], strict=True):
        f = types_frame(*m)
        spots[f.time], true[f.time] = spot, near
        records.append(gb.Record(f, Place(r[0], r[1], not r[2]), None if r[3] is None else tuple(r[3])))
    return gb.judge(records, lambda f: spots[f.time], lambda t: true[t], part['picture'])

@dataclasses.dataclass
class Place:
    x: int
    y: int
    lost: bool

def types_frame(time, x, y, size, visible):
    import chase
    return chase.Frame(None, time, x, y, size, visible)

def show(results, left, names, by='group'):
    import score
    if left:
        print('left out: ' + ', '.join(f'{n} {why}' for why, n in left.items()))
    for apart in (False, True):
        full_rows = [(c.group if by == 'group' else label.split('|')[0], identity(c), m) for c, label, m in results if (c.group == NOT_FRESH) == apart]
        rows = [(label, m) for label, _, m in full_rows]
        if not rows:
            continue
        if apart:
            print(APART)
        print(score.table(seeds.counted(full_rows), names))
        print(seeds.different(full_rows))
        print(score.not_as_good(rows, names))
        n = len(rows)
        print(f'{n} runs. on the subject at the end / kept all the time, %: ' + ', '.join(
            f'{v} {100 * sum(m[v].outcome in ("kept", "back") for _, m in rows) / n:.0f}/{100 * sum(m[v].outcome == "kept" for _, m in rows) / n:.0f}' for v in names))
    missing = {why: n for why, n in left.items() if why.startswith(('not ', 'failed '))}
    say = lambda x: f'{sum(x.values())} scenes or start points are not in this table (' + ', '.join(f'{n} {why}' for why, n in x.items()) + ')'
    if missing:
        print(f'THIS TABLE IS NOT COMPLETE: {say(missing)}, left out for every version. What remains may be the easier part: do not report these numbers.')
    elif left:
        print(f'{say(left)}, left out for every version. They cannot be judged; nothing failed.')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('set', choices=('quick', 'full'))
    ap.add_argument('versions', nargs='*', default=[], metavar='VERSION')
    ap.add_argument('--first', type=int, help='full: first seed; needed, and fresh for a report')
    ap.add_argument('--seeds', type=int, default=8)
    ap.add_argument('--old-seeds', action='store_true', help='full: drawn scenes as at first, the same pictures for all cases of a seed')
    ap.add_argument('--only', help='comma list of beginnings of the rows')
    ap.add_argument('--by', choices=('group', 'case'), default='group')
    ap.add_argument('--minutes', type=float, help='stop after this long; what is ready stays')
    ap.add_argument('--jobs', type=int, default=run_cache.SLOTS)
    a = ap.parse_args()
    names, t = a.versions or list(USUAL), time.time()
    if a.set == 'full' and a.first is None:
        ap.error('full needs --first SEED')
    scenes = quick() if a.set == 'quick' else full(a.first, a.seeds, a.old_seeds)
    scenes = [s for s in scenes if not a.only or s.group.startswith(tuple(a.only.split(',')))]
    c = Comparison(names, min(max(a.jobs, 1), run_cache.SLOTS))
    done = threading.Event()
    def watch():                    # Ctrl-C reaches the main thread, which only waits
        try:
            if not done.wait(a.minutes * 60 if a.minutes else None):
                c.stop.set()
        except KeyboardInterrupt:
            print('stopping: the runs under way are finished first', file=sys.stderr)
            c.stop.set()
    out = []
    def go():
        try:
            out.append(c.run(scenes))
        except BaseException as e:
            out.append(e)
        done.set()
    th = threading.Thread(target=go)
    th.start()
    watch()
    th.join()
    if isinstance(out[0], BaseException):
        raise out[0]
    print(f'# {a.set}, {len(scenes)} scenes, {time.time() - t:.0f} s; made now: {c.made["pictures"]} scenes ({c.cpu["pictures"]:.0f} s of processor time), '
          f'{c.made["runs"]} x a version on a scene ({c.cpu["runs"]:.0f} s); the rest was there')
    for v in c.versions:
        print(f'# {v.name}: {v.who} {os.path.basename(v.tree)}/{v.code[:8]}')
    for what, job, e in c.errors[:5]:
        print(f'ERROR in {what} {job.get("scene") or [r[0] for r in job["runs"]]}: {e["error"]}')
    if len(c.errors) > 5:
        print(f'and {len(c.errors) - 5} more errors')
    show(*out[0], names, a.by)
    if c.errors:
        raise SystemExit(f'{len(c.errors)} jobs failed')

if __name__ == '__main__':
    if not os.environ.get('FUJI_PROJECT'):          # go on from a copy of the files, so that nobody's editing gets in between
        here = run_cache.freeze()
        os.environ['FUJI_PROJECT'] = run_cache.PROJECT
        os.execv(sys.executable, [sys.executable, '-I', os.path.join(here, 'sim', 'versus.py'), *sys.argv[1:]])
    main()
