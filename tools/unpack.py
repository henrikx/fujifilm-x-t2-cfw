#!/usr/bin/env python3
"""The parts of the user's own copy of the 4.41 update that the simulator and the tests read, into work/ (never committed): work/venv/bin/python tools/unpack.py"""
import os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'card'))
import make

rom = make.flash()                                      # checks the sum of the file
os.makedirs(os.path.join(ROOT, 'work'), exist_ok=True)
with open(make.UPDATE, 'rb') as f:
    whole = f.read().translate(bytes(range(255, -1, -1)))
for name, data in [('full_inv.bin', whole)] + [(f'seg_{at:06x}.bin', make.unpack(rom, at)) for at in (0x230000, 0x440000)] \
        + [(f'seg_{at:06x}.bin', rom[at:at + n]) for at, n in ((0x60000, 113382), (0x820000, 8007636))]:        # these two are not packed
    with open(os.path.join(ROOT, 'work', name), 'wb') as f:
        f.write(data)
    print(name, len(data))
