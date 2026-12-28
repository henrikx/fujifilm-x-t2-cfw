"""tools/fwmap.py: what it reads out of invented pages, facts, linker scripts and code, and the arithmetic of --room."""
import json, os, struct, subprocess, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import fwmap

PAGE = """# A page
Marks: **[R]** read in the code, **[E]** seen in the emulator, **[T]** by others.

## Settings
- Two records at `0x10cd5e0` [E]. The word `0x10c2fe0` says which counts [R]. A guess at `0x1234568`.
- The start is kept, see
  `0x2000000`, over two lines
  of text [R, E].

| `0x189d91c` | the search | [R] |
| `0x189e1e0` | after it | |
- Kept in flash at `0x7c0000`.
- Measured there: `0x5555550` [T].
"""

def fact(facts, at):
    return next(f for f in facts if f.at == at)

def test_page_gives_place_section_and_how_sure():
    facts, lines, _ = fwmap.from_doc('docs/a.md', PAGE)
    f = fact(facts, 0x10cd5e0)
    assert (f.where, f.section, f.mark) == ('docs/a.md:5', 'Settings', '[E] seen in the emulator')
    assert 'Two records' in f.text and 'guess' not in f.text
    assert fact(facts, 0x10c2fe0).mark == '[R] read in the code'
    assert fact(facts, 0x1234568).mark == ''                                # the marks before it are not its own
    assert (fact(facts, 0x2000000).where, fact(facts, 0x2000000).mark) == ('docs/a.md:7', '[R] read in the code; [E] seen in the emulator')
    assert fact(facts, 0x189d91c).mark == '[R] read in the code' and fact(facts, 0x189e1e0).mark == ''
    assert fact(facts, 0x7c0000).kind == 'flash'

def test_a_mark_further_on_is_not_the_claims_own():
    def mark(text): return fact(fwmap.from_doc('docs/a.md', text)[0], 0x1234568).mark
    assert mark('Perhaps `0x1234568` is free, nobody has looked. The word `0x5555550` counts [E]. More of that later.') == ''
    assert mark('The word `0x1234568` counts. So does `0x5555550` [E].') == '[E] seen in the emulator (mark of the paragraph, not of this sentence)'
    assert mark('The word `0x1234568` counts [R]. So does `0x5555550` [E].') == '[R] read in the code'

def test_the_first_part_of_the_firmware_is_code():
    m = fwmap.Map({'a/b.py': 'A = 0x58f84\n'}); assert 'first part' in m.kind(0x58f84) and 'memory' not in m.kind(0x58f84) and 'first part' not in m.kind(0x3ec00)

def test_room_that_is_taken_on_another_branch():
    text = 'CODE = 0x3b800;     CODE_END = 0x3cc00;\nSTATE = 0x1c8000;   STATE_END = 0x1d0000;'; iso = 'CODE = 0x3ec00; CODE_END = 0x3f000;'
    others = fwmap.elsewhere({('one', 'new'): text, ('two', 'new'): text, ('one', 'iso'): iso}, {'iso': iso})
    assert others == [(0x3b800, 0x3cc00, 'new', 'CODE', ['one', 'two']), (0x1c8000, 0x1d0000, 'new', 'STATE', ['one', 'two'])]
    assert 'new 0x3b800-0x3cc00 (branch one and 1 more)' in fwmap.taken(others, 0x30000, 0x3ec00) and fwmap.taken(others, 0x3cc00, 0x3ec00) == ''
    r = subprocess.run([os.path.join(ROOT, 'tools', 'map'), '--room', os.path.join(ROOT, 'docs')], capture_output=True, text=True); assert r.returncode == 1 and 'no build' in r.stderr and 'Traceback' not in r.stderr

