#!/usr/bin/env python3
"""Which task and core pick, copy and use the lists of bad pixels in the whole emulated camera, and how often.   emulator/python.sh pixels/callers.py [ms in movie mode]"""
import collections, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(ROOT, 'emulator'))
from camera import Camera, CONFIGURATION
DIAL, MOVIE = 0x37c0, 7
POINTS = {0x15a94c0: 'list of one half picked', 0x1717d74: 'switched off', 0xc46ad4: 'copied to the unit', 0x17184c4: 'copied again', 0x1677204: 'unit in memory, photo or 4K film', 0x15b26d0: 'unit in memory'}
c = Camera('M'); seen = collections.Counter()

def task(core):
    """by its stack: ThreadX keeps THRD, runs, sp, stack start, stack end, size, ... and the number and name at +0xcc and +0xd0 (room/tasks.py)"""
    sp = c.reg(core, 'sp')
    for at in blocks:
        start, end = struct.unpack('<2I', c.read(at + 12, 8))
        if start <= sp <= end: return f"{c.word(at + 0xcc):#x} {c.read(at + 0xd0, 12).split(bytes(1))[0].decode('latin1')}, priority {c.word(at + 0x2c)}, not on cores {c.word(at + 0x98):#x}"
    return f'no task, sp {sp:#x}'

def note(core, name): seen[name, core, task(core), hex(c.reg(core, 'lr'))] += 1
def run(what, ms):
    c.run(ms, {at: (lambda core, name=name: note(core, name)) for at, name in POINTS.items()})
    print(f'== {what}, sensor mode {c.word(0x1d6fa6c, "B"):#x}'); [print('  ', n, *k) for k, n in sorted(seen.items())]; seen.clear()

c.run(6000); memory = c.read(0, 0x3000000)
blocks = [i for i in range(0, len(memory) - 0x150, 4) if memory[i:i + 4] == b'DRHT']; del memory
print(len(blocks), 'tasks')
run('start', 10500); run('photo mode', 1000)
low, high = sorted(struct.unpack('<HH', c.read(c.word(CONFIGURATION) + DIAL + 4 * MOVIE, 4))); c.b.xpp_adc_input('adc', 1, (low + high) // 2)
run('movie', int(sys.argv[1]) if len(sys.argv) > 1 else 3000); c.half_press(True); run('half press in movie', 1200); c.half_press(False); run('after', 1000)
c.b.close()
