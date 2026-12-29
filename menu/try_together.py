#!/usr/bin/env python3
"""The second tracking in the AF MODE lists together with the other patches, in the whole firmware with the camera's own menu, function button, Q menu, dial and focus switch.

  emulator/python.sh menu/try_together.py [--menu-only]

Loads arm/, afmode/ and menu/ (build them first; --menu-only: menu/ alone, so AF-S and AF-C share their AF mode). Checks after every step the row of
the cursor, which rows are shown, the choice (in use, as confirmed, as it goes to flash) and the AF mode of the recording side. Pictures: work/emu-out/together-*.png,
with --menu-only alone-*.png. Ends with the number of checks that failed.
"""
import json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'emulator'), os.path.join(ROOT, 'afmode')]
import af_mode, camera

SETTINGS, OTHER_BANK, KEPT, CHOICE = 0x119287c, 0x1724, 0x122064c, 0xd00        # as in try_menu.py
LIST, NODES = 0x11802c0, (0xea72c4, 0xea7884, 0xee5a10) # list on screen: node, +8 row of the cursor, +0x18 rows, +0x20 state of each, 3 is not shown
OPEN = 0x1180b20                                        # 1 while a list is on screen; the node stays afterwards
Q_MENU, AF_MODE = 0xf9c4e0, 0x232                       # the node of the 16 fields; a field's own list has the setting at +2
DRAWN = 0x13db7bc                                       # what to draw for (node, setting, value, column)
CONVERT, SET = 0xbf5e44, 0xb51098                       # (setting, value ...): original code that must never get our value
DIAL = (1, 2), (1, 3)                                   # rear dial, two switches in turn
camera.KEYS.setdefault('q', 14332)
MODE = 0x119f2bc                                        # focus switch and AF mode in one number
SINGLE, ZONE, WIDE, OWN, ALL = 2, 3, 0, 9, 7
STOCK = [SINGLE, ZONE, WIDE, ALL]
WITH_OWN = [SINGLE, ZONE, WIDE, OWN, ALL]
ENDED = 0xbbc924                                        # a menu left: r0 0 keeps the settings in use, 1 takes the confirmed ones back
IN_S = STOCK                      # the list with the switch at S; all/try_all.py: WITH_OWN in the long file, where UltraTrack is in AF-S too
NAMES = {SINGLE: 'SINGLE POINT', ZONE: 'ZONE', WIDE: 'WIDE/TRACKING', OWN: 'ULTRATRACK', ALL: 'ALL'}

