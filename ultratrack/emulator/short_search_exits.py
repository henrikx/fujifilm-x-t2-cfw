"""A short search (short_search.py) that is broken off, or followed by Fuji's own work: which plans come after it, where the lens goes, whether the
camera takes a picture with AF-C priority FOCUS.
  emulator/python.sh ultratrack/emulator/short_search_exits.py release|again|full|full-release|on|successor|guard-none|guard-stay MS_AFTER_THE_REQUEST"""
import os, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'emulator')]
import camera, watch
from lens import Lens
import short_search as short
STATUS, PRIORITY = 0x10c7600, 0x10c8900
what, at = sys.argv[1], float(sys.argv[2])
c = camera.Camera(picture='work/emu-py/frames/chart.bmp')
c.run(16000); watch.choose_tracking(c)
if what.startswith('full'):
    c.write(PRIORITY, [what == 'full'])
where = [3000]
lens = Lens(c, 4000, contrast=lambda x: .1 + .9 / (1 + ((x - where[0]) / 330) ** 2))
c.half_press()
while c.word(short.STATE) != 16:
    lens.run(1)
lens.run(8)
told = 1
if what == 'successor':                     # nothing found in the short range, and what Fuji does then
    where[0] = 8000
else:
    where[0] += 200
start, lens.log[:] = c.ms, []
search = short.Search(c, lens, told)
search.alone = what != 'successor'
search.guard = {'guard-none': 'none', 'guard-stay': 'stay'}.get(what)              # what a later request by contrast gets instead of Fuji's plan
stops = short.show(c, lens, start)
stops[short.PLANNED] = search.planned
del stops[0x176c760]
def say(text):
    print(f'{c.ms-start:7.0f} {text}: lens {round(lens.now())} state {c.word(short.STATE)} status {c.word(STATUS, "B")} priority {c.word(PRIORITY, "B")}', flush=True)
lens.run(at, stops)
say(what)
try:
    if what in ('release', 'again'):
        c.half_press(False); lens.run(200, stops); say('200 ms later')
    if what == 'again':
        c.half_press(); lens.run(700, stops)
    if what.startswith('full'):
        c.pin(camera.S2, False)
    lens.run(500, stops)
except Exception as e:
    say('THE PICTURE IS BEGUN (the emulator ends here)' if 'icture' in str(e) or what.startswith('full') else str(e)[:200])
say('end')
for t, name, v in lens.log:
    print(f'{t-start:7.0f} lens: {name} {v}')
print('failure', str(c.b.failure())[:200])
