"""The fast versions of ultratrack/sim/fast.py give the same results to the last bit."""
import hashlib, os, sys
import numpy as np, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import bench, chase, fast, pan, slip, tracker, variants, worlds

@pytest.fixture
def switched():
    """switched(True / False): the fast or the original versions."""
    def switch(on):
        fast.disable()
        if on:
            assert set(fast.enable()) == set(fast.REPLACED), 'a replaced function has changed: check its fast version against it, then update KNOWN'
    yield switch
    fast.disable()

def both(switched, f):
    out = []
    for on in (False, True):
        switched(on)
        out.append(f())
    return out

def test_unknown_source_is_left_alone(monkeypatch):
    monkeypatch.setitem(fast.KNOWN, 'pan.sample', 'another')
    before = pan.sample
    try:
        assert 'pan.sample' not in fast.enable()
        assert pan.sample is before
    finally:
        fast.disable()

@pytest.mark.parametrize('w', (640, 320, 160, 80, 40))
def test_scaling(switched, w):
    img = np.random.default_rng(w).integers(0, 256, (480, 640, 3), np.uint8)
    img[:200] = 255                         # the largest sums
    for method in ('box', 'point'):
        a, b = both(switched, lambda: chase.scale_image(img, w, method))
        assert a.dtype == b.dtype and np.array_equal(a, b)
    a, b = both(switched, lambda: chase.pack422(chase.scale_image(img, w)))
    assert a == b

def test_sample(switched):
    rng = np.random.default_rng(1)
    for tex in (rng.normal(128, 40, (300, 900, 3)).astype(np.float32), rng.normal(128, 40, (160, 160, 3))):
        for ys, xs in ((np.arange(100) + 20.3, np.arange(120) + 33.7), (np.arange(90) - 7.5, np.arange(100) + 850.2),
                       (np.arange(70) * 1.7 - .2, np.arange(80) * .6 + 3), (np.arange(5) + 295., np.arange(1) + 4.), (rng.uniform(0, 150, 40), rng.uniform(0, 150, 50))):
            a, b = both(switched, lambda: pan.sample(tex, ys, xs))
            assert a.dtype == b.dtype and np.array_equal(a, b)

@pytest.mark.parametrize('case', ('turn:hard:120', 'lookalike:plain:20', 'crossing:hard:15', 'grows:hard:1.8', 'small:hard:24', 'flicker:hard:60', 'bird:trees:50', 'covered:95'))
def test_frames(switched, case):
    def frames():
        if case.startswith('bird'):
            return [f.image for f in bench.bird_frames(case, 3)[::12]]
        if case.startswith('covered'):
            return [f.image for f in bench.plain(case, 3)[::12]]
        w, _, times = bench.make(case, 3)
        return [w.frame(t).image for t in times[::6]]
    a, b = both(switched, frames)
    assert len(a) == len(b) and all(np.array_equal(x, y) for x, y in zip(a, b))

@pytest.mark.parametrize('who', ('stock', 'movement'))
def test_follower_and_all_its_memory(switched, who):
    w, _, times = bench.make('turn:hard:120', 4)
    frames = [w.frame(t) for t in times[:12]]
    def run():
        c, out = bench.Camera(bench.beside(frames[0], .1, 0), '3:2', prototype=variants.PROTOTYPES[who]()), []
        for f in frames:
            r = c.live_frame(f)
            out.append((r, hashlib.sha256(b''.join(bytes(c.uc.mem_read(a, b - a + 1)) for a, b, _ in c.uc.mem_regions())).hexdigest()))
        return out
    a, b = both(switched, run)
    assert a == b

@pytest.mark.parametrize('kind', ('firmware', 'plain', 'neon', 'ultra'))
def test_counting(switched, kind):
    """The same number of instructions and the same stack: the firmware, our code in Thumb, UltraTrack."""
    assert fast.library(), 'ultratrack/sim/count.sh first'
    import follow_arm, ultra_arm
    w, _, times = bench.make('turn:hard:120', 4)
    frames = [w.frame(t) for t in times[:6]]
    def run():
        if kind == 'firmware':
            c, counts = bench.Camera(bench.beside(frames[0], .1, 0), '3:2', count=True), []
            for f in frames[:2]: c.live_frame(f); counts.append(c.insns)
            return counts, bool(getattr(c.uc, '_counters', ()))
        if kind == 'ultra':
            b = ultra_arm.follow('smallwalk:hard:16+press', 3327, frames=2, count=True)
            return dict(b.calls), b.arm.lowest, bool(getattr(b.arm.uc, '_counters', ()))
        c = follow_arm.Camera((6, 3), kind, measure=True, count=True)
        for f in frames: c.live_frame(f)
        return c.insns, c.added, c.lowest, len(getattr(c.uc, '_counters', ())) == 2
    a, b = both(switched, run)
    assert a[:-1] == b[:-1] and a[0] and (a[-1], b[-1]) == (False, True)

def test_endless_call_is_an_error(switched, monkeypatch):
    switched(True)
    e = tracker.Emulator()
    monkeypatch.setattr(fast, '_dog', fast.Watchdog(.2))
    e.uc.mem_write(0x24b8000, bytes.fromhex('feffffea'))        # b .
    with pytest.raises(tracker.EmuError, match='no end within'):
        e.call(0x24b8000)
    assert e.cfg(0x16500) == 3                                  # and it goes on working
