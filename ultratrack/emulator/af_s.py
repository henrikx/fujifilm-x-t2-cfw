#!/usr/bin/env python3
"""AF-S with single point in the original firmware: what the camera itself calls "locked", for each way of holding, and whether the follower runs then (ultratrack/docs/ultratrack-af-s.md).

  emulator/python.sh ultratrack/emulator/af_s.py FRAMES STEPS ...      FRAMES: folder with 000.bmp ...; STEPS: see the functions named do_...

Made up: that every measurement succeeds. Nothing of ours is in the camera: the follower is started and stopped here by the firmware's own two functions.
"""
import collections, os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'emulator'))
import camera, follow

AF_L = 6, 4
LEVER = 0x144de60                               # behind the read of setting 0x31b
ANYWHERE = 0x24f88b4                            # the drawing of the focus frame, some 13 times a second: from here a function can be called
START, STOP, SET = 0x18879d0, 0x1887a4c, 0xb51098
WORDS = {'status': (0x121a1d5, 'B'), 'af-on': (0x121ac55, 'B'), 'af-l': (0x121ac56, 'B'), 'command': (0x121ac58, 'B'), 'x': (0x119f2e8, 'b'), 'y': (0x119f2e9, 'b'),
         'follower': (0x1cfb398, 'B'), 'mode': (0x119f2bc, 'B'), 'result': (0x10c7600, 'B'), 'S1': (0x1193f76, 'B'), 'AF-ON': (0x1193f77, 'B'), 'shutter AF': (0x1192f13, 'B'), 'stored': (0x1192a6a, 'h'), 'boxes': (0x10c62b4, 'I')}
WATCHED = {0xc0d448: 'status', 0xc0e774: 'af-on', 0xc0e800: 'af-l', 0xc0e918: 'af-l command', 0xc096f8: 'af-l cancel', 0xbfd5d8: 'x', 0xbfd66c: 'y', 0xbf9df4: 'event',
           0x14e5510: 'settings sent', 0xc1d8b0: 'way of the point', 0x14e55a4: 'point moved', 0x14e5e0c: 'point moved, lock ended', 0x1769fc8: 'AF request', 0x17b04cc: 'AF starts the follower', 0x17b059c: 'AF ends the follower',
           0x1885258: 'follower on', 0x18852b4: 'follower off', 0x14e84f8: 'half press ends', 0x14fccec: 'AF-ON ends', 0x14e438c: 'AF-L changes', 0xce3da4: 'FLASH WRITE', 0xce3f28: 'FLASH ERASE', 0xd3444c: 'settings taken over'}

