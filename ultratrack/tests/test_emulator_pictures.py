"""The pictures for the emulator hold red, green and blue, not brightness and colour differences."""
import os, struct, sys
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('emulator', 'ultratrack/emulator', 'ultratrack/sim', 'ultratrack/scene')]
import scene3d, scene_pictures

def read(bmp):
    start, = struct.unpack_from('<I', bmp, 10)
    w, h = struct.unpack_from('<ii', bmp, 18)
    row = (w * 3 + 3) // 4 * 4
    return np.frombuffer(bmp, np.uint8, row * h, start).reshape(h, row)[::-1, :w * 3].reshape(h, w, 3)[..., ::-1]

def test_colours_survive_the_way_to_the_file():
    rgb = np.array([[(200, 60, 50), (40, 150, 60), (60, 70, 180), (128, 128, 128)], [(255, 255, 255), (0, 0, 0), (90, 120, 40), (230, 200, 90)]])
    out = read(scene_pictures.bmp(scene_pictures.rgb(scene3d.ycc(rgb.astype(float)))))
    assert np.abs(out.astype(int) - rgb).max() <= 2

def test_rows_are_padded_and_upright():
    a = np.arange(3 * 5 * 3, dtype=np.uint8).reshape(3, 5, 3)
    assert (read(scene_pictures.bmp(a)) == a).all()
