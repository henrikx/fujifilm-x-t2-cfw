#!/usr/bin/env python3
"""The log together with stripes by the counts (docs/card-log.md): the made-up statistics of emulator/zebra.py RAW, IMAGE QUALITY FINE and RAW by hand, and then a record of three moments: stripes; live view
brighter than the photo to come, so none; and the photo. What the text says is compared with the memory of mods/highlight/. The file: work/emu-out/log-raw.txt

  ALL_BUILT=work/all-locked-highlight-zebra-log-long emulator/python.sh all/try_log_raw.py"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'emulator')); sys.argv = [sys.argv[0], 'RAW']
with open(os.path.join(HERE, '..', 'emulator', 'zebra.py')) as f: source = f.read()
begin, _ = source.split("    if CASE.startswith('HELD'):\n        import af_on"); begin = begin.replace('600 - 45)', '600 - DARKER)')
assert '600 - DARKER)' in begin
DARKER = 45
__file__ = os.path.join(HERE, '..', 'emulator', 'zebra.py')
exec(compile(begin, 'emulator/zebra.py', 'exec'))
import camera, files
def text(): return bytes(c.b.card_read('sd', '/XT2STATE.TXT')) if '/XT2STATE.TXT' in json.dumps(json.loads(c.b.card_tree('sd', None))) else b''
def blocks(): return [x.decode('ascii') for x in re.split(rb'(?=XT2 STATE )', text()) if x]
def line(b, name): return {k: v for k, v in (x.split('=') for x in re.search(rf'^{name} (.*)\r$', b, re.M)[1].split())}
def zones_of(b, name):
    m = re.search(rf'^{name}\r\n((?:[\d ]+\r\n){{8}})', b, re.M); return [int(x) for x in m[1].split()] if m else [0] * 64
def at_rest(b):
    """Those at rest. The emulated exposure hunts, so the difference is another one each time; it has to be that of the numbers beside it."""
    out = [x.split() for x in re.findall(r'^L (.*)\r$', b.split('\nOTHER ')[0], re.M)]; known = [[int(v) for v in x] for x in out if '-' not in x]
    check(f'{len(known)} of {len(out)} looks have all numbers, and the difference is right', len(known) > 20 and all(x[2] == x[4] - x[5] - x[7] + x[8] for x in known)); return out
def record(what):
    n = len(blocks()); t.keys('menu'); t.run(1500); c.half_press(); t.run(300); c.half_press(False); t.run(5000); c.write(ALERT, b'\1'); t.run(2000)
    now = blocks(); check(f'{what}: one record', len(now) == n + 1); print(now[-1][:1500]); return now[-1]
high = files.symbols('mod-highlight')
for at in (0x1192a0d, 0x1194131, 0x12207dd): c.write(at, b'\0')
t.run(4000)        # ticked; by hand: try_log.py
share = [struct.unpack('<64H', c.read(high['given'] + 8 + 128 * k, 128)) for k in range(3)]; fresh = struct.unpack('<198I', c.read(high['fresh'], 792)); print('fresh', fresh[0], fresh[193:])
a = record('stripes'); look = at_rest(a)[-1]
check(f'the zones {sorted(zones)} and no others have a share', {k for k, x in enumerate(zones_of(a, 'SHARE G')) if x} == zones == {k for k, x in enumerate(zones_of(a, 'LAST G')) if x})
check('the shares are those in memory', [zones_of(a, f'SHARE {x}') for x in 'RGB'] == [list(x) for x in share])
check(f'WHY 0, counted, limit of ours: {line(a, "COUNT")}', line(a, 'COUNT')['WHY'] == '0' and int(line(a, 'COUNT')['COUNTED']) < 2000 and int(line(a, 'COUNT')['OURS']) > 0 and line(a, 'COUNT')['BRIGHT'] == '0')
check(f'nothing against it: {look}', look[1] == '0'); check('RAW and JPEG, stripes by the counts', line(a, 'SET')['RAW'] == '1' and line(a, 'ZEBRA')['BY'] == '2' and line(a, 'ZEBRA')['ALERT'] == '1')
DARKER = -60; t.run(5000)
b_ = record('live view brighter'); look = at_rest(b_)[-1]
check(f'the reason is that: {look}, {line(b_, "COUNT")}', look[1] == '1' and min(int(x[2]) for x in at_rest(b_) if x[2] != '-') < -5 and line(b_, 'COUNT')['BRIGHT'] == '1' and int(line(b_, 'COUNT')['GIVEN']) > 2000 and {k for k, x in enumerate(zones_of(b_, 'LAST G')) if x} == zones)
n = len(blocks()); c.half_press(); t.run(1000); c.pin(camera.S2, False); t.run(300); c.pin(camera.S2, True); c.half_press(False); t.run(5000)
now = blocks(); check('the photo: one record', len(now) == n + 1); p = re.search(r'^PHOTO (.*)\r$', now[-1], re.M); print(p and p[0]); print(now[-1][-900:])
check('with its number, RAW and JPEG, and the reason before the press', bool(p) and p[1].split()[1:3] == ['1', '3'] and p[1].split()[6] == '1')
with open(os.path.join(camera.OUT, 'log-raw.txt'), 'wb') as f: f.write(text())
overlay, commands = t.start.flash(); check('no flash', not any(overlay) and not commands and c.b.failure() == 'null')
print('bad' if bad else 'good'); sys.exit(bool(bad))