def test_facts_of_a_mod():
    text = json.dumps({'hooks': {'show': {'at': '0x16058e8', 'to': '0x16506fc', 'what': 'stores it'}}, 'functions': {'CLOCK': {'at': '0xd19570', 'what': 'ms'}}, 'values': {'N': {'is': 6, 'what': ''}}}, indent=1)
    got = {(f.at, f.name, f.kind, f.where) for f in fwmap.from_mod('mods/x/xt2-441.json', text)}
    assert (0x16058e8, 'show', 'hook', 'mods/x/xt2-441.json:3') in got and (0xd19570, 'CLOCK', 'function') in {g[:3] for g in got} and (6, 'N', 'value') in {g[:3] for g in got}
    assert fwmap.owner('mods/x/xt2-441.json:3') == 'x' and fwmap.owner('other:mods/x/xt2-441.json:3') == 'x' and fwmap.owner('docs/a.md:1') == fwmap.owner('ultratrack/docs/a.md:1') == '' and fwmap.owner('ultratrack/follow/a.c:1') == 'follow'

def test_names_in_code():
    def name(path, line, at):
        f = fact(fwmap.from_code(path, line), at); return f.name, f.kind
    assert name('a.ld', 'list_node = 0x11802c0;    /* the list on screen */', 0x11802c0) == ('list_node', '')
    assert name('a.h', '#define ZOOM (*(const int16_t *)0x1d0348c)  /* the one at 0x1b47b9e is of a scan */', 0x1d0348c) == ('ZOOM', '')
    assert name('a.h', '#define ZOOM (*(const int16_t *)0x1d0348c)  /* the one at 0x1b47b9e is of a scan */', 0x1b47b9e) == ('', '')
    assert name('a.py', 'A, B_LEN = 0x10cd5e0, 0x1fa0      # two copies', 0x10cd5e0) == ('A', '')
    assert name('a.py', "H = {0x189d91c: (0xe5d58000, 'hook_search', 0xea)}", 0x189d91c) == ('hook_search', 'hook')
    assert not [f for f in fwmap.from_code('a.py', "H = {0x189d91c: (0xe5d58000, 'hook_search', 0xea)}") if f.at == 0xe5d58000]       # an instruction

def test_address_inside_something_and_words():
    m = fwmap.Map({'docs/a.md': PAGE, 'a/b.py': 'SETTINGS = 0x10cd5e0   # two copies\n'}, [0x189d77c])
    assert m.base(0x10cd692) == 0x10cd5e0 and m.base(0x10d9999) is None
    assert m.function(0x189d91c) == 0x189d77c and m.function(0x10cd5e0) is None
    assert m.kind(0x189d77c).startswith('function') and m.kind(0xfff54000) == 'register'
    found, most, asked = m.words('two records')
    assert most == asked == 2 and found[0][2] == 'docs/a.md:5'
    assert m.users(0x10cd5e0) == ['a']

def test_ranges():
    assert [r[:3] for r in fwmap.from_doc('docs/a.md', '- `0x170000`-`0x1e0000`: free')[2]] == [(0x170000, 0x1e0000, 'docs/a.md:1')]

def test_two_names_are_both_shown():
    m = fwmap.Map({'a/b.py': 'LEFT = 0x10cd5e0\n', 'c/d.ld': 'right = 0x10cd5e0;\n'})
    assert set(fwmap.names(m, 0x10cd5e0)) == {'LEFT', 'right'}

def test_jumps_and_table():
    assert fwmap.target(0x16058e8, 0xeb012b83) == 0x16506fc
    assert fwmap.target(0x1000, 0xfa000000) == 0x1008 and fwmap.target(0x1000, 0xfb000000) == 0x100a          # to Thumb code
    assert fwmap.target(0x1000, 0xe51ff004, 0x24200) == 0x24200
    assert fwmap.target(0x1000, 0xe92d4818) is None
    assert fwmap.rows(struct.pack('<3I', 1, 1, 2) + struct.pack('<6I', 1, 2, 3, 4, 5, 6)) == [(1, 2, 3), (4, 5, 6)]

def test_the_project_itself():
    """The command as it is used, on the files of today: an address that many places know."""
    out = subprocess.run([os.path.join(ROOT, 'tools', 'map'), '0x10cd5e0'], capture_output=True, text=True, check=True).stdout
    assert 'SETTINGS' in out and 'docs/' in out and len(out.splitlines()) < 25
