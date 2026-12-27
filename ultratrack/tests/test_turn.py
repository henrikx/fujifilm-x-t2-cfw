"""Frames of a turn made from one wide still (ultratrack/sim/turn.py), on synthetic stills: no Blender needed."""
import dataclasses, os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scene'))
import recompose as rc
import scene3d, turn

def params(**kw):
    return rc.Params(**{**dict(scene='outdoor', fps=60.0, exposure=1 / 500, speed=240.0, hand=0.0), **kw})

def still_of(p, colour, plane=None):
    """A still whose colour is colour(direction); directions are unit vectors in the start camera's world."""
    yaw, pitch, w, h = rc.still_view(p)
    right, up, forward = (np.array(a) for a in rc.axes(yaw, pitch))
    f = rc.focal_px(p.focal) * rc.OVERSAMPLE
    x, y = np.meshgrid((np.arange(w) + 0.5 - w / 2) / f, (h / 2 - np.arange(h) - 0.5) / f)
    d = x[..., None] * right + y[..., None] * up + forward
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    depth = plane / d[..., 1] * (d @ forward) if plane else np.full((h, w), np.inf)
    return dict(rgb=colour(d).astype(np.float16), depth=depth.astype(np.float32))

def blob(p, radius_px=6):
    s = radius_px / rc.focal_px(p.focal)
    return lambda d: np.repeat(np.exp(-(d[..., 0] ** 2 + d[..., 2] ** 2) / (2 * s * s))[..., None], 3, axis=-1) * 0.8

def linear(img):
    v = img[..., 0] / 255
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)

def centroid(img):
    w = linear(img)
    y, x = np.mgrid[0:480, 0:640] + 0.5
    return (w * x).sum() / w.sum(), (w * y).sum() / w.sum()

@pytest.mark.parametrize('focal', [35.0, 200.0])
def test_the_still_covers_every_frame_of_both_directions(focal):
    for diagonal in (False, True):
        p = params(focal=focal, diagonal=diagonal)
        yaw, pitch, w, h = rc.still_view(p)
        rgb, _ = turn.make(p, still_of(p, lambda d: np.ones((*d.shape[:-1], 3))))
        assert len(rgb) == rc.n_frames(p) and (rgb[:, 27:453] == 255).all() and not rgb[:, :27].any()
        assert w * h < 12 * rc.W * rc.H      # stays cheap

@pytest.mark.parametrize('focal', [35.0, 200.0])
def test_the_subject_is_where_the_truth_says(focal):
    p = params(focal=focal, diagonal=True, phase=0.3, speed=240 * 35 / focal)
    rgb, _ = turn.make(p, still_of(p, blob(p)))
    for i, img in enumerate(rgb):
        t = rc.truth(p, i)
        assert centroid(img) == pytest.approx((t['x'], t['y']), abs=0.35)       # a curved path moves the blur's centre a little

def test_blur_is_as_long_as_the_movement_during_the_exposure_and_keeps_the_light():
    p = params(speed=360)
    rgb, _ = turn.make(p, still_of(p, blob(p, 4)))
    travel = [abs(np.subtract(*(rc.project(*rc.pose(p, rc.frame_time(p, i) + k / 1000), (0, 0, 0), 35)[0] for k in (-1, 1)))) for i in range(len(rgb))]
    still, fast = rgb[0], rgb[int(np.argmax(travel))]
    def width(img):
        w = linear(img)
        x = np.arange(640) + 0.5
        m = (w * x).sum() / w.sum()
        return np.sqrt((w * (x - m) ** 2).sum() / w.sum())
    length = np.sqrt(12 * (width(fast) ** 2 - width(still) ** 2))       # of a uniform smear
    assert length == pytest.approx(max(travel), rel=0.05) and length > 8
    assert linear(fast).sum() == pytest.approx(linear(still).sum(), rel=0.03)

def test_depth_is_along_the_axis_of_the_turned_camera():
    p = params(diagonal=True)
    _, depth = turn.make(p, still_of(p, lambda d: np.zeros((*d.shape[:-1], 3)), plane=5.0))
    assert depth.shape[1:] == (480, 640) and np.isnan(depth[:, :27]).all()
    i = len(depth) - 1
    _, yaw, pitch = rc.pose(p, rc.frame_time(p, i))
    right, up, forward = (np.array(a) for a in rc.axes(yaw, pitch))
    f = rc.focal_px(35)
    for u, v in ((320, 240), (10, 60), (600, 440)):
        d = (u + 0.5 - 320) / f * right + (240 - v - 0.5) / f * up + forward
        assert depth[i, v, u] == pytest.approx(5 / d[1], rel=2e-3)
    sky = turn.make(p, still_of(p, lambda d: np.zeros((*d.shape[:-1], 3))))[1]
    assert np.isinf(sky[:, 27:453]).all()

def test_one_still_serves_every_speed_rate_shutter_direction_and_phase():
    p = params()
    same = [dict(speed=60.0), dict(fps=30.0), dict(exposure=1 / 150), dict(diagonal=True), dict(phase=0.5)]
    assert {rc.still_name(dataclasses.replace(p, **k)) for k in same} == {rc.still_name(p)}
    other = [dict(focal=200.0, distance=None), dict(subject='fern'), dict(distance=3.0), dict(fnumber=4.0), dict(samples=99), dict(scene='classroom', subject='')]
    assert len({rc.still_name(dataclasses.replace(p, **k)) for k in other} | {rc.still_name(p)}) == len(other) + 1

def test_what_a_still_cannot_show_is_refused():
    for k in (dict(hand=0.02), dict(rolling=0.01), dict(mask='marker')):
        with pytest.raises(ValueError):
            turn.make(params(**k), None)

def test_sequences_look_the_same_to_the_user_of_either_mode(monkeypatch):
    p = params()
    monkeypatch.setattr(scene3d, 'load_still', lambda q: still_of(q, blob(q)))
    frames = scene3d.turned(p, noise=0)
    assert [f.time for f in frames] == [round(i * 1000 / 60) for i in range(rc.n_frames(p))]
    assert frames[0].image.shape == (480, 640, 3) and (frames[0].x, frames[0].y) == pytest.approx((320, 240))
    assert [f.time for f in scene3d.turned(p, noise=0, step=2, start=1)][:3] == [17, 50, 83]
