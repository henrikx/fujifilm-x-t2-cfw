"""The model of the live view's exposure (ultratrack/scene/exposure.py)."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scene'))
import exposure as ex

T60 = np.arange(0, 2000, 1000 / 60)
step = lambda stops, at=300: np.where(T60 >= at, float(stops), 0.)

def test_tone_curve_rises_from_black_and_clips_at_white():
    y = ex.tone(np.linspace(0, 1, 500))
    assert y[0] == 0 and abs(y[-1] - 1) < 1e-6 and (np.diff(y) > 0).all()
    assert (ex.tone(np.array([1., 2, 30])) == 1).all()

def test_exposure_is_not_a_factor_on_the_picture():
    a = np.array([.02, .1, .2, .4])
    ratio = ex.develop(a, 1) / ex.develop(a, 0)
    assert ratio[0] > ratio[-1] + .1                    # the shadows gain more than the lights, which run into white
    assert (ex.develop(a, 0) == ex.tone(a)).all()

def test_highlights_come_back_when_the_exposure_falls():
    a = np.array([1.5, 3.])
    assert (ex.develop(a, 0) == 1).all() and np.diff(ex.develop(a, -2))[0] > .1

def test_exposure_rests_while_the_brightness_does():
    assert (ex.follow(T60, np.full(len(T60), -3.), 4.) == 0).all()

@pytest.mark.parametrize('stops', [2, 1, -1, -2])
@pytest.mark.parametrize('speed', [1.5, 4, 8])
def test_exposure_follows_both_ways_late_and_not_faster_than_its_speed(stops, speed):
    ev = ex.follow(T60, step(stops), speed)
    assert (ev[T60 < 300 + ex.DELAY] == 0).all()
    assert abs(ev[-1] + stops) < .15                    # brighter scene: less exposure
    assert abs(np.diff(ev)).max() <= speed / 60 + 1e-6
    reached = T60[abs(ev + stops) < .15][0] - 300
    assert abs(stops) / speed * 1000 * .9 <= reached <= abs(stops) / speed * 1000 + ex.DELAY + 2 * ex.EVERY

def test_exposure_stops_at_its_limit():
    assert abs(ex.follow(T60, step(5), 8.)[-1] + ex.MOST) < 1e-6

def test_same_exposure_at_another_frame_rate():
    a = ex.follow(T60, step(2), 4.)
    b = ex.follow(T60[::2], step(2)[::2], 4.)
    assert abs(a[::2] - b).max() < .35 and abs(a[-1] - b[-1]) < .05

def test_meter_counts_stops_of_the_visible_part():
    a = np.full((426, 640, 3), .1)
    b = a.copy()
    b[:, 320:] *= 4
    assert abs(ex.meter(2 * a) - ex.meter(a) - 1) < .01 and abs(ex.meter(b) - ex.meter(a) - 1) < .01

def test_light_leaves_the_subject_and_reaches_its_strength_to_the_right():
    angle = np.linspace(-20, 40, 200)
    k = ex.light(angle, 3)
    assert (k[abs(angle) < 5] == 1).all() and (k[angle > 20] == 8).all() and (np.diff(k) >= 0).all()
    assert (ex.light(angle, 0) == 1).all()
