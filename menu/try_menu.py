#!/usr/bin/env python3
"""The AF MODE menu in the whole firmware, original or with the second tracking (menu/build.sh first).

  emulator/python.sh menu/try_menu.py [--stock]

Prints after every key: AF mode as the firmware has it (settings +0xa5), the menu's stored value (property 0x232), the choice byte and the
"ALL" flag, each in the settings in use, as confirmed, and in the copy that is written to flash; and writes work/emu-out/menu-*.png.
"""
import json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'emulator'))
import camera

SLOT, SLOT_LEN = 0x119287c, 0x1724                      # settings in use; as confirmed right behind them
AF_MODE, ALL, CHOICE = 0x131, 0x133, 0xd00
KEPT = 0x122064c                                        # the copy that is written to flash
CONVERT, FROM_LIST = 0xbf5e44, 0                        # (property, value, from, to): our value must never get here
CURRENT = 0x10c2fe0                                     # which of the two copies of the AF settings is in use

class Menu:
    def __init__(s, patched=True, camera_=None):
        s.c, s.leaks, s.name = camera_ or camera.Camera(), [], '' if patched else 'stock-'
        s.c.run(8000 - s.c.ms)                           # the ui segment is loaded a second time after about 5.5 s
        if patched:
            with open(os.path.join(ROOT, 'work', 'menu', 'patch.json')) as f:
                for a, b in json.load(f)['patch'].items():
                    s.c.write(int(a, 16), bytes.fromhex(b))
        s.c.run(8000)

    def _convert(s, core):
        if s.c.reg(core, 'r0') == 0x232 and s.c.reg(core, 'r1') == 9:
            s.leaks.append([hex(s.c.reg(core, r)) for r in ('r2', 'r3', 'lr')])

    def key(s, name, picture=None):
        s.c.key(name); s.c.run(150, {CONVERT: s._convert})
        s.c.key(name, False); s.c.run(900, {CONVERT: s._convert})
        if picture:
            s.c.screenshot(f'menu-{s.name}{picture}')
        print(f'{name:6}', s.state(), picture or '', flush=True)

    def state(s):
        slots = [s.c.read(a, 0xe84) for a in (SLOT, SLOT + SLOT_LEN, KEPT)]
        mode = s.c.read(camera.SETTINGS + s.c.word(CURRENT) * camera.SETTINGS_LEN + 0xa5, 1)[0]
        return {'mode': mode} | {n: tuple(x[o] for x in slots) for n, o in (('stored', AF_MODE), ('all', ALL), ('choice', CHOICE))}

    def open(s, picture=None):
        for k in ('menu', 'left', 'down', 'right', 'down'):
            s.c.key(k); s.c.run(150); s.c.key(k, False); s.c.run(900)
        s.key('right', picture)

def main():
    m = Menu('--stock' not in sys.argv)
    print('start ', m.state())
    m.open('1-list')
    for n, k in enumerate(['down'] * 4 + ['up'] * 1):
        m.key(k, f'{n + 2}-{k}')
    m.key('menu', '7-confirmed')
    m.key('right', '8-again')
    m.key('up'); m.key('back', '9-left-without-confirming')
    m.key('right'); m.key('up'); m.key('menu', '10-fuji')
    m.key('right'); m.key('up'); m.key('menu', '11-zone')
    print('our value passed on to the original code:', m.leaks, 'failure', m.c.b.failure())

if __name__ == '__main__':
    main()
