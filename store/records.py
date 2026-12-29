#!/usr/bin/env python3
"""The records in the settings part of the X-T2's flash (4.41): where they are, their check values, reading and sealing them. No emulator needed.
docs/stored-data.md has the table of the whole flash."""
import struct

BLOCK = 0x10000
# name: (first block of each of the two halves, bytes of a record, records in a half, offset of the running number)
STORES = {'errors': ((0x3d6, 0x3d8), 0x1000, 16, 0), 'counters': ((0x3da, 0x3dc), 0x60, 0xfe, 0), 'settings': ((0x3de, 0x3e0), 0x1000, 16, 0),
          'custom': ((0x3e2, 0x3e4), 0x1000, 16, 0), 'gps': ((0x3ee, 0x3f0), 0x600, 10, 0)}
PARITY, SUM = 0xf7c, 0xffc              # only the records of settings and custom: a parity bit for each word, and all words added without carry
MAIN = 0x104 - 0x10                     # offset o of the settings (as in docs/menu.md) is at MAIN + o of a settings record
OURS = {'afmode': range(0x6e0, 0x6e9), 'menu': range(0xd00, 0xd01), 'menu, list only': range(0xd01, 0xd02), 'menu, AF-S': range(0xd02, 0xd03), 'menu, page': range(0xd03, 0xd04)}

def seal(record):
    """The record with its check values as the firmware makes them (0xce8b60)."""
    words = struct.unpack_from(f'<{PARITY // 4}I', record)
    bits, total = bytearray(SUM - PARITY), 0
    for i, w in enumerate(words):
        bits[i // 8] |= (w.bit_count() & 1) << i % 8
        total ^= w
    return bytes(record[:PARITY]) + bytes(bits) + struct.pack('<I', total)

def good(record):
    return seal(record) == bytes(record)

def newest(flash, name):
    """(address, record, running number) of the newest record in one of the stores, or None. flash: {number of a 4 KB piece: bytes}, 0xff where missing."""
    halves, size, count, at = STORES[name]
    found = []
    for half in halves:
        for i in range(count):
            address = half * BLOCK + i * size
            record = read(flash, address, size)
            number = struct.unpack_from('<H', record, at)[0]
            if number != 0xffff: found.append((address, record, number))
    if not found: return None
    top = max(n for *_, n in found)
    return max(found, key=lambda x: (x[2] + 0x8000 if top - x[2] > 0x4000 else x[2]))      # the number goes from 0x7fff to 0

def read(flash, address, size):
    out = bytearray()
    while size:
        k, o = divmod(address, 0x1000); n = min(size, 0x1000 - o)
        out += bytes(flash.get(k, b'\xff' * 0x1000)[o:o + n]); address += n; size -= n
    return bytes(out)

def write(flash, address, data):
    """Changes bytes of the image, without the rules of a flash chip."""
    for i, b in enumerate(data):
        k, o = divmod(address + i, 0x1000)
        piece = bytearray(flash.get(k, b'\xff' * 0x1000)); piece[o] = b; flash[k] = bytes(piece)

def settings(record):
    """The 0xe74 bytes of the settings, first byte is offset 0x10."""
    return record[0x104:0x104 + 0xe74]

def differences(a, b):
    """Offsets of the settings where two records differ, as ranges."""
    out = []
    for o, (x, y) in enumerate(zip(settings(a), settings(b)), 0x10):
        if x != y:
            if out and out[-1][1] == o: out[-1][1] = o + 1
            else: out.append([o, o + 1])
    return [(hex(p), a[MAIN + p:MAIN + q].hex(), b[MAIN + p:MAIN + q].hex()) for p, q in out]
