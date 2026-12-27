#!/usr/bin/env python3
"""Fujifilm's own update, 4.41 over 4.41, in the emulated camera: emulator/python.sh sdstart/try_update.py own|rescue [unmarked]        (about 2 minutes each)
own: the camera's own start with our starter in block 0. rescue: from the rescue card, with the first 2 MB of flash gone up to 0xc0000. In the end flash must be Fujifilm's again.
Also says what the update does to the factory adjustments, of which there is no other copy; unmarked: they are nonsense, without the mark that they are in order."""
import json, random, sys
mode, more = sys.argv[1], sys.argv[2:]; sys.argv = ['x', 'none']
import try_sdstart as S
import camera
from kept import FLASH, Map
BACK, OK, UP, NO_KEY = 577, 326, 15, 1022                                      # samples of the keys' analog input

camera.CAMERA['sd_card'] = {'directory': '/proj/firmware/4.41'}
s = S.T.Start(S.K.read(S.K.OUT, '2-rescue', 'ffboot.bin') if mode == 'rescue' else S.T.loader_from_flash())
c, whole, own = s.c, S.K.card.flash(), random.Random(1).randbytes(S.PIECE)
OWN = 0x3e00000 // S.PIECE                                              # a part that belongs to the one camera
FACTORY = range(0x3840000 // S.PIECE, 0x3a40000 // S.PIECE)              # the factory adjustments: none of a real camera here
if 'unmarked' in more:
    factory = {k: random.Random(k).randbytes(S.PIECE) for k in FACTORY}
else:                                                                   # those the emulator starts with, from their copy in memory, with 16 bytes of ours at each piece's end
    first = S.T.Start(S.T.loader_from_flash()); first.run(8000); data = first.c.read(0x2c68000, len(FACTORY) * S.PIECE)
    factory = {k: data[n * S.PIECE:(n + 1) * S.PIECE - 16] + b'%016d' % k for n, k in enumerate(FACTORY)}
    print('mark of adjustments in order:', data[0x202:0x204].hex())
gone = {k: bytes(S.PIECE) for k in range(0xc0)} if mode == 'rescue' else {k: S.INSTALLED[k * S.PIECE:(k + 1) * S.PIECE] for k in range(S.END // S.PIECE)}
S.kept.edit(c, lambda st: st[FLASH][0]['aperture_contents'].update(overlay=Map(gone | factory | {OWN: own})))
s.stops[S.LEVEL] = lambda core: c.write(S.BATTERY_PLACE, b'\0')

def key(value, ms=300, after=2700):
    c.b.xpp_adc_input('adc', 3, value); s.run(ms); c.b.xpp_adc_input('adc', 3, NO_KEY); s.run(after)
def commands():
    return sum('flash' in r['name'] for r in json.loads(c.b.device_records()))

key(BACK, 9000, 1000)                                                   # held from the start: DISP/BACK
for k in OK, OK, UP, OK, OK: key(k)
last = -1
while c.ms < 60000 or commands() != last:
    last = commands(); s.run(15000); print(f'{c.ms / 1000:.0f} s, {commands()} flash commands', flush=True)
def look(st):
    after = {k: bytes(v) for k, v in st[FLASH][0]['aperture_contents']['overlay'].items()}
    other = [k * S.PIECE for k, v in after.items() if (k + 1) * S.PIECE <= 0x3310000 and v != whole[k * S.PIECE:(k + 1) * S.PIECE]]
    block = b''.join(after.get(k, S.STOCK[k * S.PIECE:(k + 1) * S.PIECE]) for k in range(S.END // S.PIECE))
    print('good' if block == S.STOCK and not other and after.get(OWN) == own else 'BAD', f'{mode}: the first 256 KB as from Fujifilm {block == S.STOCK}, other pieces of the firmware that differ {[hex(k) for k in other[:5]]}, own part kept {after.get(OWN) == own}, failure {c.b.failure()}')
    touched = sorted({r['offset'] // 0x10000 for r in json.loads(c.b.device_records()) if 'flash' in r['name'] and FACTORY[0] <= r['offset'] // S.PIECE <= FACTORY[-1]})
    print('erased or written among the factory adjustments, blocks of 64 KB:', [hex(k << 16) for k in touched])
    print('bytes there that are not as before, by block (all of a piece that the emulator no longer lists as changed):', {hex(b << 16): n for b in touched if (n := sum(x != y for k in range(b * 16, b * 16 + 16) for x, y in zip(after.get(k, bytes(b ^ 255 for b in factory[k])), factory[k])))})
S.kept.edit(c, look, only_look=True)
