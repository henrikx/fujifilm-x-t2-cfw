"""sim/versus.py and sim/run_cache.py: nothing is run twice, and nothing old is taken for something new."""
import fcntl, json, multiprocessing, os, shutil, subprocess, sys, threading, time
import numpy as np, pytest
import run_cache, run_worker, seeds, versus

CODE = {'sim/chase.py': 'import tracker\n', 'sim/tracker.py': 'A = 1\n', 'sim/other.py': 'B = 1\n', 'sim/rebuild/bench.py': 'import chase\ndef f():\n    import late\n',
        'sim/guard_bench.py': 'import bench\n', 'sim/late.py': 'C = 1\n', 'scene/hand.py': 'D = 1\n'}

RENDERS = pytest.mark.skipif(not os.path.isdir(os.path.join(os.path.dirname(__file__), '..', '..', 'work', 'cache')), reason='needs the full renders in work/cache (scene/)')

@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(run_cache, 'ROOT', str(tmp_path / 'cache'))
    monkeypatch.setenv('FUJI_CACHE', str(tmp_path / 'cache'))
    return tmp_path / 'cache'

def project(folder, **changed):
    for f, text in CODE.items():
        p = folder / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(changed.get(p.stem, text))
    return str(folder)

def test_digest_keeps_values_apart():
    x = [('ab', 'c'), ('a', 'bc'), ('abc',), (b'ab', 'c'), (['ab', 'c'],), (1,), ('1',), (1.0000000000000002,), (None,)]
    assert len({run_cache.digest(*v) for v in x}) == len(x)

def test_code_hash_follows_every_import(tmp_path):
    tree = project(tmp_path / 'a')
    assert set(run_cache.closure(tree, 'guard_bench')) == {'guard_bench', 'bench', 'chase', 'tracker', 'late'}
    before = run_cache.code_hash(tree, 'guard_bench')
    assert run_cache.code_hash(project(tmp_path / 'b'), 'guard_bench') == before
    for name in ('guard_bench', 'bench', 'chase', 'tracker', 'late'):
        assert run_cache.code_hash(project(tmp_path / name, **{name: 'import chase, late, bench, tracker  # changed\n'}), 'guard_bench') != before, name
    assert run_cache.code_hash(project(tmp_path / 'c', other='B = 2\n'), 'guard_bench') == before

def test_frozen_code_does_not_follow_the_files(tmp_path, cache):
    tree = project(tmp_path / 'a')
    one = run_cache.freeze(tree)
    assert run_cache.freeze(tree) == one
    (tmp_path / 'a' / 'sim' / 'tracker.py').write_text('A = 2\n')
    two = run_cache.freeze(tree)
    assert two != one and open(os.path.join(one, 'sim', 'tracker.py')).read() == 'A = 1\n'

def test_engine_changes_with_firmware_and_libraries(tmp_path, monkeypatch):
    import unicorn
    for f in run_cache.FIRMWARE:
        (tmp_path / f).write_bytes(b'x')
    seen = [run_cache.engine(str(tmp_path))]
    assert run_cache.engine(str(tmp_path)) == seen[0]
    (tmp_path / run_cache.FIRMWARE[2]).write_bytes(b'y')
    seen.append(run_cache.engine(str(tmp_path)))
    monkeypatch.setattr(unicorn, '__version__', '0')
    seen.append(run_cache.engine(str(tmp_path)))
    monkeypatch.setattr(np, '__version__', '0')
    seen.append(run_cache.engine(str(tmp_path)))
    assert len(set(seen)) == 4

def test_keys_change_with_everything(cache, monkeypatch):
    c = versus.Comparison(['stock', 'new'])
    s = versus.scene('x', 'bench', 'turn:hard:60', 3)
    key = c.scene_key(s)
    assert c.scene_key(versus.scene('another row', 'bench', 'turn:hard:60', 3)) == key
    others = [versus.scene('x', 'bench', 'turn:hard:60', 4), versus.scene('x', 'bench', 'turn:hard:61', 3), versus.scene('x', 'scene', 'turn:hard:60', 3),
              versus.scene('x', 'scene', 'turn:hard:60', 3, model='hard')]
    keys = [key, *map(c.scene_key, others)]
    p = dict(hash='a')
    keys += [c.run_key(v, p) for v in c.versions] + [c.run_key(c.versions[0], dict(hash='b'))]
    c.codes = {k: 'new code' for k in c.codes}
    keys.append(c.scene_key(s))
    c.engine = 'another'
    keys += [c.scene_key(s), c.run_key(c.versions[0], p)]
    assert len(set(keys)) == len(keys)

