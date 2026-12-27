#!/usr/bin/env python3
"""Which list of bad pixels the original firmware picks for each sensor mode, asked of its own code in Unicorn.

  work/venv/bin/python -I pixels/lists.py      needs work/emu-out/square/memory.bin (ultratrack/emulator/square.py), 64 MB of the emulated camera

Made-up lists are put in the emulated copy of the adjustments (which is empty there), one x per list, so that the result shows the list. Nothing
is written anywhere. bad-pixels-in-video.md has the result."""
import os, struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import *
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
COPY, USER, STOP, STACK = 0x2c68000, 0xc0000, 0x3f00000, 0x3ff0000
PICK, STREAM = 0x170c5d4, 0x15a91c4                 # list for the stream: (mode, out); list for frames in memory: (0, class, 0, 0, &address, &count)
MODES, NAMES, NAME_OF = 0x199f940, 0x19a06c4, 0x19a05ec

class Firmware:
    def __init__(s):
        with open(os.path.join(ROOT, 'work', 'emu-out', 'square', 'memory.bin'), 'rb') as f:
            f.read(8); s.ram = f.read()
        s.u = Uc(UC_ARCH_ARM, UC_MODE_ARM); s.u.mem_map(0, 0x4000000); s.u.mem_write(0, s.ram)
    def put(s, at, fmt, *v): s.u.mem_write(COPY + at, struct.pack('<' + fmt, *v))
    def get(s, at, fmt): return struct.unpack('<' + fmt, s.u.mem_read(at, struct.calcsize('<' + fmt)))
    def call(s, f, *args):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): s.u.reg_write(r, v)
        if len(args) > 4: s.u.mem_write(STACK, struct.pack(f'<{len(args) - 4}I', *args[4:]))
        s.u.reg_write(UC_ARM_REG_SP, STACK); s.u.reg_write(UC_ARM_REG_LR, STOP); s.u.emu_start(f, STOP, count=2_000_000)
        assert s.u.reg_read(UC_ARM_REG_PC) == STOP
        return s.u.reg_read(UC_ARM_REG_R0)

def table():
    """{mode: (name, class, [(address in the adjustments, count, dx, dy) or None for both halves], list for frames in memory)}"""
    s = Firmware(); out = {}
    for at in range(0x2440, 0x2450, 2): s.put(at, 'H', 7)       # counts of the lists, the same everywhere
    for at in range(0x2580, 0x25a4, 2): s.put(at, 'H', 7)
    for at in range(0x25ca, 0x25dc, 2): s.put(at, 'H', 5)
    s.put(0x2315, 'I', 5)
    s.put(USER, 'HBHH', 2, 0, 0x64, 1); s.put(USER + 0x1240, 'HBHH', 2, 0, 0x64, 1)
    for at in [*range(0x4a000, 0x92000, 0x4000), *range(0x9c000, 0xbc000, 0x4000)]:
        for i in range(7): s.put(at + 4 * i, 'HH', 2000 + i, 400 + i)
    for mode in range(0x45):
        r = s.ram; name = r[NAMES + 9 * r[NAME_OF + mode]:][:9].split(b'\0')[0].decode(); kind = r[MODES + 12 * mode + 1]
        s.u.mem_write(0x3e00000, bytes(0x60)); s.call(PICK, mode, 0x3e00000); halves = []
        for h in (0, 1):
            at, n, dx, dy = s.get(0x3e00020 + 12 * h, 'IHhh')
            halves.append((at, n, dx, dy) if n else None)
        s.u.mem_write(0x3e00100, bytes(8)); ok = s.call(STREAM, 0, kind, 0, 0, 0x3e00100, 0x3e00104) if kind != 0x12 else 0
        out[mode] = name, kind, halves, s.get(0x3e00100, 'II') if ok else None
    return out

if __name__ == '__main__':
    last = None
    for mode, (name, kind, halves, memory) in table().items():
        show = lambda x: '-' if not x else f'{x[0] - COPY:#x} dx {x[2]} dy {x[3]} n {x[1]}' if COPY <= x[0] < COPY + 0x200000 else f'cut copy {x[0]:#x} dx {x[2]} dy {x[3]} n {x[1]}'
        line = f'{name:5} class {kind:#4x}  first {show(halves[0]):34} second {show(halves[1]):34} in memory {hex(memory[0] - COPY) if memory else "-"}'
        print(f'{mode:#4x} {line}' if line != last else f'{mode:#4x} same'); last = line
