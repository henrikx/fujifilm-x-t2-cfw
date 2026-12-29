"""Birds that turn, flocks and swarms at 156-200 mm (ultratrack/sim/rebuild/flock.py)."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import bench, flock

def test_the_same_seed_makes_the_same_pictures():
    a, b = (flock.frames(5, 'flock', 40, length=50) for _ in range(2))
    assert all((x.image == y.image).all() and (x.x, x.y) == (y.x, y.y) for x, y in zip(a, b))
    assert (flock.frames(6, 'flock', 40, length=20)[0].image != a[0].image).any()

@pytest.mark.parametrize('seed', range(6))
def test_a_bird_turns_several_times_and_back_and_dives(seed):
    f = flock.World(seed, 'turns', 45).birds[0]
    turned = np.abs(np.diff(np.unwrap(f.heading)))
    assert turned.sum() > np.radians(250)
    assert max(abs(a) for a in f.turns) > np.radians(140) and len(f.turns) >= 3
    assert f.climb.min() < np.radians(-30)

@pytest.mark.parametrize('kind', flock.KINDS)
def test_nothing_flies_as_no_bird_can(kind):
    """Turn rate from the bank, at most 70 degrees; speed 5 to 20 m/s."""
    for b in flock.World(3, kind, 45).birds:
        assert np.abs(b.bank).max() <= np.radians(70.5) and 4 < b.speed.min() and b.speed.max() < 21
        assert np.abs(np.gradient(np.unwrap(b.heading), flock.STEP / 1000)).max() < np.radians(320)

def test_truth_is_on_the_bird():
    """What differs from the sky lies around the place that the marks go by."""
    for span in 25, 60:
        for f in flock.frames(4, 'turns', span, length=600, rate=20, noise=0):
            if f.visible:
                y, x = np.mgrid[:480, :640]
                sky = np.median(f.image[..., 0])
                near = f.image[max(int(f.y - span), 0):int(f.y + span), max(int(f.x - span), 0):int(f.x + span), 0].astype(int)
                assert abs(near - sky).max() > 20
                m = span // 4
                here = f.image[int(f.y) - m:int(f.y) + m + 1, int(f.x) - m:int(f.x) + m + 1, 0].astype(int)
                assert abs(here - sky).max() > 12

def test_a_flock_crosses_the_bird_and_one_passes_nearer():
    crossed = 0
    for seed in range(8):
        w = flock.World(seed, 'flock', 40)
        assert 5 <= len(w.birds) <= 20
        near = [min(np.hypot(*(p[:2] - q[:2])) for p, q in [(w.where(0, t), w.where(k, t))]) for k in range(1, len(w.birds)) for t in range(0, 4000, 100)]
        crossed += min(near) < 60
        assert max(w.where(k, t)[2] for k in range(1, len(w.birds)) for t in range(0, 4000, 100)) > 60
        assert min(np.hypot(*(w.where(0, 0)[:2] - w.where(k, 0)[:2])) for k in range(1, len(w.birds))) > 40        # the press is where it is alone
    assert crossed >= 6
    assert len(flock.World(1, 'swarm', 11).birds) >= 40

def test_the_hand_shakes_more_at_200_mm_and_the_stabiliser_takes_some():
    calm, rough = (np.array([w.cam(t) for t in range(0, 4000, 17)]) for w in (flock.World(3, 'turns', 45, shake=k) for k in (.2, .5)))
    step = lambda a: np.abs(np.diff(a, 2, axis=0)).mean()
    assert step(rough) > 1.8 * step(calm)

def test_the_bench_knows_the_cases(monkeypatch):
    monkeypatch.setattr(flock, 'frames', lambda *a, real=flock.frames: (a[1:], real(*a, length=100)))
    how, f = bench.bird_frames('bird:turns:45:0.2', 3)
    assert how == ('turns', 45, .2) and len(f) == 6 and f[0].image.shape == (480, 640, 3)

def test_marks_say_what_went_wrong():
    w = flock.World(2, 'flock', 40)
    truth = [(t, *w.where(0, t)[:2], 20., True) for t in range(0, 1000, 17)]
    others = [[w.where(k, t) for k in range(1, len(w.birds))] for t, *_ in truth]
    on = [(x, y, True) for _, x, y, *_ in truth]
    inside = [flock.marks(truth, o, others) for o in (on, [(x, y, False) for x, y, _ in on], [(*o[0][:2], True) for o in others], [(-500, -500, True)] * len(on))]
    assert inside[0]['on'] == 1 and inside[1]['wait'] == 1 and inside[2]['other'] > .9 and inside[3]['sky'] == 1
    assert inside[0]['until'] is None and inside[1]['until'] == 0 and not inside[1]['back']

def test_a_bird_that_cannot_be_seen_is_not_pressed_on():
    assert all(flock.World(seed, 'turns', 13).shows() for seed in range(12))
