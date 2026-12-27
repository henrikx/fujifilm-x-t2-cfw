#!/usr/bin/env python3
"""The recorded pictures of the whole firmware (work/emu-out, a big jump and brightening at once) through the follower in Unicorn:
stock, the movement prediction, and that with the references at the picture's brightness. From the project root, like brightness.py."""
import json, os, pickle, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', '..', 'emulator'), os.path.join(HERE, '..', 'sim')]
import chase, exposure_match, session, variants
from unicorn import UC_HOOK_CODE
from follow import FRAME

class Recorded(chase.Chase):
    """The follower's task fed with recorded messages and levels; the parts of session.Camera that a prototype uses."""
    def __init__(s, prototype):
        super().__init__(picture='3:2')
        s.prototype, s.shift = prototype, None
        s.uc.hook_add(UC_HOOK_CODE, lambda *_: s.shift is not None and s.uc.mem_write(session.SHIFT, struct.pack('<ii', *s.shift)),
                      begin=session.SEARCH_START, end=session.SEARCH_START)

    def picture_from(s, e):
        p = bytearray(e['message'])
        for k, (off, w) in enumerate(((0x24, 320), (0x28, 160))):
            struct.pack_into('<I', p, off, chase.IMAGES + chase.IMAGE_LEN * (k + 1))
            s.uc.mem_write(chase.IMAGES + chase.IMAGE_LEN * (k + 1), e['level'][w])
        struct.pack_into('<II', p, 4, chase.WORK, chase.WORK_LEN)
        struct.pack_into('<I', p, 0x50, chase.CALLBACK)
        post = lambda: s._post(FRAME, bytes(p))
        if s.prototype:
            s.prototype.new_frame(s, e['level'][160])
            if p[0]:
                s.prototype.started(s, True)
        s.prototype.search(s, post) if s.prototype and not p[0] else post()
        r = s.rect()
        return (r[0] + r[2] + 1) // 2, s.read(chase.STATE + 0x20, 'i'), s.read(chase.LOST_COUNT, 'i')

def small(image):
    a = np.frombuffer(image, np.uint8).reshape(120, 320)
    return np.stack([a[:, 0::4], a[:, 1::4]], 2).reshape(120, 160)[variants.Movement.ROWS].astype(np.float32)

if __name__ == '__main__':
    for name, folder in (('fern120', 'fern-f35-v120'), ('flow240', 'flowers-f35-v240')):
        with open(f'work/emu-py/frames/{folder}/true.json') as f:
            true = json.load(f)
        with open(f'work/emu-out/{name}-stock.pkl', 'rb') as f:
            log = [e for e in pickle.load(f) if 'level' in e][:-1]      # the last picture is black: released
        for version, make in (('stock', lambda: None), ('movement', variants.Movement), *exposure_match.VERSIONS.items()):
            proto = make()
            if proto:
                proto.shrink = small
            c = Recorded(proto)
            out = [(*c.picture_from(e), e['k']) for e in log]
            print(name, version, 'x (true) score/1000', *(f'{x} ({true[k][0]:.0f}) {"lost" if lost else sc // 1000}' for x, sc, lost, k in out[1:]))
