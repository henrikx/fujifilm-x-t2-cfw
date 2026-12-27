"""The follower's references brought to the brightness of the picture (ultratrack/sim/exposure_match.py)."""
import numpy as np
import pytest
import chase, exposure_match as em, session, variants
from session import World, frame_times, point_xy

START = point_xy((6, 3))

def frames(factor, cam=lambda t: (0, 0), n=24, kind='hard', seed=3, subject=lambda t: START, noise=1.):
    """factor(i): on the encoded picture of frame i, colours included."""
    w, out = World(seed, kind, cam, subject, noise=noise), []
    for i, t in enumerate(frame_times(n * 33.4, 30)[:n]):
        f = w.frame(t)
        a = chase.to_ycc(f.image).astype(float) - (0, 128, 128)
        out.append(chase.dataclasses.replace(f, image=np.clip(a * factor(i) * .7 + (0, 128, 128) + .5, 0, 255).astype(np.uint8)))
    return out

def run(prototype, fs, **kw):
    c = session.Camera(prototype=prototype, **kw)
    return c, [c.live_frame(f) for f in fs]

def lost(out):
    return sum(r.lost for r in out)

CHANGES = {'at once brighter': lambda i: 1.3 if i > 5 else 1., 'at once darker': lambda i: .7 if i > 5 else 1.,
           'slowly brighter': lambda i: 1 + .03 * min(max(i - 3, 0), 13), 'slowly darker': lambda i: 1 - .03 * min(max(i - 3, 0), 13)}

@pytest.mark.parametrize('name', CHANGES)
def test_still_subject_is_kept_when_the_brightness_changes(name):
    fs = frames(CHANGES[name])
    assert lost(run(variants.Movement(), fs)[1]) > 5
    c, out = run(em.Matched(), fs)
    assert lost(out) == 1 and not out[-1].lost          # the refusal that turns it on
    assert max(np.hypot(r.x - f.x, r.y - f.y) for r, f in zip(out, fs)) < 6

@pytest.mark.parametrize('name', CHANGES)
def test_ratio_of_the_brightness_in_a_turn(name):
    m = em.Matched()
    run(m, frames(CHANGES[name], lambda t: (.3 * t, .05 * t)))
    assert abs(m.level / em.ONE / CHANGES[name](23) - 1) < .06

def test_same_brightness_changes_nothing():
    fs = frames(lambda i: 1., lambda t: (.4 * t, 0))
    a, b = run(variants.Movement(), fs), run(em.Matched(), fs)
    assert [(r.x, r.y, r.score) for r in a[1]] == [(r.x, r.y, r.score) for r in b[1]]
    assert bytes(a[0].uc.mem_read(chase.WORK + em.FIRST, em.LENGTH)) == bytes(b[0].uc.mem_read(chase.WORK + em.FIRST, em.LENGTH))

def test_the_first_look_itself_stays():
    m = em.Matched()
    c, look = session.Camera(prototype=m), []
    for f in frames(CHANGES['slowly brighter']):
        c.live_frame(f)
        look.append(bytes(c.uc.mem_read(chase.WORK + em.FIRST, em.LENGTH)))
    assert len(set(look[1:])) == 1

def test_scaled_reference_is_the_one_of_the_brighter_picture():
    fs = frames(lambda i: 1.25 if i > 3 else 1., n=8, noise=0.)
    ref = lambda c: np.frombuffer(bytes(c.uc.mem_read(chase.WORK + em.LAST, em.LENGTH)), '<i4')
    before, after = (ref(run(None, fs[k:k + 3])[0]) for k in (0, 5))
    used = before != 0
    wrong = lambda x: np.abs(x - after)[used].mean() / np.abs(before - after)[used].mean()
    assert wrong(em.scaled(before, round(1.25 * em.ONE))) < .25

def test_another_subject_is_refused_as_before():
    """At the change of brightness another subject takes the place."""
    a, b = frames(CHANGES['at once brighter']), frames(CHANGES['at once brighter'], seed=8)
    fs = a[:6] + b[6:]
    assert lost(run(em.Matched(), fs)[1][6:]) >= 15

def test_new_press_starts_from_the_new_look():
    fs, m = frames(CHANGES['slowly brighter'], n=40), em.Matched()
    c = session.Camera(prototype=m)
    for f in fs[:20]:
        c.live_frame(f)
    c.press((6, 3))
    assert lost([c.live_frame(f) for f in fs[20:]]) <= 1 and abs(m.first / m.level - 1) < .02

def test_brightness_does_not_drift_while_the_camera_is_held():
    m, rng = em.Matched(), np.random.default_rng(1)
    w = World(5, 'hard', lambda t: (12 * np.sin(t / 90), 8 * np.sin(t / 70)), lambda t: START)
    look = lambda t: m.shrink(w.frame(t).image)
    class Still:
        following, uc, write = True, type('', (), {'hook_add': lambda *a, **k: None}), None
        read = staticmethod(lambda *a: 0)
    for t in frame_times(10000, 30):
        m.new_frame(Still, w.frame(t).image)
        w.cache.clear()
    assert abs(m.level / em.ONE - 1) < .01

def test_rows_are_compared_only_where_both_pictures_show_the_same():
    """A jump of a third of the picture: beside the common part, one shows something bright on top, the other at the bottom."""
    rng = np.random.default_rng(2)
    scene = np.repeat(np.repeat(rng.integers(40, 120, (30, 60)), 4, 0), 4, 1)[:, :220].astype(np.float32)
    a, b = scene[:106, :160].copy(), scene[:106, 56:216].copy()
    a[:30, :50] += 120
    b[-30:, -50:] += 120
    assert np.abs(np.subtract(em.Matched().estimate(a, b * 1.2), (-224, 0))).max() <= 8

def test_references_stay_as_they_are_until_the_original_refuses():
    """A bright subject near white: its contrast does not grow with the rest of the picture."""
    fs = frames(lambda i: 1 + .01 * min(max(i - 3, 0), 10))
    m = em.Matched()
    c, out = run(m, fs)
    assert not m.on and [(r.x, r.y, r.score) for r in out] == [(r.x, r.y, r.score) for r in run(em.Rows(), fs)[1]]
