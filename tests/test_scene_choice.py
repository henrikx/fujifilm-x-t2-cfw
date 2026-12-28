"""Which camera scenes a change can touch, tools/checking/camera.py, on a small project of its own."""
import json, os, shutil, sys, threading
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'checking'))
import camera
OF_ALL = ['all/', 'ultratrack/follow/', 'mods/']
FILES = {'ultratrack/emulator/guide.sh': 'for s in ${SCENES:-near far $af_s}; do', 'ultratrack/emulator/single.py': 'def af_s_one(s): pass\ndef af_s_two(s): pass\n', 'ultratrack/emulator/other.py': '', 'ultratrack/emulator/guide.py': '',
         'ultratrack/follow/go.c': '#include "go.h"\nstatic int inner(int a) { return a; }\nvoid go(int a,\n        int b) {\n  look(a);\n}\n', 'ultratrack/follow/look.c': 'int look(int a) {\n  return a;\n}\n',
         'ultratrack/follow/table.c': 'const int table[2] = {1, 2};\nint one(void) { return table[0]; }\n', 'ultratrack/follow/go.h': '', 'ultratrack/follow/gone.c': 'static int all_inside(void) { return 1; }\n', 'ultratrack/follow/hooks.S': 'hook:\n  b go\n',
         'mods/extra/extra.c': 'void look(void) {}\n', 'all/build.sh': '', 'docs/x.md': '', 'tests/test_x.py': '', 'ultratrack/follow/notes.md': ''}
RAN = {'near': ['follower:go', 'follower:hook'], 'far': ['follower:hook', 'follower:look.part.0'], 'af_s_one': ['follower:one', 'mod-extra:look'], 'af_s_two': []}
ALL = ['follower:go', 'follower:hook', 'follower:look', 'follower:look.part.0', 'follower:one', 'follower:__aeabi_x', 'mod-extra:look']

@pytest.fixture
def project(tmp_path):
    for f, text in FILES.items(): (tmp_path / f).parent.mkdir(parents=True, exist_ok=True); (tmp_path / f).write_text(text)
    where = camera.places(ALL, ['table'], {f: t for f, t in FILES.items() if f.endswith(('.c', '.S', '.h'))})
    data = dict(where=where, files={f: camera.sha(t.encode()) for f, t in FILES.items() if camera.relevant(f, OF_ALL)},
                scenes={n: dict(entered=e, files=['ultratrack/emulator/guide.py'] + ['ultratrack/emulator/single.py'] * n.startswith('af_s')) for n, e in RAN.items()})
    (tmp_path / 'tools/checking').mkdir(parents=True); (tmp_path / camera.FACTS).write_text(json.dumps(data))
    return tmp_path
def choose(root, *changed, text='// other\n'):
    for f in changed: (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).write_text(((root / f).read_text() if (root / f).exists() else '') + text)
    files = [os.path.relpath(os.path.join(d, f), root) for d, _, names in os.walk(root) for f in names]
    why, left, said = camera.choose(str(root), files, OF_ALL); assert set(why) | set(left) == set(RAN) and not set(why) & set(left); return set(why)

def test_the_scenes_are_those_of_the_guide(project): assert camera.scenes(str(project)) == ['near', 'far', 'af_s_one', 'af_s_two']
def test_nothing_changed_nothing_runs(project): assert choose(project) == set()
def test_a_file_that_plays_no_part(project): assert choose(project, 'docs/x.md', 'tests/test_x.py', 'ultratrack/follow/notes.md', 'ultratrack/emulator/other.py') == set()
def test_where_the_code_is(project):
    where = json.loads((project / camera.FACTS).read_text())['where']
    assert where == {'ultratrack/follow/go.c': ['follower:go'], 'ultratrack/follow/hooks.S': ['follower:hook'], 'ultratrack/follow/look.c': ['follower:look', 'follower:look.part.0'], 'mods/extra/extra.c': ['mod-extra:look']}
