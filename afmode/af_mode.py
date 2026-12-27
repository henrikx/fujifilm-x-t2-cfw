#!/usr/bin/env python3
"""AF-S and AF-C each remember their own AF mode: byte patches for X-T2 4.41 (emulator only). See docs/af-mode-memory.md.

patches() gives [(address, bytes)]: the code of afmode/build.sh, in place of code it makes needless, and 18 words of the firmware's two tables, one that reads a setting and
one that writes it.
"""
import os, struct

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BUILD = os.path.join(ROOT, 'work', 'afmode')
CODE = 0xbce864
GET_TABLE, SET_TABLE = 0xbeb9c4, 0xbbd764       # address of the code for setting 1, 2, ...
RECORD, RECORD_LEN = 0x119287c, 0x1724          # settings as stored, two banks
NEW = 0x6e0                                     # nine bytes for C, in the order of OLD
OLD = {0x232: 0x131, 0x233: 0x61b, 0x234: 0x61c,        # AF mode, and for the camera held upright (90 and 270 degrees)
       0x23e: 0x133, 0x23f: 0x693, 0x240: 0x694,        # ALL
       0x235: 0x134, 0x236: 0x695, 0x237: 0x696}        # the AF mode within ALL

def symbols():
    with open(os.path.join(BUILD, 'af_mode.sym')) as f:
        return {name: int(address, 16) for address, _, name in (line.split() for line in f)}

def patches():
    with open(os.path.join(BUILD, 'af_mode.bin'), 'rb') as f:
        out, sym = [(CODE, f.read())], symbols()
    for k, setting in enumerate(OLD):
        for table, name in ((GET_TABLE, f'get_{k}'), (SET_TABLE, f'set_{k}')):
            out.append((table + 4 * (setting - 1), struct.pack('<I', sym[name])))
    return out
