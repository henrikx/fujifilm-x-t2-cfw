#!/usr/bin/env python3
"""Some minutes of half presses, menu, playback and 16:9 in the whole firmware, on the original image or with the movement prediction.

  emulator/python.sh emulator/endure.py NAME [--arm] --frames DIR [--seconds N] [--watch]     (first: follow.py prepare)

Every line is one phase: what the follower did, messages sent, errors the firmware reports itself, and accesses by any other code to
the two areas the prediction uses (only with --watch, which makes the run 20 times slower). Writes by DMA are not seen by that watch; for
those the areas are compared at the end.
"""
import collections, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import follow

ERROR = 0xcee790                                # the firmware reports an error (every failed send, too)
AREAS = [(0x13d4100, 0x13d5000), (0x1aa9100, 0x1aaa000)]

class Endure(follow.Follow):
    def __init__(s, name, arm, frames, watch):
        super().__init__(arm, levels=False)
        s.sym, s.watch = {}, watch              # no reads of our own in the areas
        s.name, s.frames, s.errors, s.senders, s.seen = name, frames + frames[-2:0:-1], collections.Counter(), collections.Counter(), {}
        s.stops[ERROR] = s._error
        s.before = [s.c.read(a, b - a) for a, b in AREAS]
        own = [(a, b) for a, b in AREAS[:1] if arm]
        if watch:
            s.c.b.memory_watch_begin(AREAS, 1000, exclude_pcs=own or None)

    def _error(s, core):
        s.errors[hex(s.c.reg(core, 'r0')), hex(s.c.reg(core, 'r1')), hex(s.c.reg(core, 'lr'))] += 1

    def _send(s, core):
        s.senders[s.task(core)] += 1
        super()._send(core)

    def turn(s, seconds):
        """The pictures there and back, over and over."""
        while seconds > 0:
            part = min(seconds, len(s.frames) / 60)
            s.show(s.frames, part * 1000)
            seconds -= part

    def press(s, seconds):
        s.c.area_mode()                         # playback loads the settings again, without what was written to memory
        s.c.half_press()
        s.turn(seconds)
        s.c.half_press(False)
        s.turn(1)

    def keys(s, *names):
        for n in names:
            s.c.key(n)
            s.c.run(150, s.stops)
            s.c.key(n, False)
            s.c.run(1500, s.stops)

    def phase(s, title):
        log = [e for e in s.log if 'rect' in e]
        starts = sum(e['message'][0] != 0 for e in s.log)
        rects = [e['rect'] for e in log]
        took = sorted(e['done'] - e['ms'] for e in log)
        outside = s.c.b.memory_watch_state() if s.watch else {'records': [], 'violation': 'not watched'}
        print(f'{title} (until {s.c.ms / 1000:.1f} s): starts {starts}, searches {len(log)}, lost {sum(e["lost"] > 0 for e in log)}, '
              f'x {min((r[0] for r in rects), default=0)}..{max((r[0] for r in rects), default=0)}, '
              f'shapes {sorted({e["message"][0x14] for e in s.log})}, search median {took[len(took) // 2] if took else 0:.1f} ms, '
              f'most {took[-1] if took else 0:.1f} ms, hooks {getattr(s, "hooks", None)}, tasks sending {len(s.senders)}, '
              f'messages {sum(s.senders.values())}, errors {dict(s.errors)}, '
              f'others in our memory {len(outside["records"])} {outside["records"][:3]} {outside["violation"]}, failure {s.c.b.failure()}', flush=True)
        s.seen[title] = dict(s.senders)
        s.log.clear(); s.senders.clear(); s.errors.clear()

def main():
    a = sys.argv[1:]
    value = lambda flag, default=None: a[a.index(flag) + 1] if flag in a else default
    e = Endure(a[0], '--arm' in a, follow.pictures(value('--frames')), '--watch' in a)
    e.turn(1); e.phase('waiting')
    e.press(float(value('--seconds', 120))); e.phase('one long press')
    for _ in range(5):
        e.press(3)
    e.phase('five short presses')
    e.keys('menu', 'back', 'back'); e.phase('menu and back')
    e.press(5); e.phase('press after the menu')
    e.keys('menu', 'right', 'right', 'down', 'menu', 'back', 'back'); e.phase('16:9 chosen in the menu')
    e.c.area_mode(); e.c.half_press(); e.turn(10); e.c.screenshot(a[0] + '-16x9'); e.c.half_press(False); e.turn(1); e.phase('press in 16:9')
    e.keys('play'); e.c.run(15000, e.stops); e.c.screenshot(a[0] + '-play')
    e.c.half_press(); e.c.run(300, e.stops); e.c.half_press(False); e.c.run(8000, e.stops); e.phase('playback and back')
    e.press(5); e.c.screenshot(a[0] + '-after'); e.phase('press after playback')
    e.turn(5); e.phase('waiting again')
    if e.watch:
        e.c.b.memory_watch_end()
    for (start, end), before in zip(AREAS, e.before):
        now = e.c.read(start, end - start)
        changed = [k for k in range(len(now)) if now[k] != before[k]]
        print(hex(start), 'bytes changed', len(changed), hex(start + changed[-1]) if changed else '')
    alive = set(e.seen['waiting']) - set(e.seen['waiting again'])
    print('tasks that sent while waiting before but not after:', sorted(map(hex, alive)))

if __name__ == '__main__':
    main()
