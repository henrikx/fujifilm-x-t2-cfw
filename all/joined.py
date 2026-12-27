#!/usr/bin/env python3
"""ULTRATRACK and WIDE/TRACKING chosen in the camera's own menu, one after the other, with all patches started from the memory card: the entry, a half press, the
boxes in a turn, while the subject cannot be seen, and when it is back. In the emulator's container, after all/build.sh:

  emulator/python.sh all/joined.py FRAMES OTHER [ultra wide ...]      FRAMES: folder with 000.bmp ... (60 per second) and true.json; OTHER: one with pictures of
  something else, shown while the subject cannot be seen. ALL_BUILT=work/all-locked in front of it: that build instead of work/all. Pictures: work/emu-out/joined/FRAMES-NUMBER-NAME-*.png

The emulator's lens and sensor measure no focus. So the result of a measurement is made up, as in ultratrack/emulator/square.py: five points around the follower's; none
while the follower says that it does not see the subject, as wait.c refuses them then. The start is put on the subject. The boxes are drawn by the firmware.
"""
import json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('emulator', 'card', 'all', 'ultratrack/sim')]
import turn                                     # before the others: ultratrack/sim/ has one of the same name
import camera, files, follow, square, watch

def main(folder, other, *order):
    camera.Camera.area_mode = watch.choose_tracking
    os.makedirs(os.path.join(ROOT, 'work', 'emu-out', 'joined'), exist_ok=True)
    with open(os.path.join(folder, 'true.json')) as o:
        true = json.load(o)
    frames, others, sym = follow.pictures(folder), follow.pictures(other)[:1], files.symbols('follower')
    f = turn.FromCard(true)
    c, boxes = f.c, []
    factory = lambda: c.read(c.word(camera.CONFIGURATION), 0x200000)            # the adjustments that the camera has only once
    delivered = factory()
    shared = lambda k: c.word(sym['shared'] + 4 * k)            # pressed, rescanned, missed, sure, active, choice
    def drawn(core):
        h, w, y, x = struct.unpack('<4i', c.read(c.reg(core, 'r11') - 0x3c, 16))
        boxes.append((round(c.ms - start), x + w // 2, y + h // 2, w, 'white' if c.read(c.reg(core, 'r11') - 0xb4, 3) == b'\xff' * 3 else 'green'))
        if c.reg(core, 'sp') % 8:
            f.uneven.add('square')
    stops = {square.RESULT: lambda core: square.fill(c, core, shared(4) and shared(2)), square.DRAWN: drawn}
    def keys(*names):
        for k in names:
            c.key(k); f.show(frames[:1], 150); c.key(k, False); f.show(frames[:1], 900)
    now = 'wide'                                                # what choose_tracking() left
    for n, name in enumerate(order or ('ultra', 'wide', 'ultra', 'wide')):
        shot = lambda what: c.screenshot(f'joined/{os.path.basename(folder)}-{n}-{name}-{what}')
        if name != now:
            keys('up', 'down' if name == 'ultra' else 'up')
            f.show(frames[:1], 1500); shot('0-list')
            keys('menu'); f.show(frames[:1], 1500)
        now = name
        start, first = c.ms, len(f.log)
        def tell(what):
            shot(what)
            e = [e for e in f.log[first:] if 'done' in e]
            x, y = watch.place((e[-1]['rect'][0] + e[-1]['rect'][2]) / 2, (e[-1]['rect'][1] + e[-1]['rect'][3]) / 2, 720, 480) if e else (0, 0)
            word = c.word(sym['square_side'])
            print(f'{n} {name:5} {what:12} choice {shared(5)} ours {shared(4)} sure {shared(3)} missed {shared(2)} one box {c.read(sym['one_box'], 1)[0]}; on the screen: subject '
                  '{:.0f} {:.0f},'.format(*watch.place(*true[min(f.picture, len(true) - 1)], 720, 480)), f'follower {x:.0f} {y:.0f}, UltraTrack\'s word {watch.place((word >> 10 & 2047) / 2, (word >> 21) / 2, 720, 480)} side {2 * (word & 255)}; last boxes (ms, x, y, w)', boxes[-(1 if name == 'ultra' else 5):], flush=True)
        c.half_press()
        f.show(frames[:1], 700, extra=stops); tell('1-press')
        for k in range(4):
            f.show(frames, len(frames) / .06 / 4, at=round(k * len(frames) / 4), extra=stops); tell(f'2-turn-{k}')
        f.show(frames, 500, at=len(frames) - 1, extra=stops); tell('3-end')
        f.show(others, 200, extra=stops); f.picture = len(frames) - 1; tell('4-gone')
        f.show(others, 600, extra=stops); f.picture = len(frames) - 1; tell('5-searching')
        f.show(frames, 700, at=len(frames) - 1, extra=stops); tell('6-back')
        c.half_press(False)
        f.show(frames[-1:], 700, extra=stops); shot('7-released')
        done = [e['done'] - e['ms'] for e in f.log[first:] if 'done' in e]
        print(f'  pictures {len(done)}, boxes drawn {len(boxes)}, failure {c.b.failure()}', flush=True)
        del boxes[:]
    print('stack:', 'NOT a multiple of 8 at ' + ' '.join(sorted(f.uneven)) if f.uneven else 'a multiple of 8,', 'calls', {hex(a): n for a, n in sorted(f.at_hooks.items())}, 'records', dict(f.records))
    now = factory()
    print('factory adjustments:', len(now), 'bytes,', 'the same as after the start' if now == delivered else f'CHANGED at {[hex(i) for i in range(len(now)) if now[i] != delivered[i]][:8]}')
    overlay, commands = f.start.flash()
    print('flash changed', any(overlay), 'commands', len(commands), 'failure', c.b.failure())

if __name__ == '__main__':
    main(*sys.argv[1:])
