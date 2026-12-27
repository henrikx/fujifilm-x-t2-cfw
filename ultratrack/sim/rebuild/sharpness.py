#!/usr/bin/env python3
"""Is it seen in the live view picture that the subject itself goes out of focus? The measure, and a camera for photographs.

  sharpness.py judge FIRST LAST         a search farther: did it find the subject, or what is behind it? Seeds FIRST to LAST - 1
  sharpness.py life FIRST LAST          the same while the subject walks, turns, or the light changes
  sharpness.py visible [SEEDS]          the first question: 1 to 10 depths of field, on details of photographs (photos.py)

A depth of field is the camera's own: 17.3 um of defocus at f/2 and in proportion at others, a blur disc of 8.6 um at every aperture.
"""
import multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scene')]

CIRCLE, SENSOR, FINER = 8.65e-3, 23.6, 4            # mm of blur for a depth; mm across; drawn so much finer than 640 across

def disc(depths, width):
    """Diameter of the blur, pixels of a picture `width` wide."""
    return abs(depths) * CIRCLE * width / SENSOR

def depths(focus, d, number=2., focal=35.):
    """How many depths of field nearer (+) than `focus` metres `d` is."""
    return focal ** 2 / 1000 * (1 / d - 1 / focus) / (number * CIRCLE)

def bessel(x):
    """2 J1(x) / x, what a disc leaves of a wave; the integral over the disc's strips."""
    u = np.sin((np.arange(24) + .5) / 24 * np.pi / 2)
    w = np.cos((np.arange(24) + .5) / 24 * np.pi / 2) ** 2
    return (np.cos(np.asarray(x)[..., None] * u) * w).sum(-1) / w.sum()

def spectrum(fine):
    return np.fft.rfft2(fine)

def waves(n):
    return np.fft.rfftfreq(n) * FINER, np.fft.fftfreq(n)[:, None] * FINER       # a pixel of 640

def soft(f, blur, at=(0, 0), path=None, step=1):
    """The spectrum f (square, FINER) through a blur disc, moved to the right and down by `at`, along `path` (points, for motion), and averaged over a pixel; all in pixels of 640. step: 2 for the picture 320 wide."""
    n = f.shape[0]
    x, y = waves(n)
    r = np.linspace(0, FINER * .75, 400)
    g = f * np.interp(np.hypot(x, y), r, bessel(np.pi * blur * r)) if blur > .05 else f
    points = np.atleast_2d(at) if path is None else np.asarray(path) + at
    g = g * np.mean([np.exp(2j * np.pi * (x * (0 - a) + y * (0 - b))) for a, b in points], 0)
    k = np.sinc(x * step) * np.sinc(y * step)
    return np.fft.irfft2(g * k, (n, n))

def camera(f, blur, at=(0, 0), path=None, step=1):
    return soft(f, blur, at, path, step)[::FINER * step, ::FINER * step]

def fitted(a, b):
    """b - a out of brightness, a shift, a size and the second derivative of their mean: symmetrical, so half a pixel of shift is no blur and the noise of the two cancels.
    -> how much more blurred b is (mean square radius / 4, square pixels: disc diameter ** 2 / 32), what is not explained of b, 0 to 1."""
    m, d = (a + b) / 2, b - a
    c = m[1:-1, 1:-1]
    gx, gy = (m[1:-1, 2:] - m[1:-1, :-2]) / 2, (m[2:, 1:-1] - m[:-2, 1:-1]) / 2
    lap = m[1:-1, 2:] + m[1:-1, :-2] + m[2:, 1:-1] + m[:-2, 1:-1] - 4 * c
    y, x = (np.mgrid[:c.shape[0], :c.shape[1]] - (np.array(c.shape) - 1).reshape(2, 1, 1) / 2) / c.shape[0]
    p = np.stack([lap, gx, gy, x * gx + y * gy, c, np.ones_like(c)]).reshape(6, -1)
    d = d[1:-1, 1:-1].ravel()
    k = np.linalg.solve(p @ p.T + np.diag([1e-3] * 6), p @ d)
    return float(k[0]), float(((d - k @ p) ** 2).sum() / max(((c - c.mean()) ** 2).sum(), 1))