class Probe(follow.Follow):
    def __init__(s, frames):
        s.frames, s.good, s.kinds, s.pictures, s.drawn, s.said = frames, True, collections.Counter(), collections.Counter(), collections.Counter(), []
        s.c, s.levels, s.log, s.now, s.sent, s.sym = camera.Camera(focus='S'), False, [], None, {}, {}
        s.stops = {follow.SEND: s._send, 0x1769a44: s.result, 0x18936bc: s.kind, 0x24f88b4: s.draw}
        s.stops |= {a: lambda core, n=n: s.say(n, hex(s.c.reg(core, 'r0'))) for a, n in WATCHED.items()}
        s.c.run(17000)

    def say(s, *what):
        print(f'  {s.c.ms:7.0f}', *what, flush=True)

    def result(s, core):
        p = s.c.reg(core, 'r0')
        s.say('AF result, request', s.c.word(0x1d20c84 + 0x2c * s.c.word(0x1b1d78c, 'B'), 'B'), s.c.read(p, 12).hex(' '))
        if s.good:
            s.c.write(p, bytes((1, 1, 0, 0)) + struct.pack('<3hB', 500, 500, 0, 1))

    def kind(s, core):                          # Wide/Tracking's kind of follower, as ours would set it
        s.say('follower starts, kind', s.c.read(0x1c6dc41, 1)[0], 'at', struct.unpack('<2i', s.c.read(0x1c6dc48, 8)))
        s.c.write(0x1c6dc41, [2])

    def draw(s, core):
        k, b = s.c.reg(core, 'r0'), s.c.word(0x10c62b4)
        s.drawn[k, s.c.word(0x10c62b0) and s.c.read(s.c.word(0x10c62b0) + 0xc935, 1)[0], s.c.read(b + 0x325, 1)[0], s.c.word(b + 0x32a, 'b'), s.c.word(b + 0x32b, 'b')] += 1

    def show_(s, ms, moving=False):
        n = len(s.log); s.drawn.clear()
        if moving:
            s.show(s.frames, ms)
        else:
            s.show(s.frames[:1], ms)
        done = [e for e in s.log[n:] if 'done' in e]
        r = s.c.word
        newest = camera.SETTINGS + r(0x10c2fe0) * camera.SETTINGS_LEN
        print('   =', {k: r(*v) for k, v in WORDS.items()}, 'drawn (kind, focus, boxes, x, y)', dict(s.drawn), 'recording side: area', s.c.read(newest + 0xa5, 1)[0], 'point', r(newest + 4), r(newest + 8),
              '; pictures for the follower', len(s.log) - n, 'done', len(done), 'last', done[-1]['rect'] if done else None, done[-1]['score'] if done else None, done[-1]['lost'] if done else None, flush=True)

    def call(s, address, *args, stack=()):
        """The next drawing of the frame calls this first."""
        state = {}
        def come(core):
            reg, put = lambda n: s.c.reg(core, n), lambda n, v: s.c.b.reg_write(core, '{"Arm32": {"R": %d}}' % n, v & 0xffffffff)
            if not state:
                state.update(core=core, sp=reg('sp'), task=s.task(core), old=[reg(f'r{i}') for i in range(4)] + [reg('r12'), reg('lr')])
                sp = state['sp'] - 64 & ~7
                s.c.write(sp, struct.pack('<8I', *(list(stack) + [0] * 8)[:8]))
                for i, v in enumerate((list(args) + [0] * 4)[:4]):
                    put(i, v)
                put(13, sp); put(14, ANYWHERE); put(15, address)
            elif s.task(core) == state['task'] and reg('sp') == (state['sp'] - 64 & ~7):
                state['answer'] = reg('r0')
                for i, v in zip((0, 1, 2, 3, 12, 14, 13), state['old'] + [state['sp']]):
                    put(i, v)
                state['over'] = True
        for _ in range(80):
            s.show(s.frames[:1], 10, extra={ANYWHERE: come})
            if 'over' in state:
                break
        s.say('called', hex(address), 'answer', state.get('answer'), 'task', state.get('task'), 'over' if 'over' in state else 'NOT OVER')

def move(s, x, y):
    """What 0x14e55a4 does for the joystick, with a place of our own: the settings in use, the stored ones, and all of them to the recording side.
    Not enough for a camera: called from another task than the menus' the next half press is not taken (ultratrack/docs/ultratrack-af-s.md)."""
    for a, v in ((0xbfd5d8, (x,)), (0xbfd66c, (y,)), (0xc19838, (0x338, 1, x)), (0xc19838, (0x339, 1, y)), (0x14e5510, ())):
        s.call(a, *v)
    s.show_(400)

def joystick(s, x, y, tell=True):
    """The point moved by the event of the focus lever (0x33) alone: the menus' own task does the rest. Made up here, as our code would do it: the answer to "where to" (0xc1d8b0) and to "is the lever on" (setting 0x31b)."""
    done, r, put = [], s.c.reg, lambda core, n, v: s.c.b.reg_write(core, '{"Arm32": {"R": %d}}' % n, v & 0xffffffff)
    def place(core):
        s.say('the menus ask for the place, task', hex(s.task(core)), 'key', hex(r(core, 'r0')))
        s.c.write(r(core, 'r1'), struct.pack('b', x)); s.c.write(r(core, 'r2'), struct.pack('b', y)); done.append(s.c.ms)
        put(core, 15, r(core, 'lr'))
    def lever(core): s.say('lever\'s setting is', r(core, 'r0'), 'task', hex(s.task(core))); put(core, 0, 2)
    s.stops |= {0xc1d8b0: place, LEVER: lever}
    s.call(0xbf9df4, 0x33, 0); s.show_(500)
    del s.stops[0xc1d8b0], s.stops[LEVER]
    print('   JOYSTICK', 'moved' if done else 'NOT MOVED', (x, y), flush=True)

