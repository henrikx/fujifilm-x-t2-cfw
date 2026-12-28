"""Runs pytest, or a script, and writes down every file it uses (tools/check, docs/checking.md):   watch.py RECORD ROOT pytest PLAN [arguments]  |  watch.py RECORD ROOT SCRIPT [arguments]

RECORD gets a line of JSON for each new fact, also from processes that are forked:
  ["r"|"w"|"l"|"s", PATH]     a file opened to read (also when it is not there) or to write, a folder listed, a path asked for with os.stat
  ["i", PATH]  ["m", [NAME]]  a folder looked through for a module, all modules that were loaded: a new file with such a name in such a folder would be another module
  ["p", ARGUMENTS, FOLDER]    another program started: what it opens is not seen here
  ["all", [ID]]  ["mine", [ID]]  ["t", ID, OUTCOME, SECONDS, REASON]  ["end", CODE]       with pytest: the tests of the file, those of this part, each result
PLAN: a file of JSON: {"known": [ID], "only": [ID] or null, "part": K, "parts": N, "seconds": {ID: SECONDS}}. What passed before on the same inputs is left out, and the rest shared out by its time."""
import json, multiprocessing.util, os, runpy, sys
RECORD, ROOT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
IGNORED = tuple(os.path.realpath(p) + '/' for p in ('/proc', '/dev', '/sys', '/tmp', '/usr', '/etc', '/lib', '/lib64', '/run')) + tuple(p + '/' for p in [os.environ.get('TMPDIR')] if p)
OUTCOMES = 'failed', 'error', 'unexpected pass'
quiet = [False]                          # pytest looks around in the folders on its way to the file
out, seen, real_stat = os.open(RECORD, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_CLOEXEC, 0o644), set(), os.stat

def note(*what): os.write(out, (json.dumps(what) + '\n').encode())
def path_of(p):
    if isinstance(p, int) or p is None: return None
    p = os.path.normpath(os.path.join(os.getcwd(), os.fsdecode(p)))
    folder, name = os.path.split(p)
    if os.path.basename(folder) == '__pycache__' and '.' in name: p = os.path.join(os.path.dirname(folder), name.split('.')[0] + '.py')          # compiled from that one
    return p
def file(kind, p):
    if quiet[0] and kind in 'ls': return
    if kind in 'wsl' and '__pycache__' in os.fsdecode(p if isinstance(p, (str, bytes, os.PathLike)) else ''): return
    p = path_of(p)
    if p and (kind, p) not in seen:
        seen.add((kind, p))
        if (p + '/').startswith(ROOT + '/') or not (p + '/').startswith(IGNORED): note(kind, p)
def plain(a): return [os.fsdecode(x) if isinstance(x, (str, bytes, os.PathLike)) else str(x) for x in ([a] if isinstance(a, (str, bytes, os.PathLike)) else a)]
def hook(event, args):
    if event == 'open':
        _, mode, flags = args
        writes = isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR)
        file('w' if writes and not (mode and '+' in mode and 'r' in mode) else 'r', args[0])
        if writes and mode and '+' in mode: file('w', args[0])
    elif event in ('os.listdir', 'os.scandir'): file('i' if sys._getframe(1).f_code.co_filename.startswith('<frozen importlib') else 'l', args[0] or '.')
    elif event == 'ctypes.dlopen' and args[0] and '/' in os.fsdecode(args[0]): file('r', args[0])
    elif event == 'subprocess.Popen': note('p', plain(args[1]), path_of(args[2] or '.'))
    elif event in ('os.system', 'os.exec', 'os.posix_spawn'): note('p', ['?', *plain(args[0])], os.getcwd())
def stat(path, *a, **k):
    try: file('s', path)
    except (TypeError, ValueError, OSError): pass
    return real_stat(path, *a, **k)

def another_python(path, args, fds, start=multiprocessing.util.spawnv_passfds):
    """multiprocessing without fork starts it with no word to the hook. The one that only counts shared memory reads nothing of ours."""
    if not any(b'resource_tracker' in os.fsencode(a) for a in args): note('p', ['?', *plain(args)], os.getcwd())
    return start(path, args, fds)