def change(a, b, reach=3, unlike=False):
    """fitted() at the whole-pixel shift that fits best."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    r = reach
    mid = a[r:-r, r:-r] - a.mean()
    n = [((mid - b[r + j:b.shape[0] - r + j, r + i:b.shape[1] - r + i] * 1. + b.mean()) ** 2).sum() for j in range(-r, r + 1) for i in range(-r, r + 1)]
    j, i = divmod(int(np.argmin(n)), 2 * r + 1)
    k = fitted(a[r:-r, r:-r], b[j:b.shape[0] - 2 * r + j, i:b.shape[1] - 2 * r + i])
    return k if unlike else k[0]

def fineness(a, noise=0.):
    """The simple measure: fine detail against coarse, log 2. Needs no picture from before. noise: levels a sample, taken off (4.47 = the root of 20: 4 x 4 + 4)."""
    a = np.asarray(a, float)
    fine = np.abs(4 * a[1:-1, 1:-1] - a[1:-1, 2:] - a[1:-1, :-2] - a[2:, 1:-1] - a[:-2, 1:-1]).mean()
    fine = np.sqrt(max(fine ** 2 - (.8 * 4.47 * noise) ** 2, 0))
    return float(np.log2(max(fine, .01) / max(np.abs(a - a.mean()).mean(), .5)))

# --- the first question
def detail(rng, n, zoom=2.):
    """n x n of FINER from a photographed panorama, brightness; a pixel of the photograph is .75 / zoom of a pixel of 640, so that it is sharp enough."""
    import photos
    names = [*photos.FIRST, *photos.SECOND, *photos.THIRD]
    while True:
        p = photos.panorama(names[rng.integers(len(names))])
        size = int(n * zoom * 22.8 / 17 / FINER) + 2
        u, v = rng.integers(8192 - size), rng.integers(1850, 2500 - size)
        a = p[v:v + size, u:u + size].astype(float) @ (.299, .587, .114)
        at = np.arange(n) * zoom * 22.8 / 17 / FINER
        i, t = at.astype(int), at % 1
        a = a[:, i] * (1 - t) + a[:, i + 1] * t
        a = a[i] * (1 - t[:, None]) + a[i + 1] * t[:, None]
        m = a[n // 4:-n // 4, n // 4:-n // 4]
        if m.std() > 8:                             # else there is nothing that could be blurred
            return a

LEVELS = 0, 1, 2, 3, 5, 7, 10
HANDS = {'still': None, '1/500': .002, '1/125': .008, '1/30': .033}

def paths(rng, seconds, count, off=0):
    """Hand-held, in pixels of 640: where each of `count` frames at 30 a second was during its exposure, about the first one's place."""
    import hand
    h, t0 = hand.Hand(int(rng.integers(1 << 30))), 10 + off
    p = np.array([[np.multiply(h.tremor(t0 + k / 30 + s * seconds)[:2], 17) for s in np.linspace(-.5, .5, 5)] for k in range(count)])
    return p - p[0].mean(0)

def seen(seed):
    """-> rows: hand, noise, width, patch, depths, the two measures; six frames before and six after."""
    rng, out = np.random.default_rng((seed, 71)), []
    f = spectrum(detail(rng, 448))
    for name, seconds in HANDS.items():
        p = paths(rng, seconds, 24) if seconds else np.zeros((24, 1, 2)) + rng.uniform(-.5, .5, (24, 1, 2))
        p = p - np.round(p.mean(1, keepdims=True))                # the tracker follows to the pixel
        for step in 1, 2:
            before = [camera(f, .4, path=q, step=step) for q in p[:6]]
            for n in LEVELS:
                after = [camera(f, np.hypot(.4, disc(n, 640)), path=q, step=step) for q in p[-6:]]
                for noise in 1, 2, 4:
                    a, b = ([np.clip(np.rint(i + rng.normal(0, noise / step, i.shape)), 0, 255) for i in l] for l in (before, after))
                    for size in 32, 64:
                        m, h = 56 // step, size // 2 // step + 4
                        cut = lambda i: i[m - h:m + h, m - h:m + h]
                        out.append((name, noise, 640 // step, size, n, np.median([change(cut(i), cut(j)) for i, j in zip(a, b)]) * step * step,
                                    np.median([fineness(cut(j)) for j in b]) - np.median([fineness(cut(i)) for i in a])))
    return out

def visible(seeds):
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        rows = [r for l in pool.imap_unordered(seen, range(seeds), 2) for r in l]
    for what, k in (('fitted, disc ** 2 / 32', 5), ('fine against coarse, log 2', 6)):
        print(f'\n{what}: median at 0 and its half width (5 to 95 %); then how many are beyond the 95 % of those at 0\n| hand | noise | width | patch | at 0 | ' + ' | '.join(map(str, LEVELS[1:])) + ' |\n|' + '---|' * 11)
        for key in sorted({r[:4] for r in rows}, key=lambda q: (list(HANDS).index(q[0]), *q[1:])):
            v = {n: np.array([r[k] for r in rows if r[:4] == key and r[4] == n]) * (1 if k == 5 else -1) for n in LEVELS}
            limit = np.quantile(v[0], .95)
            print('|', ' | '.join(map(str, key)), f'| {np.median(v[0]):+.3f} +-{(limit - np.quantile(v[0], .05)) / 2:.3f} |', ' | '.join(f'{np.mean(v[n] > limit):.0%}' for n in LEVELS[1:]), '|')

