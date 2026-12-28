#!/usr/bin/env python3
"""Fujifilm's firmware alone, AF-S single point: the lever moves the focus point, a half press comes DELAY ms later, then a second one (ultratrack/docs/study/point-press.md).
  emulator/python.sh ultratrack/emulator/point_press.py [DELAY ...]
Wrong is a second press that asks for no focus: the lens's task waits for the lens for good. That a press within some 15 ms is dropped is the firmware's own doing. Each delay starts from the same power-on, or the first wrong one would spoil the rest."""
import collections, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', '..', 'emulator')]
import af_s, camera
from follow import RUNNING
from single import POINT, REQUEST, RESULT, SEND_EVENT
WAITS, CALLBACK, IRIS_DONE = 0x122ea28, 0x122ea2c, 0xd4c65c      # 2: for the lens's ready line; what is to be called then

class Stock:
    frames, call = (None,), af_s.Probe.call
    def __init__(s):
        s.c, s.count = camera.Camera('S'), collections.Counter()
        s.stops = {RESULT: s.result, REQUEST: lambda core: s.count.update(['requests'])}
        s.go(17000)
        for _ in 1, 2: s.press(500); s.go(1000)                 # the very first ones after power-on are not taken
    def result(s, core): s.c.write(s.c.reg(core, 'r0'), bytes((1, 1, 0, 0)) + struct.pack('<3hB', 500, 500, 0, 1))
    def go(s, ms): s.c.run(ms, s.stops)
    def show(s, frames, ms, extra): s.c.run(ms, s.stops | extra)
    def task(s, core): return s.c.word(s.c.word(RUNNING + 4 * core) + 0xcc)
    def say(s, *text): pass
    def point(s): return struct.unpack('2b', s.c.read(POINT, 2))
    def press(s, ms=700):
        n = s.count['requests']; s.c.half_press(); s.go(ms); s.c.half_press(False); s.go(1000)
        return s.count['requests'] - n

wrong = 0
for delay in map(float, sys.argv[1:] or (0, 10, 15, 18, 20, 22, 25, 30, 40, 60)):
    s = Stock(); was = s.point(); s.call(SEND_EVENT, 0x33, 0); s.go(0.1)
    while s.point() == was: s.go(5)
    s.go(delay); asked = s.press(), s.press()
    stuck = s.c.word(WAITS) == 2
    print(f'{delay:4.0f} ms after {was} to {s.point()}: {asked} requests', 'STUCK, waits for the ' + ('iris' if s.c.word(CALLBACK) == IRIS_DONE else 'lens') if stuck else 'good' if asked[1] else 'NO REQUEST', flush=True)
    wrong += stuck or not asked[1]
sys.exit(wrong > 0)
