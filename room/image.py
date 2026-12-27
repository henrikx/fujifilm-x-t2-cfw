#!/usr/bin/env python3
"""ffboot.bin of card/ with room/test.S in its unused part: work/room/ffboot-test.bin. room/build.sh runs this."""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'card'))
import make
BUILT = os.path.join(ROOT, 'work', 'room')

def symbols():
    with open(os.path.join(BUILT, 'test.sym')) as f:
        return {name: int(a, 16) for a, _, name in map(str.split, f)}

def image(boot, code, sym):
    """boot as card/make.py makes it; the call at make.CALL goes to our code, which calls the starter's `loaded` itself."""
    out = bytearray(boot)
    at = sym['CODE']
    if any(boot[at:sym['CODE_END']]):
        raise ValueError('the place for the code is not empty in ffboot.bin')
    if at + len(code) > sym['CODE_END']:
        raise ValueError('too long')
    out[at:at + len(code)] = code
    out[make.CALL:make.CALL + 4] = struct.pack('<I', 0xeb000000 | (sym['early'] - make.CALL - 8) >> 2)
    out[-4:] = struct.pack('<I', make.total(out[:-4]))
    return bytes(out)

if __name__ == '__main__':
    with open(os.path.join(make.OUT, 'ffboot.bin'), 'rb') as f, open(os.path.join(BUILT, 'test.bin'), 'rb') as g:
        out = image(f.read(), g.read(), symbols())
    with open(os.path.join(BUILT, 'ffboot-test.bin'), 'wb') as f:
        f.write(out)
    print('ffboot-test.bin', len(out), 'bytes')