def follower(s, name):
    s.call(START, 0, 0, 6, 3); s.show_(300); s.show_(700, True); s.c.screenshot('afs-follow-' + name)

def do_half(s):
    s.c.half_press(); s.show_(800); follower(s, 'half'); s.show_(300); s.c.half_press(False); s.show_(600)
def do_move(s):
    move(s, 5, -3); s.c.screenshot('afs-moved'); s.c.half_press(); s.show_(800); s.c.screenshot('afs-moved-half'); move(s, -4, 2); s.c.screenshot('afs-moved-locked'); s.c.half_press(False); s.show_(600)
def do_joystick(s):
    for n, (x, y) in enumerate(((5, -3), (-4, 2), (12, 6), (-12, -6), (1, 0))):
        joystick(s, x, y); s.c.screenshot(f'afs-joystick-{n}'); s.c.half_press(); s.show_(700); s.c.screenshot(f'afs-joystick-{n}-half')
        if n == 2: s.c.pin(camera.S2, False); s.show_(500); s.c.pin(camera.S2, True); s.show_(1500)
        s.c.half_press(False); s.show_(1500 if n == 2 else 600)
def do_mode(s):
    for m in 'CS':
        for pin, high in zip((9, 10), camera.FOCUS[m]):
            s.c.pin((10, pin), bool(high))
        s.show_(1500)
def do_picture(s):
    s.c.half_press(); s.show_(800); follower(s, 'picture'); s.c.pin(camera.S2, False); s.show_(500); s.c.pin(camera.S2, True); s.show_(1500); s.c.half_press(False); s.show_(3000)
def do_half_afl(s):
    s.c.half_press(); s.show_(600); s.c.pin(AF_L, False); s.show_(300); s.c.half_press(False); s.show_(500); follower(s, 'half-afl'); s.c.pin(AF_L, True); s.show_(500); s.call(STOP, 0); s.show_(300)
def do_afl(s):
    s.c.pin(AF_L, False); s.show_(600); s.c.half_press(); s.show_(600); s.c.half_press(False); s.show_(400); s.c.pin(AF_L, True); s.show_(500)
def do_toggle(s):
    print('   0x182 is', s.c.word(0x11928f1, 'B')); s.call(SET, 0x182, 1, 0); s.show_(300); print('   0x182 is', s.c.word(0x11928f1, 'B'))
    for _ in range(2):
        s.c.pin(AF_L, False); s.show_(300); s.c.pin(AF_L, True); s.show_(800)
    s.call(SET, 0x182, 0, 0); s.show_(200)
def do_off(s):                                  # the setting alone does nothing: the copy the menus send (0x119f7cb) stays as it was
    was = s.c.word(0x1192f13, 'B'); s.call(SET, 0xbd, 1 - was, 0); s.show_(300)
    s.c.half_press(); s.show_(800); s.c.half_press(False); s.show_(500)
def do_joystick_on(s):
    af_on(s)
    for n, (x, y) in enumerate(((5, -3), (-4, 2), (12, 6), (-12, -6), (1, 0))):
        joystick(s, x, y); s.c.pin(AF_L, False); s.show_(700)
        if n == 1: s.c.screenshot('afs-joystick-on')
        s.c.pin(AF_L, True); s.show_(600)
def af_on(s):
    """The AF-L button set to AF-ON in the camera's own menu."""
    def k(name, ms=150):
        s.c.key(name); s.c.run(ms); s.c.key(name, False); s.c.run(500)
    k('back', 3000)
    for name in ['down'] * 7 + ['right', 'down', 'down']:
        k(name)
    k('menu'); s.c.run(1000); s.c.half_press(); s.c.run(400); s.c.half_press(False); s.c.run(6000)
    for _ in 1, 2:
        k('back'); s.c.run(4500)
def do_on(s):
    af_on(s)
    s.c.pin(AF_L, False); s.show_(800); follower(s, 'af-on'); s.c.half_press(); s.show_(500); s.c.half_press(False); s.show_(500); s.c.pin(AF_L, True); s.show_(600)

if __name__ == '__main__':
    p = Probe(follow.pictures(sys.argv[1]))
    for step in sys.argv[2:]:
        print('#', step, flush=True)
        globals()['do_' + step](p)
        print('failure', p.c.b.failure(), flush=True)