def pytest_wrapper(f):
    if sys.argv[3] != 'pytest': return f
    import pytest; return pytest.hookimpl(wrapper=True)(f)
class Part:
    """The plug-in: takes its share of the tests, and tells how each one went."""
    def __init__(s, plan):
        with open(plan) as f: s.plan = json.load(f)
        s.took, s.told = {}, set()
    @pytest_wrapper
    def pytest_make_collect_report(s, collector):
        was, quiet[0] = quiet[0], not hasattr(type(collector), 'obj')                      # a test file has one, a folder has not
        try: return (yield)
        finally: quiet[0] = was
    def pytest_collection_modifyitems(s, config, items):
        p = s.plan; note('all', [i.nodeid for i in items]); known = set(p['known'])
        want = [i for i in items if i.nodeid not in known and (p['only'] is None or i.nodeid in p['only'])]
        times = p['seconds']; usual = sum(times.values()) / len(times) if times else .1; sums = [0] * p['parts']; mine = []
        for i in sorted(want, key=lambda i: (-times.get(i.nodeid, usual), i.nodeid)):           # the same in every part: the longest first, always to the one with the least
            k = sums.index(min(sums)); sums[k] += times.get(i.nodeid, usual) + .001
            if k == p['part']: mine.append(i.nodeid)
        mine = set(mine); note('mine', sorted(mine)); left = [i for i in items if i.nodeid not in mine]
        if left: config.hook.pytest_deselected(items=left)
        items[:] = [i for i in items if i.nodeid in mine]
    def pytest_collectreport(s, report):
        if not report.passed: note('t', report.nodeid, 'not collected' if report.failed else 'file skipped', 0, reason(report))
    def pytest_runtest_logreport(s, report):
        i = report.nodeid; s.took[i] = s.took.get(i, 0) + report.duration; xfail = hasattr(report, 'wasxfail')
        if report.failed: how = 'failed' if report.when == 'call' else 'error'
        elif report.skipped: how = 'expected failure' if xfail else 'skipped'
        elif report.when == 'call' and xfail: how = 'unexpected pass, allowed'
        else: how = 'passed' if report.when == 'teardown' else None
        if how == 'passed' and i in s.told: how = None
        if how: s.told.add(i); note('t', i, how, round(s.took[i], 3), '' if how == 'passed' else reason(report))
        elif report.when == 'teardown': note('t', i, 'time', round(s.took[i], 3), '')
def reason(report):
    r = report.longrepr
    if crash := getattr(r, 'reprcrash', None): return ' '.join(crash.message.split())[:300]          # the whole message: [[known]] in tools/check.toml looks for its pattern here
    return (r[2] if isinstance(r, tuple) else getattr(report, 'wasxfail', '') or str(r).strip().splitlines()[-1])[:300] if r or hasattr(report, 'wasxfail') else ''

if __name__ == '__main__':
    what, sys.argv = sys.argv[3], sys.argv[3:]; part = Part(sys.argv[1]) if what == 'pytest' else None
    sys.addaudithook(hook); os.stat = stat
    multiprocessing.set_start_method('fork'); multiprocessing.util.spawnv_passfds = another_python          # the usual way from Python 3.14 on hides what the others read
    if what == 'pytest':
        import pytest
        sys.path[0] = os.getcwd(); code = int(pytest.main(sys.argv[2:], plugins=[part]))         # as python -m pytest
    else:
        sys.path[0] = os.path.dirname(os.path.abspath(what)); file('r', what); code = 0
        try: runpy.run_path(what, run_name='__main__')
        except SystemExit as e: code = e.code if isinstance(e.code, int) else int(e.code is not None)
        if code is None: code = 0
    sys.stdout.flush(); note('m', sorted({n.split('.')[0] for n in list(sys.modules)})); note('end', code); sys.exit(code)
