#!/usr/bin/env python3
"""Does the camera take the picture while the focus status is "not in focus"? AF-C, Wide/Tracking, original firmware:

  emulator/python.sh emulator/focus_priority.py release|focus bad|good|lost [POSITION of the drive dial]

release, focus: the AF-C priority, chosen in the menu. bad: every request ends with "not in focus", as it always does in the
emulator; good: the status of each result is made "in focus" where the AF task writes it; lost: good at half press until 200 ms before the full press.
"""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'emulator')]
import camera, watch
DRIVE, S2 = 0x37c0, (0, 1)
PRIORITY, STATUS = 0x10c8900, 0x10c7600             # 0 RELEASE, 1 FOCUS; 0 none, 1 not in focus, 2 in focus
WRITES = {0xd37d2c: 0xe5c01000, 0xd37d5c: 0xe5c01001}          # (result, status), (result, what the screen shows): 0 in focus, 2 not; the store in them
priority, what, *position = sys.argv[1:]

c = camera.Camera()
c.run(16000)
watch.choose_tracking(c)
if priority == 'focus':
    for name in ['menu'] + ['down'] * 13 + ['right', 'down', 'right', 'down', 'menu', 'back', 'back', 'back']:
        c.key(name); c.run(150); c.key(name, False); c.run(700)
if position:
    low, high = sorted(struct.unpack('<HH', c.read(c.word(camera.CONFIGURATION) + DRIVE + 4 * int(position[0]), 4)))
    c.b.xpp_adc_input('adc', 1, (low + high) // 2)
    c.run(2500)
print('drive', hex(c.word(0x119f25c, 'B')), 'priority', c.word(PRIORITY, 'B'))
assert c.word(PRIORITY, 'B') == (priority == 'focus')
start, good = c.ms, what != 'bad'

old = {at: c.read(at, 16) for at in WRITES}
def make(good):
    for at, store in WRITES.items():                # cmp r1, #2; moveq r1, #0; the store; bx lr
        c.write(at, struct.pack('<4I', 0xe3510002, 0x03a01000, store, 0xe12fff1e) if good else old[at])
make(good)

def seen(name):
    def f(core):
        print(f'{c.ms - start:6.0f} ms {name}: kind {c.word(0x1d20c84 + 0x2c * c.word(0x1b1d78c, "B"), "B")}, burst {c.word(0x118bb4c, "B")}, status {c.word(STATUS, "B")}, priority {c.word(PRIORITY, "B")}', flush=True)
    return f
stops = {a: seen(n) for a, n in {0x175a10c: 'request', 0x14e1e9c: 'THE SCREEN ASKS FOR THE PICTURE', 0xd33264: 'burst flag', 0x1639d2c: 'result: may a waiting picture go?'}.items()}
c.half_press(); c.run(1000, stops)
if what == 'lost':
    make(False)
    c.run(200, stops)
print('full press'); c.pin(S2, False)
try:
    c.run(1200, stops)
except Exception as e:
    sys.exit(f'{c.ms - start:6.0f} ms THE PICTURE IS BEGUN, the emulator can go no further: {e}')
print(f'{c.ms - start:6.0f} status', c.word(STATUS, 'B'), 'priority', c.word(PRIORITY, 'B'))
if what == 'lost':
    make(True)
    print('in focus again')
    try:
        c.run(600, stops)
    except Exception as e:
        sys.exit(f'{c.ms - start:6.0f} ms THE PICTURE IS BEGUN, the emulator can go no further: {e}')
c.pin(S2, True); c.half_press(False); c.run(500, stops)
print('failure', str(c.b.failure())[:300])
