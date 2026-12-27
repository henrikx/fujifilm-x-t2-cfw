#!/usr/bin/env python3
"""A camera that the original firmware has left on Wide/Tracking, with none of our choices stored: is it ULTRATRACK in AF-C? The stored page is changed right after the
firmware has read it (as in menu/try_restart.py). Then the list, a half press, and WIDE/TRACKING chosen by hand. In the emulator's container, after all/build.sh:

  emulator/python.sh all/default.py FRAMES [S]      S: started with the switch at S, then turned to C. Pictures: work/emu-out/default-*.png
"""
import json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('emulator', 'card', 'all', 'ultratrack/sim')]
import turn                                     # before the others: ultratrack/sim/ has one of the same name
import camera, files, follow, square, try_card
COPY, PAGE, PAGE_COPY, SETTINGS_IN_PAGE = 0xcf2bbc, 0x10a9c08, 0x10a8c08, 0xf4          # as in menu/try_restart.py
NEWEST = 0x10c2fe0                              # which of the two copies of the settings counts, they take turns
AF_MODE, CHOICE, OWN_C, LIST, SETTINGS = 0x131, 0xd00, 0x6e0, 0x11802c0, 0x119287c

class Used(try_card.Start):
    done = 0
    def __init__(s, *a, **k):
        super().__init__(*a, **k)
        s.stops[COPY] = s.copy
        s.turn_to('S' if 'S' in sys.argv[2:] else 'C')
    def copy(s, core):
        at = PAGE + SETTINGS_IN_PAGE
        if not s.done and s.c.reg(core, 'r0') == PAGE_COPY and s.c.reg(core, 'r1') == PAGE:
            s.done = 1
            print('stored: AF mode', s.c.read(at + AF_MODE, 1)[0], 'choice', s.c.read(at + CHOICE, 1)[0], 'modes of C', list(s.c.read(at + OWN_C, 9)))
            s.c.write(at + AF_MODE, [0])
    def turn_to(s, focus):
        for pin, high in zip((9, 10), camera.FOCUS[focus]):
            s.c.pin((10, pin), bool(high))

def main(folder, *_):
    camera.Camera.area_mode, try_card.Start = lambda c: None, Used
    with open(os.path.join(folder, 'true.json')) as o:
        true = json.load(o)
    frames, sym, f = follow.pictures(folder), files.symbols('follower'), turn.FromCard(true)
    c, boxes, name, bad = f.c, [], 'S' if 'S' in sys.argv[2:] else 'C', 0
    shared = lambda k: c.word(sym['shared'] + 4 * k)
    show = lambda ms, **k: f.show(frames[:1], ms, **k)
    def drawn(core):
        h, w, y, x = struct.unpack('<4i', c.read(c.reg(core, 'r11') - 0x3c, 16))
        boxes.append((c.word(c.word(0x10c62b4) + 0x38e, 'B'), x + w // 2, y + h // 2, w))
    stops = {square.RESULT: lambda core: square.fill(c, core, shared(4) and shared(2)), square.DRAWN: drawn}
    def keys(*names):
        for k in names:
            c.key(k); show(150); c.key(k, False); show(900)
    def check(what, good, *told):
        nonlocal bad
        bad += not good
        print('ok  ' if good else 'BAD ', what, *told, flush=True)
    area = lambda: c.word(camera.SETTINGS + c.word(NEWEST) * camera.SETTINGS_LEN + 0xa5, 'B')
    cursor = lambda: c.word(c.word(c.word(LIST) + 0x10) + 8 * c.word(LIST + 8))
    def press(what, ultra):
        del boxes[:]
        c.half_press(); show(700, extra=stops); f.show(frames, len(frames) / .06, extra=stops); c.screenshot(f'default-{name}-{what}'); many = c.word(c.word(0x10c62b4) + 0x38e, 'B')
        check(f'half press, {what}', shared(4) == 1 and shared(5) == ultra == c.read(sym['one_box'], 1)[0] and (many == 1) == ultra and bool(boxes), 'choice', shared(5), 'boxes', many)
        if ultra:                               # one square, at many places; after WIDE/TRACKING or a press in S the group of the last press may be drawn once more
            places, group = {b[1:3] for b in boxes if b[0] == 1}, [b[0] for b in boxes if b[0] != 1]
            check(f'the square, {what}', len(places) > 10 and len(group) <= (0 if name == 'C' and what == 'ultratrack' else max(group, default=0)), 'places', len(places), 'group first', group)
        c.half_press(False); show(900, extra=stops)
    show(3000)
    if name == 'S':
        keys('up'); check('the list in S is on WIDE/TRACKING', cursor() == 0, cursor()); keys('back')
        c.half_press(); show(1500, extra=stops); c.screenshot('default-S-half'); check('a half press in S does not start ours', shared(4) == 0 and c.read(sym['one_box'], 1)[0] == 0); c.half_press(False); show(900, extra=stops)
        f.start.turn_to('C'); show(1500)
    press('ultratrack', 1)
    check('AF mode', area() == 5, area(), 'stored choice', c.word(SETTINGS + CHOICE, 'B'))
    keys('up'); c.screenshot(f'default-{name}-list'); check('the list in C is on ULTRATRACK', cursor() == 9, cursor())
    keys('up', 'menu'); press('wide', 0); check('WIDE/TRACKING is remembered', c.word(SETTINGS + CHOICE, 'B') == 1)
    keys('up'); check('the list in C is on WIDE/TRACKING', cursor() == 0, cursor()); keys('down', 'menu'); press('ultratrack-again', 1)
    print('failed checks', bad, 'failure', c.b.failure())

if __name__ == '__main__':
    main(*sys.argv[1:])
