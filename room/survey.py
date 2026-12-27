#!/usr/bin/env python3
"""Which memory does the whole firmware leave alone, through every mode the emulator can reach (docs/room.md)?

  emulator/python.sh room/survey.py map NAME [flash|card|test|BUILD] [seed]     fills the first MEMORY bytes with a pattern before the first instruction, uses the camera
                                                                     and saves what is left of it: work/emu-out/room-NAME.bits (1 bit per 16 bytes, 1 = untouched)
  emulator/python.sh room/survey.py drive NAME [flash|card|test] [seed]   the same, with a fresh camera for each position of the drive dial (movies, bursts, ...)
  emulator/python.sh room/survey.py movie|wifi NAME [flash|card|test] [seed]     the same for these two, with memory instead of the devices the emulator lacks
  emulator/python.sh room/survey.py watch NAME [flash|card|test]          as map, and records every read, write and fetch in PLACES (room/places.py); very slow
BUILD: a folder in work/ with files for the camera, as all-locked.
Writes by devices (DMA) show in the pattern; reads by them don't show at all. """
import collections, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
WHAT, NAME, HOW, SEED = (sys.argv[1:] + [None] * 4)[:4]
sys.argv = sys.argv[:1]                                 # try_card.py reads it
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'card'), os.path.join(HERE, '..', 'emulator')]
import numpy as np
from camera import CONFIGURATION, KEYS, OUT, S2
import places, try_card

MEMORY, STEP = 0x4000000, 16
DRIVE = 0x37c0                                          # of the key table at 0xfa4d00: type 0x107, channel 1, eight positions
KEYS.setdefault('q', 14332)                            # as in menu/try_together.py
BUTTONS = {'fn1': (0, 14), 'ae-l': (6, 2), 'af-l': (6, 4), 'fn2': (2, 4), 'rear-dial': (2, 2), 'front-dial': (0, 13), 'delete': (13, 6), 'pin-0-11': (0, 11), 'view': (0, 15)}
DRIVE_ORDER = 1, 2, 3, 4, 5, 6, 0
MOVIE = 7                                               # its drive code is 0x2c (docs/port.md)
# Movies and Wi-Fi need devices the emulator has no model of. Their registers become plain memory: at the load or store of the firmware's own
# functions for registers, the address in r0 is changed. So what these devices would do is not tried, only the firmware's code around them.
REGISTER_CODE, UNKNOWN, INSTEAD = (0x5ab54, 0x5ab6c, 0x5ab84, 0x5ab9c, 0x5abb4, 0x5abcc), {0xfffd2, 0xfff94}, 0x38000000

# Bits a device sets when it is ready, for which the firmware waits without end: end of a reset (0x15b61cc), data gone (0x15b69f0), a steady clock (as in the usual SD controllers, assumed).
READY = {0xfffd2000: 1, 0xfffd2098: 1 << 18 | 1 << 2, 0xfff9412c: 2}

