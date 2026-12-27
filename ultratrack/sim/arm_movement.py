#!/usr/bin/env python3
"""Movement prediction as ARM code (arm/, built by arm/build.sh) in the unpacked 4.41 image, in memory only.

  patches()   {address: bytes} for chase.Chase(patches=...), after checking that the image is what the patch expects
  Camera      session.Camera with the patch; .added: instructions of the added code per live frame
  arm_movement.py FILE    the same patch for emulator/run.sh --patch FILE (guest memory of one emulator run)

No file for a camera is made here.
"""
import hashlib, os, struct, sys
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chase, session, tracker

BUILT, SOURCE = os.path.join(tracker.W, 'arm'), os.path.join(tracker.W, '..', 'arm')
IMAGE_SHA256 = '303af230324e4ffe536d590b78d0ab4f94d8f8799079e9b96e13b434d7165222'      # rec segment of 4.41
SEARCH, SEARCH_OLD = 0x189d91c, 0xe5d58000      # ldrb r8, [r5]
START, START_OLD = 0x1893c84, 0xebfffb35        # bl 0x1892960
RAM = (0x13d4000, 0x24b7000)                    # rec segment and its variables
PLACES = ('CODE', 'CODE_END'), ('STATE', 'STATE_END')

def symbols():
    with open(os.path.join(BUILT, 'movement.sym')) as f:
        return {name: int(a, 16) for a, _, name in map(str.split, f)}

def jump(at, to, link=False):
    """to: odd for Thumb code, which only a call can reach."""
    if to & 1:
        if not link:
            raise ValueError(f'a jump without return into Thumb code at {to:#x}')
        return struct.pack('<I', 0xfa << 24 | (to - at - 8 & 2) << 23 | (to - at - 8) // 4 & 0xffffff)
    return struct.pack('<I', (0xeb if link else 0xea) << 24 | (to - at - 8) // 4 & 0xffffff)

def image():
    """The unpacked rec segment, (load address, bytes)."""
    name, base = next(x for x in tracker.SEGS if x[1] == RAM[0])
    with open(os.path.join(tracker.W, name), 'rb') as f:
        return base, f.read()

def check_build():
    """movement.bin and .sym are what arm/build.sh made from the sources as they are now."""
    def digest(path):
        with open(path, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    try:
        with open(os.path.join(BUILT, 'movement.sha256')) as f:
            made = {name: h for h, name in map(str.split, f)}
        now = {name: digest(os.path.join(BUILT, name)) for name in ('movement.bin', 'movement.sym')}
        now |= {name: digest(os.path.join(SOURCE, name)) for name in os.listdir(SOURCE)}
    except OSError as e:
        raise ValueError(f'the ARM code is not built, run arm/build.sh: {e}')
    if made != now:
        raise ValueError(f'the built ARM code does not belong to the sources, run arm/build.sh: {sorted(k for k in made | now if made.get(k) != now.get(k))}')

def patches():
    check_build()
    sym, (base, d) = symbols(), image()
    if hashlib.sha256(d).hexdigest() != IMAGE_SHA256:       # so every address used here means what it did when it was read
        raise ValueError('the image is not firmware 4.41')
    with open(os.path.join(BUILT, 'movement.bin'), 'rb') as f:
        code = f.read()
    for first, end in PLACES:
        if any(d[sym[first] - base:sym[end] - base]):
            raise ValueError(f'{first} is not empty in the image')
    for at, old in ((SEARCH, SEARCH_OLD), (START, START_OLD)):
        if struct.unpack_from('<I', d, at - base)[0] != old:
            raise ValueError(f'unexpected instruction at {at:#x}')
    return {sym['CODE']: code, SEARCH: jump(SEARCH, sym['hook_search']), START: jump(START, sym['hook_start'], True)}

def emulator_patch(at_ms=300):
    """The patch in the emulator's own format: byte replacements in guest memory at one moment of a run. The firmware loads the
    segment between 100 and 150 ms after the start, which undoes earlier patches, and has not run any of it at 300 ms."""
    base, d = image()
    return ''.join(f'[[patch]]\naddress = {a:#x}\noriginal_hex = "{d[a - base:a - base + len(b)].hex()}"\npatched_hex = "{b.hex()}"\n'
                   f'at_ms = {at_ms}\nreason = "movement prediction"\n\n' for a, b in patches().items())

class Camera(session.Camera):
    def __init__(s, *a, measure=False, **kw):
        s.added, s.lowest = [], 1 << 32
        super().__init__(*a, patches=patches(), **kw)
        s.symbols = symbols()
        if measure:
            s.uc.hook_add(UC_HOOK_CODE, s._added, begin=s.symbols['CODE'], end=s.symbols['CODE_END'] - 1)

    def _added(s, uc, addr, size, _):
        s.added[-1] += 1
        s.lowest = min(s.lowest, uc.reg_read(A.UC_ARM_REG_SP))

    def live_frame(s, frame):
        s.added.append(0)
        return super().live_frame(frame)

    @property
    def total(s):
        """Movement since the last match in 160x120 pixels, as the ARM code has it."""
        return s.read(s.symbols['STATE'] + 4, 'i'), s.read(s.symbols['STATE'] + 8, 'i')

    @property
    def skipped(s):
        """Did the last frame not fit the one before it?"""
        return s.read(s.symbols['STATE'] + 12, 'I') != 0

if __name__ == '__main__':
    with open(sys.argv[1], 'w') as f:
        f.write(emulator_patch(int(sys.argv[2]) if len(sys.argv) > 2 else 300))
