"""Fuji's contrast scan made a short one around the present distance: the changes are written by the debugger here,
where firmware code would be hooked in. One run a line of the arguments: CHANGE of the subject's distance in depths of field at f/2 (+ nearer),
TOLD the direction the search is given (1 nearer, -1 farther, 0 Fuji's own scan), REACH and STEP in depths, WIDTH of the contrast's peak at half height
to one side, LOW the contrast far away from it (1: flat), NOISE of each reading, BEHIND a second, equally strong peak so many depths farther.
  emulator/python.sh ultratrack/emulator/short_search.py CHANGE,TOLD[,REACH[,STEP[,WIDTH[,LOW[,NOISE[,BEHIND]]]]]] ...   (LONG=1: every sample)"""
import os, random, struct, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'emulator')]
import camera, watch
from lens import Lens

PLAN, KIND = 0x1b31870, 0x1c27848               # the plan being made; the kind of the running one
SCAN = 0x1c27840                                # pointer to the running scan: the plan's first 0x1ac bytes, then its results
PLANNED, MOTION = 0x17b72f4, 0x18013a4          # after Fuji's plan is made; Fuji's 'how the lens will move' for a plan
DEPTH, INTERVAL = 40, 0x1b48178
STATE = 0x1c6d8a0

class Search:
    """told: direction, 0 off; reach and step in depths of field."""
    def __init__(s, c, lens, told, reach=10, step=2.5, log=print):
        s.c, s.lens, s.told, s.reach, s.step, s.log, s.calls = c, lens, told, reach, step, log, 0
        s.running, s.alone, s.guard = False, True, None

    def planned(s, core):
        c = s.c
        if s.calls and c.reg(core, 'sp') == s.calls:            # back from MOTION
            s.calls = 0
            return
        kind = c.word(PLAN + 1, 'B')
        if c.word(c.word(SCAN) + 1, 'B'):                       # what comes after a scan that found nothing: nothing
            return c.write(PLAN + 1, [3]) if s.running and s.alone else None
        s.running, told, s.told = bool(s.told), s.told, 0       # one time only; every other plan is Fuji's
        if not told and s.guard == 'none':
            return c.write(PLAN + 1, [3])
        if not told and s.guard != 'stay' or kind == 3:
            return
        s.running = True
        way, step = int(told or 1), round(s.step * DEPTH)
        start = round(s.lens.now())
        end = start + way * (round(s.reach * DEPTH) if told else 1)
        speed = step * 1000000 // c.word(INTERVAL)
        c.write(PLAN + 1, [9, way < 0, way < 0])
        c.write(PLAN + 4, struct.pack('<6h', 0, start, start, end, c.word(PLAN + 0xc, 'h'), way * step))
        c.write(PLAN + 0x10, struct.pack('<IHH', speed, step * 10, c.word(PLAN + 0x16, 'H') * step * 10 // max(c.word(PLAN + 0x14, 'H'), 1)))
        c.write(PLAN + 0x1c, struct.pack('<3I', speed, speed, speed))
        s.calls = c.reg(core, 'sp')
        for r, v in ((0, PLAN), (1, speed), (2, 0), (14, PLANNED), (15, MOTION)):
            s.lens.set(core, r, v)

def show(c, lens, start):
    s16 = lambda a: c.word(a, 'h')
    def plan(core):
        P = PLAN
        print(f'{c.ms-start:7.0f} plan: kind {c.word(P+1,"B")} from {s16(P+8)} to {s16(P+10)} step {s16(P+0xe)} why {c.word(0x1b48e08,"B")}', flush=True)
    def sample(core):
        S = c.word(SCAN)
        print(f'{c.ms-start:7.0f} sample {lens.sample[0]:5} {lens.sample[1]:.3f} {c.read(S+0x60,16).hex()}')
    def end(core):
        S = c.word(SCAN)
        print(f'{c.ms-start:7.0f} END: peak {s16(S+0x8e)} result {c.word(S+0x8c,"B")} good {c.read(S+0x160,3).hex()} lens {round(lens.now())}')
    def request(core):
        print(f'{c.ms-start:7.0f} request, lens {round(lens.now())}')
    def result(core):
        print(f'{c.ms-start:7.0f} result {c.read(c.reg(core,"r0"),4).hex()}')
    return {0x176bbcc: plan, 0x176c760: sample, 0x176cd24: end, 0x175a10c: request, 0x1769a44: result}

def run(change, told, reach=10, step=2.5, width=8.25, low=.1, noise=0, behind=0, ms=600, brief=True):
    c = camera.Camera(picture='work/emu-py/frames/chart.bmp')
    c.run(16000); watch.choose_tracking(c)
    where, w = [3000], width * DEPTH
    lens = Lens(c, 4000, contrast=lambda x: 1 / (1 + ((x - 3000) / w) ** 2))
    chance = random.Random(1)
    def contrast(x):
        k = 1 / (1 + ((x - where[0]) / w) ** 2)
        if behind:
            k = max(k, 1 / (1 + ((x - where[0] + behind * DEPTH) / w) ** 2))
        return (low + (1 - low) * k) * (1 + noise * chance.gauss(0, 1))
    start = c.ms
    c.half_press()
    while c.word(STATE) != 16 and c.ms < start + 1500:          # Fuji's first scan
        lens.run(1)
    lens.run(8)
    was = where[0]
    where[0] += round(change * DEPTH)
    lens.contrast = contrast
    print(f'--- change {change:g} told {told:g} reach {reach:g} step {step:g} width {width:g} low {low:g} noise {noise:g} behind {behind:g}: '
          f'subject {was} -> {where[0]}, lens {round(lens.now())}')
    start, lens.log[:] = c.ms, []
    search = Search(c, lens, told, reach, step)
    stops = show(c, lens, start)
    stops[PLANNED] = search.planned
    sample, seen, ended = stops[0x176c760], [], []
    if brief:
        stops[0x176c760] = lambda core: seen.append(lens.sample)
    end = stops[0x176cd24]
    def over(core):
        end(core); ended.append(c.ms)
    stops[0x176cd24] = over
    while not ended and c.ms < start + ms:
        lens.run(1, stops)
    lens.run(1, {a: f for a, f in stops.items() if a == 0x1769a44})
    if brief:
        print('        samples', *(f'{(x-where[0])/DEPTH:.1f}:{k:.2f}' for x, k in seen))
    else:
        for t, what, v in lens.log:
            print(f'{t-start:7.1f} lens: {what} {v}')
    peak = c.word(c.word(SCAN) + 0x8e, 'h')
    print(f'        peak is {(peak-where[0])/DEPTH:+.1f} depths off the subject, {(peak-was)/DEPTH:+.1f} from the start', c.b.failure() or '', flush=True)
    return c, lens

if __name__ == '__main__':
    for a in sys.argv[1:]:
        run(*[float(x) for x in a.split(',')], brief='LONG' not in os.environ)