# --- a search farther, and the subject's own sharpness before and after it
def scan(moved, behind, share, width, reach=10., noise=None):
    """Where Fuji's scan says the peak is, depths farther than the start; None: no peak. The curve and the samples of ultratrack/sim/wrong_ask.py."""
    x = 1.25 + 2.5 * np.arange(int(reach / 2.5) + 1)
    peak = lambda at: 1 / (1 + ((x - at) / width) ** 2)
    v = (.1 + (1 - share) * .9 * peak(moved) + share * .9 * peak(behind)) * (1 if noise is None else 1 + noise)
    i = int(v.argmax())
    if not 0 < i < len(v) - 1:
        return None
    a, b, c = v[i - 1:i + 2]
    return float(x[i] + 2.5 * (a - c) / (2 * (a - 2 * b + c)))

def two(near, far, mask, blur_near, blur_far, path, step=1):
    """The subject, cut out by `mask`, before what is behind it."""
    m = camera(mask, blur_near, path=path, step=step)
    return camera(near, blur_near, path=path, step=step) + camera(far, blur_far, path=path, step=step) * (1 - m)

SHUTTERS = {'1/500': .002, '1/125': .008, '1/60': .0167}
MEASURES = 'fit', 'fine 16', 'fine 24', 'fine 32', 'best 16', 'best 24', 'best 32'