def test_changed_render_is_a_changed_file(cache, tmp_path):
    store, f = run_cache.Store(str(cache)), tmp_path / 'still.npz'
    f.write_bytes(b'1')
    a = store.file_hash(f)
    assert store.file_hash(f) == a
    f.write_bytes(b'2')
    assert store.file_hash(f) != a

def test_clean_up_deletes_the_oldest_pictures_only(cache):
    store = run_cache.Store(str(cache))
    for k in range(5):
        store.put_frames(str(k), np.zeros(1000, np.uint8))
        os.utime(store.frames(str(k)), (k + 1, k + 1))
    store.put('runs', 'r', 1)
    assert store.has_frames('0')                            # used now, so no longer the oldest
    assert store.clean(limit=3500, spare=0) == 2
    assert [store.has_frames(str(k)) for k in range(5)] == [True, False, False, True, True]
    assert store.clean(limit=0, spare=0) == 0               # all used a moment ago: someone may be reading them
    assert store.get('runs', 'r') == 1 and store.get('runs', 'q') is None

def _hold(root, n, ready, go):
    run_cache.ROOT = root
    with run_cache.slot(n) as k:
        ready.put(k)
        go.wait(30)

def test_places_are_shared_between_processes(cache):
    ctx = multiprocessing.get_context('fork')
    ready, go = ctx.Queue(), ctx.Event()
    ps = [ctx.Process(target=_hold, args=(str(cache), 2, ready, go)) for _ in range(3)]
    for p in ps:
        p.start()
    assert {ready.get(timeout=20), ready.get(timeout=20)} == {0, 1}
    time.sleep(.3)
    assert ready.empty()                                    # the third one waits
    ps_alive = [p for p in ps if p.is_alive()]
    assert len(ps_alive) == 3
    go.set()
    ready.get(timeout=20)
    for p in ps:
        p.join(20)

def test_quick_set():
    q = versus.quick()
    assert 100 <= len(q) <= 200 and len(set(q)) == len(q)
    for s in q:
        job = s.spec[2]
        if s.kind in ('bench', 'scene'):
            assert job[1] in {seeds.case_seed(job[0], k) for k in range(versus.FRESH)}, job
        else:
            assert job[3] < versus.FRESH
    assert {'fast turn', 'full render', 'lookalike', 'hidden', 'moving subject', 'small subject', 'bird, sky', 'bird, trees', 'exposure', 'all should pass'} <= {s.group for s in q}

def test_same_as_the_benches_and_only_once(cache, monkeypatch):
    """The whole way with real workers: what the old benches give, and nothing is run a second time."""
    import bench, guard_bench as gb
    monkeypatch.setattr(versus, 'HERE', os.path.join(run_cache.freeze(), 'sim'))       # someone may be editing the files
    scenes = [versus.scene('a', 'bench', 'turn:hard:200', 5), versus.scene('b', 'scene', 'turn:hard:120', 5)]
    names = ['stock', 'guard=new', 'rebuild']
    c = versus.Comparison(names, 2)
    out, left = c.run(scenes)
    assert not c.errors and not left and c.made == {'pictures': 2, 'runs': 6}      # a job for each scene and each version's code
    by = {s.group: m for s, _, m in out}
    old = bench.marks(bench.synthetic(('turn:hard:200', 5, names))[1])
    assert {n: old[n] for n in names} == by['a']
    gb.MODEL = 'likely'
    loop = gb.scene_job(('turn:hard:120', 5, ['stock', 'new']))[1]
    assert loop == {'stock': by['b']['stock'], 'new': by['b']['guard=new']}
    again = versus.Comparison(names, 2)
    assert again.run(scenes)[0] == out and not again.made
    os.unlink(again.store.frames(again.keyed[0][1]))        # pictures deleted meanwhile: only made again when a version needs them
    third = versus.Comparison(['stock', 'movement'], 2)
    third.run(scenes)
    assert third.made == {'pictures': 1, 'runs': 2} and not third.errors

