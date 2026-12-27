#!/usr/bin/env python3
"""The locked build (all/build.sh locked; docs/port.md) in the whole emulated camera, with the flash of a used one: nothing that is done may reach it.

  emulator/python.sh all/try_lock.py locked         needs work/emu-out/store-ours.pickle of store/try_store.py make

Started from the card: ULTRATRACK, half press, WIDE/TRACKING, half press, another setting, the menu's reset, pixel mapping, OFF; then the original firmware from
the flash that is left. Pictures: work/emu-out/lock-*.png
"""
import os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
NAME = sys.argv[1]
os.environ['ALL_BUILT'] = os.path.join(ROOT, 'work', 'all-' + NAME)
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'menu', 'card', 'store', 'emulator')]
sys.argv = sys.argv[:1]
import files, kept, try_card, try_store, try_together
check, WRITERS = try_store.check, (try_store.PROGRAM, try_store.ERASE, *try_store.FIRMWARE)

flash, before, mode = try_store.load('ours')
put = {'flash': dict(flash['flash']), 'chip': list(flash['chip'])}
put['chip'][0x5f] = 0xf7                        # started this way the emulator needs that, else the settings are reset, the original's too
start = try_card.Start(files.read('ffboot.bin'))
s = try_store.Run.__new__(try_store.Run)
s.name, s.log, s.c = NAME, [], start.c
c, order = s.c, []
kept.put(c, put)
s.stops = dict(start.stops)
locked = lambda: all(c.word(a) == files.jump(a, files.symbols('early')['locked']) for a in files.LOCKED)
def first(core, note=s.stops[try_card.APPLICATION]):
    order.append((core, locked(), hex(c.b.reg_read(1 - core, '"Pc"'))))
    note(core)
s.stops[try_card.APPLICATION] = first
s.stops |= {a: s._note(a) for a in (try_store.RESET, try_store.STORE, try_store.POWER_OFF, *WRITERS)}
c.run(16500, s.stops)
check('locked before the first instruction of the firmware', bool(order) and all(o[1] for o in order), order)
check('started', c.b.failure() == 'null' and locked(), s.log)
shot = lambda what: c.screenshot(f'lock-{NAME}-{what}')
def press(what):
    c.half_press(); c.run(2000, s.stops); shot(what); c.half_press(False); c.run(700, s.stops)
def quiet(what, end='null'):
    called = [x[1] for x in s.log if int(x[1], 16) in WRITERS]
    check(f'{what}: no command to the flash', not try_store.commands(c) and (c.b.failure() == 'null' or end in c.b.failure()), f'{try_store.commands(c)}; asked to write or erase {len(called)} times {sorted(set(called))}, resets {len(s.called(try_store.RESET))}')
def choose(value):
    while try_together.Together.list(s)[1] != value:
        s.keys('down')
    shot(f'list-{value}'); s.keys('menu back back back')
s.turn('C'); s.keys('menu left down right down right'); choose(0); s.keys('menu right'); choose(9)       # the menu opens where it was left
check('ULTRATRACK chosen', s.mode() == 5 and s.ours()[1][0] == 0, (s.mode(), s.ours())); press('ultratrack'); quiet('ULTRATRACK')
s.keys('menu right'); choose(0)
check('WIDE/TRACKING chosen', s.mode() == 5 and s.ours()[1][0] == 1, (s.mode(), s.ours())); press('wide'); quiet('WIDE/TRACKING')
at = s.state()['settings']
s.keys('menu left up right down menu down menu'); shot('setting'); s.keys('back back back')
check('another setting', s.state()['settings'] != at, sum(a != b for a, b in zip(at, s.state()['settings']))); quiet('another setting')
s.keys('menu'); s.keys('down ' * 14); shot('mapping-0'); s.keys('menu'); shot('mapping-1'); c.run(4000, s.stops); shot('mapping-2'); s.keys('back')       # it refuses: battery not full
quiet('pixel mapping')
s.keys('menu left down down down down down right menu down down down down down down'); shot('reset-0'); s.keys('menu menu up'); shot('reset-1'); before_reset = s.state()['settings']; s.keys('menu'); c.run(3000, s.stops); shot('reset-2'); check('SHOOTING MENU RESET done', s.state()['settings'] != before_reset, sum(a != b for a, b in zip(before_reset, s.state()['settings']))); s.keys('back back back')
quiet('menu reset'); press('after')
shot('before-off')
left = s.off(); quiet('OFF', 'supply off')
same = {k: put['flash'].get(k) for k in put['flash'].keys() | left['flash'].keys() if put['flash'].get(k, b'\xff' * 0x1000) != left['flash'].get(k, b'\xff' * 0x1000)}
check('the flash is the same byte for byte', not same, [hex(k * 0x1000) for k in same])
check('it was the lock that kept it so', any(int(x[1], 16) in WRITERS for x in s.log))
print('power chip', bytes(put['chip'][0x50:0x60]).hex(), bytes(left['chip'][0x50:0x60]).hex())
left['chip'][0x5f] = flash['chip'][0x5f]
s = try_store.Run('lock-original', False, 'C', left)
try_store.same_start('the original firmware afterwards', s, before)
s.c.half_press(); s.c.run(1500, s.stops); s.c.screenshot(f'lock-{NAME}-original'); s.c.half_press(False); s.c.run(500, s.stops)
check('and its half press', s.c.b.failure() == 'null')
print('failed checks:', try_store.failed)
