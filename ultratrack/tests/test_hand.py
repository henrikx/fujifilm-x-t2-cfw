"""The hand-held movement (ultratrack/scene/hand.py) and its use in rendered and cut turns. No Blender needed."""
import dataclasses, os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scene'))
import hand, recompose as rc
import scene3d, turn
from test_turn import blob, centroid, params, still_of

BANDS = ((3, 7), (7, 13), (13, 21))

def rms(v, lo, hi, rate=240):
    """Per axis (columns): rms of the movement between two frequencies."""
    w = np.hanning(len(v))[:, None]
    power = np.abs(np.fft.rfft((v - v.mean(0)) * w, axis=0)) ** 2 * 2 / len(v) / (w ** 2).sum()
    f = np.fft.rfftfreq(len(v), 1 / rate)
    return np.sqrt(power[(f >= lo) & (f < hi)].sum(0))

def test_holding_still_shakes_as_much_as_measured():
    t = np.arange(0, 20, 1 / 240)
    got = [[rms(np.array([hand.Hand(seed).even(x) for x in t]), *b) for b in BANDS] for seed in range(4)]     # the measured table is a median: without the jolts
    want = [[.060, .032, .067], [.032, .013, .039], [.020, .009, .022]]      # degrees: yaw, pitch, roll
    assert np.sqrt(np.mean(np.square(got), 0)) == pytest.approx(np.array(want), rel=.15)

def shape(v):
    """What tells jolts from an even shake, of a movement at 60 frames/s: kurtosis (even: 3) of the part above some 4 Hz,
    and its strongest quarter second over the median one."""
    k = np.convolve(np.ones(7), np.ones(7))
    h = v[6:-6] - np.convolve(v, k / k.sum(), 'valid')
    level = [h[i:i + 15].std() for i in range(0, len(h) - 15, 5)]
    return (h ** 4).mean() / (h ** 2).mean() ** 2, max(level) / np.median(level)

def test_the_shake_has_jolts_as_strong_as_those_of_re_aiming():
    got = np.array([[shape(np.array([h.tremor(k / 60)[axis] for k in range(200)])) for axis in (0, 1)] for h in map(hand.Hand, range(30))])
    kurtosis, burst = np.median(got, 0).mean(0)
    assert 5 < kurtosis < 12 and 3 < burst < 7         # measured with re-aiming: 7 and 12, 4.3 and 7.0; its calm part: 4 and 1.6

def test_a_jolt_starts_within_a_frame_or_two_and_moves_the_camera_too():
    t = np.arange(0, 20, 1 / 240)
    for f in (lambda h, x: h.jolt(x)[0], lambda h, x: h.jolt(x)[1]):
        v = np.array([f(hand.Hand(4), x) for x in t])
        assert np.abs(v).max() > 4 * np.abs(v).mean() and np.abs(np.diff(v, axis=0)).max() * 4 > .3 * np.abs(v).max()

def test_turning_shakes_more_and_holding_never_stops():
    h = hand.Hand(3, angle=60, speed=30)        # 3 s
    t = np.arange(.8, 2.2, 1 / 240)
    smooth = lambda v: v - np.array([np.convolve(c, np.ones(31) / 31, 'same') for c in v.T]).T
    part = lambda ts: smooth(np.array([h.at(x) for x in ts]))[31:-31, 0].std()
    assert part(t) > 2.5 * part(t - 4)
    still = np.array([h.at(x) for x in np.arange(-2, 0, 1 / 60)])
    assert (np.abs(np.diff(still, axis=0)).max(1) > 0).all()

def test_the_turn_is_uneven_misses_a_little_and_is_corrected():
    ends, peaks = [], []
    for seed in range(40):
        h = hand.Hand(seed, angle=14, speed=120, strength=1)
        t = np.arange(0, h.duration + hand.SETTLE, 1 / 1000)
        s = np.array([h.progress(x) for x in t])
        assert h.progress(-1) == 0 and s[-1] == pytest.approx(1)
        peaks.append(np.abs(np.gradient(s)).max() * 1000 * 14)
        ends.append(h.progress(h.duration) - 1)
    assert peaks == pytest.approx([120] * 40, rel=.01)
    assert min(ends) < -.03 and max(ends) > .05 and max(np.abs(ends)) <= .12
    assert len({round(e, 6) for e in ends}) == 40

def test_same_seed_same_movement_and_strength_scales_it():
    a, b, c = hand.Hand(1), hand.Hand(1, strength=.5), hand.Hand(2)
    assert a.at(.3) == hand.Hand(1).at(.3) != c.at(.3)
    assert np.array(b.at(.3)) == pytest.approx(np.array(a.at(.3)) / 2)

def shaky(**kw):
    return params(**{**dict(shake=1.0, seed=2, speed=120.0), **kw})

