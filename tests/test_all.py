"""The start from the memory card with all patches (all/, docs/port.md): the table of changes and its use, in Unicorn. The whole start: all/try_all.py."""
import os, struct, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'all'))
import files
unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R9, UC_ARM_REG_SP
if not os.path.exists(os.path.join(files.BUILT, 'ffboot.bin')):
    pytest.skip('run all/build.sh first', allow_module_level=True)
IMAGE, CHANGES, SYM, SEGMENTS = files.read('ffboot.bin'), files.changes(), files.symbols('early'), files.menu.segments()
PAGE = os.path.exists(os.path.join(files.BUILT, 'page.sym'))           # menu/page.S too
PIXELS = os.path.exists(os.path.join(files.BUILT, 'pixels.sym'))       # pixels/ is in the long file only
CALLS = {SYM['EMPTY_CACHES'], SYM['EMPTY_INSTRUCTIONS']}
PIXELS = os.path.exists(os.path.join(files.BUILT, 'pixels.sym'))       # pixels/ is in the long file only
STOP = files.card.symbols()['stop']

class Machine:
    def __init__(s, spoiled=None):
        s.uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); s.uc.ctl_set_cpu_model(unicorn.arm_const.UC_CPU_ARM_CORTEX_A7)
        s.uc.mem_map(0, 0x3200000)
        s.uc.mem_write(0, b'\xa5' * 0x200000); s.uc.mem_write(0, IMAGE)
        for at, d in SEGMENTS.items():
            s.uc.mem_write(at, d)
        if spoiled:
            s.uc.mem_write(spoiled, struct.pack('<I', s.word(spoiled) ^ 1))
        s.before = {a: s.word(a) for c in CHANGES for a in c}
    def word(s, at):
        return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def run(s, at, *stops, status=0):
        s.uc.reg_write(UC_ARM_REG_SP, 0x3100000); s.uc.reg_write(UC_ARM_REG_R0, status)
        hooks = [s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(), begin=x, end=x) for x in stops]
        s.uc.emu_start(at, 0xfffffffc, count=20_000_000)
        for h in hooks: s.uc.hook_del(h)
        pc = s.uc.reg_read(UC_ARM_REG_PC)
        assert pc == STOP or s.uc.reg_read(UC_ARM_REG_SP) == 0x3100000
        return pc
    def start(s, code=0, ui=0):
        """The three moments, as in the firmware. Core 0 only."""
        assert s.run(files.card.CALL, files.card.CALL + 4) == files.card.CALL + 4
        for a in CALLS:                         # they need the whole firmware
            s.uc.mem_write(a, struct.pack('<I', 0xe12fff1e))
        for at, status in (files.CODE_LOADED, code), (files.UI_LOADED, ui):
            assert s.run(at, at + 4, status=status) == at + 4 and s.uc.reg_read(UC_ARM_REG_R9) == status == s.uc.reg_read(UC_ARM_REG_R0)
        return {a for a, w in s.before.items() if s.word(a) != w}

def test_files():
    boot, ffsys = files.build()
    assert (boot, ffsys) == (IMAGE, files.read('ffsys.bin'))
    card = files.card.build()[0]
    ours = [r[:2] for r in files.regions() if r[2] != 'starter']
    assert [i for i in range(0, len(boot), 4) if boot[i:i + 4] != card[i:i + 4] and not any(a <= i < b for a, b in ours)] == [files.card.CALL]        # loader and starter unchanged
    assert len(boot) == len(card) and struct.unpack('<I', boot[-4:])[0] == files.card.total(boot[:-4])

def test_calls_into_thumb_code():
    sym, new = files.symbols('follower'), {a: w[1] for c in CHANGES for a, w in c.items()}
    for at, (_, name, kind) in files.FOLLOWER.items():
        assert new[at] >> 24 == kind if not sym[name] & 1 else (new[at] >> 25, kind) == (0x7d, 0xeb)
        assert at + 8 + ((new[at] & 0xffffff ^ 0x800000) - 0x800000) * 4 + (new[at] >> 23 & 2) * (sym[name] & 1) == sym[name] & ~1
    assert {n for _, n, _ in files.FOLLOWER.values() if sym[n] & 1} == {'on_start', 'on_press', 'on_track', 'on_window', 'on_result', 'on_plan'}

def test_every_reader_of_the_one_box_switch_asks_ours():
    """0xce35e4 gives a byte of the factory adjustments, 0x1650d is asked for in five places (movw, movt, bl). Nothing of ours may write there."""
    readers = {base + i + 8 for base, d in SEGMENTS.items() for i in range(0, len(d) - 8, 4) if d[i:i + 8] == struct.pack('<2I', 0xe306050d, 0xe3400001)}
    assert readers == {a for a, (_, name, _) in files.FOLLOWER.items() if name == 'hook_one_box'} and len(readers) == 5
    assert files.symbols('square')['one_box'] == files.symbols('follower')['one_box']