def test_one_scene_after_the_other_in_one_worker(cache, monkeypatch):
    """What one scene reads is no reason to refuse the next one; nor is an error on the way."""
    monkeypatch.setattr(versus, 'HERE', os.path.join(run_cache.freeze(), 'sim'))
    scenes = [versus.scene('a', 'bench', c, 5) for c in ('turn:hard:200', 'no:such:case', 'reversal:hard:80')]
    c = versus.Comparison(['rebuild'], 1)
    out, left = c.run(scenes)
    assert len(out) == 2 and c.made == {'pictures': 2, 'runs': 2} and len(c.errors) == 1 and 'DATA_FILES' not in c.errors[0][2]['error']
    assert left == {'failed while the pictures were made': 1}

# --- files a version reads -------------------------------------------------------------------------

def test_our_own_files_keep_their_keys():
    """The keys of all stored results cover these files. After a change in one: if every result stays the same, write its new hash into
    versus.SAME (the stored results stay valid); if not, take its line out (everything is made anew)."""
    for f, (now, _) in versus.SAME.items():
        assert run_cache.file_hash(os.path.join(run_cache.CODE, 'sim', f)) == now, f

def test_declared_data_is_part_of_the_code(tmp_path):
    plain = project(tmp_path / 'a')
    old = run_cache.digest(*sorted((m, run_cache.file_hash(p)) for m, p in run_cache.closure(plain, 'guard_bench').items()))
    assert run_cache.code_hash(plain, 'guard_bench') == old             # nothing declared: the key it always was
    tree = project(tmp_path / 'b', tracker="DATA_FILES = 'sim/limits.json', 'work/table.npy'\n")
    (tmp_path / 'b' / 'work').mkdir()
    seen = [run_cache.code_hash(tree, 'guard_bench')]                   # not there yet
    for f in ('sim/limits.json', 'work/table.npy'):
        for text in 'xy':
            (tmp_path / 'b' / f).write_text(text)
            seen.append(run_cache.code_hash(tree, 'guard_bench'))
    assert len(set(seen)) == 5
    other = project(tmp_path / 'c', other="DATA_FILES = 'sim/limits.json',\n")          # not imported by the version
    assert run_cache.code_hash(other, 'guard_bench') == old
    for wrong in ("DATA_FILES = NAMES\n", "DATA_FILES = 'sim/limits.json'\n", "DATA_FILES = '/etc/passwd',\n", "DATA_FILES = '../x',\n"):
        with pytest.raises(ValueError, match='DATA_FILES'):
            run_cache.code_hash(project(tmp_path / 'd', tracker=wrong), 'guard_bench')

def test_declared_data_is_frozen_with_the_code(tmp_path, cache):
    tree = project(tmp_path / 'a')
    (tmp_path / 'a' / 'sim' / 'weights.npy').write_bytes(b'1')
    before = run_cache.freeze(tree)
    assert not os.path.exists(os.path.join(before, 'sim', 'weights.npy'))
    project(tmp_path / 'a', tracker="DATA_FILES = 'sim/weights.npy', 'work/table.npy'\n")
    one = run_cache.freeze(tree)
    (tmp_path / 'a' / 'sim' / 'weights.npy').write_bytes(b'2')
    two = run_cache.freeze(tree)
    assert one != two and [open(os.path.join(t, 'sim', 'weights.npy'), 'rb').read() for t in (one, two)] == [b'1', b'2']

def test_watch_sees_every_way_to_open(tmp_path):
    """In a process of its own: a hook cannot be taken out again."""
    code = f'''
import sys, os, subprocess
sys.path.insert(0, {run_cache.HERE!r})
import run_worker, numpy as np
d = {str(tmp_path)!r}
for n in 'abcdefgh':
    np.save(f'{{d}}/{{n}}.npy', np.zeros(4096))
w = run_worker.Watch([f'{{d}}/a.npy'])
np.load(f'{{d}}/b.npy')
with w:
    np.load(f'{{d}}/a.npy')                                 # covered
    np.load(f'{{d}}/c.npy'); np.load(f'{{d}}/d.npy', mmap_mode='r'); np.memmap(f'{{d}}/e.npy', mode='r'); np.fromfile(f'{{d}}/f.npy')
    os.close(os.open(f'{{d}}/g.npy', os.O_RDONLY))
    os.chdir(d); open('h.npy', 'rb').close()
    open(f'{{d}}/log', 'w').close()                         # only written
    try: open(f'{{d}}/none.npy')
    except OSError: pass
    import colorsys                                         # Python's own
    subprocess.run(['true'])
np.load(f'{{d}}/b.npy')
print(*(os.path.basename(x) for x in w.uncovered()))
'''
    r = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True)
    assert r.stdout.split() == ['c.npy', 'd.npy', 'e.npy', 'f.npy', 'g.npy', 'h.npy', 'none.npy', 'true'], r.stderr