@pytest.mark.parametrize('f, want', [('ultratrack/follow/go.c', {'near'}), ('ultratrack/follow/look.c', {'far'}), ('ultratrack/follow/hooks.S', {'near', 'far'}), ('mods/extra/extra.c', {'af_s_one'}), ('ultratrack/emulator/single.py', {'af_s_one', 'af_s_two'})])
def test_a_change_runs_the_scenes_that_were_in_it(project, f, want): assert choose(project, f) == want
@pytest.mark.parametrize('f', ['ultratrack/follow/go.h', 'ultratrack/follow/gone.c', 'ultratrack/follow/table.c', 'all/build.sh', 'ultratrack/follow/new.c', 'ultratrack/emulator/guide.py', 'ultratrack/emulator/guide.sh', 'emulator/patches/a.patch'])
def test_what_cannot_be_tied_to_scenes_runs_all(project, f): assert choose(project, f) == set(RAN)
def test_a_file_that_is_gone_runs_all(project): (project / 'ultratrack/follow/look.c').unlink(); assert choose(project) == set(RAN)
def test_a_new_scene_runs(project):
    (project / 'ultratrack/emulator/single.py').write_text(FILES['ultratrack/emulator/single.py'] + 'def af_s_three(s): pass\n')
    assert 'af_s_three' in camera.choose(str(project), list(FILES), OF_ALL)[0]
def test_nothing_recorded_runs_all(project): (project / camera.FACTS).unlink(); assert choose(project) == set(RAN)

class Check:
    """As much of tools/check as the scenes need."""
    def __init__(s, root, bad=()): s.tree = s.shared = s.home = s.memory = str(root); s.images = ['localhost/fuji-emulator 1']; s.table = {'scenes': {'needs': ['card']}}; s.built, s.bad, s.said = [], bad, []; s.content, s.now = {}, []; s.lock = threading.Lock(); s.name = 'one'; s.root = str(root)
    def build(s, wanted): s.built += wanted; return list(s.bad)
    def workers(s, jobs):
        for _, f in jobs: f()
    def say(s, *what): s.said.append(what)
    def program(s, command, env):
        os.makedirs(os.path.join(s.tree, env['GUIDE'])); s.ran = getattr(s, 'ran', 0) + 1; name = env['SCENES']
        with open(os.path.join(s.tree, env['GUIDE'], name + '-b.txt'), 'w') as f: f.write(s.log)
        return 1, f'b {name}: WRONG, see it'
@pytest.fixture
def complete(tmp_path, monkeypatch):
    for v in 'EMULATOR', 'EMULATOR_IMAGE': monkeypatch.delenv(v, raising=False)
    for f in 'firmware/4.41/FWUP0010.DAT', 'emu-target/release-emulator/lib_native.so', 'emulator/patches/a.patch', 'b/ffboot.bin': (tmp_path / f).parent.mkdir(parents=True); (tmp_path / f).write_text('x')
    (tmp_path / camera.BUILT_WITH).write_text(camera.sha(b'x') + '  -\n'); return tmp_path

def test_what_the_scenes_read_is_made_first(complete): c = Check(complete); assert camera.ready(c, 'all-long') and c.built == ['card', 'all-long']
@pytest.mark.parametrize('gone, word', [('firmware/4.41/FWUP0010.DAT', 'update file'), ('emu-target/release-emulator/lib_native.so', 'no emulator'), (camera.BUILT_WITH, 'patches')])
def test_what_is_missing_is_said_in_one_line(complete, capsys, gone, word):
    (complete / gone).unlink(); c = Check(complete); assert not camera.ready(c); said = capsys.readouterr().out; assert word in said and said.count('\n') == 1 and not c.built
def test_a_build_that_fails_stops_the_scenes(complete): assert not camera.ready(Check(complete, bad=['card']))
def test_scenes_that_cannot_begin_stop_the_round(complete, capsys):
    c = Check(complete); c.log = 'Traceback (most recent call last):\n  File "x"\nFileNotFoundError: work/card/starter.sym\n'
    assert camera.run(c, 'b', ['near', 'far'], fresh=True) == ['near', 'far'] and c.ran == 1 and not c.said; assert 'starter.sym' in capsys.readouterr().out
