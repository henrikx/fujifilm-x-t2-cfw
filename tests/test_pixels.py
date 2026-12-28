"""The bad pixels of PIXEL MAPPING in film (pixels/pixels.c, pixels/bad-pixels-in-video.md): our code between the firmware's own functions, in Unicorn, with made-up lists.
What the two units receive is compared with a second way to work it out. ALL_BUILT: another build than work/all-locked-long."""
import os, random, re, struct, sys
import pytest
ROOT = os.path.join(os.path.dirname(__file__), '..'); BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-locked-long')
pytest.importorskip('unicorn')
MEMORY = os.path.join(ROOT, 'work', 'emu-out', 'square', 'memory.bin')
if not os.path.exists(os.path.join(BUILT, 'pixels.sym')) or not os.path.exists(MEMORY):
    pytest.skip('LONG_FILE=1 all/build.sh locked and ultratrack/emulator/square.py first', allow_module_level=True)
sys.path.insert(0, os.path.join(ROOT, 'pixels'))
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_ALL
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0
from lists import COPY, PICK, USER, Firmware
from made_up import FAST, FHD, FILMS, PHOTO, UHD, cut, entry, expected, made_up, pack, pixels, plain, unpack
SIZE, OUT, RECORD, PLACE = 0x200000, 0x3e00000, 0x3e10000, 0x3e20000
SYM = {n: int(a, 16) for a, _, n in map(str.split, open(os.path.join(BUILT, 'pixels.sym')))}
CODE = open(os.path.join(BUILT, 'pixels.bin'), 'rb').read()
HOOKS = {0x15a94c0: 'on_list', 0x1677204: 'on_frame'}
UNITS = 0xfff3b200, 0xfff3f200                              # where the unit in the stream has the lists of the even and the odd columns
FILM, FILM_COUNT = 0x139500, 0x2318