def test_no_shake_changes_nothing_and_keeps_the_cached_files():
    p = params()
    assert rc.cache_name(p) == rc.cache_name(dataclasses.replace(p, seed=5)) != rc.cache_name(shaky())
    assert rc.cache_name(rc.Params('outdoor', speed=120.0, fps=60.0, exposure=1 / 500, samples=8)) == 'outdoor-flowers-f35-v120-fps60-sh500-hor-ff550c3478'
    assert rc.roll(p, .1) == 0
    assert len({rc.still_name(shaky(seed=s)) for s in range(3)}) == 1 and rc.still_name(shaky()) != rc.still_name(p)

if not os.path.isdir(scene3d.CACHE):
    pytest.skip('no cached renders', allow_module_level=True)

@pytest.mark.parametrize('focal', [35.0, 200.0])
def test_a_shaky_turn_cut_from_a_still_is_where_the_truth_says(focal):
    p = shaky(focal=focal, diagonal=True, speed=120 * 35 / focal, exposure=1 / 2000)
    rgb, _ = turn.make(p, still_of(p, blob(p)))
    assert len(rgb) == rc.n_frames(p)
    seen = 0
    for i, img in enumerate(rgb):
        t = rc.truth(p, i)
        if 30 < t['x'] < 610 and 57 < t['y'] < 423:
            assert centroid(img) == pytest.approx((t['x'], t['y']), abs=.35); seen += 1
    assert seen > 40 and (rc.truth(p, 0)['x'], rc.truth(p, 0)['y']) == pytest.approx((320, 240))

def test_the_picture_rolls():
    p = shaky(exposure=1 / 2000)
    off = 100 / rc.focal_px(35)         # a second mark, 100 px right of the subject at the start
    def marks(d):
        x, z = d[..., 0] / d[..., 1], d[..., 2] / d[..., 1]
        return np.repeat(np.exp(-((x - off) ** 2 + z ** 2) / (2 * (4 / rc.focal_px(35)) ** 2))[..., None], 3, -1) * .8
    rgb, _ = turn.make(p, still_of(p, marks))
    rolls = [np.degrees(rc.roll(p, rc.frame_time(p, i))) for i in range(len(rgb))]
    i = int(np.argmax(np.abs(rolls)))
    assert abs(rolls[i]) > .3
    pos, yaw, pitch = rc.pose(p, rc.frame_time(p, i))
    u, v, _ = rc.project(pos, yaw, pitch, (off * p.distance, 0, 0), 35, rc.roll(p, rc.frame_time(p, i)))
    assert centroid(rgb[i]) == pytest.approx((u, v), abs=.35)

def test_the_still_is_wide_enough_for_many_hands():
    for focal, speed in ((35.0, 60.0), (35.0, 240.0), (200.0, 40.0)):
        for seed in range(60):
            p = shaky(focal=focal, seed=seed, diagonal=seed % 2 == 1, speed=speed)
            assert all(turn.covered(p, rc.frame_time(p, i)) for i in range(rc.n_frames(p)))

def test_a_movement_beyond_the_still_is_refused():
    p = shaky(shake=40.0)
    with pytest.raises(ValueError):
        turn.make(p, still_of(p, blob(p)))

def arc(**kw):
    return shaky(**{**dict(reach=.2), **kw})

def test_the_camera_swings_around_the_body_and_sways():
    p = arc()
    start = rc.pose(p, rc.frame_time(p, 0))[0]
    assert start == pytest.approx((0, -p.distance, 0))
    end = np.array(rc.pose(p, rc.duration(p) + hand.SETTLE)[0]) - start
    yaw = rc.amplitude(p)[0]
    assert end == pytest.approx((-.2 * np.sin(yaw), .2 * (np.cos(yaw) - 1), 0), abs=.008)       # turned right (yaw < 0): moved right
    assert end[0] > .03
    held = np.array([rc.pose(p, t)[0] for t in np.arange(-3, 0, 1 / 60)])
    assert .0005 < held.std(0).max() < .005 and (np.abs(np.diff(held, axis=0)).max(1) > 0).all()

def test_translation_needs_shake_and_a_full_render_and_has_its_own_name():
    assert len({rc.cache_name(p) for p in (shaky(), arc(), arc(reach=.3))}) == 3
    with pytest.raises(ValueError):
        params(reach=.2)
    with pytest.raises(ValueError):
        turn.make(arc(), None)

def test_the_truth_includes_the_translation():
    p, q = arc(), shaky()
    i = rc.n_frames(p) - 1
    a, b = rc.truth(p, i), rc.truth(q, i)
    assert 10 < b['x'] - a['x'] < 45        # moved about 5 cm to the right, 2 m away: the subject goes farther left