def test_a_scene_that_breaks_off_later_is_wrong_and_the_others_go_on(complete):
    c = Check(complete); c.log = '  1 good\nTraceback (most recent call last):\nValueError\n'; assert camera.run(c, 'b', ['near', 'far'], fresh=True) == ['near', 'far'] and c.ran == 2

def test_a_script_that_came_after_the_recording_counts(complete):
    """guide.py was changed and uses a new helper: what was good is good with that helper only. Also one that no scene opened before."""
    c = Check(complete); c.now = ['ultratrack/emulator/guide.py', 'ultratrack/emulator/helper.py', 'ultratrack/emulator/other.py', 'docs/x.md']; c.content = dict.fromkeys(c.now, '1'); data = {'files': {'ultratrack/emulator/guide.py': '1', 'ultratrack/emulator/other.py': '1'}, 'scenes': {'near': {'files': ['ultratrack/emulator/guide.py']}}}
    def key(**new): c.content |= {f'ultratrack/emulator/{f}.py': v for f, v in new.items()}; return camera.key(c, 'b', 'near', data)
    first = key(); assert key(helper='2', other='2') == first; changed = key(guide='2'); assert key(helper='3') != changed; changed = key(); assert key(other='3') != changed; changed = key(); c.content['docs/x.md'] = '2'; assert key() == changed
def test_an_emulator_whose_build_did_not_end_is_not_used(complete, capsys):
    (complete / 'emu-src.sum').write_text(camera.sha(b'x') + '  -\n'); (complete / camera.BUILT_WITH).unlink(); assert not camera.ready(Check(complete)) and 'patches' in capsys.readouterr().out
def test_the_tree_must_be_the_one_of_the_build(complete):
    c = Check(complete); c.content = {'mods/iso/iso.c': 'a' * 64}; made = complete / 'b/mod-sources.sha256'; made.write_text('a' * 64 + '  mods/iso/iso.c\n')
    ask = lambda given, others: camera.other_tree(c, str(complete / 'b'), given, ['near'], others)
    assert ask(False, {}) is ask(False, {'two': ['near']}) is ask(True, {'two': ['near', 'af_s_new']}) is None and 'af_s_new' in ask(False, {'two': ['near', 'af_s_new']})
    made.write_text('b' * 64 + '  mods/iso/iso.c\n'); assert 'mods/iso/iso.c' in ask(True, {})
def test_two_at_once_keep_both_results(complete):
    """The other one ends while this one runs: its results stay, and its logs are its own."""
    one, two = Check(complete), Check(complete); two.name = 'two'; two.tree = str(complete / 'tree'); shutil.copytree(complete, complete / 'tree')
    def program(c, name, within=None):
        def f(command, env):
            os.makedirs(os.path.join(c.tree, env['GUIDE'])); open(os.path.join(c.tree, env['GUIDE'], name + '.txt'), 'w').close()
            if within: within()
            return 0, f'b {name}: good\nTHE GUIDE: all good'
        return f
    two.program = program(two, 'far'); one.program = program(one, 'near', lambda: camera.run(two, 'b', ['far'])); assert camera.run(one, 'b', ['near']) == []
    assert len(json.loads((complete / 'camera scenes.json').read_text())) == 2 and os.listdir(complete / 'camera/one') == ['near.txt'] and os.listdir(complete / 'camera/two') == ['far.txt']
def test_another_name_of_the_image(complete, capsys, monkeypatch):
    monkeypatch.setenv('EMULATOR_IMAGE', 'localhost/other'); assert not camera.ready(Check(complete)) and 'no image localhost/other' in capsys.readouterr().out
    c = Check(complete); c.images = ['localhost/other 1']; assert camera.ready(c)
def test_a_build_without_mods_is_not_stopped_by_an_empty_list(complete):
    (complete / 'b/mod-sources.sha256').write_text('\n'); assert camera.other_tree(Check(complete), str(complete / 'b'), True, ['near'], {}) is None
