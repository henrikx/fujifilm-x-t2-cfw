#!/usr/bin/env python3
"""The backup card in the emulated camera: emulator/python.sh sdstart/try_backup.py [image of another card | unread]
Without an image: both files must be all of flash, and no flash command. With one that is too small: `failed`, red blinking. unread: so too when Fujifilm's reading says once that it failed."""
import random, sys
unread, image = sys.argv[1:] == ['unread'], [a for a in sys.argv[1:] if a != 'unread']; sys.argv = ['x', 'none']
import try_sdstart as S
import camera
from kept import FLASH, Map
if image: camera.CAMERA['sd_card'] = {'image': image[0]}
own = {k: random.Random(k).randbytes(S.PIECE) for k in (0x3e00, 0x3840, 0x3fff)}
s = S.T.Start(S.program('backup')); c, pins = s.c, []
S.kept.edit(c, lambda st: st[FLASH][0]['aperture_contents'].update(overlay=Map(own)))
s.stops[S.SET_PIN] = lambda core: pins.append((c.ms, c.reg(core, 'r0'), c.reg(core, 'r1')))
told = S.K.symbols('backup')['told']; word = lambda k: c.word(told + 4 * k)
if unread:
    def refuse(core):
        if c.reg(core, 'r1') == 0xf0200000 and 0x24000 <= c.reg(core, 'lr') < 0x28000: c.b.reg_write(core, '{"Arm32":{"R":0}}', 0xffffff01); c.b.reg_write(core, '"Pc"', c.reg(core, 'lr'))
    s.stops[S.READ] = refuse
s.run(2000); last, since = 0, c.ms
while not word(4) and c.ms - since < 40000:
    s.run(1000)
    if word(3) != last: last, since = word(3), c.ms
pins.clear(); s.run(4000)
on = {pin: sum(v == 1 for _, p, v in pins if p == pin) / max(1, sum(p == pin for _, p, _ in pins)) for pin in (S.GREEN, S.RED)}
print(f'{c.ms / 1000:.0f} s, {word(3)} parts, done {word(4)}, result {S.RESULTS[word(2)]!r}, share of the time green {on[S.GREEN]:.2f}, red {on[S.RED]:.2f}, failure {c.b.failure()}, flash commands {s.flash()[1]}')
print(str(c.b.card_state('sd'))[:300], str(c.b.card_tree('sd'))[-500:])
if image or unread:
    good = word(2) == S.RESULTS.index('failed') and on[S.GREEN] == 0 and .3 < on[S.RED] < .7
else:
    files = [bytes(c.b.card_read('sd', f'/FLASH{k}.BIN')) for k in (1, 2)]; whole = S.K.card.flash(); whole += b'\xff' * (-len(whole) % S.PIECE)
    same = all(files[0][at:at + S.PIECE] == own.get(at // S.PIECE, whole[at:at + S.PIECE]) for at in [*range(0, len(whole), S.PIECE), *(k * S.PIECE for k in own)])
    good = files[0] == files[1] and len(files[0]) == 64 << 20 and same and word(2) == 1 and not s.flash()[1] and .3 < on[S.GREEN] < .7 and not on[S.RED]
print('good' if good else 'BAD', '' if image or unread else (files[0] == files[1], len(files[0]), same))
