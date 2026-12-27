#!/usr/bin/env python3
"""Many short searches in the whole firmware, each with a contrast of its own in every block. First all/build.sh.

  emulator/python.sh ultratrack/emulator/block_scans.py IN OUT       both in work/emu-out/, pickled lists

IN: (way, values): way +1 nearer, -1 farther; values(picture 0 to 4)(point 0 to 24): the sum of that block in the picture taken at +-1.25, 3.75, 6.25, 8.75, 11.25 depths, 1 for the lens's full one.
OUT, for each: None if the scan did not end, else dict: points (kind, place), peak, pick, output (where Fuji's tracker sends the lens), found; places in depths from where the lens was, larger is nearer;
at: the places the pictures were taken at.
The lens, phase detection and the follower are made up as in ours_short_search.py. Between two searches the subject's distance is set back to 3000 and the pause between searches is taken away."""
import os, pickle, re, struct, sys, time
source, result = sys.argv[1:3]
sys.argv = [sys.argv[0], 'found']
sys.path[:0] = ['/proj/ultratrack/emulator', '/proj/emulator']
import ours_short_search as o, files
D, S = o.DEPTH, o.SUBJECT
GOAL, WISH, LAST = 4 * 12, 4 * 24, 4 * 26           # in w of ultratrack/follow/wait.c
with open('/proj/work/emu-out/' + source, 'rb') as f:
    jobs = pickle.load(f)
s = o.Run(); s.quiet = True
s.say = lambda *a: None
s.c.write(o.CHOICE, [0])
c, w, out = s.c, s.sym['w'], []
o.held(s)
base = c.word(w + GOAL, 'i')
assert base == S, base
now = {}
def blocks(at):
    if 'values' not in now: return [.3] * 49
    k = min(int(abs(at - S) / D / 2.5), 4)
    now['at'].append((at - S) / D)
    v = now['values'][k]
    return [v[5 * (i // 7) + i % 7] if i < 35 and i % 7 < 5 else 0 for i in range(49)]
s.lens.blocks = blocks
def plan(core):
    if now.get('way') and c.word(w + WISH, 'i') == 10 * D:
        c.write(w + WISH, struct.pack('<i', 10 * D * now['way'])); now['begun'] = True
s.stops[0x17b72f0] = plan
def ended(core):
    r = s.now
    if c.word(r + 4, 'B') > 6 and now.get('begun') and 'out' not in now:
        u = lambda off: c.word(r + off, 'h')
        depths = lambda v: (v - S) / D
        scan = c.word(o.SCAN)
        now['out'] = dict(points=[(c.word(r + 0xdc + 20 * k, 'B'), depths(u(0xde + 20 * k))) for k in range(25)], peak=depths(u(0x4b2)), pick=c.word(r + 0xe, 'B'), output=now['output'],
                          found=c.word(scan + 0x8c, 'B') == 0 and c.word(scan + 0x160, 'B') == 1, at=now['at'])
    o.Run.result(s, core)
s.stops[0x1769a44] = ended
with open(os.path.join(files.BUILT, 'follower.asm')) as f:            # where our on_track() goes on after Fuji's tracker: what that has chosen is still there
    back = re.search(r'<on_track>:\n(?:.*\n)*?.*<track>\n\s*([0-9a-f]+):.*\n\s*([0-9a-f]+):', f.read())[2]
def tracked(core): now['output'] = (c.word(s.now + 0x1572, 'h') - S) / D
s.stops[int(back, 16)] = tracked

began = time.time()
for n, (way, values) in enumerate(jobs):
    now.clear(); now.update(way=way, values=values, at=[])
    c.write(w + LAST, struct.pack('<I', c.word(w + LAST) - 4000 & 0xffffffff))
    s.ask(1)
    end = c.ms + 700
    while 'out' not in now and c.ms < end: s.run(10)
    out.append(now.get('out'))
    c.write(w + GOAL, struct.pack('<i', S))
    now.pop('values')
    end = c.ms + 700
    while c.ms < end and not (abs(s.lens.now() - S) < 2 and s.records[-1][1] < 7): s.run(10)
    s.run(90); s.lens.log.clear(); s.records[:-1] = []
    if n % 50 == 49:
        print(n + 1, f'{time.time() - began:.0f} s', sum(o is None for o in out), 'without an end', flush=True)
        with open('/proj/work/emu-out/' + result, 'wb') as f: pickle.dump(out, f)
with open('/proj/work/emu-out/' + result, 'wb') as f: pickle.dump(out, f)
print(len(out), f'{time.time() - began:.0f} s', sum(o is None for o in out), 'without an end; failure', c.b.failure())
