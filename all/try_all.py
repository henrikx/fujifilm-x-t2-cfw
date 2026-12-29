#!/usr/bin/env python3
"""work/all/ffboot.bin in the whole emulated camera, from the start with the memory card (docs/port.md). First all/build.sh.

emulator/python.sh all/try_all.py together    the checks of menu/try_together.py, with all patches as they come from the card
emulator/python.sh all/try_all.py stock|card|ours shooting, menus, half press, focus switch, playback as in card/try_card.py, for `compare`
work/venv/bin/python all/try_all.py compare   their pictures, screen by screen, against stock
emulator/python.sh all/try_all.py damaged     a word of the second or third code segment is not as expected: nothing may stay changed
Another build of all/build.sh: its name behind the word, as in `together locked`.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) > 2:
    os.environ['ALL_BUILT'] = os.path.join(HERE, '..', 'work', 'all-' + sys.argv[2])
what, sys.argv = sys.argv[1], sys.argv[:1]
sys.path[:0] = [os.path.join(HERE, '..', d) for d in ('all', 'menu', 'card', 'emulator')]

def compare():
    import zlib
    import numpy as np
    def picture(name):                          # as camera.py writes them: one IDAT, no filters
        with open(os.path.join(folder, name), 'rb') as f:
            d = f.read()
        w, h = struct.unpack_from('>2I', d, 16)
        rows = zlib.decompress(d[41:41 + struct.unpack_from('>I', d, 33)[0]])
        return np.frombuffer(rows, np.uint8).reshape(h, 1 + 4 * w)[:, 1:].reshape(h, w, 4)[..., :3].astype(int)
    folder = os.path.join(HERE, '..', 'work', 'emu-out')
    for name in sorted(n[10:] for n in os.listdir(folder) if n.startswith('all-stock-') and n.endswith('.png')):
        for other in 'card', 'ours':
            a, b = (picture(f'all-{v}-{name}') for v in ('stock', other))
            y, x = np.nonzero((a != b).any(2))
            print(name, other, f'{len(x)} pixels differ, by {abs(a - b).max()} at most, x {x.min()}-{x.max()}, y {y.min()}-{y.max()}' if len(x) else 'the same')

if what == 'compare':
    compare(); sys.exit()
import try_card, try_together, files

def image():
    return files.read('ffboot.bin')

def words():
    """{address: (old, new)} of all changed words."""
    return {a: w for c in files.changes() for a, w in c.items()}

class FromCard(try_together.Together):
    def __init__(s):
        s.start = try_card.Start(image())
        s.c, s.others, s.failed, s.name, s.starts, s.ended, s.drawn, s.leaks = s.start.c, True, 0, 'card', [], [], None, []
        s.start.run(16500)
        print(*s.start.log, sep='\n'); s.start.report('started')
        s.arm = {'hook_start': files.symbols('follower')['on_start'] & ~1}      # where a start comes past
        new = [(a, struct.pack('<I', w[1])) for a, w in words().items()] + list(files.parts().values())
        word = files.symbols('square')['square_side']                  # the one word that is written while the camera runs
        s.loaded = {a + k: b for a, data in new for k, b in enumerate(data) if not word <= a + k < word + 4}
        changed = [hex(a) for a, b in s.loaded.items() if s.c.word(a, 'B') != b]
        s.failed += bool(changed)
        print('not as patched after the start:', changed[:8])
        s.factory = s.adjustments()
        s.turn('S')                             # try_together starts with the switch at S

    def adjustments(s):
        """Those the camera has only once (docs/stored-data.md): the whole copy in memory."""
        return s.c.read(s.c.word(0x1025344), 0x200000)

def together():
    made = []
    if 'page' in files.PARTS: try_together.IN_S = try_together.WITH_OWN           # built with UltraTrack in AF-S
    try_together.Together = lambda others: made.append(FromCard()) or made[0]
    try_together.main(True)
    overlay, commands = made[0].start.flash()
    same = made[0].factory == made[0].adjustments()
    print('factory adjustments', 'the same as after the start' if same else 'CHANGED')
    print('flash changed', any(overlay), 'commands', len(commands), 'GOOD' if same and not any(overlay) and not commands and not made[0].failed else 'BAD')

def damaged():
    bad = 0
    for name, at, place in ('second segment', files.CODE_LOADED, 0x189d91c), ('menus', files.UI_LOADED, 0x2759098), ('load reported as failed', files.CODE_LOADED, None):
        s = try_card.Start(image())
        def spoil(core):
            s.c.write(place, struct.pack('<I', s.c.word(place) ^ 0x100))
        if place:
            s.stops[at] = spoil
        else:                                   # only our code is told so: the segment is there, and the firmware can go on
            s.stops[files.symbols('early')['segment_loaded']] = lambda core: s.c.b.reg_write(core, '{"Arm32": {"R": 0}}', 1) if s.c.reg(core, 'r1') == 1 else None
        s.run(17500)
        left = [hex(a) for a, (old, new) in words().items() if a != place and s.c.word(a) != old]
        overlay, commands = s.flash()
        good = not left and not any(overlay) and not commands and s.c.b.failure() == 'null'
        s.c.half_press(); s.run(1500); s.c.half_press(False); s.run(500)
        good = good and s.c.b.failure() == 'null'
        bad += not good
        print('good' if good else 'BAD ', name, 'still changed', left, 'flash commands', len(commands), 'failure', s.c.b.failure()[:200], flush=True)
        s.c.screenshot('all-damaged-' + name.split()[0])
    print('failed:', bad)

if what == 'together': together()
if what == 'stock': try_card.use('all-stock', try_card.loader_from_flash())
if what == 'card': try_card.use('all-card', try_card.file())     # the file without our patches: what the card start alone changes
if what == 'ours': try_card.use('all-ours', image())
if what == 'damaged': damaged()