class Together:
    def __init__(s, others=True, focus='S'):
        s.c, s.others, s.failed, s.name, s.starts, s.ended = camera.Camera(focus), others, 0, 'together' if others else 'alone', [], []
        s.loaded, s.drawn, s.leaks = {}, None, []
        s.c.run(100)
        if others:                                      # settings are read from 131 ms on
            s.load(af_mode.patches())
        s.c.run(8000 - s.c.ms)                          # the ui segment is loaded a second time after about 5.5 s
        s.arm = s.patch('arm') if others else {}
        s.patch('menu')
        s.c.run(8000)

    def load(s, patches):
        for a, b in patches:
            for k in range(len(b)):
                assert a + k not in s.loaded, f'two patches at {a + k:#x}'
                s.loaded[a + k] = b[k]
            s.c.write(a, b)

    def patch(s, name):
        with open(os.path.join(ROOT, 'work', name, 'patch.json')) as f:
            d = json.load(f)
        s.load((int(a, 16), bytes.fromhex(b)) for a, b in d['patch'].items())
        return d['symbols']

    def run(s, ms):
        stops = {ENDED: lambda core: s.ended.append((s.c.ms, s.c.reg(core, 'r0'))), DRAWN: s._drawn, CONVERT: s._leak, SET: s._leak}
        if s.arm:
            stops[s.arm['hook_start']] = lambda core: s.starts.append((s.c.ms, 1 - s.c.word(SETTINGS + CHOICE, 'B')))
        s.c.run(ms, stops)

    def _drawn(s, core):
        if s.c.reg(core, 'r1') == AF_MODE:
            s.drawn = s.c.reg(core, 'r2')

    def _leak(s, core):
        if AF_MODE <= s.c.reg(core, 'r0') <= AF_MODE + 2 and s.c.reg(core, 'r1') == OWN:
            s.leaks.append([hex(s.c.reg(core, r)) for r in ('r0', 'lr')])

    def dial(s, steps):
        turn = [(1, 0), (0, 0), (0, 1), (1, 1)]
        for a, b in (turn if steps > 0 else turn[2::-1] + turn[3:]) * abs(steps):
            for where, high in zip(DIAL, (a, b)):
                s.c.pin(where, bool(high))
            s.run(5 if (a, b) != (1, 1) else 700)
        s.run(300)

    def keys(s, names):
        for name in names.split():
            s.c.key(name); s.run(150)
            s.c.key(name, False); s.run(900)

    def turn(s, at):
        for pin, high in zip((9, 10), camera.FOCUS[at]):
            s.c.pin((10, pin), bool(high))
        s.run(1500)

    def half_press(s, ms=1000):
        s.starts, s.ended = [], []
        s.c.half_press(); s.run(ms); s.c.half_press(False); s.run(1500)

    def list(s):
        """Rows shown and the one of the cursor; None when the AF MODE list is not on screen."""
        node = s.c.word(LIST) if s.c.word(OPEN, 'B') else 0
        if node == Q_MENU:                              # only one value is on screen, and all of them can be reached if the dial does
            field = s.c.word(s.c.word(node + 0x10) + 8 * s.c.word(LIST + 8) + 4)
            return None, s.drawn if s.c.word(field + 2, 'H') == AF_MODE else None
        if node not in NODES:
            return None, None
        at, count = s.c.word(LIST + 8), s.c.word(LIST + 0x18)
        values = [s.c.word(s.c.word(node + 0x10) + 8 * k) for k in range(count)]
        states = s.c.read(LIST + 0x20, count)
        return [v for v, state in zip(values, states) if state != 3], values[at]

    def check(s, what, choice, mode=None, rows=None, cursor=None, picture=None):
        """choice: 1 ULTRATRACK, 0 WIDE/TRACKING; stored as the opposite, so that 0 is ULTRATRACK."""
        shown, at = s.list()
        choices = [s.c.word(a + CHOICE, 'B') for a in (SETTINGS, SETTINGS + OTHER_BANK, KEPT)]
        now = s.c.word(MODE, 'B')
        good = choices == [1 - choice] * 3 and mode in (None, now) and rows in (None, shown) and cursor in (None, at)
        s.failed += not good
        print('ok  ' if good else 'BAD ', f'{what}: stored {choices} mode {now} cursor {NAMES.get(at)} rows {shown}',
              '' if good else f'; expected {1 - choice} {mode} {NAMES.get(cursor)} {rows}', flush=True)
        if picture:
            s.run(1500)                                 # lists slide in and out
            s.c.screenshot(f'{s.name}-{picture}')

