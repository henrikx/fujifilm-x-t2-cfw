"""tools/check on a small project of its own: nothing that a change needs is left out, and nothing uncertain is remembered (docs/checking.md)."""
import json, os, pathlib, shutil, signal, subprocess, sys, tempfile, time
import pytest
IMAGE = os.environ.get('EMULATOR_IMAGE') or 'localhost/fuji-emulator'
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.join(HERE, '..', 'tools')
TABLE = '''untested = ["docs/", "*.md", "tools/check.toml"]
shortest_part = 0.5
of_all = ["src/"]
of_a_build = []
[[build]]
out = "out"
run = "tools/build.sh"
[[run]]
name = "a program"
run = "sim/program.py 3"
'''
FILES = {'src/a.h': 'one\n', 'src/a.c': 'two\n', 'mods/m.py': 'def twice(x): return 2 * x\n', 'mods/other.py': 'X = 1\n', 'docs/a.md': 'text\n', '.gitignore': 'work\n__pycache__/\n',
         'tools/build.sh': '#!/bin/bash\nset -eu\ncd "$(dirname "$0")/.."; if grep -q broken src/a.c; then exit 1; fi; mkdir -p work/out; cat src/a.h src/a.c > work/out/a.bin\n',
         'sim/program.py': 'import os, sys\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mods"))\nimport m\nsys.exit(m.twice(int(sys.argv[1])) != 6)\n',
         'tests/test_built.py': 'import os, pytest\nif not os.path.exists("work/out/a.bin"): pytest.skip("run tools/build.sh first", allow_module_level=True)\ndef test_it(): assert open("work/out/a.bin").read().startswith("one")\n',
         'tests/test_m.py': 'import sys, pytest\nsys.path.insert(0, "mods")\nimport m\n@pytest.mark.parametrize("x", range(6))\ndef test_twice(x): assert m.twice(x) == x + x\n',
         'tests/test_other.py': 'import sys, time, pytest\nsys.path.insert(0, "mods")\nimport other\n@pytest.mark.parametrize("n", range(4))\ndef test_x(n): time.sleep(.3); assert other.X\n'
                                '@pytest.mark.xfail(strict=True)\ndef test_known(): assert False\n@pytest.mark.skip(reason="no such camera")\ndef test_left(): pass\n'}
ALL = 13           # tests that pass, with the program

