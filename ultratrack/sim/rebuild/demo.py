#!/usr/bin/env python3
"""The animation in README.md: what UltraTrack does with a photographed panorama (photos.py) seen by a simulated hand-held camera.

  work/venv/bin/python ultratrack/sim/rebuild/demo.py [PANORAMA.NUMBER] [OUT.gif]      needs ultratrack/scene/fetch_photos.py and ffmpeg

The square is the tracker's own answer to every picture, 60 a second: place, size and colour (green: sure, white: not). Only the camera's path is
made up. Coming nearer is the same picture made larger: the panorama has no depth. The delay of the camera's screen is not shown."""
import os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import anchor, bench, chase, photos, scene3d

RATE, SHOWN_RATE, WIDE = 60, 12, 400
PRESS = 700                     # ms
TURNS = [(1300, 450, (-190, -40)), (2500, 500, (200, 60)), (6900, 500, (0, 0))]         # start, length, where the subject is then, from the middle
SIZES = [(3500, 1300, 2.), (5300, 1300, 1.)]                                           # start, length, how many times as large
SAYS = [(0, 'Put the focus point on something'), (PRESS, 'Start the focus'), (1250, 'Turn the camera to recompose'), (3450, 'Go nearer'), (5250, 'Go back'), (6850, '')]
END = 7900

def eased(t, start, length):
    u = min(max((t - start) / length, 0.), 1.)
    return u * u * (3 - 2 * u)

def along(t, first, steps):
    now = np.asarray(first, float)
    for start, length, to in steps:
        now = now + (np.asarray(to, float) - now) * eased(t, start, length)
    return now

class Walk(photos.Photo):
    def _render(s, t):
        usual, photos.FOCAL = photos.FOCAL, photos.FOCAL * along(t, 1., SIZES)
        try: return super()._render(t)
        finally: photos.FOCAL = usual
    def where(s, t):
        usual, photos.FOCAL = photos.FOCAL, photos.FOCAL * along(t, 1., SIZES)
        try: return super().where(t)
        finally: photos.FOCAL = usual

def box(image, x, y, side, colour, line=3):
    h, w = image.shape[:2]
    l, r, t, b = (int(round(v)) for v in (x - side / 2, x + side / 2, y - side / 2, y + side / 2))
    for rows, columns in ((slice(max(t, 0), max(t + line, 0)), slice(max(l, 0), max(r, 0))), (slice(max(b - line, 0), max(b, 0)), slice(max(l, 0), max(r, 0))),
                          (slice(max(t, 0), max(b, 0)), slice(max(l, 0), max(l + line, 0))), (slice(max(t, 0), max(b, 0)), slice(max(r - line, 0), max(r, 0)))):
        image[rows, columns] = colour

def main(what='cambridge.9', out=os.path.join(HERE, '..', '..', 'docs', 'ultratrack.gif')):
    name, _, number = what.partition('.')
    def path(t):                                                    # of the camera: against the subject's way in the picture; the same pixels at every size
        return tuple(-along(t, (0., 0.), TURNS) / along(t, 1., SIZES))
    camera, roll = bench.with_tremor(f'demo {what}', path)
    world = Walk(name, int(number), 1, camera, (chase.W / 2, chase.H / 2), roll, noise=1.5)
    font = 'drawtext=fontcolor=white:fontsize=22:box=1:boxcolor=black@0.55:boxborderw=8:x=(w-text_w)/2:y=h-46'
    says = [f"{font}:text='{text}':enable='between(t,{a / 1000},{b / 1000 - .001})'" for (a, text), (b, _) in zip(SAYS, SAYS[1:] + [(END, '')]) if text]
    tail = ','.join(['hqdn3d=5:5:7:7', *says, f'scale={WIDE}:-2:flags=lanczos', 'split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle'])
    rows = chase.H - 2 * chase.BAND
    movie = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{chase.W}x{rows}', '-r', str(SHOWN_RATE), '-i', '-', '-filter_complex', tail, '-loop', '0', out], stdin=subprocess.PIPE)
    tracker, off, sure, sides = None, [], 0, []
    for n in range(END * RATE // 1000):
        t = n * 1000 / RATE
        f = world.frame(t); shown = f.image.copy()
        if t < PRESS:
            place, side, colour = (chase.W / 2, chase.H / 2), 40, (255, 255, 255)
        else:
            tracker = tracker or anchor.Tracker((chase.W // 2, chase.H // 2))
            r = tracker.step(scene3d.ycc(f.image), f.time)
            good = r.state == anchor.LOCKED
            place, side, colour = (r.x, r.y), r.drawn.side, (40, 230, 60) if good else (255, 255, 255)
            off.append(np.hypot(r.x - f.x, r.y - f.y)); sure += good; sides.append(side)
        if n % (RATE // SHOWN_RATE) == 0:
            box(shown, *place, side, colour)
            movie.stdin.write(shown[chase.BAND:chase.H - chase.BAND].tobytes())
    movie.stdin.close()
    if movie.wait(): raise SystemExit('ffmpeg')
    at = lambda ms: sides[int((ms - PRESS) * RATE / 1000)]
    print(f'{what}: green {100 * sure / len(off):.0f} %, off the subject at most {max(off):.0f} pixels, median {np.median(off):.1f}; side {at(3300)} -> {at(5200)} -> {at(6800)}; {os.path.getsize(out) >> 10} KB')

if __name__ == '__main__':
    main(*sys.argv[1:])
