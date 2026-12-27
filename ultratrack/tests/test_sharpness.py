"""ultratrack/sim/rebuild/sharpness.py: how much a picture has become blurred or sharp, on patterns blurred by a known disc."""
import os, sys
import numpy as np
import pytest
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sim', 'rebuild')]
import sharpness as sh

TEXTURE = np.random.default_rng(5).uniform(30, 220, (384, 384))

def test_blur_of_a_depth():
    assert sh.disc(10, 640) == pytest.approx(2.33, abs=.02)     # 10 x 8.6 um on 23.6 mm
    assert sh.disc(10, 320) == pytest.approx(1.17, abs=.01)
    assert sh.depths(1, 1 / 1.1) == pytest.approx(7.1, abs=.1)  # 10 % nearer from 1 m at f/2
    assert sh.depths(1, 1 / 1.1, number=4) == pytest.approx(3.6, abs=.1)
    assert sh.depths(4, 5) < 0                                  # farther

def test_camera_keeps_brightness_and_shift():
    a, b = (sh.camera(sh.spectrum(TEXTURE), 0, at=at) for at in ((0, 0), (2, -1)))
    assert a.mean() == pytest.approx(TEXTURE.mean(), abs=.1)
    assert np.allclose(np.roll(a, (-1, 2), (0, 1)), b, atol=1e-6)

@pytest.mark.parametrize('depths', (4, 7, 10))
def test_change_has_the_size_and_the_sign(depths):
    f = sh.spectrum(TEXTURE)
    sharp, soft = (sh.camera(f, np.hypot(2.5, sh.disc(n, 640))) for n in (0, depths))     # no sharper than photographs: else the differences between pixels fall short of the derivative
    expected = sh.disc(depths, 640) ** 2 / 32
    assert sh.change(sharp, soft) == pytest.approx(expected, rel=.6)       # more than the derivative says: it is taken between pixels
    assert sh.change(soft, sharp) == pytest.approx(-sh.change(sharp, soft), rel=.05)

def test_shift_light_and_size_are_no_change():
    f = sh.spectrum(TEXTURE)
    a = sh.camera(f, .8)
    assert abs(sh.change(a, sh.camera(f, .8, at=(.45, -.3)))) < .01
    assert abs(sh.change(a, sh.camera(f, .8, at=(1.4, -2)))) < .01
    assert abs(sh.change(a, a * .7 + 9)) < .01

def test_noise_alone_is_no_change():
    rng = np.random.default_rng(1)
    a = sh.camera(sh.spectrum(TEXTURE), .8)
    c = [sh.change(a + rng.normal(0, 4, a.shape), a + rng.normal(0, 4, a.shape)) for _ in range(20)]
    assert abs(np.mean(c)) < .01

def test_scan_takes_the_background_as_in_wrong_ask():
    assert sh.scan(0, 6, .8, 3.5) == pytest.approx(6, abs=1.5)      # the subject has not moved
    assert sh.scan(5, 15, .3, 3.5) == pytest.approx(5, abs=1.5)
    assert sh.scan(0, 30, .3, 2) is None

def test_fineness_falls_with_blur_not_with_light():
    f = sh.spectrum(TEXTURE)
    a, b = (sh.camera(f, d) for d in (.5, 2.5))
    assert sh.fineness(b) < sh.fineness(a) - .3
    assert sh.fineness(a * .6 + 5) == pytest.approx(sh.fineness(a), abs=.01)

def test_noise_is_taken_off():
    rng = np.random.default_rng(2)
    a = sh.camera(sh.spectrum(TEXTURE), 3.)
    n = a * .5 + rng.normal(0, 2, a.shape)
    assert abs(sh.fineness(n, 2.) - sh.fineness(a)) < abs(sh.fineness(n) - sh.fineness(a)) / 2

def test_no_answer_goes_back():
    assert sh.verdict([], [1.]) is False and sh.verdict([1.], []) is False
    assert sh.verdict([1.], [1.2]) and not sh.verdict([1.], [1.02])