def test_every_place_is_its_owners_alone():
    """The places that the scripts of the linker give, not only the bytes in them: none touches another, the loader's stacks or the kernel. Every part ends within its own."""
    r = files.regions()
    low = ['menu', 'early', 'table'] if files.card.LONG else ['early', 'table', 'menu']          # docs/room.md
    front = [m for m in files.MODS if m == 'formatguard']                                    # the only mod in front of us all
    assert [x[2] for x in r] == [*(f'mod-{m}' for m in front), *['page'] * PAGE, *low, 'af_mode', 'square', 'starter', 'follower', *(f'mod-{m}' for m in files.MODS if m not in front), *['pixels'] * PIXELS, 'sums']
    assert all(a[0] < a[1] <= b[0] for a, b in zip(r, r[1:])) and r[-1][0] < r[-1][1]
    stacks = struct.unpack_from('<5I', files.card.flash(), files.card.LOADER + 0x378)       # the loader's list of them: they grow down from these
    assert max(stacks) == files.STACKS_END == 0x210a0 and r[0][0] - files.STACKS_END >= (0xc00 if front else 0x1000)
    assert r[-1][1] == len(IMAGE) == files.card.SIZE <= 0x40000                             # there the kernel is loaded
    place = {name: (a, b) for a, b, name in r}
    for name, (at, data) in (files.parts() | {'table': (SYM['TABLE'], files.table())}).items():
        assert data and at == place[name][0] and at + len(data) <= place[name][1], name
    follower, square = files.symbols('follower'), files.symbols('square')
    assert follower['TABLE'] == SYM['TABLE'] and follower['UNDONE'] == SYM['STATE']
    assert follower['square_side'] == follower['SQUARE_WORD'] == square['square_side'] == square['CODE']
    assert follower['ALL_CODE'] == place[low[0]][0] and follower['ALL_CODE_END'] == len(IMAGE) - 4 == files.card.symbols()['IMAGE_SUM'] == follower['BUILD_SUM'] + 4
    empty = [(0x10000, r[0][0])] + [(b[1], c[0]) for b, c in zip(r, r[1:])]
    assert not any(any(IMAGE[a:b]) for a, b in empty)

@pytest.mark.parametrize('name, to', [('menu', 0x23900), ('table', 0x22f00), ('square', 0x23f00), ('early', 0x21000), ('af_mode', 0x24100), ('follower', 0x24100), ('square', files.card.SIZE - 0x100), *[('pixels', a) for a in (0x3e000, files.card.SIZE - 0x100) if PIXELS]])
def test_a_part_in_a_wrong_place_is_not_built(monkeypatch, name, to):
    real = files.symbols
    monkeypatch.setattr(files, 'symbols', lambda n: real(n) | ({'TABLE': to} if (n, name) == ('early', 'table') else {'CODE': to} if n == name else {}))
    with pytest.raises(ValueError, match='place'):
        files.build()

@pytest.mark.parametrize('name', files.MODS)
def test_only_the_follower_gives_way_to_a_mod(monkeypatch, name):
    """Its place ends where the first mod begins, as long as its code does not. A mod in any other place that is taken, also in the empty end of one, stops the build."""
    real, read, parts, mod, follower = files.symbols, files.read, files.parts, f'mod-{name}', files.parts()['follower']
    first = min(a for m in files.MODS if (a := files.symbols(f'mod-{m}')['CODE']) > follower[0])
    assert [r[1] for r in files.regions() if r[2] == 'follower'] == [first]
    end, taken = follower[0] + len(follower[1]), [(files.symbols(n)['CODE'], files.symbols(n)['CODE_END']) for n in files.PARTS if n != 'follower'] + [(SYM['TABLE'], SYM['TABLE_END'])]
    monkeypatch.setattr(files, 'read', lambda n: bytes(8) if n == mod + '.bin' else read(n))
    for at, why in [(b - 16, 'two in one place') for _, b in taken] + [(end - 16, 'no place for follower')]:
        moved = {'CODE': at, 'CODE_END': at + 16} | ({'STATE': at + 8, 'STATE_END': at + 16} if name in files.IN_THE_FILE else {})       # with its memory, where that is a piece of its place
        monkeypatch.setattr(files, 'symbols', lambda n: real(n) | (moved if n == mod else {}))
        monkeypatch.setattr(files, 'parts', lambda: parts() | {mod: (at, bytes(16))})
        with pytest.raises(ValueError, match=why):
            files.build()

def test_sums_of_the_file():
    """The one that the starter compares before anything else runs; that of our own code, which the measuring build shows, with the two words as they are while the camera runs."""
    assert len(IMAGE) == files.card.SIZE and 0x20000 <= len(IMAGE) <= 0x100000 and len(IMAGE) % 4 == 0
    assert struct.unpack('<I', IMAGE[-4:])[0] == files.card.total(IMAGE[:-4])
    if 'measured_text' in files.symbols('follower'):
        sym, start, m = files.symbols('follower'), files.card.symbols(), Machine()
        assert m.run(0, 0x180, STOP) == 0x180
        words = {a: m.word(a) for a in range(sym['ALL_CODE'], sym['ALL_CODE_END'], 4)}
        assert words[start['started']] == start['STARTED'] and sum(w for a, w in words.items() if a != sym['SQUARE_WORD']) & 0xffffffff == 0

