"""Birds that turn, flocks and swarms in the sky, followed by hand with the 55-200 at 156 to 200 mm. MODELLED, not camera images.

frames(seed, kind, span, shake) -> [chase.Frame] at 60 a second, 5 s; x, y is the middle of the body. Cases of ultratrack/sim/rebuild/bench.py: bird:KIND:SPAN:SHAKE.
kind: turns (one gull: at least three turns, one of them back, and a dive), flock (5 to 20 like gulls on their own ways, one passes about twice as near),
swarm (45 to 70 small dark birds that fly together, before a sky with more contrast). span: pixels of 640 with the wings spread, at the distance of the followed bird.

What it is made of (birds.py has one bird of one look in the picture's plane, at 35 mm):
- Each bird flies in space and is seen from below, 10 to 40 degrees up. It turns as anything that flies must: rate = 9.8 tan(bank) / speed. So a gull at 8 m/s with the wings
  60 degrees down turns 122 degrees a second, and back takes 1.5 s. Seen from the side its place slows down, stands, and goes back; what changes quickly is its *look*: from an edge to
  the whole area of the wings, from the dark upper side to the light one below.
- Speeds, metres a second: gulls 6.5 to 11 through the air (black-headed gull 9 to 11, herring gull 10 to 12 on their way, slower over food or in circles: Pennycuick's and
  Bruderer's tables, from memory, not looked up), small dark birds (jackdaws) 10 to 13; wind up to 4 on top. Bank up to 65 degrees, rolled at up to 250 degrees a second: ASSUMED.
- 97 pixels a degree at 200 mm (17 at 35 mm, birds.PX): the hand's tremor (ultratrack/scene/hand.py, measured on a film without a stabiliser) moves the picture that much more. The
  lens's stabiliser and the second hand leave `shake` of it: .2 (stabiliser works well: 58 pixels for a jolt become 12) or .5. Which is right is NOT KNOWN.
- The photographer sees where the bird goes 0.15 to 0.25 s late, loses it at every turn and catches up.
- Tones and sizes as in photographs of gulls: sky 85 to 175 bright with soft clouds (5 % to 95 %: 12 levels up and down), wings darker than the sky above and
  below, body and belly near the sky's own brightness, everything a little out of focus.
Not in it: leaves, the picture turning about its axis, gaps in live view while a photo is taken, changes of exposure.
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
import birds, chase, hand, score
from chase import Frame, W, H

KINDS = 'turns', 'flock', 'swarm'
STEP = 5                                # ms
LENGTH = 5000
G = 9.8
rad = np.radians

class Bird:
    """One flight in space, metres: right, up, away; from the point where it starts. Headings: 0 to the right, 90 degrees away."""
    def __init__(s, rng, kind, metres, length, heading, home=None, start=(0, 0, 0)):
        n = length // STEP + 60
        s.t, s.metres = np.arange(n) * STEP, metres
        dt = STEP / 1000
        cruise = rng.uniform(10, 13) if kind == 'swarm' else rng.uniform(6.5, 9.5) if kind == 'turns' else rng.uniform(7, 11)
        v, psi, climb, bank = cruise, heading, rng.uniform(-.1, .1), 0.
        wish, up, most, s.turns = psi, 0., rad(55), []
        # what it does next, and when
        if kind == 'turns':
            plan, t = [], rng.uniform(200, 500)
            sizes = [rng.uniform(150, 190), rng.uniform(50, 100), rng.uniform(60, 120)] + [rng.uniform(60, 180) for _ in range(3)]
            order = list(rng.permutation(3)) + [3, 4, 5]
            dive = rng.integers(0, 2)
            for k, i in enumerate(order):
                plan.append(('turn', rng.choice((-1, 1)) * rad(sizes[i])))
                if k == dive:
                    plan.append(('dive', -rad(rng.uniform(40, 65))))
            next_at = t
        else:
            plan, next_at = None, rng.uniform(0, 900)
        pull = 0
        p, out = np.array(start, float), []
        for k in range(n):
            now = k * STEP
            if now >= next_at:
                if plan is None:                    # wander, and back when far from the others
                    away = p - home(now) if home else np.zeros(3)
                    far = np.hypot(away[0], away[2])
                    if kind == 'swarm':
                        wish = heading + rng.normal(0, .5) + .6 * np.sin(now / 1500)
                    elif far > 6 and rng.random() < .8:
                        wish = np.arctan2(-away[2], -away[0]) + rng.normal(0, .5)
                    else:
                        wish = wish + rng.normal(0, 1.4)
                    up, most = np.clip(rng.normal(0, .3) - .06 * away[1], -.8, .5), rad(rng.uniform(35, 65))
                    next_at = now + rng.uniform(400, 1500)
                elif plan and abs(wish - psi) < .4:
                    what, much = plan.pop(0)
                    if what == 'turn':
                        s.turns.append(much)
                        wish, most = wish + much, rad(rng.uniform(50, 65))
                        next_at = now + rng.uniform(100, 400)
                    else:
                        up, pull = much, now + rng.uniform(600, 900)
                        next_at = now + rng.uniform(100, 500)
            if pull and now > pull:
                up, pull = rng.uniform(0, .4), 0
            miss = wish - psi if plan is not None else (wish - psi + np.pi) % (2 * np.pi) - np.pi
            bank += np.clip(np.clip(1.8 * miss, -most, most) - bank, -rad(250) * dt, rad(250) * dt)
            climb += np.clip(up - climb, -2 * dt, 2 * dt)
            v = np.clip(v + (-.7 * G * np.sin(climb) - (v - cruise) / 2) * dt, 5, 20)
            psi += np.clip(G * np.tan(bank) / v, -5, 5) * dt
            p = p + dt * v * np.array([np.cos(climb) * np.cos(psi), np.sin(climb), np.cos(climb) * np.sin(psi)])
            out.append((*p, psi, climb, bank, v))
        out = np.array(out)
        s.place, s.heading, s.climb, s.bank, s.speed = out[:, :3], out[:, 3], out[:, 4], out[:, 5], out[:, 6]
        rate, phase = (rng.uniform(5.5, 7) if kind == 'swarm' else rng.uniform(2.8, 3.6)), rng.uniform(0, 2 * np.pi)
        beats = np.clip(1.6 * np.sin(s.t / rng.uniform(300, 600) + rng.uniform(0, 6)) + .6 + 1.5 * np.sin(s.climb) - .8 * (np.abs(s.bank) > rad(40)), .05, 1)
        s.phase, s.beats = phase + 2 * np.pi * rate * s.t / 1000, beats
        s.tones = rng.normal(0, 1, 3)
        s.blur = abs(rng.normal(0, .7))

    def at(s, t):
        k = np.clip(t / STEP, 0, len(s.t) - 1.001)
        i, f = int(k), k - int(k)
        mix = lambda a: a[i] * (1 - f) + a[i + 1] * f
        return mix(s.place), mix(s.heading), mix(s.climb), mix(s.bank), mix(s.phase), mix(s.beats)

def quilt(rng, n, cell):
    """Noise that repeats after n pixels, 0 on average, about 1 strong."""
    m = n // cell
    a = rng.normal(0, 1, (m, m))
    x = np.arange(n) / cell
    i, f = x.astype(int), x - x.astype(int)
    f = f * f * (3 - 2 * f)
    a = a[i % m] * (1 - f)[:, None] + a[(i + 1) % m] * f[:, None]
    return (a[:, i % m] * (1 - f) + a[:, (i + 1) % m] * f) * 1.8

class World:
    def __init__(s, seed, kind, span, shake=.35, length=LENGTH):
        if kind not in KINDS:
            raise ValueError(kind)
        s.seed, s.kind, s.span, s.length = seed, kind, span, length
        for k in range(30):                     # the press is on a bird that can be seen: at 13 pixels one with the wings seen from the edge is grey on grey
            s.make(np.random.default_rng((seed, 41, k) if k else (seed, 41)), kind, span, shake, length)
            if s.shows():
                break

    def shows(s):
        """Do at least two samples of the 320 wide picture differ from the sky by 12 levels at the press?"""
        t, n = 0, int(s.span)
        cam, (x, y, _) = s.cam(t), s.where(0, t)
        img = birds.tiled(s.clouds, np.arange(W) + cam[0], np.arange(H) + cam[1]).astype(np.float32)
        before = img[..., 0].copy()
        s.draw(img, 0, np.array([0., 2, 4]))
        d = (img[..., 0] - before).reshape(H // 2, 2, W // 2, 2).mean((1, 3))
        return (np.abs(d) >= 12).sum() >= 2

    def make(s, rng, kind, span, shake, length):
        s.metres = .7 if kind == 'swarm' else rng.uniform(1.0, 1.4)
        s.px = birds.PX * rng.uniform(156, 200) / 35                    # pixels a degree
        s.far = s.metres / rad(span / s.px)
        s.up = rad(rng.uniform(10, 40))                                 # how high they stand
        s.scale = span / s.metres                                       # pixels a metre at that distance
        s.wind = rng.uniform(0, 4) * np.array([rng.choice((-1, 1)), 0, 0]) + rng.normal(0, .5, 3) * (1, 0, 1)
        # the followed one crosses the picture more often than it flies towards the camera or away
        heading = rng.choice((0, np.pi)) + rng.uniform(-.7, .7)
        s.birds = [Bird(rng, kind, s.metres, length, heading, home=lambda t: np.zeros(3))]
        if kind == 'flock':
            s.flock(rng, int(rng.integers(5, 21)))
        elif kind == 'swarm':
            s.birds[0].blur = rng.uniform(0, .5)
            for _ in range(int(rng.integers(44, 70))):
                s.birds.append(Bird(rng, kind, s.metres * rng.uniform(.9, 1.1), length, heading + rng.normal(0, .3), start=s.free(rng, 640, 420, 25)))
        s.camera(rng, shake)
        s.sky(rng)

    def free(s, rng, wide, high, apart):
        """A place to start, in pixels around the followed bird but not on it, as a place in space."""
        while True:
            x, y = rng.uniform(-wide, wide), rng.uniform(-high, high)
            if np.hypot(x, y) > apart:
                return x / s.scale, y / s.scale, rng.uniform(-8, 8)

    def flock(s, rng, n):
        for k in range(1, n):
            near = k == 1
            for _ in range(200):
                b = Bird(rng, 'flock', s.metres * rng.uniform(.92, 1.08), s.length, rng.uniform(0, 2 * np.pi), start=s.free(rng, min(380, 9 * s.span), min(230, 6 * s.span), 1.5 * s.span),
                         home=lambda t: np.zeros(3))
                if near:                            # one flies past, 1.8 to 2.8 times as near, in front of the followed bird or close to it
                    b.nearer = rng.uniform(1.8, 2.8)
                    t = rng.uniform(.25, .85) * s.length
                    b.place = b.place + s.birds[0].at(t)[0] * (1 / b.nearer, 1 / b.nearer, 0) - b.at(t)[0] * (1, 1, 0) + rng.normal(0, .5 * s.metres, 3) * (1, 1, 0)
                    b.blur += 1.5
                s.birds.append(b)
                if all(np.hypot(*(s.seen(k, t)[0] - s.seen(0, t)[0])) > 1.2 * s.span for t in (0, 60, 120)):
                    break
                s.birds.pop()

    def seen(s, k, t):
        """(place in pixels from the middle of the sky, larger than at the usual distance by)."""
        b = s.birds[k]
        p = b.at(t)[0] + s.wind * t / 1000 * (1 if k != 1 or s.kind != 'flock' else 1 / getattr(b, 'nearer', 1))
        y, z = p[1] * np.cos(s.up) - p[2] * np.sin(s.up), p[1] * np.sin(s.up) + p[2] * np.cos(s.up)       # up in the picture, and away
        k = getattr(b, 'nearer', 1) / max(1 + z / s.far * getattr(b, 'nearer', 1), .2)
        return np.array([p[0], -y]) * s.scale * k, k

    def camera(s, rng, shake):
        n = s.length // STEP + 60
        way = np.array([s.seen(0, k * STEP)[0] for k in range(n)])
        v = np.gradient(way, STEP, axis=0)
        late = int(rng.uniform(150, 250) / STEP)
        cam, pace = np.zeros((n, 2)), v[0].copy()
        cam[0] = way[0] + rng.normal(0, 25, 2)
        aim = cam[0] - way[0]
        for k in range(1, n):
            o = max(k - late, 0)
            pace += (v[o] + .003 * (way[o] + aim - cam[max(o, 0)]) - pace) * STEP * .01
            cam[k] = cam[k - 1] + pace * STEP
        h = hand.Hand(s.seed, strength=shake)
        s.path = cam + np.array([h.tremor(k * STEP / 1000)[:2] for k in range(n)]) * s.px

    def cam(s, t):
        k = np.clip(t / STEP, 0, len(s.path) - 1.001)
        return s.path[int(k)] * (1 - k % 1) + s.path[int(k) + 1] * (k % 1)

    def where(s, k, t):
        """(x, y in the picture, span) of bird k."""
        at, larger = s.seen(k, t)
        return np.array([*(at - s.cam(t) + (W / 2, H / 2)), larger * s.scale * s.birds[k].metres])

    def sky(s, rng):
        strong = 2.2 if s.kind == 'swarm' else 1.
        s.light = rng.uniform(95, 172)
        big, mid, small = quilt(rng, 1024, 256), quilt(rng, 1024, 64), quilt(rng, 1024, 16)
        y = strong * (rng.uniform(5, 9) * big + rng.uniform(1, 2) * mid + .6 * small)
        c = quilt(rng, 1024, 256)
        s.clouds = np.stack([s.light + y, 128 + rng.uniform(-3, 2) + 1.5 * c + .05 * y, rng.uniform(130, 138) - 2 * c - .05 * y], 2)
        s.sun = np.array([rng.choice((-1, 1)) * .8, rng.uniform(-.2, .3), rng.uniform(-.5, .5)])          # low in the evening

    def draw(s, img, k, times):
        """Bird k on the picture, the mean over the times of the exposure. Returns the part and how much it covers there."""
        b = s.birds[k]
        x0, y0, span = s.where(k, times[len(times) // 2])
        blur = b.blur * (1 if span > 20 else .5)
        r = int(.62 * span + blur + 4 + max(np.abs(s.where(k, t)[:2] - (x0, y0)).max() for t in (times[0], times[-1])))
        xa, xb, ya, yb = max(int(x0) - r, 0), min(int(x0) + r + 1, W), max(int(y0) - r, 0), min(int(y0) + r + 1, H)
        if xa >= xb or ya >= yb:
            return None
        y, x = np.mgrid[ya:yb, xa:xb].astype(np.float32)
        turns = np.arange(len(times)) * 2.4
        cover, colour = np.zeros(x.shape, np.float32), np.zeros((*x.shape, 3), np.float32)
        for t, a, e in zip(times, turns, np.sqrt((np.arange(len(times)) + .5) / len(times))):
            u, v, span = s.where(k, t)
            left = np.ones(x.shape, np.float32)
            for part, tone in s.shape(b, t, span):
                c = left * part(x - u - blur * e * np.cos(a), y - v - blur * e * np.sin(a))
                left, cover, colour = left - c, cover + c, colour + c[..., None] * tone
        colour /= np.maximum(cover, 1e-6)[..., None]
        cover = np.minimum(cover / len(times), 1)
        p = np.s_[ya:yb, xa:xb]
        img[p] += cover[..., None] * (colour - img[p])
        return p, cover

    def shape(s, b, t, span):
        """[(coverage of (x, y) from the body's middle, tone)], the front one first."""
        _, psi, climb, bank, phase, beats = b.at(t)
        f = np.array([np.cos(climb) * np.cos(psi), np.sin(climb), np.cos(climb) * np.sin(psi)])
        level = np.array([np.sin(psi), 0, -np.cos(psi)])                                # to its right
        over = np.cross(level, f) * (1 if np.cross(level, f)[1] > 0 else -1)
        # a positive bank makes psi grow: it leans to its left, where psi grows to
        right, over = level * np.cos(bank) + over * np.sin(bank), over * np.cos(bank) - level * np.sin(bank)
        across, sees = np.array([[1, 0, 0], [0, -np.cos(s.up), np.sin(s.up)]]), np.array([0, np.sin(s.up), np.cos(s.up)])
        flat = lambda p: across @ p * span
        beat = np.sin(phase) * beats
        inner, outer = .18 + .65 * beat, -.12 + .9 * np.sin(phase - .7) * beats
        L, dark = s.light, s.kind == 'swarm'
        out = []
        for side in (1, -1):
            d1, d2 = (right * side * np.cos(a) + over * np.sin(a) for a in (inner, outer))
            sweep = .04 + .05 * (1 - beats)
            wrist, tip = d1 * .2 + f * .05, d1 * .2 + d2 * .3 - f * sweep
            for (p, q, wp, wq, d) in ((np.zeros(3) + f * .03, wrist, .075, .06, d1), (wrist, tip, .06, .014, d2)):
                n = over * np.cos(inner if d is d1 else outer) - right * side * np.sin(inner if d is d1 else outer)
                below = n @ sees > 0
                lit = max((n if not below else -n) @ s.sun, 0)
                tone = (.16 if dark else (.60 if below else .44) + .25 * lit + .04 * b.tones[0]) * L
                corners = [flat(v) for v in (p + f * wp, q + f * wq, q - f * wq, p - f * wp)]
                out.append((outline(corners, .010 * span), (tone, 121 if not dark else 126, 133 if not dark else 130)))
        lit = max(-over @ s.sun, 0) + abs(right @ s.sun) * .5
        tone = .15 * L if dark else (.80 + .30 * lit + .08 * b.tones[1]) * L
        tail, head = flat(-f * .19), flat(f * .17)
        body = lambda x, y: birds.capsule(x, y, tail, head, .022 * span + .15, .045 * span + .15)
        return [(c, np.array(tone, np.float32)) for c, tone in [(body, (tone, 122 if not dark else 126, 135 if not dark else 130)), *out[0::2], *out[1::2]]]

    def picture(s, t, exposure, noise):
        """(image, how much of the followed bird's body nearer ones hide)."""
        cam = s.cam(t)
        img = birds.tiled(s.clouds, np.arange(W) + cam[0], np.arange(H) + cam[1]).astype(np.float32)
        hidden, mine = 0., None
        for k in sorted(range(len(s.birds)), key=lambda k: s.seen(k, t)[1]):
            a, b = s.where(k, max(t - exposure / 2, 0)), s.where(k, t + exposure / 2)
            size = max(a[2], b[2])
            if not (-size < b[0] < W + size and -size < b[1] < H + size):
                continue
            n = int(np.clip(np.hypot(*(a - b)[:2]) / 1.5 + s.birds[k].blur * 2, 3, 7))
            got = s.draw(img, k, np.maximum(np.linspace(t - exposure / 2, t + exposure / 2, n), 0))
            x, y, _ = s.where(0, t)
            if k and mine and got and 0 <= x < W and 0 <= y < H:
                p, cover = got
                j, i = int(y) - p[0].start, int(x) - p[1].start
                if 0 <= j < cover.shape[0] and 0 <= i < cover.shape[1]:
                    hidden = max(hidden, float(cover[j, i]))
            mine = mine or k == 0
        rng = np.random.default_rng((s.seed, int(t * 1000), 43))
        i, j = rng.integers(0, 200, 2)
        img += noise * GRAIN[j:j + H, i:i + W][:, ::rng.choice((-1, 1))]
        return np.clip(img + .5, 0, 255).astype(np.uint8), hidden

GRAIN = np.random.default_rng(42).normal(0, 1, (H + 200, W + 200, 3)).astype(np.float32)

def outline(corners, thick):
    """Coverage of a four-cornered thing, at least so thick (half, pixels) when it is seen from the edge."""
    c = np.array(corners)
    axis = c[1] + c[2] - c[0] - c[3]
    axis = axis / max(np.hypot(*axis), 1e-6)
    low, high = (c @ axis).min(), (c @ axis).max()              # from the edge its sides are parallel and never meet
    if np.sum(c[:, 0] * np.roll(c[:, 1], -1) - c[:, 1] * np.roll(c[:, 0], -1)) < 0:
        c = c[::-1]
    def f(x, y):
        d = np.full(x.shape, 1e3, np.float32)
        for a, b in zip(c, np.roll(c, -1, 0)):
            e = b - a
            n = np.hypot(*e)
            if n > 1e-3:
                d = np.minimum(d, ((y - a[1]) * e[0] - (x - a[0]) * e[1]) / n)
        along = x * axis[0] + y * axis[1]
        return np.clip(np.minimum(d, np.minimum(along - low, high - along)) + thick + .4, 0, 1)
    return f

def frames(seed, kind='turns', span=45, shake=.35, length=LENGTH, rate=60, exposure=8., noise=2.5):
    w, out = World(seed, kind, span, shake), []
    for t in np.arange(0, length - 1e-6, 1000 / rate):
        img, hidden = w.picture(t, exposure, noise)
        x, y, size = w.where(0, t)
        inside = 5 < x < W - 5 and chase.BAND + 5 < y < H - chase.BAND - 5
        out.append(Frame(img, int(round(t)), x, y, max(.5 * size, 16), bool(inside and hidden < .5)))
    return out

def others(seed, kind, span, shake, times):
    """The other birds at these times: [[(x, y, span)]]."""
    w = World(seed, kind, span, shake)
    return [[w.where(k, t) for k in range(1, len(w.birds))] for t in times]

# ---------------------------------------------------------------------------------------------------
LOST_FOR = 200                          # ms not on the bird: then it is lost; as long on it again: back

def marks(truth, places, others, band=chase.BAND):
    """truth: (ms, x, y, size, visible); places: (x, y, seen) per frame.
    on / edge / wait / other / sky: shares of the frames in which the bird is well inside the picture (score.EDGE) and to be seen: on it (as near as score.py wants it), on its
    wing (within half its span), says that it isn't seen, on another bird
    (closer to it than half its span), on nothing. until: ms from the press until it is lost, None if never. how: what the loss was. back: found again after the first loss, share of
    the later frames on it: after."""
    m, state = score.EDGE, []
    for (t, x, y, size, visible), (u, v, seen), o in zip(truth, places, others):
        if not (visible and m <= x <= W - m and band + 16 <= y <= H - band - 16):
            state.append(None)
            continue
        if not seen:
            state.append('wait')
        elif np.hypot(u - x, v - y) <= min(score.LIMIT, size / 2):
            state.append('on')
        else:
            state.append('edge' if np.hypot(u - x, v - y) <= size else 'other' if any(np.hypot(u - a, v - b) <= max(c / 2, 6) and np.hypot(u - a, v - b) < np.hypot(u - x, v - y) for a, b, c in o) else 'sky')
    known = [(t[0], s) for t, s in zip(truth, state) if s]
    out = {k: sum(s == k for _, s in known) / max(len(known), 1) for k in ('on', 'edge', 'wait', 'other', 'sky')}
    until = since = how = back = None
    good = None
    for t, s in known:
        if s in ('on', 'edge'):
            since, good = None, t if good is None else good
            if until is not None and not back and t - good >= LOST_FOR:
                back = True
        else:
            since, good = t if since is None else since, None
            if until is None and t - since >= LOST_FOR:
                until, how = since, s
    later = [s == 'on' for t, s in known if until is not None and t > until]
    return dict(out, until=until, how=how, back=bool(back), after=float(np.mean(later)) if later else None, frames=len(known))