def with_line(tmp_path, monkeypatch, line, name='tree'):
    """The project with a line added to sim/rebuild/anchor.py, as the files as they are now."""
    tree = tmp_path / name
    shutil.copytree(run_cache.freeze(), tree, symlinks=True)
    with open(tree / 'sim/rebuild/anchor.py', 'a') as f:
        f.write('\n' + line + '\n')
    (tree / 'sim/review.json').write_text('{"LIMIT": 0.68}')
    monkeypatch.setattr(versus, 'HERE', os.path.join(run_cache.freeze(str(tree)), 'sim'))
    return tree

def test_a_file_the_key_does_not_cover_is_refused(cache, tmp_path, monkeypatch):
    read = "import json, os\nwith open(os.path.join(os.path.dirname(__file__), '..', 'review.json')) as f:\n    LIMIT = json.load(f)['LIMIT']"
    scenes = [versus.scene('a', 'bench', 'turn:hard:200', s) for s in (5, 6)]
    with_line(tmp_path, monkeypatch, read)
    c = versus.Comparison(['rebuild'], 1)
    out, left = c.run(scenes)
    assert not out and c.made == {'pictures': 2} and len(c.errors) == 2     # the second one too, though the file was read before it
    assert all('review.json' in e['error'] and 'DATA_FILES' in e['error'] for *_, e in c.errors)
    codes = set()
    for name, limit in (('one', '0.68'), ('two', '0.02')):
        tree = with_line(tmp_path, monkeypatch, "DATA_FILES = 'sim/review.json',\n" + read, name)
        (tree / 'sim/review.json').write_text('{"LIMIT": %s}' % limit)
        monkeypatch.setattr(versus, 'HERE', os.path.join(run_cache.freeze(str(tree)), 'sim'))
        c = versus.Comparison(['rebuild'], 1)
        c.run(scenes[:1])
        assert not c.errors and c.made == {'runs': 1}
        codes.add(c.versions[0].code)
    assert len(codes) == 2

def test_a_declared_file_that_changes_meanwhile_is_refused(cache, tmp_path, monkeypatch):
    with_line(tmp_path, monkeypatch, "DATA_FILES = 'sim/review.json',")
    c = versus.Comparison(['rebuild'], 1)
    (tmp_path / 'x').write_text('{}')
    os.replace(tmp_path / 'x', os.path.join(c.versions[0].tree, 'sim/review.json'))
    c.run([versus.scene('a', 'bench', 'turn:hard:200', 5)])
    assert c.made == {'pictures': 1} and 'changed' in c.errors[0][2]['error']

# --- workers ---------------------------------------------------------------------------------------

class FakeWorker:
    """Dies on jobs in `deadly` as often as told there."""
    deadly, started = {}, 0
    def __init__(s, *_):
        FakeWorker.started += 1
        s.dead = False
    def do(s, job):
        assert not s.dead, 'a dead worker was asked again'
        if s.deadly.get(job, 0) > 0:
            s.deadly[job] -= 1
            s.dead = True
            return dict(error='the worker ended (-9)', died=True)
        return dict(cpu=0)
    def close(s):
        pass

@pytest.mark.parametrize('n', (1, 2))
@pytest.mark.parametrize('deadly, failed, started', (({3: 1}, [], 1), ({3: 9}, [3], 2), ({k: 9 for k in range(8)}, list(range(8)), None)))
def test_a_dead_worker_is_replaced(monkeypatch, n, deadly, failed, started):
    monkeypatch.setattr(versus, 'Worker', FakeWorker)
    monkeypatch.setattr(FakeWorker, 'deadly', dict(deadly))
    monkeypatch.setattr(FakeWorker, 'started', 0)
    seen = {}
    versus.work(('x',), list(range(8)), n, threading.Event(), lambda j, a: seen.update({j: 'error' in a}))
    assert set(seen) == set(range(8)) and [j for j in sorted(seen) if seen[j]] == failed        # every job has an answer
    if started:
        assert FakeWorker.started <= n + started
    else:
        assert FakeWorker.started <= versus.DEAD * n        # when each one dies at once, it is given up

