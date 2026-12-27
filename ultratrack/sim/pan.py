#!/usr/bin/env python3
"""Synthetic camera pans for the follower simulator (ultratrack/sim/chase.py): how fast a pan does it survive?

The scenes are synthetic noise textures, not camera images: a textured background and a subject with its own
texture and colour, both moved by the pan. Speeds are pixels of the 640x480 frame per processed frame; the
follower's real frame rate is unknown.

  work/venv/bin/python -I ultratrack/sim/pan.py [--kind 2] [--step 3] [--profile const] [--scene plain] [--set ID=BYTE]
"""
import argparse, dataclasses, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chase
from chase import Frame, W, H

FRAME_MS = 33           # assumed time between processed frames (only the time stamp depends on it)
MARGIN = 80             # the subject stays this far from the frame edges

def noise_texture(rng, h, w, cell, contrast=1.0):
    """Smooth value noise, two octaves, h x w floats around 128."""
    out = np.zeros((h, w))
    for c, amp in ((cell, 0.7), (max(cell // 4, 2), 0.3)):
        a = rng.uniform(-128, 128, (h // c + 2, w // c + 2))
        ys, xs = np.arange(h) / c, np.arange(w) / c
        yi, xi = ys.astype(int), xs.astype(int)
        fy, fx = (ys - yi)[:, None], (xs - xi)[None, :]
        out += amp * (a[yi][:, xi] * (1 - fy) * (1 - fx) + a[yi + 1][:, xi] * fy * (1 - fx) +
                      a[yi][:, xi + 1] * (1 - fy) * fx + a[yi + 1][:, xi + 1] * fy * fx)
    return 128 + contrast * out

def sample(tex, ys, xs):
    """Bilinear sample of an HxWxC texture at the grid ys x xs (clamped)."""
    h, w = tex.shape[:2]
    ys, xs = np.clip(ys, 0, h - 1.001), np.clip(xs, 0, w - 1.001)
    yi, xi = ys.astype(int), xs.astype(int)
    fy, fx = (ys - yi)[:, None, None], (xs - xi)[None, :, None]
    return (tex[yi][:, xi] * (1 - fy) * (1 - fx) + tex[yi + 1][:, xi] * fy * (1 - fx) +
            tex[yi][:, xi + 1] * (1 - fy) * fx + tex[yi + 1][:, xi + 1] * fy * fx)

class Scene:
    """The world is wider than the frame; camera offsets are in frame pixels.
    plain: background and subject differ in texture, contrast and colour.
    hard: the background is made of the same kind of texture and colour as the subject."""
    PAD = 1600

    def __init__(s, seed, kind='plain', size=80):
        rng = np.random.default_rng(seed)
        s.size, s.rng = size, rng
        wh, ww = H + 2 * 200, W + 2 * s.PAD
        hard = kind == 'hard'
        bg = [noise_texture(rng, wh, ww, 16 if hard else 48, 1.5 if hard else 0.6),
              noise_texture(rng, wh, ww, 64, 0.25) + (40 if hard else -10),
              noise_texture(rng, wh, ww, 64, 0.25) + (40 if hard else -10)]
        s.bg = np.stack(bg, 2)
        n = size * 2
        fg = [noise_texture(rng, n, n, 16, 1.5),
              noise_texture(rng, n, n, 64, 0.25) + 40,
              noise_texture(rng, n, n, 64, 0.25) + 40]
        s.fg = np.stack(fg, 2)

    def render(s, cam, at, scale=1.0, blur=(0, 0), noise=0.0):
        """cam: camera offset (x, y); at: subject centre in the frame; blur: smear vector in pixels."""
        steps = max(1, min(8, int(np.hypot(*blur) / 3) + 1))
        acc = 0
        for k in range(steps):
            t = (k / (steps - 1) - 0.5) if steps > 1 else 0.0
            dx, dy = t * blur[0], t * blur[1]
            img = sample(s.bg, np.arange(H) + 200 + cam[1] + dy, np.arange(W) + s.PAD + cam[0] + dx)
            side = s.size * scale
            x0, y0 = at[0] - side / 2 - dx, at[1] - side / 2 - dy
            xa, xb = max(int(np.ceil(x0)), 0), min(int(np.ceil(x0 + side)), W)
            ya, yb = max(int(np.ceil(y0)), 0), min(int(np.ceil(y0 + side)), H)
            if xb > xa and yb > ya:
                k_ = s.fg.shape[0] / side
                img[ya:yb, xa:xb] = sample(s.fg, (np.arange(ya, yb) - y0) * k_, (np.arange(xa, xb) - x0) * k_)
            acc = acc + img
        img = acc / steps
        if noise:
            img = img + s.rng.normal(0, noise, img.shape)
        return np.clip(img + 0.5, 0, 255).astype(np.uint8)

def shifts(profile, speed, frames=12, warm=3, tail=8):
    """Per-frame camera movement in x (pixels). The subject moves the opposite way in the frame.
    const: speed until it has crossed 400 px; ease: 0 -> speed -> 0 over `frames` frames (a recompose);
    reverse: a recompose out and straight back; jump: one single frame of `speed`."""
    if profile == 'const':
        move = [speed] * max(1, int(round((W - 2 * MARGIN) / max(speed, 1e-9))) if speed else frames)
        move = move[:60]
    elif profile in ('ease', 'reverse'):
        move = [speed * np.sin(np.pi * (i + 0.5) / frames) for i in range(frames)]
        total = sum(move)
        if total > W - 2 * MARGIN:      # the subject would leave the frame: hold the peak speed for less time
            n = max(2, int(frames * (W - 2 * MARGIN) / total))
            move = [speed * np.sin(np.pi * (i + 0.5) / n) for i in range(n)]
        if profile == 'reverse':
            move = move + [-m for m in move]
    elif profile == 'jump':
        move = [speed]
    else:
        raise ValueError(profile)
    return [0.0] * warm + [float(m) for m in move] + [0.0] * tail

def frames(scene, moves, noise=2.0, shutter=0.25, breathe=0.03, vertical=0.0):
    """Iterable of chase.Frame. shutter: blur length as a fraction of the frame's movement; breathe:
    relative change of the subject's size; vertical: vertical movement per pixel of horizontal movement."""
    total = sum(m for m in moves if m > 0) if any(moves) else 0.0
    lo, hi = min(np.cumsum(moves)), max(np.cumsum(moves))
    start = W / 2 + (lo + hi) / 2 if total else W / 2
    cam = np.cumsum(moves)
    for i, (c, m) in enumerate(zip(cam, moves)):
        scale = 1 + breathe * np.sin(i / 4)
        x, y = start - c, H / 2 - c * vertical
        half = scene.size * scale / 2
        yield Frame(scene.render((c, c * vertical), (x, y), scale, (m * shutter, m * vertical * shutter), noise),
                    i * FRAME_MS, x, y, scene.size * scale, -half < x < W + half and -half < y < H + half)

@dataclasses.dataclass
class Stats:
    mean_error: float   # pixels, over moving and settling frames
    max_error: float
    off: int            # frames with the matched centre outside the subject
    lost: int           # frames the follower itself reported no match
    returned: int       # times it got back onto the subject after being off it
    ends_on: bool       # on the subject on the last frame

def follow(source, warm=1, **kw):
    """Run one sequence; the follower starts on the true subject position of the first frame."""
    source = iter(source)
    first = next(source)
    c = chase.Chase(start=(int(round(first.x)), int(round(first.y))), **kw)
    c.step(first)
    if not c.following:
        raise ValueError('the follower refused this start (no usable template)')
    out = [(f, r) for f, r in chase.run(c, source)]
    return c, out

def stats(out):
    err = [float(np.hypot(r.x - f.x, r.y - f.y)) for f, r in out]
    off = [e > f.size / 2 for e, (f, r) in zip(err, out)]
    return Stats(float(np.mean(err)), max(err), sum(off), sum(r.lost for _, r in out),
                 sum(a and not b for a, b in zip(off, off[1:])), not off[-1])

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--set', action='append', default=[], metavar='ID=BYTE', help='override a tuning byte')
    ap.add_argument('--kind', type=int, default=2, choices=(0, 2, 3))
    ap.add_argument('--step', type=int, choices=(1, 2, 3, 4), help="size step (default: the code's)")
    ap.add_argument('--profile', default='const', choices=('const', 'ease', 'reverse', 'jump'))
    ap.add_argument('--frames', type=int, default=12, help='length of one ease in frames')
    ap.add_argument('--scene', default='plain', choices=('plain', 'hard'))
    ap.add_argument('--speeds', default='8,16,32,48,64,80,96,128')
    ap.add_argument('--seeds', type=int, default=3)
    ap.add_argument('--shutter', type=float, default=0.25, help='blur length as a fraction of the movement')
    ap.add_argument('--noise', type=float, default=2.0, help='sensor noise, sigma in 8-bit levels')
    a = ap.parse_args()
    cfg = {int(k, 0): int(v, 0) for k, v in (x.split('=') for x in a.set)}
    print(f'# {a.scene} scene, {a.profile}, kind {a.kind}, step {a.step or "default"}, {a.seeds} seeds'
          f', shutter {a.shutter}, noise {a.noise}{", set " + " ".join(a.set) if a.set else ""}; synthetic images; '
          'px of 640x480 per frame')
    print('speed  frames  mean_err  max_err  off  lost  returned  ends_on')
    for speed in (float(x) for x in a.speeds.split(',')):
        res = []
        for seed in range(a.seeds):
            moves = shifts(a.profile, speed, a.frames)
            _, out = follow(frames(Scene(seed, a.scene), moves, a.noise, a.shutter), cfg_overrides=cfg, start_kind=a.kind,
                            size_step=a.step)
            res.append(stats(out))
        n = len(out)
        m = lambda k: np.mean([getattr(r, k) for r in res])
        print(f'{speed:5.0f}  {n:6d}  {m("mean_error"):8.1f}  {max(r.max_error for r in res):7.1f}  '
              f'{m("off"):3.0f}  {m("lost"):4.0f}  {m("returned"):8.1f}  '
              f'{sum(r.ends_on for r in res)}/{len(res)}', flush=True)

if __name__ == '__main__':
    main()