def pattern(seed=1):
    return np.random.default_rng(int(seed or 1)).integers(0, 2**32, MEMORY // 4, dtype=np.uint32)

class Survey(try_card.Start):
    """A start with nothing in memory but the pattern and the loader (or an ffboot.bin), and a walk through the modes; flash: the normal start, card: card/, test: room/build.sh."""
    def __init__(s, image, seed=1):
        super().__init__(image)
        s.image, s.fill = image, pattern(seed)
        for a in range(0, MEMORY, 0x400000):
            s.c.write(a, s.fill[a // 4:(a + 0x400000) // 4].tobytes())
        s.c.write(0, image); s.c.write(try_card.PARK, bytes.fromhex('feffffea'))
        s.n = 0

    def now(s):
        return np.concatenate([np.frombuffer(s.c.read(a, 0x400000), np.uint32) for a in range(0, MEMORY, 0x400000)])

    def shot(s, title):
        s.n += 1
        if not s.c.screenshot(f'room-{NAME}-{s.n:02d}-{title}'):
            print('  no picture on the screen')
        watched = s.c.b.memory_watch_state()
        print(f'{s.c.ms / 1000:7.1f} s {title}: watch {len(watched["records"])} {watched["records"][:4]} {watched["violation"]}, failure {s.c.b.failure()[:200]}', flush=True)

    def button(s, pin, ms=150, after=700):
        s.c.pin(pin, False); s.run(ms); s.c.pin(pin, True); s.run(after)

    def stand_in(s):
        """From now on UNKNOWN registers are memory."""
        def access(core):
            if time.monotonic() > limit:
                raise TimeoutError('the firmware asks these devices again and again')
            at = s.c.reg(core, 'r0')
            if at >> 12 in UNKNOWN:
                s.touched[hex(at)] += 1
                s.c.b.reg_write(core, '{"Arm32": {"R": 0}}', INSTEAD + (at & 0xfffff))
                if at in READY:
                    there = INSTEAD + (at & 0xfffff)
                    s.c.write(there, struct.pack('<I', s.c.word(there) | READY[at]))
        s.touched, limit = collections.Counter(), time.monotonic() + 420
        s.stops |= {a: access for a in REGISTER_CODE}

    def drive(s, position):
        """The drive dial: channel 1, bounds of position 0-7 from the settings, like Camera.key."""
        low, high = sorted(struct.unpack('<HH', s.c.read(s.c.word(CONFIGURATION) + DRIVE + 4 * position, 4)))
        s.c.b.xpp_adc_input('adc', 1, (low + high) // 2); s.run(2500)

    def picture(s, hold=600, after=5000):
        """Half, then full press (S2 is a pin of its own) and let go."""
        s.c.half_press(); s.run(1200); s.c.pin(S2, False); s.run(hold)
        s.c.pin(S2, True); s.run(100); s.c.half_press(False); s.run(after)

    def leave(s, after=1500):
        """A half press ends every menu, list and playback; the BACK button would change what the screen shows."""
        s.c.half_press(); s.run(300); s.c.half_press(False); s.run(after)

    def focus(s, mode):
        for pin, high in zip((9, 10), try_card.FOCUS[mode]):
            s.c.pin((10, pin), bool(high))
        s.run(1200)

    def walk(s):
        s.run(16500); s.shot('shooting')
        s.key('menu'); s.shot('menu')
        s.key('down', 'down', 'down', 'right', 'right'); s.shot('menu-list'); s.leave()
        s.key('menu', 'left', *['down'] * 5, 'right', 'down'); s.shot('setup-menu'); s.leave()
        s.key('q'); s.run(800); s.shot('q'); s.key('down'); s.leave()
        s.c.half_press(); s.run(2000); s.shot('half-press'); s.c.half_press(False); s.run(800)
        s.focus('M'); s.picture(); s.shot('picture')
        s.key('play'); s.run(15000); s.shot('playback')
        s.key('right', 'up', 'down'); s.run(3000); s.shot('playback-next')
        s.key('menu', 'down', 'right'); s.shot('playback-menu'); s.leave(8000); s.shot('back')
        for name, pin in BUTTONS.items():
            s.button(pin); s.run(500); s.shot(name); s.leave()
        s.focus('S'); s.focus('C')
        s.c.half_press(); s.run(2000); s.c.half_press(False); s.run(1000); s.shot('last')

    def walk_drive(s, position):
        """One position of the drive dial, two pictures (a movie: start and end), playback."""
        s.run(16500); s.focus('M')
        s.drive(position); s.shot(f'drive{position}')
        s.picture(hold=3000, after=3000); s.shot(f'taken{position}')
        s.picture(after=4000); s.shot(f'taken{position}-again')
        s.key('play'); s.run(12000); s.shot(f'playback{position}')

    def walk_movie(s):
        s.run(16500); s.focus('M'); s.stand_in()
        s.drive(MOVIE); s.shot('movie')
        s.picture(hold=600, after=6000); s.shot('movie-taking')
        s.picture(hold=600, after=6000); s.shot('movie-ended')
        s.key('menu', 'down'); s.shot('movie-menu'); s.leave()
        s.key('play'); s.run(12000); s.shot('movie-playback'); print('  stand-in', s.touched.most_common(12))

    def walk_wifi(s):
        s.run(16500); s.focus('M'); s.picture(); s.stand_in()
        s.key('play'); s.run(15000); s.button(BUTTONS['fn1'], after=8000); s.shot('wifi')
        s.key('menu'); s.run(8000); s.shot('wifi-2'); s.key('back'); s.run(5000); s.shot('wifi-3'); print('  stand-in', s.touched.most_common(12))

def finish(s, same):
    """What is still untouched, also when the emulator gave up on the way: it can still read the memory."""
    now = s.now()
    same &= (now == s.fill).reshape(-1, STEP // 4).all(1)
    return now

def main():
    if HOW == 'test':
        with open(os.path.join(HERE, '..', 'work', 'room', 'ffboot-test.bin'), 'rb') as f:
            image = f.read()
    else:
        image = try_card.file() if HOW == 'card' else try_card.loader_from_flash()
        if HOW not in (None, 'card', 'flash'):
            with open(os.path.join(HERE, '..', 'work', HOW, 'ffboot.bin'), 'rb') as f:
                image = f.read()
    same = np.ones(MEMORY // STEP, bool)
    for part in {'drive': DRIVE_ORDER, 'movie': ['walk_movie'], 'wifi': ['walk_wifi']}.get(WHAT, ['walk']):
        s = Survey(image, SEED)
        if WHAT == 'watch':
            s.c.b.memory_watch_begin(places.WATCH, 1000)
        try:
            s.walk_drive(part) if WHAT == 'drive' else getattr(s, part)()
        except Exception as e:
            print(f'{s.c.ms / 1000:7.1f} s ended by the emulator: {e}, stand-in {getattr(s, "touched", None)}', flush=True)
        now = finish(s, same)
        if len(image) > places.CODE_PLACE[0]:
            a, b = (np.frombuffer(x[places.CODE_PLACE[0]:len(image)], np.uint32) for x in (now.tobytes(), image))
            print('our part of the file, changed words:', [f'{places.CODE_PLACE[0] + 4 * int(i):#x}: {a[i]:#x}' for i in np.flatnonzero(a != b)[:20]])
        if WHAT == 'watch':
            print('watch', s.c.b.memory_watch_state())
        s.c.b.close()
    now.tofile(os.path.join(OUT, f'room-{NAME}.ram'))
    np.packbits(same).tofile(os.path.join(OUT, f'room-{NAME}.bits'))
    for start, end in places.runs(same, 0x1000):
        print(f'untouched {start * STEP:#x}..{end * STEP:#x} {(end - start) * STEP // 1024} KB')

if __name__ == '__main__':
    main()
