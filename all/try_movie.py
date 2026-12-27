#!/usr/bin/env python3
"""4K without the battery grip on the movie screen: the time it offers, original and ours (docs/recording-limit.md). In the emulator's container, after all/build.sh:

  emulator/python.sh all/try_movie.py original | ours [KEYS ...]      pictures: work/emu-out/movie-*.png

The card is said to have FREE bytes. Only the screen before a recording: the emulator can't record."""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('room', 'emulator', 'card', 'all')]
WHICH, STEPS = sys.argv[1], sys.argv[2:]
sys.argv = ['x', 'movie', 'movie-' + WHICH, 'flash', '1']
import files, survey, try_card
FREE, ROOM = 60 * 10 ** 9, 0x1702fc4
image = try_card.loader_from_flash() if WHICH == 'original' else files.read('ffboot.bin')
s = survey.Survey(image, 1)
R = lambda n: '{"Arm32": {"R": %d}}' % n
def room(core):
    b = s.c.b
    b.reg_write(core, R(0), FREE & 0xffffffff); b.reg_write(core, R(1), FREE >> 32); b.reg_write(core, '"Pc"', s.c.reg(core, 'lr'))
s.run(16500); s.shot('photo')
s.stops[ROOM] = room
LIMIT, asked, seen = 0x17036f0, {}, []                  # (.., settings, with grip, &seconds a recording may last, &seconds on the card)
def ask(core):
    settings, grip, may = (s.c.reg(core, r) for r in ('r1', 'r2', 'r3'))
    asked[core] = s.c.read(settings, 7).hex(), grip, may, s.c.word(s.c.reg(core, 'sp'))
def answered(core):
    if core in asked:
        settings, grip, may, card = asked.pop(core)
        seen.append((settings, 'grip' if grip else 'body', s.c.word(may), s.c.word(card)))
s.stops[LIMIT] = ask
SITES = [base + i for base, d in files.menu.segments().items() for i in range(0, len(d) - 3, 4) if d[i + 3] == 0xeb and struct.unpack_from('<I', d, i)[0] == files.jump(LIMIT, LIMIT, 0xeb) & 0xff000000 | (LIMIT - base - i - 8) // 4 & 0xffffff]
s.stops |= {at + 4: answered for at in SITES}
print('called from', [hex(a) for a in SITES])
s.drive(survey.MOVIE); s.shot('movie'); print('  ', sorted(set(seen))); seen.clear()
for k in STEPS:
    s.key(k); s.run(500); s.shot(k)
    print('  ', sorted(set(seen))); seen.clear()
print('failure', s.c.b.failure(), 'flash', [len(x) for x in s.flash()])