def function_button(t):
    """The list of its own that "up" opens in the shooting view. Starts in C, on WIDE/TRACKING, choice 0."""
    s_wide, c_wide, c_single = 1, 5, 6
    t.keys('up'); t.check('button: list opened', 0, c_wide, WITH_OWN, WIDE, '12-button-list')
    t.keys('down'); t.check('button: on ULTRATRACK', 0, c_wide, WITH_OWN, OWN, '13-button-on-own')
    t.keys('up'); t.keys('menu'); t.check('button: passed over, WIDE/TRACKING confirmed', 0, c_wide)
    t.keys('up down'); t.half_press(); t.check('button: ULTRATRACK confirmed by a half press', 1, c_wide)
    t.keys('up'); t.check('button: list opened again', 1, c_wide, WITH_OWN, OWN, '14-button-list-own')
    t.run(3000); t.check('button: waited, no key', 1, c_wide, WITH_OWN, OWN)
    t.half_press(); t.check('button: confirmed without moving', 1, c_wide)
    t.keys('up up'); t.check('button: on WIDE/TRACKING', 1, c_wide, WITH_OWN, WIDE)
    t.ended = []; t.keys('back')
    confirms = [how for _, how in t.ended][:1] == [0]
    t.check(f'button: BACK, which {"confirms" if confirms else "does not confirm"} {t.ended}', int(not confirms), c_wide)
    t.keys('up'); t.check('button: list after BACK', int(not confirms), c_wide, WITH_OWN, WIDE if confirms else OWN)
    if confirms:
        t.keys('down')
    t.keys('menu'); t.check('button: ULTRATRACK confirmed', 1, c_wide)
    t.keys('up down down'); t.check('button: on SINGLE POINT, round the end', 1, c_single, WITH_OWN, SINGLE)
    t.keys('menu'); t.check('button: SINGLE POINT confirmed', 1, c_single)
    t.keys('up up up'); t.keys('menu'); t.check('button: ULTRATRACK confirmed from the other side', 1, c_wide)
    t.turn('S'); t.keys('up'); t.check('S, button: list opened', 1, s_wide, IN_S, WIDE, '15-S-button-list')
    t.turn('C'); t.check('button: turned to C with the list open', 1, c_wide, WITH_OWN, OWN)
    t.turn('S'); t.keys('menu'); t.check('S, button: WIDE/TRACKING confirmed', 1, s_wide)
    t.turn('C'); t.keys('up up'); t.keys('menu'); t.check('button: WIDE/TRACKING confirmed', 0, c_wide)
    t.keys('up down'); t.keys('menu'); t.check('button: ULTRATRACK confirmed', 1, c_wide)

def q_menu(t):
    """The Q menu: the rear dial changes the field the cursor is on. Starts in C, on ULTRATRACK, choice 1."""
    s_wide, c_wide, c_single = 1, 5, 6
    t.keys('q right'); t.check('Q: on the field AF MODE', 1, c_wide, None, OWN, '16-Q-own')
    t.dial(-1); t.check('Q: dial to WIDE/TRACKING', 1, c_wide, None, WIDE, '17-Q-wide')
    t.keys('menu'); t.check('Q: WIDE/TRACKING confirmed', 0, c_wide)
    t.keys('q'); t.check('Q: opened again', 0, c_wide, None, WIDE)
    t.dial(1); t.check('Q: dial to ULTRATRACK', 0, c_wide, None, OWN)
    t.dial(1); t.check('Q: dial to ALL', 0, None, None, ALL)
    t.dial(1); t.check('Q: dial to SINGLE POINT', 0, c_single, None, SINGLE)
    t.keys('menu'); t.check('Q: SINGLE POINT confirmed', 0, c_single)
    t.keys('q'); t.dial(3); t.check('Q: dial to ULTRATRACK', 0, c_wide, None, OWN)
    t.keys('right left'); t.check('Q: another field and back', 0, c_wide, None, OWN)
    t.half_press(); t.check('Q: ULTRATRACK confirmed by a half press', 1, c_wide)
    t.keys('q'); t.run(1000); t.keys('q'); t.check('Q: opened and closed', 1, c_wide)
    t.keys('q'); t.dial(-1); t.ended = []; t.keys('back')
    confirms = [how for _, how in t.ended][:1] == [0]
    t.check(f'Q: WIDE/TRACKING, BACK, which {"confirms" if confirms else "does not confirm"} {t.ended}', int(not confirms), c_wide)
    t.keys('q'); t.dial(int(confirms)); t.keys('menu'); t.check('Q: ULTRATRACK confirmed', 1, c_wide)
    t.turn('S'); t.keys('q'); t.check('S, Q: opened', 1, s_wide, None, WIDE, '18-S-Q')
    t.dial(1); t.check('S, Q: dial goes on from WIDE/TRACKING', 1, None, None, IN_S[IN_S.index(WIDE) + 1])
    t.dial(-1); t.check('S, Q: dial back', 1, s_wide, None, WIDE)
    t.turn('C'); t.check('Q: turned to C while open', 1, c_wide)
    t.keys('menu'); t.check('Q: closed', 1, c_wide)
    t.keys('up'); t.check('button: list after the Q menu', 1, c_wide, WITH_OWN, OWN); t.half_press()
    t.keys('menu right'); t.check('C, list of the MENU button', 1, c_wide, WITH_OWN, OWN)

