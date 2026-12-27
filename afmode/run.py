#!/usr/bin/env python3
"""AF-S and AF-C with their own AF mode in the whole firmware, with keys, menu and focus switch only.

  WALL_SECONDS=600 emulator/python.sh afmode/run.py turn [--original]     choose ALL in S and Wide/Tracking in C, turn, look at the screen
  WALL_SECONDS=600 emulator/python.sh afmode/run.py power-on              start with both stored, the switch in S, C and M
Pictures: work/emu-out/afmode-*.png. Ends with the number of checks that failed.
"""
import collections, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'emulator'), HERE]
import af_mode, camera
from af_mode import RECORD, NEW

SINGLE, ZONE, WIDE = 2, 3, 0                    # values of the setting AF mode
MODE = 0x119f2bc                                # what the recording side works with: switch and AF mode in one number
NEWEST = 0x10c2fe0                              # which of the two settings records of the recording side counts; they take turns
STORED = 0x122064c                              # the settings the flash writer takes, same offsets as RECORD
STORED_COPY = 0x1180b3c                         # readers get this one
READ_SETTINGS = 0xbbc870
FOLLOWER = 0x50                                 # task number of the subject follower
SEND = 0xcef910

class Camera(camera.Camera):
    def __init__(s, focus='S', patched=True, stored=None):
        super().__init__(focus=focus)
        s.opened, s.failed, s.sent = False, 0, collections.Counter()
        s.run(100)                              # settings are read from 131 ms on
        if patched:
            for address, data in af_mode.patches():
                s.write(address, data)
        if stored:
            def put(core, done=[]):             # once, before the user interface reads them for the first time
                if s not in done:
                    done.append(s)
                    for at in (STORED, STORED_COPY):
                        for offset, value in stored.items():
                            s.write(at + offset, [value])
            s.run(200, {READ_SETTINGS: put})
        s.run(16000 - s.ms)

    def turn(s, at):
        for pin, high in zip((9, 10), camera.FOCUS[at]):
            s.pin((10, pin), bool(high))
        s.run(1500)

    def keys(s, names):
        for name in names.split():
            s.key(name)
            s.run(120)
            s.key(name, False)
            s.run(900)

    def choose(s, downs, end='menu'):
        """AF mode through the menu: `downs` steps from the present one, then OK (or 'back')."""
        s.menu()
        s.keys('menu')
        s.keys('down ' * downs if downs > 0 else 'up ' * -downs)
        s.keys(end)
        s.leave()

    def menu(s):
        """The line AF MODE of the menu; the firmware opens the menu where it was left."""
        s.keys('menu' if s.opened else 'menu left down right down')
        s.opened = True

    def leave(s):
        s.keys('back back')
        s.run(1000)

    def bytes(s, *offsets, base=RECORD):
        return [s.word(base + o, 'B') for o in offsets]

    def check(s, what, mode, base=None):
        """mode: expected MODE and the newest AF area mode of the recording side."""
        now = s.word(MODE, 'B')
        newest = s.word(camera.SETTINGS + s.word(NEWEST) * camera.SETTINGS_LEN + 0xa5, 'B')
        good = now == mode == newest
        s.failed += not good
        print('ok  ' if good else 'BAD ', what, 'mode', now, 'expected', mode, 'newest record', newest, 'S', s.bytes(0x133, 0x134, 0x131), 'C', s.bytes(NEW + 3, NEW + 6, NEW))

    def press(s):
        """Half press for 1 s: messages to the follower."""
        s.sent.clear()
        def send(core):
            s.sent[s.reg(core, 'r0')] += 1
        s.half_press()
        s.run(1000, {SEND: send})
        s.half_press(False)
        s.run(1000)
        return s.sent[FOLLOWER]

def turn(patched):
    c, name = Camera(patched=patched), 'afmode' if patched else 'afmode-original'
    shot = lambda what: c.screenshot(f'{name}-{what}')
    c.check('start in S', 2)
    c.turn('C'); c.check('C before any choice', 6)
    c.turn('S'); c.choose(3); c.check('S: ALL chosen', 2); shot('1-S-all-chosen')
    c.turn('C'); c.check('C still single point', 6)
    c.menu(); shot('2-C-menu-before'); c.leave()
    c.choose(2 if patched else -1); c.check('C: Wide/Tracking chosen', 5); shot('3-C-wide-chosen')
    for k in range(3):
        c.turn('S'); c.check('S again', 2)
        if not k:
            shot('4-S-again')
            c.menu(); shot('5-S-menu'); c.leave()
            print('follower messages in a press, S:', c.press())
        c.turn('C'); c.check('C again', 5)
        if not k:
            shot('6-C-again')
            c.menu(); shot('7-C-menu'); c.leave()
            n = c.press()
            print('follower messages in a press, C:', n)
            c.failed += not n
    c.turn('M'); c.check('M', 0); shot('8-M')
    c.turn('S'); c.check('S after M', 2)
    c.turn('C'); c.check('C after M', 5)
    c.choose(-1, 'back back'); c.check('C after leaving the list with BACK', 5)
    c.choose(-1); c.check('C: zone chosen', 7)
    c.turn('S'); c.check('S after that', 2)
    print('stored', c.bytes(*range(0x131, 0x135), *range(NEW, NEW + 9), base=STORED))
    return c

def power_on():
    stored, failed = {0x131: SINGLE, 0x133: 1, 0x134: SINGLE, NEW: WIDE + 1, NEW + 3: 0 + 1, NEW + 6: SINGLE + 1}, 0
    for at, mode in (('S', 2), ('C', 5), ('M', 0)):
        c = Camera(at, stored=stored)
        c.check('power-on in ' + at, mode)
        c.screenshot('afmode-power-on-' + at)
        failed += c.failed
    c.turn('C'); c.check('then C', 5)
    c.turn('S'); c.check('then S', 2)
    c.failed += failed
    return c

if __name__ == '__main__':
    c = turn('--original' not in sys.argv) if sys.argv[1] == 'turn' else power_on()
    print('failed checks:', c.failed, c.b.failure())
