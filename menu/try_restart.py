#!/usr/bin/env python3
"""What keeps the choice of tracking: playback, and power-on with a stored page that has Wide/Tracking from the original firmware, so ULTRATRACK (choice 0) (menu/build.sh first).

  emulator/python.sh menu/try_restart.py

The emulator cannot carry its flash over to a new start and the way to power-off was not found, so the page is changed after the firmware
has read it from flash, at the first use. That tests everything from there on, not the writing.
"""
import collections, struct
import try_menu
from try_menu import camera

COPY, PAGE, PAGE_COPY = 0xcf2bbc, 0x10a9c08, 0x10a8c08  # memcpy; the page read from flash and what it is compared with before a write
SETTINGS_IN_PAGE = 0x104 - 0x10                         # offset o of the settings is at PAGE + SETTINGS_IN_PAGE + o
NEAR = try_menu.CHOICE - 16, try_menu.CHOICE + 16        # watched; copies of the whole settings go through COPY's function
WRITE_PAGE = 0xce8bb8

def power_on(focus='C'):
    c, done = camera.Camera(focus), []
    def copy(core):
        if not done and c.reg(core, 'r0') == PAGE_COPY and c.reg(core, 'r1') == PAGE:
            at = PAGE + SETTINGS_IN_PAGE
            print(f'page read from flash at {c.ms:.0f} ms: AF mode', c.read(at + try_menu.AF_MODE, 1)[0], 'choice',
                  c.read(at + try_menu.CHOICE, 1)[0])
            c.write(at + try_menu.AF_MODE, [0]); done.append(1)
    while not done and c.ms < 4000:
        c.run(50, {COPY: copy})
    m = try_menu.Menu(camera_=c)
    print('started', m.state())
    m.open('restart-list')
    m.key('back'); m.key('back')
    return m

def use(m):
    c, slot, writes, seen = m.c, try_menu.SLOT, [], collections.Counter()
    c.b.memory_watch_begin([(slot + a, slot + b) for a, b in [NEAR]], 20000, exclude_pcs=None)
    c.half_press(); c.run(700); c.half_press(False); c.run(500)
    print('after a half press', m.state())
    for r in c.b.memory_watch_state()['records']:
        if r['source'] != 'host-read':              # our own
            seen[r.get('pc') and hex(r['pc']), r['source']] += 1
    c.b.memory_watch_end()
    assert sum(seen.values()) < 20000
    print('accesses around the choice in the settings in use', dict(seen))
    c.key('play'); c.run(150); c.key('play', False); c.run(15000, {WRITE_PAGE: lambda core: writes.append(round(c.ms))})
    c.half_press(); c.run(300); c.half_press(False); c.run(8000, {WRITE_PAGE: lambda core: writes.append(round(c.ms))})
    print('after playback', m.state(), 'pages written to flash at', writes, 'failure', c.b.failure())

if __name__ == '__main__':
    s = power_on('S')                                   # the new entry is not offered there; the choice must stay
    for pin, high in zip((9, 10), camera.FOCUS['C']):
        s.c.pin((10, pin), bool(high))
    s.c.run(1500)
    print('started in S, then turned to C', s.state())
    use(power_on())
