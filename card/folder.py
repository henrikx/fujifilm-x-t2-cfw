#!/usr/bin/env python3
"""The three files that a start without buttons needs, as one set.   card/folder.py check FOLDER   |   card/folder.py make BUILD FOLDER
FFAUTO.BIN (its form is FujiMod's) has the length and the CRC-32 of its own ffboot.bin. With another version's, the starter in flash refuses ours and Fujifilm's firmware starts.
Run `check` on the folder before it is copied to a card, and on the card afterwards.
Licence: GNU GPL, version 2 only, as sdstart/ (sdstart/LICENSE.md)."""
import os, struct, sys, zlib

def yes(boot):
    return struct.pack('<4s3I', b'FMAS', 1, len(boot), zlib.crc32(boot))

def read(folder, name):
    with open(os.path.join(folder, name), 'rb') as f:
        return f.read()

def check(folder):
    return read(folder, 'FFAUTO.BIN') == yes(read(folder, 'ffboot.bin')) and len(read(folder, 'ffsys.bin')) == 2048

def make(build, folder):
    os.makedirs(folder)                                             # never over an older one
    files = {n: read(build, n) for n in ('ffboot.bin', 'ffsys.bin')}
    for name, data in (files | {'FFAUTO.BIN': yes(files['ffboot.bin'])}).items():
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)

if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'make':
        make(*sys.argv[2:])
    elif len(sys.argv) != 3 or sys.argv[1] != 'check':
        sys.exit(__doc__)
    good = check(sys.argv[-1]); print('the files belong together' if good else 'FFAUTO.BIN DOES NOT BELONG TO ffboot.bin: Fujifilm\'s firmware would start')
    sys.exit(not good)