def dial_in_all(t):
    """ALL without a list: on the screen for the AF area the rear dial goes through sizes and modes. Starts in C, in the MENU button's list, choice 1."""
    c_wide, c_zone = 5, 7
    t.keys('down'); t.keys('menu'); t.check('ALL confirmed', 1)
    t.keys('up right'); t.check('ALL, screen for the AF area', 1, picture='19-ALL-area')
    modes = []
    for _ in range(9):
        t.dial(1); modes.append(t.c.word(MODE, 'B'))
        if modes[-1] == c_wide:
            break
    t.check(f'ALL, dial through the modes {modes} to Wide/Tracking', 1, c_wide)
    t.dial(-1); t.check('ALL, dial back to zone', 1, c_zone)
    t.dial(1); t.half_press(); t.check('ALL, Wide/Tracking by the dial, half press', 1, c_wide)
    print('     follower started, with the choice:', t.starts)
    t.keys('up'); t.check('ALL, list of the button', 1, c_wide, WITH_OWN, ALL)
    t.keys('up'); t.half_press(); t.check('button: ULTRATRACK confirmed', 1, c_wide)

def main(others):
    t = Together(others)
    s_wide, c_wide, c_zone = 1, 5, 7
    t.keys('menu left down right down')
    t.keys('right'); t.check('S, list opened', 1, 2, IN_S, SINGLE, '01-S-list')
    for value in IN_S[1:]:
        t.keys('down'); t.check('S, down', 1, None, IN_S, value)
    t.keys('down'); t.check('S, down once more', 1, None, IN_S, SINGLE)
    t.keys('up'); t.keys('menu'); t.check('S, ALL confirmed (fault 2)', 1)
    t.keys('right' + ' up' * (len(IN_S) - 1 - IN_S.index(WIDE))); t.keys('menu'); t.check('S, WIDE/TRACKING confirmed', 1, s_wide)

    t.turn('C'); t.keys('right'); t.check('C, list opened', 1, None, WITH_OWN, None, '02-C-list')
    if t.list()[1] == SINGLE:                           # with afmode/ C has a mode of its own by now
        t.keys('down down down')
    t.check('C, on ULTRATRACK, which was never chosen', 1, c_wide, WITH_OWN, OWN)
    t.keys('up'); t.check('C, on WIDE/TRACKING', 1, c_wide, WITH_OWN, WIDE)
    t.keys('menu'); t.check('C, WIDE/TRACKING confirmed', 0, c_wide)
    t.keys('right'); t.check('C, list again', 0, c_wide, WITH_OWN, WIDE)
    t.keys('down'); t.check('C, on ULTRATRACK', 0, c_wide, WITH_OWN, OWN, '03-C-on-own')
    t.keys('down'); t.check('C, passed to ALL', 0, None, WITH_OWN, ALL)
    t.keys('menu'); t.check('C, ALL confirmed after passing', 0)
    t.keys('right'); t.check('C, list again', 0, None, WITH_OWN, ALL)
    t.keys('up'); t.keys('menu'); t.check('C, ULTRATRACK confirmed', 1, c_wide, picture='04-C-own-confirmed')
    t.keys('right'); t.check('C, list again', 1, c_wide, WITH_OWN, OWN)
    t.keys('up'); t.check('C, on WIDE/TRACKING', 1, c_wide, WITH_OWN, WIDE, '05-C-moved-off-own')
    t.keys('back'); t.check('C, BACK', 1, c_wide, picture='06-C-after-back')
    t.keys('right'); t.check('C, list after BACK', 1, c_wide, WITH_OWN, OWN, '06-C-list-after-back')
    t.keys('up up'); t.keys('menu'); t.check('C, ZONE confirmed', 1, c_zone)
    t.keys('right down down down'); t.keys('menu'); t.check('C, ALL confirmed', 1)
    t.keys('right up'); t.keys('menu'); t.check('C, ULTRATRACK confirmed', 1, c_wide)

    t.turn('S'); t.keys('right'); t.check('S, list opened', 1, s_wide, IN_S, WIDE)
    t.keys('up down'); t.keys('menu'); t.check('S, WIDE/TRACKING confirmed (fault 1)', 1, s_wide)
    t.turn('C'); t.keys('right'); t.check('C, list opened', 1, c_wide, WITH_OWN, OWN)
    t.turn('S'); t.check('turned to S with the list open', 1, s_wide, IN_S, WIDE, '07-turned-to-S')
    t.turn('C'); t.check('turned to C with the list open', 1, c_wide, WITH_OWN, OWN, '08-turned-to-C')
    t.turn('M'); t.check('turned to M with the list open, which closes it', 1, 0, picture='09-turned-to-M')
    t.turn('C'); t.keys('up'); t.check('C again, back on the line AF MODE', 1, c_wide)     # in M the line is grey and the cursor went on to the next one
    t.keys('right up'); t.check('C, on WIDE/TRACKING', 1, c_wide, WITH_OWN, WIDE)
    t.turn('S'); t.keys('menu'); t.check('turned to S, confirmed there', 1, s_wide, picture='10-S-confirmed')
    t.turn('C'); t.keys('right'); t.check('C, list opened', 1, c_wide, WITH_OWN, OWN)
    t.keys('up'); t.keys('menu'); t.check('C, WIDE/TRACKING confirmed', 0, c_wide)

    t.keys('right'); t.keys('down'); t.check('C, on ULTRATRACK', 0, c_wide, WITH_OWN, OWN)
    t.half_press(); t.check('left the list by a half press, which confirms', 1, c_wide, picture='11-after-half-press')
    print('     menu left', t.ended, 'follower started, with the choice:', t.starts)
    t.half_press()
    print('     next half press: follower started, with the choice:', t.starts)
    if others:
        good = bool(t.starts) and all(choice == 1 for _, choice in t.starts)
        t.failed += not good
        print('ok  ' if good else 'BAD ', 'follower sees the choice')
    t.keys('menu right'); t.check('C, list opened', 1, c_wide, WITH_OWN, OWN)
    t.keys('up'); t.ended = []
    t.c.key('play'); t.run(150); t.c.key('play', False); t.run(4000)
    confirms = [how for _, how in t.ended][:1] == [0]
    t.check(f'left the list by the playback button, which {"confirms" if confirms else "does not confirm"} {t.ended}', int(not confirms))
    t.half_press(); t.run(3000); t.half_press()         # out of playback, which takes a while
    function_button(t)
    q_menu(t)
    dial_in_all(t)
    t.failed += bool(t.leaks)
    print('our value passed on to the original code:', t.leaks)
    changed = [hex(a) for a, b in t.loaded.items() if t.c.word(a, 'B') != b]
    t.failed += bool(changed)
    print('patches overwritten at the end:', changed[:8], 'failure', t.c.b.failure())
    print('failed checks:', t.failed)

if __name__ == '__main__':
    main('--menu-only' not in sys.argv)
