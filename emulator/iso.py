#!/usr/bin/env python3
"""The number of AUTO ISO on the screen of the whole camera, next to Fuji's own (docs/iso-in-use.md). In the emulator's container, after LONG_FILE=1 all/build.sh [locked]:

  emulator/python.sh emulator/iso.py stock|ours S|C|CON|MOVIE [locked]      S, C: focus switch; CON: AF-C with SHUTTER AE on, as the camera comes; C: OFF

Each step gives the sensitivity of the automatic exposure (or leaves the firmware's own), and says what the text of the ISO item was and whether the picture of it is the one
of that number. ours: every line has to be good, else the script ends with 1. Pictures: work/emu-out/iso-WHICH-CASE-*.png"""
import collections, os, struct, sys, zlib
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
WHICH, CASE, *REST = sys.argv[1:]; sys.argv = sys.argv[:1]
os.environ['ALL_BUILT'] = os.path.join(ROOT, 'work', 'all-locked-long' if 'locked' in REST else 'all-long')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'card', 'emulator', 'room')]
import camera, files, try_card
READING, HANDLER, SHOW_AGAIN, TEXT_DONE, TEXT = 0x1c21ac4, 0x16058e8, 0x1638a38, 0x2503aa8, 0x2262d54
OURS = WHICH == 'ours'
AF_L, AE_L, REAR_DIAL_CHANNEL = (6, 4), (6, 2), 5
STEPS = {200: 600, 400: 700, 640: 767, 800: 800, 1600: 900, 3200: 1000}
DIAL = {200: 91, 400: 230, 800: 367, 1600: 505, 3200: 643, 'A': 1010}      # of the ISO dial, analog input 5
OFF = 'right/1500 down right/1500 down menu/1700'
SHUTTER_AE = 'menu/1700 left/1300 down*4 down/1300 right/1500 down*3 right/1700 down*10 ' + OFF
PLACE = [files.symbols('mod-iso')[n] for n in ('CODE', 'CODE_END')] if OURS else (0, 0)
IMAGE = files.read('ffboot.bin') if OURS else try_card.loader_from_flash()

class Run:
    def __init__(s):
        s.force, s.texts, s.asked, s.readings, s.bad, s.shapes = None, [], collections.Counter(), collections.Counter(), 0, {}
        s.start = try_card.Start(IMAGE); s.c = c = s.start.c
        for pin, high in zip((9, 10), try_card.FOCUS['S' if CASE in ('S', 'PICTURE') else 'C']):
            c.pin((10, pin), bool(high))
        s.start.stops |= {HANDLER: s.reading, TEXT_DONE: s.text, SHOW_AGAIN: s.again}
        c.b.xpp_adc_input('adc', 5, DIAL['A'])
    def reading(s, core):
        s.readings[s.c.word(READING + 11, 'B')] += 1
        if s.force and s.c.word(READING + 11, 'B') <= 1:
            s.c.write(READING + 12, struct.pack('<h', s.force))
    def text(s, core):
        s.texts.append((round(s.c.ms), s.c.read(TEXT, 8).split(b'\0')[0].decode()))
    def again(s, core):
        s.asked[s.c.reg(core, 'r0'), 'ours' if PLACE[0] <= s.c.reg(core, 'lr') < PLACE[1] or s.c.reg(core, 'lr') == HANDLER + 4 else 'fuji'] += 1
    def run(s, ms): s.start.run(ms)
    def keys(s, names):
        for w in names.split():
            name, _, wait = w.partition('/'); name, _, times = name.partition('*')
            for _ in range(int(times or 1)):
                s.c.key(name); s.run(150); s.c.key(name, False); s.run(int(wait or 600))
    def shape(s):
        """The number on the screen: which points of its place are white."""
        _, _, w, h, rgba = s.c.b.display_frames()[0]
        return bytes(min(rgba[(y * w + x) * 4:(y * w + x) * 4 + 3]) > 240 for y in range(438, 466) for x in range(492, 556))
    def shown(s):
        now = s.shape()
        return [n for n, x in s.shapes.items() if sum(a != b for a, b in zip(x, now)) < 25]
    def step(s, title, number, ms=1200, held=False):
        """number: what has to be there with our build; None: only said."""
        s.force = STEPS.get(number, s.force) if not held else s.force
        s.texts.clear(); s.asked.clear(); s.readings.clear(); s.run(ms)
        name = f'iso-{WHICH}-{CASE}-' + title.replace(' ', '-').replace(',', ''); s.c.screenshot(name)
        now = s.texts[-1][1] if s.texts else None
        same = s.shown()
        good = not OURS or number is None or now == str(number) and (number not in s.shapes or same == [number])
        s.bad += not good
        order = [t for k, (_, t) in enumerate(s.texts) if not k or s.texts[k - 1][1] != t]
        print(f'{s.c.ms / 1000:6.1f} s  {title:34} text {now or "-":6} on the screen {str(*same) if same else "?":5} texts {order} drawn {len(s.texts)}, our wish {s.asked[0x8033, "ours"]}, readings {dict(s.readings)}{"" if good else "   WRONG, not " + str(number)}', flush=True)
    def learn(s):
        """The numbers as the camera draws them for a fixed ISO."""
        for n in 200, 400, 800, 1600, 3200:
            s.c.b.xpp_adc_input('adc', 5, DIAL[n]); s.step(f'dial at {n}', n if not s.shapes else None, 900); s.shapes[n] = s.shape()
            if s.texts[-1][1] != str(n): s.bad += 1; print('   WRONG')
        s.c.b.xpp_adc_input('adc', 5, DIAL['A'])
    def leave(s, ms=3000):
        s.c.half_press(); s.run(400); s.c.half_press(False); s.run(ms)

