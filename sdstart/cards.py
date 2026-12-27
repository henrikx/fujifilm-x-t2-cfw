#!/usr/bin/env python3
"""The files for the memory cards around the starter (docs/sd-start.md). sdstart/build.sh runs it: first `header`, for the compiler, then `cards`.
Everything goes to work/sdstart/: it holds bytes of Fujifilm's firmware."""
import hashlib, os, struct, sys, zlib
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'card')]
import make as card
OUT = os.path.join(ROOT, 'work', 'sdstart')
BUILD = os.path.join(OUT, 'build')
USED = 0xba0                                    # of block 0; behind it everything is empty up to the loader at 0x20000
STUB, REDIRECT, STOCK, NEW = 0x30000, 0x38, 0xe3a0e000, 0xe1a0e000      # the starter, in the 64 KB behind the loader; `mov lr, #0` in block 0, before its `bx lr`, becomes `mov lr, r0`
RAN, ROM_SUM = 0x5ee17e57, 0x9aa8eacf             # program.c, first_look. CRC-32 of the 32 KB at 0xfff00000 of the ROM that we know, boot-rom/bootrom.py
# That word is also on core 1's way through block 0 (0x20, 0x34, wfi at 0x4c, 0x38), with r0 = 1: with the bit cleared it would go to address 1. The known ROM never sends it there.
COPY = {0x1c0: 0xe59f0044, 0x1c4: 0xe3a01000, 0x1c8: 0xe3a02801, 0x1cc: 0xe8b007f8, 0x1d0: 0xe8a107f8, 0x1d4: 0xe2522020, 0x1d8: 0x1afffffb, 0x1dc: 0xe12fff1e, 0x20c: 0xf0020000,
        0x30: 0xea000000, 0x3c: 0xe12fff1e}     # why r0 is then 0xf0030000: the loop that copies 0x10000 bytes from 0xf0020000, and nothing behind it but the way out
PROGRAMS = {'backup': '1-backup', 'check': '3-check', 'install': '4-install', 'remove': '7-remove'}
MAIN, SECOND = (0xb51000, 'seg_230000.bin'), (0x13d4000, 'seg_440000.bin')
LOCKED = {0xce3da4: (0xe92d48f0, 'nothing'), 0xce3f28: (0xe92d4818, 'nothing'), 0xce3d40: (0xe92d4878, 'nothing'), 0xce457c: (0xe92d4818, 'nothing'),   # as all/files.py
          0xc5a63c: (0xe92d4ff0, 'refused'), 0xc5aedc: (0xe92d48f0, 'refused'),                 # the only two functions with write or erase commands
          0xc5b6d0: (0xe92d4818, 'refused'), 0xc5b74c: (0xe92d4818, 'refused')}                 # the only two that send an erase command
CODE_LOADED, NEXT_EVENT, TICK = (0xcf7514, 0xe1a09000, 'code_loaded'), (0x14da7ac, 0xe92d4ff0, 'on_ui'), (0xc82d44, 0xe92d4ff0, 'on_tick')
WRITTEN = (0x1564414, 0xe92d4800, 'on_written')                 # `backup` only

def read(*path):
    with open(os.path.join(*path), 'rb') as f:
        return f.read()

def symbols(name):
    return {n: int(a, 16) for a, _, n in map(str.split, read(BUILD, name + '.sym').decode().splitlines())}

def jump(at, to):
    if not -0x2000000 <= to - at - 8 < 0x2000000 or (to | at) & 3:
        raise SystemExit(f'no jump from {at:#x} to {to:#x}')
    return 0xea << 24 | (to - at - 8) // 4 & 0xffffff