class Camera(Firmware):
    """The firmware's memory with our two hooks, and a watch on every write."""
    def __init__(s, hooks=True):
        super().__init__(); s.u.mem_map(0xfff00000, 0x100000, UC_PROT_ALL)
        [s.u.mem_write(COPY + a, bytes(b - a)) for a, b in ((0x2300, 0x2330), (0x2440, 0x2450), (0x2580, 0x25a4), (0x4a000, 0x92000), (0x9c000, 0xc8000), (0x139500, 0x13e000))]; s.u.mem_write(SYM['STATE'], bytes(SYM['STATE_END'] - SYM['STATE'])); s.put(0xb4, 'B', 0xbd); s.put(0xc9, 'B', 0)
        s.lists, s.film, s.hooks = {}, [], hooks
        s.u.mem_write(SYM['CODE'], CODE)
        for at, name in HOOKS.items() if hooks else ():
            s.u.mem_write(at, struct.pack('<I', 0xeb << 24 | (SYM[name] - at - 8) // 4 & 0xffffff))
        s.ours, s.wrong, s.instructions = set(), [], 0
        s.u.hook_add(UC_HOOK_MEM_WRITE, s._write); s.u.hook_add(UC_HOOK_CODE, s._count, begin=SYM['CODE'], end=SYM['CODE_END'])
        s.calls = []
        for at, name, value in (0x15b2648, 'free', 0), (0x15b277c, 'go', 0), (0x15b2838, 'end', 0), (0x15b28a4, 'close', 0), (0xceed8c, 'task', 1), (0xcef13c, 'wait', 0), (0x16d003c, 'debug', 0), (0xcf739c, 'x', 0), (0x576c4, 'x', 0), (0x16cf70c, 'x', 0), (0x16cf71c, 'x', 0), (0xd0ad80, 'x', 0):
            s.u.mem_write(at, struct.pack('<2I', 0xe3a00000 | value, 0xe12fff1e))
        s.u.hook_add(UC_HOOK_CODE, s._go, begin=0x15b277c, end=0x15b277c)
        s.u.hook_add(UC_HOOK_CODE, lambda u, *_: u.mem_write(u.reg_read(UC_ARM_REG_R0 + 1), struct.pack('<I', 0x10)), begin=0xcef13c, end=0xcef13c)       # the unit is ready
        s.u.mem_write(0x1ac6120, b'\1')
    def _count(s, *_): s.instructions += 1
    def _go(s, u, *_):
        """The unit in memory starts: with which list?"""
        at, n = struct.unpack('<I', u.mem_read(0xfff7e00c, 4))[0], struct.unpack('<I', u.mem_read(0xfff7e018, 4))[0]
        s.calls.append((at, n, bytes(u.mem_read(at, (9 * n + 1) // 2))))
    def _write(s, u, access, at, size, value, _):
        pc = u.reg_read(UC_ARM_REG_PC)
        if SYM['CODE'] <= pc < SYM['CODE_END']:
            s.ours.add(at)
            if not (SYM['STATE'] <= at < SYM['STATE_END'] or 0x3fef800 <= at < 0x3ff0000 or OUT + 0x20 <= at < OUT + 0x26 or OUT + 0x2c <= at < OUT + 0x32): s.wrong.append((hex(pc), hex(at)))
        if COPY <= at < COPY + SIZE or at >= 0xfff00000 and at >> 12 not in (0xfff3b, 0xfff3c, 0xfff3d, 0xfff3e, 0xfff3f, 0xfff40, 0xfff41, 0xfff42, 0xfff43, 0xfff7e): s.wrong.append((hex(pc), hex(at)))

    def factory(s, mode, lists):
        """lists: {half: [(x, y)]}, sorted here"""
        at, count, *_ = FILMS[mode]; s.lists[mode] = lists
        for h in (0, 1):
            e = [entry(mode, x, y) for y, x in sorted((y, x) for x, y in lists[h])]
            if e: e[-1] |= 1 << 31
            s.put(count + 2 * h, 'H', len(e)); s.u.mem_write(COPY + at + 0x4000 * h, struct.pack(f'<{len(e)}I', *e))
    def film_factory(s, entries): s.put(FILM_COUNT, 'I', len(entries)); s.u.mem_write(COPY + FILM, pack(entries)); s.film = entries
    def mapped(s, entries, count=None, check=None):
        head = lambda n: struct.pack('<I', n)[:3] + struct.pack('<HH', 0x64, 33)
        s.u.mem_write(COPY + USER, bytes(0x1280)); s.u.mem_write(COPY + USER, head(len(entries) if count is None else count)); s.u.mem_write(COPY + USER + 0x40, pack(entries))
        s.u.mem_write(COPY + USER + 0x1240, head(len(entries) if check is None else check))

    def change(s, mode):
        """The sensor mode changes, and the two lists go to the unit, all by the firmware. {half: [(entry as in the list, without the shift)]}, and as they are in the unit"""
        s.u.mem_write(OUT, bytes(0x100)); before = bytes(s.u.mem_read(COPY, SIZE)); s.instructions = 0
        s.call(PICK, mode, OUT); s.cost = s.instructions; out = {}
        for h, copy in ((0, 0xc46ad4), (1, 0xc46c44)):
            s.u.mem_write(UNITS[h], b'\xee' * 0x4000); assert s.call(copy, OUT + 0x80, OUT + 0x20 + 12 * h) == 0
            at, n, dx, dy = s.get(OUT + 0x20 + 12 * h, 'IHhh'); e = list(struct.unpack(f'<{n}I', s.u.mem_read(UNITS[h], 4 * n)))
            assert n == 0 or [v >> 31 for v in e] == [0] * (n - 1) + [1]
            out[h] = [v - dx - (dy << 16) & 0x7fffffff for v in e]
        assert s.wrong == [] and bytes(s.u.mem_read(COPY, SIZE)) == before
        return out

    def frame(s, drive=0x2c, size=6, exposure=0, iso=200):
        """The unit goes over a picture in memory. [(place of the list, entries)] of its runs"""
        s.u.mem_write(RECORD, bytes(0x6000)); s.u.mem_write(RECORD + 0x450, bytes([drive])); s.u.mem_write(RECORD + 0x45d, bytes([size])); s.calls = []
        s.u.mem_write(RECORD + 0xd24, struct.pack('<H', iso)); s.u.mem_write(RECORD + 0x85c, struct.pack('<i', exposure))
        before = bytes(s.u.mem_read(COPY, SIZE)); s.instructions = 0
        s.call(0x1676e40, RECORD, PLACE, 0); s.cost = s.instructions
        assert s.wrong == [] and bytes(s.u.mem_read(COPY, SIZE)) == before
        return [(at, unpack(raw, n)) for at, n, raw in s.calls]

@pytest.mark.parametrize('seed', range(4))
@pytest.mark.parametrize('mode', [FHD, 0x1f, 0x20, UHD, 0x1c, 0x1d, FAST, 0x22])
def test_the_unit_gets_the_factorys_pixels_and_those_of_pixel_mapping(mode, seed):
    first = {0x1f: FHD, 0x20: FHD, 0x22: FAST, 0x1c: UHD, 0x1d: UHD}.get(mode, mode)
    c, factory, found = Camera(), made_up(first, seed), pixels(seed + 10, (120, 40, 1000, 25)[seed])
    c.factory(first, factory); c.mapped(found)
    want = expected(first, factory, [p[:2] for p in found])
    assert sum(map(len, want.values())) > sum(map(len, factory.values()))
    assert c.change(mode) == (cut(want) if first == FAST else want)
    assert c.change(mode) == (cut(want) if first == FAST else want)             # and once more, in the other of our two places

@pytest.mark.parametrize('mode', [PHOTO, 0x23, 0x25, 0x27, 0x28, 0x2c, 0x34, 1, 2, 9, 0x3e, 0x42])
def test_other_modes_get_what_they_got(mode):
    """Live view between photos, autofocus: the same with and without us"""
    seen = []
    for hooks in True, False:
        c = Camera(hooks); r = random.Random(3)
        for at in [*range(0x4a000, 0x92000, 0x4000), *range(0x9c000, 0xac000, 0x4000)]:
            e = sorted(r.randrange(3, 900) << 16 | r.randrange(3, 1300) for _ in range(300)); c.u.mem_write(COPY + at, struct.pack('<300I', *e))
        for at in [*range(0x2440, 0x2448, 2), *range(0x2580, 0x25a4, 2)]: c.put(at, 'H', 300)
        c.mapped(pixels(3)); seen.append(c.change(mode))
    assert seen[0] == seen[1] and seen[0][0]

def test_edges_of_the_picture_and_both_halves():
    c, factory = Camera(), made_up(FHD, 5, 50)
    raw = [(x, 289 + 2 * y, 0, 4) for y in (0, 1, 2, 3, 1720, 1721, 1722, 1723) for x in (0, 1, 2, 3, 4, 5, 6026, 6027, 6028, 6029, 6030, 6031)]
    raw += [(x, y, 0, 4) for y in (0, 287, 288, 3736, 3737, 4031) for x in (100, 101, 102)] ; raw.sort(key=lambda p: (p[1], p[0]))
    c.factory(FHD, factory); c.mapped(raw); got = c.change(FHD)
    assert got == expected(FHD, factory, [p[:2] for p in raw])
    new = [(v & 0x1fff, v >> 16 & 0x1fff) for h in (0, 1) for v in got[h] if v not in plain(factory, FHD)[h]]
    assert {y for _, y in new} == {2, 3, 1720, 1721} and {x for x, _ in new} <= {1, 2, 3013, 3014}
    c.factory(UHD, made_up(UHD, 5, 50)); raw = [(x, y, 0, 4) for y in (527, 528, 530, 532, 533, 3498, 3500, 3502, 3504) for x in (407, 408, 409, 410, 5621, 5622, 5623, 5624)]
    c.mapped(raw); assert c.change(UHD) == expected(UHD, c.lists[UHD], [p[:2] for p in raw])

def test_a_pixel_the_factory_has_stays_as_the_factory_has_it():
    """Also with other fields than usual; and the second of a green pair alone changes nothing."""
    c, factory = Camera(), made_up(FHD, 6)
    c.factory(FHD, factory); at = COPY + 0x52000; e = c.get(at, '3I'); c.u.mem_write(at, struct.pack('<I', e[0] ^ 1 << 13))
    x, y = (e[0] & 0x1fff) * 2, 289 + 2 * (e[0] >> 16 & 0x1fff); known = [(x, y) for h in (0, 1) for x, y in factory[h]]
    c.mapped(sorted(((x, 289 + 2 * y, 0, 4) for x, y in known[:300]), key=lambda p: (p[1], p[0]))); got = c.change(FHD)
    assert got[0] == [e[0] ^ 1 << 13] + plain(factory, FHD)[0][1:] and got[1] == plain(factory, FHD)[1]
    assert c.get(OUT + 0x20, 'I')[0] == at                               # nothing new: the factory's list itself
    c.mapped([(x, y, 0, 4) for y in range(1009, 1020, 2) for x in (601, 604) if y % 6 != 3]); assert c.change(FHD) == got

def broken():
    good = pixels(8)
    yield 'empty', lambda c: c.mapped([])
    yield 'erased', lambda c: c.u.mem_write(COPY + USER, b'\xff' * 0x1280)
    yield 'count', lambda c: c.mapped(good, check=len(good) + 1)
    yield 'too many', lambda c: c.mapped(good, count=1025, check=1025)
    yield 'very many', lambda c: c.mapped(good, count=0xffffff, check=0xffffff)
    yield 'temperature', lambda c: c.put(USER + 0x1243, 'H', 99)
    yield 'time', lambda c: c.put(USER + 0x1245, 'H', 99)
    yield 'no time', lambda c: (c.put(USER + 5, 'H', 0), c.put(USER + 0x1245, 'H', 0))
    yield 'switched off', lambda c: c.put(0xb4, 'B', 0xad)
    yield 'column', lambda c: c.mapped(good[:50] + [(6032, 2001, 0, 4)] + good[50:])
    yield 'row', lambda c: c.mapped(good + [(100, 4032, 0, 4)])
    yield 'the zero', lambda c: c.mapped(good[:3] + [(600, 2001, 8, 4)] + good[3:])
    yield 'pointer 0', None

@pytest.mark.parametrize('name, spoil', list(broken()), ids=[n for n, _ in broken()])
def test_in_doubt_as_fujifilm_does_it(name, spoil):
    c = Camera(); factory = {m: made_up(m, 7) for m in (FHD, UHD, FAST)}; film = pixels(9, 500)
    for m in factory: c.factory(m, factory[m])
    c.film_factory([(x, y, k, s) for x, y, k, s in film if x < 5216 and y < 2976]); c.mapped(pixels(8))
    if spoil:
        spoil(c)
    else:                                                               # the adjustments are not loaded: the firmware itself must not come to the lists either
        c.u.mem_write(0x1025344, bytes(4)); c.u.mem_write(OUT, bytes(0x100)); c.u.mem_write(OUT + 0x20, struct.pack('<IHhh', COPY + 0x52000, 7, 1, 2))
        c.call(SYM['on_list'], 0, OUT + 0x20); assert c.get(OUT + 0x20, 'IHhh') == (COPY + 0x52000, 7, 1, 2) and c.wrong == []
        return
    for m in factory:
        assert c.change(m) == (cut(plain(factory[m], m)) if m == FAST else plain(factory[m], m))
        if m != FAST: assert [c.get(OUT + 0x20 + 12 * h, 'I')[0] for h in (0, 1)] == [COPY + FILMS[m][0] + 0x4000 * h for h in (0, 1)]
    assert [at for at, _ in c.frame()] == [COPY + FILM]

@pytest.mark.parametrize('what', ['empty', 'row', 'column', 'order', 'twice', 'full', 'too full'])
def test_a_list_of_the_factory_that_is_not_as_expected_stays(what):
    c, factory = Camera(), made_up(FHD, 11); c.factory(FHD, factory); at = COPY + 0x52000; c.mapped(pixels(12)); before = Camera(False); before.factory(FHD, factory)
    for k in c, before:
        a, b = k.get(at + 40, '2I')
        if what == 'empty': k.put(0x2584, 'H', 0)
        if what in ('row', 'column', 'order', 'twice'): k.u.mem_write(at + 40, struct.pack('<2I', *{'row': (a, b & 0xffff | 1724 << 16), 'column': (a, b & ~0x1fff | 3016), 'order': (b, a), 'twice': (a, a)}[what]))
        if what in ('full', 'too full'):
            n = 2048 - (what == 'full') * 40; e = [v for v in range(4 << 16, 1700 << 16, 0x8000) for v in [v & 0x1fff0000 | 5 + (v >> 15 & 1) * 700]][:n]; k.put(0x2584, 'H', len(e)); k.u.mem_write(at, struct.pack(f'<{len(e)}I', *e))
    got, was = c.change(FHD), before.change(FHD)
    assert (got[0] == was[0]) == (what != 'full') and got[1] != was[1]                 # the other half is still helped
    if what == 'full': assert len(got[0]) > len(was[0]) and set(was[0]) <= set(got[0])

def film_lists(seed, n=1600, found=120):
    r = random.Random(seed); film = [(r.randrange(5216), r.randrange(2976), r.randrange(8), r.randrange(16)) for _ in range(n)]        # in no order
    return film, pixels(seed + 1, found)

@pytest.mark.parametrize('seed, n, found', [(1, 1600, 120), (2, 1601, 120), (3, 1, 1), (4, 2048, 1000), (5, 300, 128)])
def test_frames_of_a_4k_film(seed, n, found):
    """The unit goes over each frame once, as before, with one list: the factory's as it is, and those of PIXEL MAPPING behind it."""
    c = Camera(); film, raw = film_lists(seed, n, found)
    if found > 100: raw = sorted(raw + [(x + 408, y + 528, 1, 1) for x, y, _, _ in film[5:9]], key=lambda p: (p[1], p[0]))           # four that the factory knows
    if found == 1: raw = [(700, 701, 5, 12)]
    c.film_factory(film); c.mapped(raw); c.factory(UHD, made_up(UHD, seed))
    assert c.frame() == [(COPY + FILM, film)]                            # not made yet: the factory's
    c.change(UHD); known = {p[:2] for p in film}
    new = [(x - 408, y - 528, k, s) for x, y, k, s in raw if 2 <= x - 408 < 5214 and 2 <= y - 528 < 2974 and (x - 408, y - 528) not in known]
    got = c.frame(); assert new and got == [(SYM['STATE'] + 0x8000, film + new)] and got[0][0] % 64 == 0
    c.change(FHD); c.change(UHD); assert c.frame() == got

def test_a_4k_film_repairs_all_rows():
    """The recorded frames have odd rows (y - 528), too; the list of the unit in the stream has every second row only."""
    c, raw = Camera(), [(1000 + y % 60, y, 0, 4) for y in range(600, 700)]; c.film_factory([(1, 1, 0, 0)]); c.mapped(raw); c.factory(UHD, made_up(UHD, 1)); c.change(UHD)
    (_, got), = c.frame(); assert {(x + 408, y + 528) for x, y, *_ in got[1:]} == {p[:2] for p in raw} and sum(y & 1 for _, y, *_ in got[1:]) == 50

@pytest.mark.parametrize('mode', [FHD, 0x20, FAST])
def test_the_4k_list_is_there_before_a_recording(mode):
    """With 4K chosen the screen before a recording runs in the sensor modes of Full HD (pixels/try_film.py), so the list is made there."""
    c = Camera(); film, raw = film_lists(24); c.film_factory(film); c.mapped(raw); c.factory(FHD, made_up(FHD, 1)); c.factory(FAST, made_up(FAST, 1)); c.change(mode)
    got = c.frame(); assert got[0][0] == SYM['STATE'] + 0x8000 and got[0][1][:len(film)] == film and len(got[0][1]) > len(film)

def test_the_4k_list_is_made_once_and_anew_after_pixel_mapping():
    c = Camera(); film, raw = film_lists(20); c.film_factory(film); c.mapped(raw); c.factory(UHD, made_up(UHD, 1))
    c.change(UHD); first = c.cost; got = c.frame(); c.ours.clear(); c.change(UHD)
    assert c.cost < first and not any(SYM['STATE'] + 0x8000 <= a < SYM['STATE'] + 0x8000 + 13824 for a in c.ours) and c.frame() == got
    c.mapped(pixels(30)); c.change(UHD); assert c.frame()[0][1][:len(film)] == film and c.frame() != got
    c.mapped([]); c.change(UHD); assert c.frame() == [(COPY + FILM, film)]

@pytest.mark.parametrize('modes, ours', [(0, 1), (0x14, 1), (0xeb, 1), (0x10, 0), (4, 0), (0xfb, 0), (0xef, 0)])
def test_two_modes_can_not_share_one_run(modes, ours):
    """The byte 0xc9 of the adjustments has a mode for each list that the unit in memory goes through: bit 2 for the factory's, bit 4 for PIXEL MAPPING's. Our joined list
    is one run and has one mode, so with different ones the frames of a 4K film get the factory's list. The unit in the stream has a mode of its own (bit 5) for all it gets."""
    c, factory = Camera(), made_up(FHD, 1); film, raw = film_lists(24); c.film_factory(film); c.mapped(raw); c.factory(FHD, factory)
    c.put(0x2309, 'I', 60); c.put(0x23b0, '24H', *[1000] * 24); c.u.mem_write(COPY + 0xec400, pack(film[60:120])); c.put(0xc9, 'B', modes)
    mode = lambda run: c.get(0x1ae8674 + 12 * run, 'B')[0]                    # as the firmware has filled in its runs, 0x1676e40
    assert len(c.frame(1, 0)) == 2 and [mode(0), mode(1)] == [2 * (modes >> 2 & 1), 2 * (modes >> 4 & 1)]      # a photo: a run and a mode for each
    assert c.change(FHD) == expected(FHD, factory, [p[:2] for p in raw]) and c.get(OUT + 0x38, 'B')[0] == 1 + (modes >> 5 & 1)
    assert [at for at, _ in c.frame()] == [SYM['STATE'] + 0x8000 if ours else COPY + FILM] and mode(0) == 2 * (modes >> 2 & 1)
    c.put(0xc9, 'B', 0x10); c.change(FHD); assert [at for at, _ in c.frame()] == [COPY + FILM]                 # one that is there already is not used either

def test_a_count_that_was_overwritten_is_not_used():
    c = Camera(); film, raw = film_lists(20); c.film_factory(film); c.mapped(raw); c.factory(UHD, made_up(UHD, 1)); c.change(UHD); n = len(c.frame()[0][1])
    most = int(re.search(r'MAPPED_MOST = (\d+)', open(os.path.join(ROOT, 'pixels', 'pixels.c')).read())[1]); at = SYM['STATE'] + 0x8000 + 13888 + 4 * most + (most + 3 & ~3) + 20
    assert n > len(film) and struct.unpack('<I', c.u.mem_read(at, 4))[0] == n
    c.u.mem_write(at, struct.pack('<I', 0x30000)); assert c.frame() == [(COPY + FILM, film)]

@pytest.mark.parametrize('drive, size, exposure', [(1, 0, 0), (0x2c, 5, 0), (1, 6, 0), (0x2c, 0, 0)])
def test_photos_are_repaired_as_before(drive, size, exposure):
    seen = []
    for hooks in True, False:
        c = Camera(hooks); film, raw = film_lists(21); c.film_factory(film); c.mapped(raw); c.factory(UHD, made_up(UHD, 1)); c.put(0x2306, 'I', 50); c.put(0x2309, 'I', 60)
        c.put(0x23b0, '24H', *[1000] * 24); c.u.mem_write(COPY + 0xc9100, pack(film[:50])); c.u.mem_write(COPY + 0xec400, pack(film[60:120]))
        c.change(UHD); seen.append(c.frame(drive, size, exposure))
    assert seen[0] == seen[1] and seen[0][-1] == (COPY + USER + 0x40, raw)

@pytest.mark.parametrize('n', [0, 2049, 0xffffff])
def test_a_4k_list_of_the_factory_that_does_not_fit(n):
    c = Camera(); film, raw = film_lists(22); c.film_factory(film); c.mapped(raw); c.factory(UHD, made_up(UHD, 1)); c.put(FILM_COUNT, 'HB', n & 0xffff, n >> 16); c.change(UHD)
    assert c.get(SYM['state'] + 0, 'I') and [at for at, _ in (c.frame() if n < 5000 else [])] == ([COPY + FILM] if 0 < n < 5000 else [])

def test_cost():
    """Instructions of ours at one change of the sensor mode (once, both halves) and for one frame. A made-up camera with about 1,200 entries and 120 pixels."""
    c = Camera(); film, raw = film_lists(23); c.film_factory(film); c.mapped(raw); cost = {}
    for m in FHD, FAST, UHD, PHOTO: c.factory(m, made_up(m, 2, 900)) if m != PHOTO else None; c.change(m); cost.setdefault('first', c.cost); c.change(m); cost[hex(m)] = c.cost
    c.change(UHD); cost['4K again'] = c.cost; c.frame(); cost['frame'] = c.cost; c.mapped(pixels(3, 1024)); c.change(UHD); cost['4K, 1024 pixels'] = c.cost
    print(cost); assert cost['frame'] < 150 and cost[hex(PHOTO)] < 200 and cost[hex(FHD)] < 100_000 and cost[hex(UHD)] < 100_000 and cost['first'] < 350_000