r = Run(); c = r.c
r.force = STEPS[1600]; r.run(16500)
print('build', os.path.basename(files.BUILT) if OURS else 'Fuji', 'texts from the start:', r.texts[:12])
if OURS and [t for _, t in r.texts if t not in ('800', '1600', 'AUTO')]: r.bad += 1; print('   WRONG text at the start')
if CASE == 'MOVIE':
    low, high = sorted(struct.unpack('<HH', c.read(c.word(camera.CONFIGURATION) + 0x37c0 + 4 * 7, 4))); c.b.xpp_adc_input('adc', 1, (low + high) // 2); r.run(2500)
    for n in 200, 1600: r.step(f'film {n}', n)
    r.force = None; r.step('film, its own', None)
elif CASE == 'PICTURE':                         # the firmware's own numbers all the way: before the press, fixed, and what playback says of the picture
    with open(os.path.join(ROOT, 'work', 'emu-py', 'frames', 'light', 'bright.bmp'), 'rb') as f: scene = f.read()
    r.force = None
    for k in 1, .43, .2:
        c.b.set_scene_picture(bmp=scene[:54] + bytes(min(255, int(x * k)) for x in scene[54:])); r.run(3000); r.step(f'light {k}', None)
        c.half_press(); r.step(f'light {k} half press', None); c.pin(camera.S2, False); r.run(400); c.pin(camera.S2, True); c.half_press(False); r.run(5000)
        r.keys('play/15000'); c.screenshot(f'iso-{WHICH}-{CASE}-picture-{k}'); r.leave(8000)
else:
    r.learn()
    if CASE == 'C':
        r.keys(SHUTTER_AE); r.leave(7000)
    c.b.xpp_adc_input('adc', 6, 1010); r.run(1500); r.step('shutter dial at A', 1600); c.b.xpp_adc_input('adc', 6, 656); r.run(1500)
    for n in 200, 1600, 400, 640: r.step(f'nothing pressed {n}', n)
    c.half_press(); r.step('half press', 640)
    r.step('half press, other light', 3200)
    c.half_press(False); r.step('let go', 3200); r.step('let go, other light', 800)
    c.pin(AE_L, False); r.step('AE-L', 800); c.pin(AE_L, True); r.step('AE-L let go', 1600)
    c.key('back'); r.run(3000); c.key('back', False); r.run(500); r.keys('down*7 right down*2 menu/1200'); r.leave(6000)        # AF-L is AF-ON, as in all/af_on.py
    for k in range(4):                          # BACK also changes what the screen shows: through the information screen back to the usual one
        r.force = 700; r.run(1000)
        if r.shown() == [400]: break
        r.texts.clear(); r.run(1000); c.screenshot(f'iso-{WHICH}-{CASE}-view-{k}'); print('  another view, texts', sorted({t for _, t in r.texts})); r.keys('back/4000')
        if not OURS and k == 2: break
    r.step('before AF-ON', 400)
    c.pin(AF_L, False); r.step('AF-ON', 400); r.step('AF-ON, other light', 1600, 2500); c.pin(AF_L, True); r.step('AF-ON let go', 200)
    r.texts.clear(); r.asked.clear(); steady = [740, 748, 751, 749, 752, 830]; r.force = 740; r.run(1000); r.texts.clear(); r.asked.clear()
    for k in range(60): r.force = steady[k % 6]; r.run(73)
    print('  4.4 s of light that trembles over an edge: texts', collections.Counter(t for _, t in r.texts), 'our wish', r.asked[0x8033, 'ours'])
    if OURS and r.asked[0x8033, 'ours']: r.bad += 1; print('   WRONG')
    r.step('before the menu', 1600); r.keys('menu/1500'); c.screenshot(f'iso-{WHICH}-{CASE}-menu'); r.force = 700; r.leave(); r.step('after the menu', 400)
    r.keys('q/1500'); c.screenshot(f'iso-{WHICH}-{CASE}-q'); r.leave(); r.step('after the Q menu', 3200)
    if CASE == 'S':                             # in AF-C the emulated camera stands still after a picture, also with Fuji's firmware
        c.half_press(); r.run(1000); c.pin(camera.S2, False); r.run(400); c.pin(camera.S2, True); c.half_press(False); r.force = None; r.run(5000); r.step('after a picture', None)
    r.keys('play/15000'); c.screenshot(f'iso-{WHICH}-{CASE}-playback'); r.force = 700; r.texts.clear(); r.leave(100)
    r.run(8000); print('  back from playback, texts', [t for k, t in enumerate(r.texts) if not k or r.texts[k - 1][1] != t[1]]); r.step('after playback', 400)
    c.b.xpp_adc_input('adc', 5, DIAL[200]); r.step('dial at 200', 200); c.b.xpp_adc_input('adc', 5, DIAL['A']); r.texts.clear(); r.force = 1000; r.step('dial at A again', 3200)
print('failure', c.b.failure(), '-', r.bad, 'wrong')
sys.exit(bool(r.bad or c.b.failure() != 'null'))
