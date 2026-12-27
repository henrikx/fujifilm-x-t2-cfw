"""The scenes hand the tracker what the camera does: brightness, Cb, Cr; the photographs are red, green, blue."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import chase, photos, point_choice, readings

pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(photos.FOLDER, 'delta_2', 'delta_2.rgb')), reason='ultratrack/scene/fetch_photos.py')
GREY, RED = (90, 90, 90), (200, 40, 40)
SEEN = {GREY: (90, 128, 128), RED: (87.84, 101, 208)}

def frames(colour, monkeypatch):
    """The three benches' pictures of a world all of one colour."""
    for module, name in (point_choice, 'DEPTH'), (point_choice, 'UNIT'), (point_choice, 'LENS'), (readings, 'PER_UNIT'), (readings, 'SHIFTS'):
        monkeypatch.setattr(module, name, getattr(module, name))                    # nearer.py sets its lens there: put back for the tests behind this one
    import nearer, size_scenes
    monkeypatch.setattr(photos, 'panorama', lambda name: np.broadcast_to(np.array(colour, np.uint8), (photos.HEIGHT, photos.WIDTH, 3)))
    yield photos.Photo('delta_2', 3, 1, lambda t: (0, 0), (320, 240), noise=0).frame(0).image
    s = nearer.Scene('1:1:1000', 1)                                                 # 1: not the box, which has its own colours
    yield s.picture(0, nearer.place_of(1.))[0]
    s = size_scenes.Scene('still', 1)
    monkeypatch.setattr(s, 'render', lambda t: np.broadcast_to(np.array(colour, np.float32), (chase.H, chase.W, 3)))
    yield s.frame(0)

@pytest.mark.parametrize('colour', [GREY, RED])
def test_pictures_are_brightness_and_two_colour_planes(colour, monkeypatch):
    for image in frames(colour, monkeypatch):
        inside = image[chase.BAND:chase.H - chase.BAND].reshape(-1, 3)
        assert np.allclose(inside.mean(0), SEEN[colour], atol=1.), inside.mean(0)
        assert abs(inside - inside.mean(0)).max() < 12                              # the noise
        for band in image[:chase.BAND], image[chase.H - chase.BAND:]:               # black
            assert (band == (0, 128, 128)).all()