def judged(seed):
    """-> rows: shutter, moved, behind, goal, share of the subject in the middle 48 pixels, measures. Both a wrong ask (moved 0) and a right one."""
    rng, out = np.random.default_rng((seed, 72)), []
    subject, back = detail(rng, 448), detail(rng, 448)
    y, x = (np.mgrid[:448, :448] - 224.) / FINER
    rx, ry = rng.uniform(12, 50), rng.uniform(16, 60)               # half axes, pixels of 640
    mask = ((x / rx) ** 2 + (y / ry) ** 2 < 1).astype(float)
    layers = spectrum(subject * mask), spectrum(back), spectrum(mask)
    inside = mask[224 - 96:224 + 96, 224 - 96:224 + 96].mean()
    for moved in 0., float(rng.uniform(3, 9)):
        for _ in range(50):
            behind = moved + rng.uniform(3, 12)
            goal = scan(moved, behind, rng.uniform(.3, .9), rng.uniform(2, 8), noise=rng.normal(0, .02, 5))
            if goal is not None:
                break
        else:
            continue
        noise = float(rng.choice((1, 2, 4)))
        for name, seconds in SHUTTERS.items():
            p = paths(rng, seconds, 24)
            p = p - np.round(p.mean(1, keepdims=True) / 2) * 2
            a, b = ([np.clip(np.rint(i + rng.normal(0, noise / 2, i.shape)), 0, 255) for i in
                     [two(*layers, np.hypot(.4, disc(moved - at, 640)), np.hypot(.4, disc(behind - at, 640)), q, 2) for q in l]] for at, l in ((0, p[:6]), (goal, p[-6:])))
            cut = lambda i, n: i[28 - n // 2:28 + n // 2, 28 - n // 2:28 + n // 2]
            r = [-np.median([change(cut(i, 32), cut(j, 32)) for i, j in zip(a, b)])]
            for how in np.median, np.max:
                r += [how([fineness(cut(j, n)) for j in b]) - how([fineness(cut(i, n)) for i in a]) for n in (16, 24, 32)]
            out.append((name, moved, behind, goal, inside, *map(float, r)))
    return out

def judge(first, last):
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        rows = [r for l in pool.imap_unordered(judged, range(first, last), 2) for r in l]
    good = lambda r: abs(r[3] - r[1]) <= 3
    for full in 0, .8:
        print(f'\nsubject fills at least {full:.0%} of the middle 48 pixels\n| shutter | wrong ones: error of 3 to 5, over 5 depths | right ones | measure | limit | wrong ones left, 3 to 5 | over 5 | right ones kept |\n|' + '---|' * 8)
        for name in SHUTTERS:
            g = [r for r in rows if r[0] == name and r[4] >= full]
            some = [r for r in g if 3 < abs(r[3] - r[1]) <= 5]; far = [r for r in g if abs(r[3] - r[1]) > 5]; right = [r for r in g if r[1] and good(r)]
            for k, what in enumerate(MEASURES):
                for limit in ((0, .02, .04) if k == 0 else (0, .05, .1)):
                    share = lambda l: f'{np.mean([r[5 + k] > limit for r in l]):.0%}'
                    print(f'| {name} | {len(some)}, {len(far)} | {len(right)} | {what} | {limit} | {share(some)} | {share(far)} | {share(right)} |')

LIFE = 'still', 'light', 'turns', 'walks', 'all'
CALM = 4                                # pixels of 640 in 33 ms: what counts as calm, as in size_signal.py

def verdict(before, after, limit=.05):
    """Is the subject sharper than before? Nothing to go by: no, back to the held distance."""
    return bool(before and after and max(after) - max(before) > limit)

def alive(seed):
    """Like judged(), at 1/125 s with a subject 20 to 44 cm wide at 1 to 8 m. -> (life, distance, moved, goal, the verdict of each form, in the order of FORMS)"""
    rng, out = np.random.default_rng((seed, 74)), []
    subject, back = detail(rng, 448), detail(rng, 448)
    y, x = (np.mgrid[:448, :448] - 224.) / FINER
    d = float(rng.choice((1, 2, 4, 8)) * rng.uniform(.85, 1.15))
    r = rng.uniform(.10, .22) * 974 / d
    mask = ((x / r) ** 2 + (y / r / rng.uniform(1, 1.5)) ** 2 < 1).astype(float)
    far, cut = spectrum(back), spectrum(mask)
    noise = float(rng.choice((1, 2, 4))) / 2                            # at 320 wide
    known = noise * rng.uniform(.7, 1.3)
    for life in LIFE:
        light = rng.uniform(.6, 1.6) if life in ('light', 'all') else 1.
        turned = np.roll(subject, int(rng.uniform(8, 40) * FINER), 1) if life in ('turns', 'all') else subject
        fast = 974 / d * rng.uniform(.3, 1.2) if life in ('walks', 'all') else 0.
        speeds = rng.uniform(-fast, fast, 2)                            # pixels a second, before and after
        near = [spectrum(i * mask) for i in (subject, turned)]
        for moved in 0., float(rng.uniform(3, 9)):
            for _ in range(50):
                behind = moved + rng.uniform(3, 12)
                goal = scan(moved, behind, rng.uniform(.3, .9), rng.uniform(2, 8), noise=rng.normal(0, .02, 5))
                if goal is not None:
                    break
            else:
                continue
            p, seen = paths(rng, .008, 28), []
            p = p - np.round(p.mean(1, keepdims=True) / 2) * 2
            for i, at, q, v, g in ((0, 0, p[:8], speeds[0], 1.), (1, goal, p[-8:], speeds[1], light)):
                go = np.linspace(-.5, .5, 5)[:, None] * (v * .008, 0)       # the tracker keeps the subject in the middle, what is left is the blur; the background moves instead
                one = [(camera(near[i], np.hypot(.4, disc(moved - at, 640)), path=k + go, step=2) +
                        camera(far, np.hypot(.4, disc(behind - at, 640)), path=k, step=2) * (1 - camera(cut, np.hypot(.4, disc(moved - at, 640)), path=k + go, step=2))) * g for k in q]
                pictures = [np.clip(np.rint(a + rng.normal(0, noise, a.shape)), 0, 255)[16:-16, 16:-16] for a in one]
                calm = [k for k in range(8) if abs(v) / 30 <= CALM]
                n = int(np.clip(r / 2 * 1.4, 10, 24)) // 2                                # a patch no larger than the subject
                seen.append(([fineness(a) for a in pictures], [fineness(pictures[k], known) for k in calm], [fineness(pictures[k][12 - n:12 + n, 12 - n:12 + n], known) for k in calm]))
            out.append((life, d, moved, goal, *(verdict(b, a) for b, a in zip(*seen))))
    return out

FORMS = 'fine 24', 'and calm, noise off', 'and no larger than the subject'

def alive_table(first, last):
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        rows = [r for l in pool.imap_unordered(alive, range(first, last), 2) for r in l]
    print('| | form | background left, off by over 5 depths | off by 3 to 5 | right ones kept |\n|---|---|---|---|---|')
    for what, k in [(l, lambda r, l=l: r[0] == l) for l in LIFE] + [(f'about {m} m', lambda r, m=m: abs(r[1] / m - 1) < .2) for m in (1, 2, 4, 8)]:
        g = [r for r in rows if k(r)]
        off = lambda r: abs(r[3] - r[2])
        for i, form in enumerate(FORMS):
            share = lambda l: f'{sum(r[4 + i] for r in l)} of {len(l)} ({np.mean([r[4 + i] for r in l]):.0%})'
            print(f'| {what} | {form} |', share([r for r in g if off(r) > 5]), '|', share([r for r in g if 3 < off(r) <= 5]), '|', share([r for r in g if r[2] and off(r) <= 3]), '|')

if __name__ == '__main__':
    if sys.argv[1] == 'life':
        alive_table(int(sys.argv[2]), int(sys.argv[3]))
    if sys.argv[1] == 'judge':
        judge(int(sys.argv[2]), int(sys.argv[3]))
    if sys.argv[1] == 'visible':
        visible(int(sys.argv[2]) if len(sys.argv) > 2 else 100)
