#!/usr/bin/env python3
"""BMP pictures for the emulator from the cached full renders (35 mm, seed 100), with the true subject position in true.json.

  scene_pictures.py                 list the renders
  scene_pictures.py NAME            work/emu-py/frames/NAME/000.bmp ... (60 per second, 3:2)

The frames of ultratrack/sim/ hold Y, Cb, Cr; the emulator wants red, green, blue.
"""
import json, os, struct, sys
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')

def rgb(ycc):
    """BT.601 full range Y, Cb, Cr -> red, green, blue (uint8): the way back of scene3d.ycc."""
    y, cb, cr = np.moveaxis(ycc.astype(float) - (0, 128, 128), -1, 0)
    return np.clip(np.stack([y + 1.402 * cr, y - .344136 * cb - .714136 * cr, y + 1.772 * cb], -1) + .5, 0, 255).astype(np.uint8)

def bmp(a):
    h, w, _ = a.shape
    rows = np.zeros((h, (w * 3 + 3) // 4 * 4), np.uint8)
    rows[:, :w * 3] = a[::-1, :, ::-1].reshape(h, -1)
    return b'BM' + struct.pack('<IHHI', 54 + rows.size, 0, 0, 54) + struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, rows.size, 2835, 2835, 0, 0) + rows.tobytes()

def main(name=None):
    sys.path[:0] = [os.path.join(ROOT, d) for d in ('ultratrack/sim', 'ultratrack/sim/rebuild', 'ultratrack/scene')]
    import bench, scene3d
    found = [(f, p) for f, p in bench.rendered_folders() if p['scene'] == 'outdoor' and p.get('reach') and p.get('shake') and p['focal'] == 35 and p['seed'] == 100]
    if not name:
        for f, p in found:
            print(f, p['subject'], p['speed'], p['fps'], p['diagonal'])
        return
    frames = scene3d.load(next(f for f, _ in found if name in str(f)), 2., 100)
    out = os.path.join(ROOT, 'work', 'emu-py', 'frames', name)
    os.makedirs(out, exist_ok=True)
    for k, f in enumerate(frames):
        with open(os.path.join(out, f'{k:03}.bmp'), 'wb') as o:
            o.write(bmp(rgb(f.image[27:453])))
    with open(os.path.join(out, 'true.json'), 'w') as o:
        json.dump([(f.x, f.y) for f in frames], o)
    print(len(frames), 'pictures in', out)

if __name__ == '__main__':
    main(*sys.argv[1:])
