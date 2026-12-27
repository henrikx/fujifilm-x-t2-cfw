#!/usr/bin/env python3
"""A half press with a moving picture in the whole firmware, on the original image or with the movement prediction (arm/).

  work/venv/bin/python -I emulator/follow.py prepare            the patch for the container (from ultratrack/sim/arm_movement.py)
  emulator/python.sh emulator/follow.py run NAME [--arm] --frames DIR [--ms N]
  work/venv/bin/python -I emulator/follow.py compare NAME [--arm]   the same levels through the follower in Unicorn

DIR holds 000.bmp, 001.bmp ... (3:2 pictures, 60 per second). run writes work/emu-out/NAME.pkl: one entry per frame of the follower.
"""
import json, os, pickle, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
OUT, PATCH = os.path.join(ROOT, 'work', 'emu-out'), os.path.join(ROOT, 'work', 'arm', 'patch.json')
sys.path[:0] = [HERE, os.path.join(ROOT, 'ultratrack', 'sim')]

SEND, SEARCH = 0xcef910, 0x189d920              # message send; in the search, after the place of the hook
FOLLOWER, RECTS = 0x1c759dc, 0x1c75c74
RUNNING = 0x5bf90                               # kernel: running task's control block, one for each core; number at +0xcc
FRAME, RESULT = 0x174a, 0x1750                  # messages of the follower's task: a picture; search done

def prepare():
    import arm_movement
    with open(PATCH, 'w') as f:
        json.dump({'symbols': arm_movement.symbols(), 'patch': {hex(a): b.hex() for a, b in arm_movement.patches().items()}}, f)

class Follow:
    """The camera at the shooting screen, AF-C with Wide/Tracking, with everything the follower does recorded in .log."""
    def __init__(s, arm=False, levels=True, ms=16000):
        import camera
        s.c, s.levels, s.log, s.now, s.sent = camera.Camera(focus='C'), levels, [], None, {}
        s.c.run(300)                            # the segment is loaded between 100 and 150 ms and not used yet
        s.sym = {}
        if arm:
            with open(PATCH) as f:
                d = json.load(f)
            s.sym = d['symbols']
            for a, b in d['patch'].items():
                s.c.write(int(a, 16), bytes.fromhex(b))
        s.stops = {SEND: s._send, SEARCH: s._search}
        if arm:
            s.tasks = set()
            s.hooks = {'hook_search': 0, 'hook_start': 0}
            for name in s.hooks:
                s.stops[s.sym[name]] = lambda core, name=name: s._hook(core, name)
        s.c.run(ms - 300)
        s.c.area_mode()

    def _hook(s, core, name):
        s.hooks[name] += 1
        s.tasks.add((name, hex(s.task(core))))

    def task(s, core):
        """Number of the running task, from the kernel's list of what runs on each core."""
        return s.c.word(s.c.word(RUNNING + 4 * core) + 0xcc)

    def _search(s, core):
        if s.now is not None:
            s.now['shift'] = struct.unpack('<ii', s.c.read(FOLLOWER + 0xd0, 8))

    def _send(s, core):
        c, m = s.c, s.c.reg(core, 'r1')
        to, msg = c.reg(core, 'r0'), c.word(m, 'H')
        s.sent[to] = s.sent.get(to, 0) + 1
        if to != 0x50:
            return
        if msg == FRAME:
            p = c.read(c.word(m + 8), 0x60)
            s.now = {'ms': c.ms, 'message': p, 'k': s.picture}
            if s.levels:
                s.now['level'] = {w: c.read(struct.unpack_from('<I', p, off)[0], w * w * 3 // 2) for off, w in ((0x24, 320), (0x28, 160))}
            s.log.append(s.now)
        elif msg == RESULT and s.now is not None:
            s.now |= {'done': c.ms, 'rect': struct.unpack('<4i', c.read(RECTS, 16)), 'score': c.word(FOLLOWER + 0x20, 'i'), 'lost': c.word(FOLLOWER + 0x20c, 'i')}
            if s.sym:
                s.now['total'] = struct.unpack('<ii', c.read(s.sym['STATE'] + 4, 8))

    def show(s, pictures, ms, at=0, extra=None):
        """Run ms with the pictures at 60 per second from number `at` on; the last one stays."""
        start, n = s.c.ms, None
        while s.c.ms < start + ms - .01:
            k = min(at + int((s.c.ms - start) * .06 + .01), len(pictures) - 1)
            if k != n:
                s.c.b.set_scene_picture(bmp=pictures[k])
                s.picture = n = k
            following = start + (k - at + 1) / .06 if k < len(pictures) - 1 else start + ms
            s.c.run(min(following, start + ms) - s.c.ms, s.stops | (extra or {}))

def pictures(folder):
    out = []
    for n in sorted(x for x in os.listdir(folder) if x.endswith('.bmp')):
        with open(os.path.join(folder, n), 'rb') as f:
            out.append(f.read())
    return out

def run(name, arm, folder, ms):
    f, frames = Follow(arm), pictures(folder)
    f.show(frames[:1], 500)
    f.c.half_press()
    f.show(frames[:1], 400)                     # the follower starts on the still picture
    f.show(frames, ms)
    f.c.screenshot(name)
    f.c.half_press(False)
    f.show(frames[-1:], 300)
    with open(os.path.join(OUT, name + '.pkl'), 'wb') as o:
        pickle.dump(f.log, o)
    print(len(f.log), 'pictures for the follower,', getattr(f, 'hooks', ''), getattr(f, 'tasks', ''), {hex(k): v for k, v in sorted(f.sent.items())}, f.c.b.failure())
    for e in f.log:
        print(round(e['ms']), e['k'], 'start' if e['message'][0] else '', *(e.get(k) for k in ('rect', 'score', 'lost', 'shift', 'total')), round(e.get('done', 0) - e['ms'], 1))

def compare(name, arm):
    """The recorded levels and messages through the follower in Unicorn: the same area, score and count of lost frames?"""
    import arm_movement, chase
    with open(os.path.join(OUT, name + '.pkl'), 'rb') as f:
        log = pickle.load(f)
    c, same, n = chase.Chase(patches=arm_movement.patches() if arm else None, picture='3:2'), 0, 0
    for e in log:
        p = bytearray(e['message'])
        for k, (off, w) in enumerate(((0x24, 320), (0x28, 160))):
            struct.pack_into('<I', p, off, chase.IMAGES + chase.IMAGE_LEN * (k + 1))
            c.uc.mem_write(chase.IMAGES + chase.IMAGE_LEN * (k + 1), e['level'][w])
        struct.pack_into('<II', p, 4, chase.WORK, chase.WORK_LEN)
        struct.pack_into('<I', p, 0x50, chase.CALLBACK)
        c._post(FRAME, bytes(p))
        if 'rect' in e and not p[0]:
            r, n = (c.rect(), c.read(FOLLOWER + 0x20, 'i'), c.read(chase.LOST_COUNT, 'i')), n + 1
            same += r == (e['rect'], e['score'], e['lost'])
            if r != (e['rect'], e['score'], e['lost']):
                print('differs at', round(e['ms']), 'emulator', e['rect'], e['score'], e['lost'], 'Unicorn', *r)
    print(f'{same} of {n} searches the same')

if __name__ == '__main__':
    a = sys.argv[1:]
    value = lambda flag, default=None: a[a.index(flag) + 1] if flag in a else default
    if a[0] == 'prepare':
        prepare()
    elif a[0] == 'run':
        run(a[1], '--arm' in a, value('--frames'), float(value('--ms', 1500)))
    elif a[0] == 'compare':
        compare(a[1], '--arm' in a)
