#!/usr/bin/env python3
"""The whole emulated camera, started from the card with our long file, or the original: from live view to film, and through the film modes. What does the unit in the stream get?

  ALL_BUILT=work/all-locked-long emulator/python.sh pixels/try_film.py ours|original [KEYS ... on the movie screen]

Made-up lists are put in the emulated copy of the adjustments. What the unit gets is compared with pixels/made_up.py; at the end that copy and
the emulated flash must be as before. The emulator can't record, so the frames of a 4K film are only in tests/test_pixels.py; and it does not come back
from film to live view, with the original either: the recorder waits for the sound chip (0x1286 to its task), which is not there. That way is only in tests/test_pixels.py, too.
Without KEYS: MOVIE MODE through the four 4K modes and three of Full HD. FULL HD HIGH SPEED REC hangs the emulator, with the original as well."""
import hashlib, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('room', 'emulator', 'card', 'all', 'pixels')]
WHICH, KEYS = sys.argv[1], sys.argv[2:]
sys.argv = ['x', 'film', 'pixels-' + WHICH, 'flash', '1']
import files, survey, try_card
from camera import CONFIGURATION
from made_up import FAST, FHD, FILMS, UHD, cut, expected, made_up, pack, pixels, plain, unpack
WRITE, MODE, SIZE, FILM = 0x5ab4c, 0x1d6fa6c, 0x200000, 0x139500       # the firmware's store to a register: (address, value); the sensor mode
KEYS = KEYS or 'menu left down down down down right right up up up up down down down down down down up menu back back'.split()
s = survey.Survey(files.read('ffboot.bin') if WHICH == 'ours' else try_card.loader_from_flash(), 1)
s.run(16500); s.stand_in(); copy = s.c.word(CONFIGURATION); wrong = []
put = lambda at, data: s.c.write(copy + at, data)
def check(what, right):
    print('  ok ' if right else '  WRONG', what, flush=True); wrong.extend([] if right else [what])

factory, found = {m: made_up(m, 5 + m) for m in FILMS}, pixels(9)
for m, (at, count, *_) in FILMS.items():
    for h, e in plain(factory[m], m).items():
        put(count + 2 * h, struct.pack('<H', len(e))); put(at + 0x4000 * h, struct.pack(f'<{len(e)}I', *e[:-1], e[-1] | 1 << 31))
film = [(x - 408, y - 528, k, n) for x, y, k, n in pixels(77, 900) if 408 <= x < 5624 and 528 <= y < 3504]
put(0x2318, struct.pack('<I', len(film))[:3]); put(FILM, pack(film))
head = struct.pack('<I', len(found))[:3] + struct.pack('<HH', 0x64, 33)
for at in (0xc0000, 0xc1240): put(at, head)
put(0xc0040, pack(found)); put(0xb4, bytes([s.c.word(copy + 0xb4, 'B') | 0x10]))
before = s.c.read(copy, SIZE)
got, times, modes = {}, {}, set()
def store(core):
    a = s.c.reg(core, 'r0')
    for h, unit in enumerate((0xfff3b200, 0xfff3f200)):
        if unit <= a < unit + 0x4000: got.setdefault(h, {})[(a - unit) // 4] = s.c.reg(core, 'r1'); times[h] = times.get(h, 0) + 1
s.stops[WRITE] = store
# A unit that the film uses never reports back in the emulator (its flag 0x1cfb196), and the firmware waits for it before it leaves the film: when it looks (0x1874bec), it is done.
s.stops[0x1874bec] = lambda core: s.c.write(0x1cfb196, bytes(1))

def lists():
    """The two lists up to the mark on the last entry, as the unit has them now, with the shift in them"""
    out = {}
    for h in (0, 1):
        e = got.get(h, {}); n = next((i for i in range(0x1000) if e.get(i, 1 << 31) >> 31), 0); out[h] = [e[i] & 0x7fffffff for i in range(n + 1)] if n in e else []
    return out

def look(name):
    mode, l = s.c.word(MODE, 'B'), lists(); print(f'{s.c.ms / 1000:6.1f} s {name}: sensor mode {mode:#x}, entries {len(l[0])} + {len(l[1])}, {times} stores, {hashlib.sha256(repr(l).encode()).hexdigest()[:12]}', flush=True)
    base = next((b for b, span in ((FHD, (0x1e, 0x1f, 0x20)), (UHD, (0x1b, 0x1c, 0x1d, 0x17, 0x18)), (FAST, (0x21, 0x22))) if mode in span), None)
    if base:
        modes.add(mode); want = expected(base, factory[base], [p[:2] for p in found]) if WHICH == 'ours' else plain(factory[base], base)
        if base == FAST: want = cut(want)
        # the shift of the picture is the same for every entry
        d = {a - b for h in (0, 1) for a, b in zip(l[h], want[h])}
        check(f'the unit has the {sum(map(len, want.values()))} entries, {sum(map(len, factory[base].values()))} of them the factory\'s; shift {[hex(v & 0xffffffff) for v in d]}', len(d) == 1 and all(len(l[h]) == len(want[h]) for h in l))
    times.clear(); return mode, l

if __name__ == '__main__':
    s.drive(survey.MOVIE); s.shot('film'); look('film')
    for k in KEYS: s.key(k); s.run(500); s.shot(k); look(k)
    print('sensor modes', [hex(m) for m in sorted(modes)])
    if WHICH == 'ours':
        known = {p[:2] for p in film}; want = film + [(x - 408, y - 528, k, n) for x, y, k, n in found if 2 <= x - 408 < 5214 and 2 <= y - 528 < 2974 and (x - 408, y - 528) not in known]
        check(f"our list for the frames of a 4K film: the factory's {len(film)} and {len(want) - len(film)} more", unpack(s.c.read(files.symbols('pixels')['STATE'] + 0x8000, (9 * len(want) + 1) // 2), len(want)) == want)
    check('the adjustments are untouched', s.c.read(copy, SIZE) == before)
    overlay, commands = s.flash(); print('  flash:', [len(x) for x in overlay], 'commands', len(commands)); check('no failure', s.c.b.failure() in ('null', None, ''))
    print('WRONG:', wrong if wrong else 'nothing'); s.c.b.close(); sys.exit(bool(wrong))