def damaged():
    places = {x for a, b, _ in files.regions() for x in (a, a + 5, b - 1)} | {0x21100, 0x22000, 0x31000, len(IMAGE) - 4, len(IMAGE) - 1}
    for at in sorted(x for x in places if x < len(IMAGE)):
        yield pytest.param(IMAGE[:at] + bytes([IMAGE[at] ^ 0x10]) + IMAGE[at + 1:], id=f'flipped-{at:x}')
    for n in sorted({0x200, 0x21100, 0x22e00, 0x23400, 0x24000, 0x24200, 0x28000, 0x30000, 0x30e00, 0x31000, 0x31200, 0x38000, len(IMAGE) - 0x200, len(IMAGE) - 4, len(IMAGE) - 1}):
        for fill in 0xa5, 0, 0xff:
            if n < len(IMAGE) and IMAGE[:n] + bytes([fill]) * (len(IMAGE) - n) != IMAGE: yield pytest.param(IMAGE[:n] + bytes([fill]) * (len(IMAGE) - n), id=f'cut-{n:x}-{fill:x}')

@pytest.mark.parametrize('image', list(damaged()))
def test_a_damaged_or_short_file_stops_before_anything_of_ours_runs(image):
    """Also behind the starter and behind 0x31000. No write; of our code only the check has run."""
    m, seen, writes = Machine(), set(), []
    m.uc.mem_write(0, image)
    m.uc.hook_add(unicorn.UC_HOOK_BLOCK, lambda uc, pc, size, _: seen.add(pc))
    m.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda *a: writes.append(a[2]))
    m.uc.reg_write(UC_ARM_REG_SP, 0x3100000)
    for x in 0x180, STOP, 0x4c: m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(), begin=x, end=x)
    m.uc.emu_start(0, 0xfffffffc, count=20_000_000)
    start = files.card.symbols()
    assert m.uc.reg_read(UC_ARM_REG_PC) in (STOP, 0x4c) and not writes
    assert all(x < 0x104 or start['start'] <= x <= STOP for x in seen)

def test_everything_changed():
    m = Machine()
    assert m.start() == {a for c in CHANGES for a in c}
    assert all(m.word(a) == new for c in CHANGES for a, (_, new) in c.items())
    assert not any(m.uc.mem_read(SYM['WORK'], SYM['WORK_END'] - SYM['WORK'])) and m.word(SYM['WORK'] - 4) == m.word(SYM['WORK_END']) == 0xa5a5a5a5
    assert m.word(files.card.symbols()['HOOK']) == 0xe8bd8830

def test_write_lock():
    """In the locked build the four functions through which everything is erased and written only say that all went well; in the others
    they are the original's. The words are among the first ones, changed before the firmware runs and before the second core is let go."""
    locked, m = 'locked' in os.path.basename(files.BUILT.rstrip('/')), Machine()
    m.start()
    for at in 0xce3da4, 0xce3f28, 0xce3d40, 0xce457c:
        old = struct.unpack('<I', files.menu.original(SEGMENTS, at, 4))[0]
        assert (at in CHANGES[0]) == locked and not any(at in c for c in CHANGES[1:])
        if not locked:
            assert m.word(at) == old
            continue
        to = at + 8 + ((m.word(at) & 0xffffff ^ 0x800000) - 0x800000) * 4
        assert m.word(at) >> 24 == 0xea and to == SYM['locked'] and struct.unpack_from('<2I', IMAGE, to) == (0xe3a00000, 0xe12fff1e)
        m.uc.reg_write(unicorn.arm_const.UC_ARM_REG_LR, 0x100)
        assert m.run(at, 0x100, status=0x1234) == 0x100 and m.uc.reg_read(UC_ARM_REG_R0) == 0
    text = b''.join(struct.pack('<H', ord(c)) for c in 'ULTRATRACK TEST')
    assert (text in IMAGE) == locked and text[:20] in IMAGE

def test_menus_loaded_again():
    m = Machine(); m.start()
    m.uc.mem_write(0x24b7000, SEGMENTS[0x24b7000])
    m.run(files.UI_LOADED, files.UI_LOADED + 4)
    assert all(m.word(a) == new for c in CHANGES for a, (_, new) in c.items())

@pytest.mark.parametrize('at', [a for c in CHANGES[1:] for a in c])
def test_other_segment(at):
    assert Machine(at).start() == set()

@pytest.mark.parametrize('failed', [{'code': 1}, {'ui': 1}, {'code': -1 & 0xffffffff}])
def test_load_failed(failed):
    assert Machine().start(**failed) == set()

def test_other_main_part():
    for at in CHANGES[0]:
        m = Machine(at)
        assert m.run(files.card.CALL, files.card.CALL + 4, STOP) == STOP
        assert all(m.word(a) == w for a, w in m.before.items())
