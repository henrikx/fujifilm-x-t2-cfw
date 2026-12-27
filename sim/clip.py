#!/usr/bin/env python3
"""Run the original follower on an ordinary video file: a clean clip, without focus boxes or lines in the picture.

  clip.py CLIP.MOV --start 300,180 [--picture 16:9] [--rate 30] [--from 1.5] [--length 4] [--marked out.mp4]

--start: the subject in the first frame used, in pixels of the 640 wide picture; the follower starts on the nearest
focus point, as in the camera. 16:9 is the camera's own 16:9 format (640x360) and shows the whole clip. 3:2 cuts the
sides off to fill 640x426. A clip from the camera is finished video, not live view: its contrast and noise differ.
"""
import argparse, collections, os, struct, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import session

Row = collections.namedtuple('Row', 'time x y lost starts')     # ms; pixels of the picture; starts so far

def layout(picture):
    """(width, height, rows above it in the follower's 640x480 image)"""
    return {'16:9': (640, 360, 60), '3:2': (640, 426, 27)}[picture]

def frames(path, picture='16:9', rate=60, begin=0, length=None):
    """The clip as 480x640x3 (Y, Cb, Cr, full range) images. ASSUMED: black above and below the picture."""
    w, h, top = layout(picture)
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(begin), '-i', path] + (['-t', str(length)] if length else [])
    cmd += ['-vf', f'fps={rate},scale={w}:{h}:force_original_aspect_ratio=increase:flags=area:out_range=pc,crop={w}:{h}',
            '-f', 'rawvideo', '-pix_fmt', 'yuv444p', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        while len(b := p.stdout.read(w * h * 3)) == w * h * 3:
            img = np.empty((480, 640, 3), np.uint8)
            img[:] = 0, 128, 128
            img[top:top + h] = np.moveaxis(np.frombuffer(b, np.uint8).reshape(3, h, w), 0, 2)
            yield img
    finally:
        p.stdout.close()
        p.kill()
        p.wait()

def camera(point, picture='16:9', **kw):
    """session.Camera; it does not know 16:9, but the follower does (0x1893670), so that is set here."""
    if picture == '3:2':
        return session.Camera(point, **kw)
    c = session.Camera(point, picture='4:3', **kw)
    c.uc.mem_write(session.ASPECT, struct.pack('<HH', 9, 16))
    return c

def follow(path, start, picture='16:9', rate=60, begin=0, length=None, marked=None, **kw):
    w, h, top = layout(picture)
    c, rows, out = camera(session.nearest_point(start[0], start[1] + top), picture, **kw), [], None
    if marked:
        out = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv444p', '-color_range', 'pc', '-s',
                                f'{w}x{h}', '-r', str(rate), '-i', '-', '-pix_fmt', 'yuv420p', marked], stdin=subprocess.PIPE)
    for k, img in enumerate(frames(path, picture, rate, begin, length)):
        t = k * 1000 / rate
        r = c.live_frame(session.Frame(img, int(round(t))))
        rows.append(Row(t, r.x, r.y - top, r.lost, len(c.starts)))
        if out:
            pic = img[top:top + h].copy()
            x, y = int(np.clip(r.x, 17, w - 18)), int(np.clip(r.y - top, 17, h - 18))
            box = pic[y - 17:y + 18, x - 17:x + 18]
            inner = box[2:-2, 2:-2].copy()
            box[:] = (100, 100, 230) if r.lost else (235, 60, 60)
            box[2:-2, 2:-2] = inner
            out.stdin.write(np.moveaxis(pic, 2, 0).tobytes())
    if out:
        out.stdin.close()
        out.wait()
    return rows

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('clip')
    a.add_argument('--start', required=True, type=lambda s: tuple(float(v) for v in s.split(',')))
    a.add_argument('--picture', default='16:9', choices=('16:9', '3:2'))
    a.add_argument('--rate', type=float, default=60, help='frames per second given to the follower')
    a.add_argument('--from', dest='begin', type=float, default=0, help='seconds')
    a.add_argument('--length', type=float, help='seconds')
    a.add_argument('--marked', help='write a video with the result drawn in: green found, red lost')
    a = a.parse_args()
    print('time_ms,x,y,lost,starts')
    for r in follow(a.clip, a.start, a.picture, a.rate, a.begin, a.length, a.marked):
        print(f'{r.time:.0f},{r.x},{r.y},{int(r.lost)},{r.starts}')

if __name__ == '__main__':
    main()
