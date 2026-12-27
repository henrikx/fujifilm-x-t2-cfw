#!/usr/bin/env python3
"""ffboot.bin and ffsys.bin for the start from the memory card, from the official update file and work/card/starter.bin; in first/ the ones that only stop (docs/card-test.md)."""
import hashlib, os, struct

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LONG = os.environ.get('LONG_FILE', '0') not in ('', '0')
OUT = os.path.join(ROOT, 'work', 'card-long' if LONG else 'card')
UPDATE = os.path.join(ROOT, 'firmware', '4.41', 'FWUP0010.DAT')
UPDATE_SHA = 'dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25'
FFSYS_SHA = 'b1e52216d083b43b430b2abcb880ebf72ca055c0ff9623d23bc03bddcb539351'      # also stated by xt2-fx-secondary-menu (build.py) and openfugaku-tools (recipes) for the X-T2 4.41
HEADER = 0x25c                          # of the update file; behind it the flash contents, every byte inverted
MEMORY, MEMORY_LEN = 0x210, 0x800       # flash: memory settings, which block 0 uses at every normal start
LOADER, LOADER_LEN = 0x20000, 0x10000   # flash: the loader; block 0 copies this much to address 0 at every normal start
MAIN, MAIN_AT, MAIN_LEN = 0x230000, 0xb51000, 0x45f35c      # flash, address, unpacked size
CODE, CODE_END = 0x24000, 0x24200       # starter.S
SIZE = 0x40000 if LONG else 0x31000     # 0x31000: the length of every file that has started the X-T2 this was tried on; a longer one was never tried by us (docs/room.md).
                                        # 0x40000 is the most without a change of the loader: it loads the kernel there
VECTOR, FIRST, CALL = 0x20, 0xf0, 0x69c # the places changed in the loader: 7 words, 4 of them unused before

def sha(b):
    return hashlib.sha256(b).hexdigest()

def flash():
    data = open(UPDATE, 'rb').read()
    if sha(data) != UPDATE_SHA:
        raise SystemExit('not the official 4.41 update file for the X-T2')
    return data[HEADER:].translate(bytes(range(255, -1, -1)))

def unpack(data, at):
    """A packed part: 20 bytes header, then runs of bytes (token below 128) or copies from what is already out."""
    size, packed = struct.unpack_from('<2I', data, at)
    out, pos, end = bytearray(), at + 20, at + packed
    while pos < end:
        token = data[pos]; pos += 1
        if token < 128:
            out += data[pos:pos + token]; pos += token
        else:
            back, n = (token & 127) << 4 | data[pos] >> 4, data[pos] & 15; pos += 1
            for _ in range(n):
                out.append(out[-back])
    if len(out) != size:
        raise SystemExit('unpacking failed')
    return bytes(out)

def total(data):
    """The sum of starter.S."""
    h = 0
    for (w,) in struct.iter_unpack('<I', data):
        h = (h * 31 + w) & 0xffffffff
    return h

def symbols():
    return {name: int(value, 16) for value, _, name in (line.split() for line in open(os.path.join(OUT, 'starter.sym')))}

def build():
    rom, sym = flash(), symbols()
    first, code = (open(os.path.join(OUT, n), 'rb').read() for n in ('first.bin', 'starter.bin'))
    ffsys = rom[MEMORY:MEMORY + MEMORY_LEN]
    if sha(ffsys) != FFSYS_SHA:
        raise SystemExit('the memory settings are not the ones the reference projects use')
    main = unpack(rom, MAIN)
    if len(main) != MAIN_LEN or total(main) != sym['MAIN_SUM']:
        raise SystemExit(f"MAIN_SUM in starter.S must be {total(main):#x}")
    if main[sym['HOOK'] - MAIN_AT:][:4] != struct.pack('<I', 0xe8bd8830):               # pop {r4, r5, fp, pc}
        raise SystemExit('the hook is not where it should be')
    image = bytearray(rom[LOADER:LOADER + LOADER_LEN]) + bytes(SIZE - LOADER_LEN)
    word = lambda w: struct.pack('<I', w)
    for at, old, new in ((VECTOR, word(0x100), word(FIRST)),
                         (FIRST, bytes(16) + word(0xeb00001e), first),                                          # nothing, bl 0x180
                         (CALL, word(0xe1a06000), word(0xeb000000 | (sym['loaded'] - CALL - 8) >> 2))):         # mov r6, r0 -> bl loaded
        if image[at:at + len(new)] != old:
            raise SystemExit(f'the loader is different at {at:#x}')
        image[at:at + len(new)] = new
    if CODE + len(code) != CODE_END or sym['IMAGE_SUM'] != SIZE - 4:
        raise SystemExit('starter.S is not built for this file')
    image[CODE:CODE_END] = code
    image[-4:] = struct.pack('<I', total(image[:-4]))
    return bytes(image), ffsys

def stop_image():
    """The file for the first test: it only stops both cores. As long as ffboot.bin, with the same vector table and a sum at the end, but without the loader.
    The vectors lead to the three instructions of `stop` in starter.S; every other word is a jump to itself."""
    sym, code = symbols(), open(os.path.join(OUT, 'starter.bin'), 'rb').read()
    image = bytearray(struct.pack('<I', 0xeafffffe) * (SIZE // 4))
    image[:0x20] = flash()[LOADER:LOADER + 0x20]                    # ldr pc, [pc, #24], eight times
    image[0x20:0x40] = struct.pack('<I', FIRST) * 8
    stop = code[sym['stop'] - CODE:][:12]
    if stop != struct.pack('<3I', 0xf10c01c0, 0xe320f003, 0xeafffffd):          # cpsid aif; wfi; b back to the wfi
        raise SystemExit('`stop` in starter.S has changed')
    image[FIRST:FIRST + 12] = stop
    image[-4:] = struct.pack('<I', total(image[:-4]))
    return bytes(image)

def save(folder, boot, ffsys):
    os.makedirs(folder, exist_ok=True)
    lines = []
    for name, data in ('ffboot.bin', boot), ('ffsys.bin', ffsys):
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)
        lines.append(f'{sha(data)}  {name}\n'); print(os.path.relpath(folder, ROOT), len(data), lines[-1], end='')
    with open(os.path.join(folder, 'SHA256SUMS'), 'w') as f:
        f.writelines(lines)

if __name__ == '__main__':
    boot, ffsys = build()
    save(OUT, boot, ffsys)
    save(os.path.join(OUT, 'first'), stop_image(), ffsys)
