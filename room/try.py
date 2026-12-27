#!/usr/bin/env python3
"""The test function of room/test.S in the whole emulated camera, started with work/room/ffboot-test.bin.

  emulator/python.sh room/try.py          (first: room/build.sh)
Prints who may write the code segment when we change it, the calls that change such rights, and what the function left behind after three presses with Wide/Tracking.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = sys.argv[:1]
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'card'), os.path.join(HERE, '..', 'emulator')]
import numpy as np
import image, places, try_card, watch

RIGHTS, SEGMENT = 0xcf2100, 0x13d4000                   # the firmware's function that changes the rights of a stretch: start, length, new rights

def main():
    sym = image.symbols()
    with open(os.path.join(image.BUILT, 'ffboot-test.bin'), 'rb') as f:
        boot = f.read()
    s = try_card.Start(boot)
    c, log = s.c, []
    def here(what):
        def stop(core):
            log.append((round(c.ms, 1), core, what, [hex(c.reg(core, r)) for r in ('r0', 'r1', 'r2')]))
            if what == 'code loaded':
                words = np.frombuffer(c.read(0, 0x200000), '<u4')
                print('code segment when we change it:', [r[2] for r in places.rights(words) if r[0] <= SEGMENT < r[1]])
            if what == 'pressed':
                log[-1] += hex(c.word(c.word(0x5bf90 + 4 * core) + 0xcc)),
        return stop
    s.stops |= {RIGHTS: here('rights'), sym['code_loaded']: here('code loaded'), sym['pressed']: here('pressed')}
    s.run(16500)
    print(*log, sep='\n'); log.clear()
    watch.choose_tracking(c)
    counts = []
    for _ in range(3):
        c.half_press(); s.run(1500); c.half_press(False); s.run(1000)
        counts.append(struct.unpack('<2I', c.read(sym['WORK'], 8)))
    print('function:', counts, 'instructions of its own', sym['ADDS'], *log, sep='\n  ')
    work = np.frombuffer(c.read(sym['WORK'], sym['WORK_LEN']), '<u4')[2:]
    print('working memory as written:', bool((work == counts[-1][0]).all()), len(work) * 4)
    n = sym['CODE_END'] - sym['CODE']
    print('our code unchanged:', c.read(sym['CODE'], n) == boot[sym['CODE']:sym['CODE_END']])
    c.screenshot('room-test')
    s.report('end')
    good = [b - a for a, b in zip([x[0] for x in counts], [x[0] for x in counts[1:]])] == [1, 1] and counts[-1][1] == sym['ADDS']
    print('good' if good else 'BAD')

if __name__ == '__main__':
    main()