def test_a_killed_worker_says_so(cache):
    w = versus.Worker('scene', run_cache.freeze(), ('bench', 'guard_bench'))
    w.p.kill()
    a = w.do(dict(scene=['bench', None, ['turn:hard:200', 5]], key='k'))
    assert a['died'] and '-9' in a['error']
    w.close()

def test_exposure_scenes_leave_the_bench_as_it_was(monkeypatch):
    import exposure_bench as eb
    before, seen = (eb.develop, eb.follow), []
    monkeypatch.setattr(eb, 'job', lambda a: seen.append(eb.develop is not before[0]))
    for _ in range(3):
        run_worker.exposure_scene(['flowers', 60, 30, 0, ['bright'], ['fast']], 'likely')
        assert (eb.develop, eb.follow) == before
    assert seen == [True] * 3

# --- the table -------------------------------------------------------------------------------------

def results(*rows):
    import score
    s = lambda o: score.Score(o, 0., 0., 0., 0., 0., 0., 0., 0, 9)
    return [(versus.scene(group, 'bench', case, 1), f'{case}|x', {'stock': s(a), 'new': s(b)}) for group, case, a, b in rows]

def test_scenes_that_are_never_fresh_are_counted_apart(capsys):
    versus.show(results(('turn', 'turn:hard:60', 'kept', 'kept'), (versus.NOT_FRESH, 'full', 'lost', 'kept')), {}, ['stock', 'new'])
    out = capsys.readouterr().out
    first, apart = out.split(versus.APART)
    assert versus.NOT_FRESH not in first and versus.NOT_FRESH in apart
    assert '1 runs. on the subject at the end / kept all the time, %: stock 100/100, new 100/100' in first
    assert 'stock 0/0, new 100/100' in apart
    versus.show(results((versus.NOT_FRESH, 'full', 'lost', 'kept')), {}, ['stock', 'new'], 'case')
    assert versus.APART in capsys.readouterr().out

@RENDERS
def test_full_renders_are_there_for_every_seed_and_say_so():
    rows = {first: [s for s in versus.full(first, 8) if s.kind == 'full'] for first in (1000, 1050, 1100)}
    assert len(rows[1000]) == 48 and rows[1000] == rows[1050] == rows[1100]
    assert {s.group for s in rows[1000]} == {versus.NOT_FRESH} and 'not fresh' in versus.NOT_FRESH and versus.NOT_FRESH.startswith('full render')

def test_the_last_line_says_what_is_left_out(capsys):
    rows, names = results(('turn', 'turn:hard:60', 'kept', 'kept')), ['stock', 'new']
    last = lambda left, rows=rows: (versus.show(rows, left, names), capsys.readouterr().out.strip().splitlines()[-1])[1]
    assert last({}).startswith('1 runs.')
    x = last({'failed with new': 2, 'not finished': 3})
    assert x.startswith('THIS TABLE IS NOT COMPLETE: 5 ') and '2 failed with new' in x and '3 not finished' in x and 'easier' in x
    assert last({'not finished': 3}, []).startswith('THIS TABLE IS NOT COMPLETE: 3 ')
    x = last({'the hand leaves the still': 2})
    assert x.startswith('2 scenes or start points are not in this table') and 'NOT COMPLETE' not in x

def test_a_failed_scene_is_not_called_unfinished(cache, monkeypatch):
    c = versus.Comparison(['stock', 'new'])
    scenes = [versus.scene('x', 'bench', 'turn:hard:60', s) for s in (1, 2, 3)]
    keyed = [(s, c.scene_key(s)) for s in scenes]
    for _, k in keyed[:2]:
        c.store.put('scenes', k, dict(skipped=None, parts=[dict(hash=k)]))
    c.errors = [('runs', dict(key=keyed[0][1], runs=[['guard=new', 0, c.run_key(c.versions[1], dict(hash=keyed[0][1]))]]), dict(error='')),
                ('pictures', dict(key=keyed[2][1], scene=[]), dict(error=''))]
    assert c.results(keyed)[1] == {'failed with new': 1, 'not finished': 1, 'failed while the pictures were made': 1}
