#!/usr/bin/env python3
"""Which AF requests a half press and then a full press in AF-C, Wide/Tracking make, original firmware (docs/port.md, "The full press"):

  emulator/python.sh emulator/full_press.py [POSITION]        of the drive dial, 0 to 6; without it the dial stays where the emulator starts

Each line: kind of request (0x1731c44), the burst flag that makes its records kind 2 (0xd33290), "held" (0xd2de08), records so far (+0xc). After the picture
the emulator stops at some positions; what comes before that is the firmware's own.
"""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'emulator')]
import camera, watch
DRIVE = 0x37c0             # room/survey.py
S2 = (0, 1)
POINTS = {0x175a10c: 'request starts', 0x1885260: 'NEW PRESS for the follower', 0xd33264: 'burst flag set'}

c = camera.Camera()
c.run(16000)
watch.choose_tracking(c)
if sys.argv[1:]:
    low, high = sorted(struct.unpack('<HH', c.read(c.word(camera.CONFIGURATION) + DRIVE + 4 * int(sys.argv[1]), 4)))
    c.b.xpp_adc_input('adc', 1, (low + high) // 2)
    c.run(2500)
print('drive', hex(c.word(0x119f25c, 'B')))
start = c.ms

def seen(name):
    def f(core):
        at = 0x1d20c84 + 0x2c * c.word(0x1b1d78c, 'B')
        record = 0x1b569b4 + c.word(0x1b569aa, 'H') % 100 * 0x159c
        print(f'{c.ms - start:6.0f} ms {name}: kind {c.word(at, "B")}, burst {c.word(0x118bb4c, "B")}, held {c.word(0x118ad9e, "B")}, records {c.word(record + 0xc, "B")}', flush=True)
    return f
stops = {a: seen(n) for a, n in POINTS.items()}
c.half_press(); c.run(1000, stops)
print('full press'); c.pin(S2, False); c.run(1500, stops)
c.pin(S2, True); c.half_press(False); c.run(500, stops)
print('failure', c.b.failure())