def header():
    flash, stub = card.flash(), read(BUILD, 'stub.bin')
    word = lambda at: struct.unpack_from('<I', flash, at)[0]
    if any(b != 0xff for b in flash[USED:0x20000] + flash[STUB:0x40000]) or word(REDIRECT) != STOCK or any(word(at) != w for at, w in COPY.items()):
        raise SystemExit('flash is not as expected')
    if bin(STOCK ^ NEW).count('1') != 1 or NEW & ~STOCK or STUB != 0x20000 + 0x10000:
        raise SystemExit('the redirect is wrong, or not one bit')
    if struct.unpack_from('<I', stub)[0] != jump(STUB, STUB + 0x48) or bin((0x48 - 8) // 4).count('1') != 1:
        raise SystemExit('the first instruction of the starter must have a distance of one bit')
    lines = ['/* From cards.py. Bytes of Fujifilm\'s firmware: not to be passed on. */', '#include <stdint.h>']
    for name, data in ('BLOCK0', flash[:USED]), ('STARTER', stub):
        words = struct.unpack(f'<{len(data) // 4}I', data)
        lines += [f'static const uint32_t {name}[{len(words)}] = {{'] + ['    ' + ' '.join(f'{w:#010x},' for w in words[i:i + 8]) for i in range(0, len(words), 8)] + ['};']
    at = symbols('stub'); lines += [f'#define {n} {v:#x}u' for n, v in (('CRC_AT', at['crc'] - at['entry']), ('CARD_FILE_AT', at['card_file'] - at['entry']), ('ROM_SUM', ROM_SUM), ('RAN', RAN))]
    with open(os.path.join(BUILD, 'wanted.h'), 'w') as f:
        f.write('\n'.join(lines) + '\n')

def program(name):
    boot, _ = card.build()
    out, code, sym = bytearray(boot), read(BUILD, name + '.bin'), symbols(name)
    main, second = (read(ROOT, 'work', file) for _, file in (MAIN, SECOND))
    if card.total(main[:card.MAIN_LEN]) != card.symbols()['MAIN_SUM']:
        raise SystemExit('the main part is not 4.41')
    changes = [{}, {}]
    for k, part in enumerate(({at: v for at, v in LOCKED.items()} | {CODE_LOADED[0]: CODE_LOADED[1:], TICK[0]: TICK[1:]}, {NEXT_EVENT[0]: NEXT_EVENT[1:]} | ({WRITTEN[0]: WRITTEN[1:]} if name == 'backup' else {}))):
        base, data = (MAIN[0], main) if k == 0 else (SECOND[0], second)
        for at, (old, to) in sorted(part.items()):
            if struct.unpack_from('<I', data, at - base)[0] != old:
                raise SystemExit(f'unexpected instruction at {at:#x}')
            changes[k][at] = old, jump(at, sym[to])
    n = len(changes[0]), len(changes[0]) + len(changes[1])
    table = struct.pack('<3I', *n, n[1]) + b''.join(struct.pack('<3I', at, *w) for c in changes for at, w in c.items())
    if len(table) > sym['TABLE_END'] - sym['TABLE']: raise SystemExit('table too long')
    for at, data in (sym['CODE'], code), (sym['TABLE'], table):
        if any(out[at:at + len(data)]) and at == sym['CODE']: raise SystemExit('no room')
        out[at:at + len(data)] = data
    out[card.CALL:card.CALL + 4] = struct.pack('<I', jump(card.CALL, sym['before_main' if name == 'check' else 'early']) + (1 << 24))
    if name in ('check', 'install'):                            # the last look before the loader: `mov lr, #0x104; mov pc, #0x180` at the end of `start` in card/starter.S
        way = struct.pack('<2I', 0xe3a0ef41, 0xe3a0fd06); at = out.find(way, card.CODE)
        if at < 0 or at % 4 or out.count(way) != 2: raise SystemExit('the end of `start` is not as expected')       # the other one is our own
        out[at:at + 4] = struct.pack('<I', jump(at, sym['before_loader']))
    out[-4:] = struct.pack('<I', card.total(out[:-4]))
    return bytes(out)

def yes(boot):
    """FFAUTO.BIN: this ffboot.bin may be started without the buttons. FujiMod's form: mark, version, length, CRC-32."""
    return struct.pack('<4s3I', b'FMAS', 1, len(boot), zlib.crc32(boot))

def save(folder, files):
    """The files and SHA256SUMS. Nothing else may be in the folder: it is copied to a card as it is."""
    folder = os.path.join(OUT, folder)
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder): os.remove(os.path.join(folder, old))
    for name, data in files.items():
        with open(os.path.join(folder, name), 'wb') as f: f.write(data)
    sums = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name, data in files.items())
    with open(os.path.join(folder, 'SHA256SUMS'), 'w') as f: f.write(sums)
    print(folder[len(OUT) + 1:], *(f'{name} {len(data)}' for name, data in files.items()))

def cards():
    ffsys = card.build()[1]
    for name, folder in PROGRAMS.items():
        save(folder, {'ffboot.bin': program(name), 'ffsys.bin': ffsys, f'{name.upper()}.TXT': b'This card: ' + name.encode() + b'\r\n'}
             | ({'FFAUTO.BIN': yes(program(name))} if name == 'check' else {}))          # for the dry run
    ours = read(ROOT, 'work', os.environ.get('BUILD', 'all-long'), 'ffboot.bin')
    save('6-daily', {'ffboot.bin': ours, 'ffsys.bin': ffsys, 'FFAUTO.BIN': yes(ours)})

if __name__ == '__main__':
    {'header': header, 'cards': cards}[sys.argv[1]]()