class Project:
    def __init__(s, root, shared):
        s.root = root
        if not root.exists():
            for f, text in FILES.items(): s.write(f, text)
            for f in 'check', 'checking/watch.py', 'checking/camera.py': (root / 'tools' / f).parent.mkdir(exist_ok=True); shutil.copy(os.path.join(TOOLS, f), root / 'tools' / f)
            s.write('tools/check.toml', TABLE); (root / 'tools/build.sh').chmod(0o755); s.git('init', '-qb', 'main'); s.git('add', '.'); s.git('commit', '-qm', 'first')
        (root / 'work').symlink_to(shared)
    def write(s, f, text): (s.root / f).parent.mkdir(parents=True, exist_ok=True); (s.root / f).write_text(text)
    def git(s, *a): subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=s.root, check=True, capture_output=True)
    def start(s, *a, **k): return subprocess.Popen([sys.executable, str(s.root / 'tools/check'), '--jobs', '4', '--memory', '0', '--timings', str(s.root.parent / (s.root.name + '.json')), *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **k)
    def check(s, *a, code=0, **k):
        p = s.start(*a, **k); said = p.communicate(timeout=60)[0]; assert p.returncode == code, said
        with open(s.root.parent / (s.root.name + '.json')) if (s.root.parent / (s.root.name + '.json')).exists() else open(os.devnull) as f: s.last = json.loads(f.read() or '{}')
        return said
    def ran(s): return {n.split('/')[-1] for n in s.last}

@pytest.fixture
def project():
    """Not in /tmp: a test with a /tmp of its own would not find it."""
    with tempfile.TemporaryDirectory(prefix='test-check-', dir='/var/tmp') as d:
        at = pathlib.Path(d); shared = at / 'shared' / 'work'; shared.mkdir(parents=True); (shared / 'venv').symlink_to(sys.prefix); yield Project(at / 'one', shared)
def second(project, name='two'):
    project.git('worktree', 'add', '-q', '-b', name, str(project.root.parent / name)); return Project(project.root.parent / name, project.root.parent / 'shared' / 'work')

def test_the_same_as_pytest_by_itself(project):
    """Also when a file is run in parts: the same tests, each once, with the same results."""
    said = project.check('--all'); assert f'All good: {ALL} tests passed' in said and 'no such camera' in said
    (project.root / 'work').unlink(); (project.root / 'work' / 'out').mkdir(parents=True); (project.root / 'work/out/a.bin').write_text('one\ntwo\n')
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-rA', '-p', 'no:cacheprovider', 'tests'], cwd=project.root, capture_output=True, text=True).stdout
    shutil.rmtree(project.root / 'work'); (project.root / 'work').symlink_to(project.root.parent / 'shared' / 'work')
    plain = {l.split()[1] for l in r.splitlines() if l.startswith('PASSED')}; assert len(plain) == ALL - 2          # the program, the expected failure
    for again in range(2):
        said = project.check('--all', '--fresh'); how = [x for n, rs in project.last.items() if n.startswith('tests') for r in rs for x in r['how'].items()]
        assert '(part 2 of' in said and sorted(i for i, h in how if h == 'passed') == sorted(plain) and [h for i, h in how if h != 'passed'] in (['expected failure', 'skipped'], ['skipped', 'expected failure'])

def test_a_changed_source_runs_its_users_again_and_nothing_else(project):
    project.check('--all'); assert 'All good: 0 tests' in project.check('--all') and not project.last
    assert 'good before with the same files' in project.check() and not project.last
    project.write('src/a.h', 'one more\n'); assert 'tests/test_built.py: uses src/a.h' in project.check('--list'); project.check(); assert project.ran() == {'test_built.py'}
    project.write('mods/m.py', 'def twice(x): return x + x\n'); project.check(); assert project.ran() == {'test_m.py', 'a program'}
    project.check(); assert not project.last
    project.write('mods/m.py', FILES['mods/m.py']); project.write('src/a.h', FILES['src/a.h']); project.check(); assert not project.last           # as it was: known
    project.write('docs/a.md', 'other\n'); project.check(); assert not project.last
    project.write('tests/test_m.py', FILES['tests/test_m.py'] + 'def test_new(): pass\n'); assert '7 passed' in project.check(); assert project.ran() == {'test_m.py'}

def test_a_fault_fails_and_is_not_remembered(project):
    project.check('--all'); project.write('mods/m.py', 'def twice(x): return 2 * x + (x == 3)\n')
    for _ in range(2):
        said = project.check(code=1); assert 'failed: tests/test_m.py::test_twice[3]' in said and 'failed: run' in said and 'Only these again: tools/check' in said
    assert '1 failed' in project.check(code=1) and [len(r['how']) for r in project.last['tests/test_m.py']] == [1]                    # the five others passed with the same fault
    said = project.check('tests/test_m.py::test_twice[3]', code=1); assert project.ran() == {'test_m.py'}
    project.write('mods/m.py', FILES['mods/m.py']); project.git('commit', '-q', '--allow-empty', '-m', 'x'); project.check(); assert project.ran() <= {'test_m.py', 'a program'}

def test_a_build_that_fails(project):
    project.check('--all'); project.write('src/a.c', 'broken\n'); assert 'no test was run' in project.check(code=1)
    project.write('src/a.c', FILES['src/a.c']); project.check(); project.write('tools/build.sh', FILES['tools/build.sh'].replace('mkdir', 'exit 0; mkdir')); project.write('src/a.h', 'one more\n'); project.check('--all', code=1)

def test_a_file_it_does_not_know_runs_everything(project):
    project.check('--all'); project.write('src/new.bin.txt', 'x'); project.check()
    project.write('data.bin', 'x'); said = project.check(); assert 'everything runs' in said and len(project.last) == 4; project.check(); assert not project.last
    project.write('data.bin', 'y'); project.check(); assert len(project.last) == 4; (project.root / 'data.bin').unlink()
    project.write('tools/lonely.py', 'x = 1\n'); said = project.check(); assert 'no check covers: tools/lonely.py' in said and not project.last
    project.write('tools/checking/scenes.json', '{"files": {"tools/lonely.py": ""}}'); assert 'no check covers: tools/lonely.py' in project.check('--list')          # the list of the scenes names every script
    project.git('add', '.'); project.git('commit', '-qm', 'x'); project.check('--all'); project.write('tools/lone.py', 'x = 1\n'); project.check(); project.git('add', '.'); project.git('commit', '-qm', 'y'); project.check(); assert not project.last          # on main now, and still nobody's

def test_a_file_that_was_asked_for_and_now_comes(project):
    project.write('tests/test_there.py', 'import os\ndef test_a(): assert not os.path.exists("mods/flag.txt")\ndef test_b():\n    try: open("mods/more.txt")\n    except FileNotFoundError: return\n    assert 0\n'); project.check('--all')
    project.write('mods/flag.txt', ''); assert 'failed: tests/test_there.py::test_a' in project.check(code=1); (project.root / 'mods/flag.txt').unlink()
    project.write('mods/more.txt', ''); assert 'failed: tests/test_there.py::test_b' in project.check(code=1)

def test_what_a_program_reads_that_a_test_starts(project):
    project.write('sim/helper.py', 'print(open("mods/list.txt").read())\n'); project.write('mods/list.txt', 'a'); project.write('tests/test_starts.py', 'import subprocess, sys\ndef test_a(): assert subprocess.run([sys.executable, "sim/helper.py"], capture_output=True, text=True).stdout == "a\\n"\n')
    project.check('--all'); project.write('mods/list.txt', 'b'); assert 'failed: tests/test_starts.py::test_a' in project.check(code=1)

def test_an_interrupted_run_is_not_remembered(project):
    project.write('tests/test_slow.py', 'import time\ndef test_a(): pass\ndef test_slow(): time.sleep(20)\n'); began = time.time(); p = project.start('test_slow'); time.sleep(3); p.send_signal(signal.SIGTERM)
    said = p.communicate(timeout=30)[0]; assert p.returncode == 130 and time.time() - began < 15 and 'not remembered' in said
    assert not [f for d, _, fs in os.walk(project.root / 'work/tool-check/memory') for f in fs if 'slow' in d and f[0].isdigit()] and 'run ' in project.check('--list', 'test_slow')
    project.write('tests/test_slow.py', 'import os\ndef test_a(): pass\ndef test_dies(): os._exit(0)\n'); assert 'not finished: tests/test_slow.py::test_dies' in project.check('test_slow', code=1)
    assert '1 not finished' in project.check('test_slow', code=1)

@pytest.mark.parametrize('how', (signal.SIGTERM, signal.SIGINT, signal.SIGKILL))
def test_its_containers_end_with_it(project, how):
    """By their ids, at once; after a kill, at the start of the next check. A container of somebody else goes on."""
    if not shutil.which('podman') or subprocess.run(['podman', 'image', 'exists', IMAGE]).returncode: pytest.skip('needs podman and the image of the emulator')
    def running(): return subprocess.run(['podman', 'ps', '-q', '--no-trunc'], capture_output=True, text=True).stdout.split()
    def scratch(): return {n for n in os.listdir('/var/tmp') if n.startswith('fuji-check-')}
    def held(pid): return [os.path.realpath(f'/proc/{pid}/fd/{f}') for f in os.listdir(f'/proc/{pid}/fd')]          # somebody else's check may begin meanwhile
    command = f'podman run --rm --network none {IMAGE} sleep 60'; before = scratch()
    project.write('tests/test_waits.py', f'import subprocess\ndef test_a(): subprocess.run({command.split()})\n')
    other = subprocess.check_output(['podman', 'run', '-d', *command.split()[2:]], text=True).strip()
    try:
        p = project.start('test_waits'); until = time.time() + 30; ids = []
        while not ids and time.time() < until:
            time.sleep(.3); mine = {n for n in scratch() - before if f'/var/tmp/{n}/lock' in held(p.pid)}; ids = [i for n in mine for f in (os.listdir(f'/var/tmp/{n}/containers') if os.path.isdir(f'/var/tmp/{n}/containers') else ()) for i in open(f'/var/tmp/{n}/containers/{f}').read().split() if i in running()]
        assert len(ids) == 1; p.send_signal(how); said = p.communicate(timeout=40)[0] if how != signal.SIGKILL else p.wait()
        if how == signal.SIGKILL: project.check('test_m')
        assert not set(ids) & set(running()) and other in running() and not mine & scratch(), said
    finally: subprocess.run(['podman', 'rm', '-f', '-t', '0', other], capture_output=True)

def test_podman_is_out_of_reach_with_a_tmp_of_its_own(project):
    """There it would spoil the state of all containers of the user. Only the stub is called here, never podman itself."""
    project.write('tools/check.toml', 'own_tmp = ["tests/test_tmp.py"]\n' + TABLE)
    project.write('tests/test_tmp.py', '''import os, shutil, subprocess
def test_a():
    with open("/tmp/fuji-check-fixed-name", "x") as f: f.write("x")
    stub = shutil.which("podman"); assert "/none/" in stub and "exec" not in open(stub).read()
    r = subprocess.run([stub, "ps"], capture_output=True, text=True); assert r.returncode == 125 and "no podman" in r.stderr
    run, store = f"/run/user/{os.getuid()}", os.path.expanduser("~/.local/share/containers")
    assert not os.path.isdir(run) or os.listdir(run) == []
    assert not os.path.isdir(store) or not os.access(store, os.W_OK)
''')
    project.check('test_tmp'); project.check('--fresh', 'test_tmp'); assert not os.path.exists('/tmp/fuji-check-fixed-name')
    project.write('tests/test_tmp.py', 'import os\nPLACE = "/tmp/x"\ndef test_a(): assert os.path.exists("/run/user/%d" % os.getuid()) == ' + str(os.path.exists(f'/run/user/{os.getuid()}')) + '\n'); project.write('tools/check.toml', TABLE); project.check('test_tmp')          # the text alone gives none

def test_it_waits_for_memory(project):
    p = project.start('--memory', '100000', 'test_m'); time.sleep(4); assert p.poll() is None; p.send_signal(signal.SIGTERM); assert 'of memory left' in p.communicate(timeout=30)[0]

def test_a_known_failure_is_named_and_not_counted(project):
    project.write('tests/test_other.py', 'def test_x(): assert 0\ndef test_y(): assert 0\n'); project.write('tools/check.toml', TABLE + '[[known]]\nid = "tests/test_other.py::test_x"\nwhy = "the lamp"\nsays = "assert 0"\n')
    said = project.check('test_other', code=1); assert 'KNOWN, also fails on main: tests/test_other.py::test_x: the lamp' in said and 'FAILED: 1: 0 tests' in said and 'failed: tests/test_other.py::test_x' not in said
    project.write('tests/test_other.py', 'def test_x(): assert 0\n'); project.check('test_other'); assert 'KNOWN' in project.check('test_other') and project.last

def test_a_new_file_in_a_folder_that_is_listed_or_searched(project):
    project.write('tests/test_lists.py', 'import os\ndef test_a(): assert len(os.listdir("mods")) < 9\n'); project.check('--all')
    project.write('mods/other.py', 'X = 2\n'); project.check(); assert project.ran() == {'test_other.py'}               # not new: whoever lists the folder sees no difference
    project.write('mods/lonely.py', ''); project.check(); assert project.ran() == {'test_lists.py'}
    project.write('mods/json.py', ''); project.check(); assert {'test_lists.py', 'test_m.py', 'a program'} <= project.ran()          # another json than before for whoever looks there

def test_a_missing_build_is_a_failure(project):
    project.write('tools/check.toml', TABLE.replace('[[build]]\nout = "out"\nrun = "tools/build.sh"\n', '')); assert 'file skipped: tests/test_built.py: ' in project.check('--all', code=1)

def test_two_worktrees_at_once(project):
    other = second(project); other.write('src/a.h', 'wrong\n'); other.write('mods/other.py', 'X = 0\n'); a, b = project.start('--all'), other.start('--all'); time.sleep(1)
    project.write('mods/other.py', 'X = 0\n')                  # what is edited meanwhile is for the next check
    said = a.communicate(timeout=60)[0], b.communicate(timeout=60)[0]; assert (a.returncode, b.returncode) == (0, 1), said
    assert 'failed: tests/test_built.py::test_it' in said[1] and 'failed: tests/test_other.py' in said[1] and not (project.root / 'work/out').exists()
    project.write('mods/other.py', FILES['mods/other.py']); other.write('src/a.h', FILES['src/a.h']); other.write('mods/other.py', FILES['mods/other.py']); project.check('--all'); assert not project.last
    other.check('--all'); assert not other.last                # what passed in one counts in the other

def test_two_in_one_worktree_wait_for_each_other(project):
    a = project.start('--all'); time.sleep(.5); b = project.start('--all'); said = a.communicate(timeout=60)[0], b.communicate(timeout=60)[0]; assert a.returncode == b.returncode == 0 and 'waiting for it' in ''.join(said), said

def test_into_takes_one_build_only(project):
    said = project.check('--build', 'locked', code=1, env={**os.environ, 'INTO': 'card-1', 'LONG_FILE': '1'}); assert 'INTO is for one build' in said

POOL = 'from multiprocessing import {how}\ndef f(n):\n    with open("mods/list.txt") as g: return g.read()\nif __name__ == "__main__":\n    with {pool} as p: raise SystemExit(p.map(f, [1]) != ["a"])\n'
@pytest.mark.parametrize('how, pool', [('Pool', 'Pool(1)'), ('get_context', 'get_context("spawn").Pool(1)'), ('get_context', 'get_context("forkserver").Pool(1)')])
def test_what_other_processes_of_python_read(project, how, pool):
    project.write('sim/program.py', POOL.format(how=how, pool=pool)); project.write('mods/list.txt', 'a'); project.write('tests/test_reads.py', 'def test_a(): open("mods/list.txt").close()\n'); project.check('--all'); project.write('mods/list.txt', 'b'); assert 'failed: run' in project.check(code=1)

def test_what_was_noted_by_another_watcher_does_not_count(project):
    project.check('--all'); f = project.root / 'tools/checking/watch.py'; f.write_text(f.read_text() + '# another\n'); project.git('commit', '-qam', 'x'); project.check(); assert len(project.last) == 4

def test_a_file_that_a_test_wrote_over_is_put_back(project):
    project.write('mods/other.py', 'X = 0\n'); project.write('tests/test_aa.py', 'def test_a(): open("mods/other.py", "w").write("X = 1\\n")\n'); project.check('test_aa')
    assert 'failed: tests/test_other.py' in project.check('test_other', code=1)

def test_a_known_failure_of_another_kind_counts(project):
    project.write('tests/test_other.py', 'import mods_not_there\ndef test_x(): assert 0\n'); known = TABLE + '[[known]]\nid = "tests/test_other.py::test_x"\nwhy = "the lamp"\nsays = "assert 1[0-4]? < 1$"\n'; project.write('tools/check.toml', known); project.check('test_other', code=1)
    for text, code in ('import not_there', 1), ('assert 15 < 1', 1), ('assert 14 < 1', 0): project.write('tests/test_other.py', f'def test_x(): {text}\n'); assert ('KNOWN' in project.check('test_other', code=code)) == (not code)

def test_an_unknown_file_counts_on_main_too(project):
    project.check('--all'); project.write('mods/secret.bin', 'x'); project.write('tests/test_m.py', FILES['tests/test_m.py'] + 'def test_s():\n    import ctypes; b = ctypes.create_string_buffer(9); c = ctypes.CDLL(None); c.read(c.open(b"mods/secret.bin", 0), b, 1); assert b.value == b"x"\n')
    project.git('add', '.'); project.git('commit', '-qm', 'x'); project.check('--all'); (project.root / 'mods/secret.bin').write_text('y\n'); project.git('commit', '-qam', 'y')
    assert 'failed: tests/test_m.py::test_s' in project.check('--all', code=1); assert 'failed: tests/test_m.py::test_s' in project.check(code=1)

def test_a_source_that_no_build_takes_is_named(project):
    project.write('tools/check.toml', TABLE.replace('["src/"]', '["src/", "mods/"]').replace('run = "tools/build.sh"', 'run = "MODS=old tools/build.sh"')); project.write('mods/new/new.c', '#error\n'); project.write('mods/old/old.c', ''); said = project.check()
    assert 'no check covers: mods/new/new.c' in said and 'mods/old' not in said

def test_a_compiler_with_paths_from_the_root(project):
    project.write('mods/c.h', '#define N 1\n'); project.write('mods/c.c', '#include "c.h"\nint a[N ? 1 : -1];\n'); project.write('tests/test_cc.py', 'import subprocess\ndef test_a(): assert subprocess.run(["cc", "-fsyntax-only", "mods/c.c"]).returncode == 0\n')
    project.write('tests/test_reads.py', 'def test_a(): open("mods/c.h").close()\n'); project.check('--all'); project.write('mods/c.h', '#define N 0\n'); assert 'failed: tests/test_cc.py::test_a' in project.check(code=1)

def test_a_test_file_without_a_test_and_a_script_that_cannot_run(project):
    project.write('tests/test_none.py', 'x = 1\n'); assert 'has no test: tests/test_none.py' in project.check('test_none', code=1)
    project.write('tools/check.toml', TABLE.replace('run = "tools/build.sh"', 'run = "tools/build.sh"\nfrom = ["src/", "tools/build.sh"]')); project.check('test_m'); (project.root / 'tools/build.sh').chmod(0o644); assert 'no test was run' in project.check('test_built', code=1)

def test_a_fault_that_is_already_on_main_is_found(project):
    """There no change is left to go by: what has no good result with these files runs, and its builds."""
    project.check('--all'); project.write('mods/m.py', 'def twice(x): return 2 * x + 1\n'); project.git('commit', '-qam', 'x')
    for _ in range(2): assert 'failed: tests/test_m.py::test_twice[3]' in project.check(code=1) and project.ran() == {'test_m.py', 'a program'}
    project.write('mods/m.py', FILES['mods/m.py']); project.write('src/a.h', 'wrong\n'); project.git('commit', '-qam', 'y'); assert 'failed: tests/test_built.py::test_it' in project.check(code=1)
    project.write('src/a.h', FILES['src/a.h']); project.git('commit', '-qam', 'z'); assert 'good before' in project.check() and not project.ran() - {'test_built.py'}; project.check('--fresh'); assert len(project.last) == 4
def test_main_that_was_never_checked(project): assert f'All good: {ALL} tests' in project.check()
def test_a_branch_still_goes_by_its_changes(project):
    project.git('checkout', '-qb', 'b'); project.check('--all'); project.write('mods/other.py', 'X = 2\n'); project.git('commit', '-qam', 'x'); assert 'uses nothing that changed since main: 3 of 4' in project.check() and project.ran() == {'test_other.py'}

@pytest.mark.parametrize('place', ('firmware/x.txt', 'work/all-mine/x.txt'))
def test_a_file_opened_by_its_real_path(project, place):
    """Outside of the copy: a firmware file behind its link, a build in the shared work/, which the copy has not."""
    there = project.root.parent / 'shared' / place; there.parent.mkdir(); there.write_text('a'); project.write('tests/test_real.py', f'def test_a(): assert open({str(there)!r}).read() == "a"\n')
    project.check('--all'); project.check('--all'); assert not project.last
    there.write_text('b'); assert 'failed: tests/test_real.py::test_a' in project.check('--all', code=1)

@pytest.mark.parametrize('command', (['sha256sum', '-c', 'work/data/sums'], ['bash', '-c', 'test "$(<work/data/x)" = a'], ['bash', '-c', 'read x <"$PWD/work/data/x"; test $x = a', 'work/data/x'], ['cc', '-fsyntax-only', '-xc', '-include', 'work/data/x.h', '/dev/null'], [sys.executable, '-c', 'import sys; sys.exit(open(sys.argv[1]).read() != "a\\n")', 'work/data/x']))
def test_a_file_in_work_that_a_program_is_given(project, command):
    data = project.root.parent / 'shared/work/data'; data.mkdir(); (data / 'x').write_text('a\n'); (data / 'x.h').write_text('int a;\n'); (data / 'sums').write_text('87428fc522803d31065e7bce3cf03fe475096631e5e07bbd7a0fde60c4cf25c7  work/data/x\n')
    project.write('tests/test_given.py', f'import subprocess\ndef test_a(): assert subprocess.run({command!r}).returncode == 0\n'); project.check('--all'); project.check('--all'); assert not project.last
    for f in 'x', 'x.h', 'sums': (data / f).write_text('b c\n')
    assert 'failed: tests/test_given.py::test_a' in project.check('--all', code=1)

def test_a_build_that_was_not_reached_is_made_later(project):
    """a is made anew, c fails, b would have come after a: next time a is up to date, and b is not."""
    project.write('tools/check.toml', TABLE + '''
[[build]]
out = "a"
run = "mkdir -p work/a; cp src/a.h work/a/a"
from = ["src/a.h"]
[[build]]
out = "c"
run = "if grep broken src/c; then exit 1; fi; mkdir -p work/c; cp src/c work/c/c"
from = ["src/c"]
after = ["a"]
[[build]]
out = "b"
run = "mkdir -p work/b; cp work/a/a work/b/b"
from = ["src/b"]
after = ["a"]
''')
    project.write('src/c', 'good\n'); project.write('src/b', ''); project.write('tests/test_b.py', 'def test_a(): assert open("work/b/b").read() == open("src/a.h").read()\n'); project.check('--all')
    project.write('src/a.h', 'one more\n'); project.write('src/c', 'broken\n'); assert 'no test was run' in project.check('--jobs', '1', code=1)
    project.write('src/c', 'good\n'); said = project.check('--jobs', '1'); assert 'work/b' in said and 'test_b.py' in project.ran()

def test_without_bwrap_it_says_so_in_one_line(project, tmp_path):
    for d in os.environ['PATH'].split(':'):
        for n in os.listdir(d) if os.path.isdir(d) else ():
            if n != 'bwrap' and not os.path.lexists(tmp_path / n): (tmp_path / n).symlink_to(os.path.join(d, n))
    project.write('tools/check.toml', 'own_tmp = ["tests/test_m.py"]\n' + TABLE); said = project.check('test_m', code=1, env={**os.environ, 'PATH': str(tmp_path)})
    assert 'not run: tests/test_m.py: there is no bwrap' in said and 'Traceback' not in said
