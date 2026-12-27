"""How ultratrack/sim/rebuild/bench.py turns a run into marks (ultratrack/sim/score.py)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import bench

def run(states, errors=None, start=0):
    errors = errors or [0] * len(states)
    return dict(band=27, truth=[[33. * i, 300, 200, 90, True] for i in range(len(states))],
                out={'rebuild': [(300 + e, 200, s, 0) for s, e in zip(states, errors)]})

def test_held_by_the_scene_counts_as_lost_for_one_and_as_a_match_for_the_other():
    m = bench.marks(run([1, 1, 2, 2, 2, 2]))
    assert (m['rebuild'].outcome, m['rebuild+held'].outcome) == ('lost', 'kept')

def test_a_wrong_place_held_by_the_scene_is_wrong_for_the_second():
    m = bench.marks(run([1, 1, 2, 2, 2, 2], [0, 0, 0, 80, 80, 80]))
    assert (m['rebuild'].wrong, m['rebuild+held'].outcome) == (0, 'drift')

def test_the_first_frame_is_not_judged():
    assert bench.marks(run([1, 1, 1], [99, 0, 0]))['rebuild'].judged == 2

def test_the_spot_keeps_its_place_on_a_growing_subject():
    from chase import Frame
    frames = [Frame(None, i, 300, 200, 80 * (1 + i), True) for i in range(2)]
    bench.follow, old = (lambda *a: [(0, 0, 1, 0)] * 2), bench.follow
    try:
        assert bench.trace(['stock'], frames, (320, 200))['truth'][1][1:3] == [340, 200]
    finally:
        bench.follow = old

def test_guard_starts_on_the_exact_pixel_and_sees_the_same_frames():
    w, _, times = bench.make('hidden:hard:300', 200)
    frames = [w.frame(t) for t in times[:7]]               # before it is covered
    start = bench.beside(frames[0], .2, -.1)
    loop = bench.guard_loop(start, '3:2')
    out = [loop.frame(f, bench.readings_of(bench.guard_bench.world_surfaces(w), 200), f.time) for f in frames]
    assert loop.camera.starts[0][1] == start
    assert not out[-1].result.lost and abs(out[-1].result.x - frames[-1].x - (start[0] - frames[0].x)) < 20
    assert out[0].chosen is not None                            # the choice of focus points got its distances

def test_guard_gets_distances_and_the_others_do_not():
    asked = []
    w, _, times = bench.make('turn:hard:60', 200)
    frames = [w.frame(t) for t in times[:3]]
    readings = lambda t: asked.append(t) or bench.readings_of(bench.guard_bench.world_surfaces(w), 200)(t)
    bench.trace(['stock', 'rebuild'], frames, bench.beside(frames[0], 0, 0), '3:2', readings)
    assert not asked
    bench.trace(['guard'], frames, bench.beside(frames[0], 0, 0), '3:2', readings)
    assert asked == [f.time for f in frames]

def test_distances_of_a_bird_and_of_what_hides_it():
    from chase import Frame
    from guard_bench import NEAR, FRONT, BACK
    f = Frame(None, 0, 300, 200, 40, True)
    assert bench.frame_surfaces([f])(0) == [(300, 200, 40, 40, NEAR)]
    assert bench.frame_surfaces([Frame(None, 0, 300, 200, 40, False)])(0)[0][4] == FRONT
    assert bench.frame_surfaces([f], (160, 124))(0) == [(300, 200, 160, 124, NEAR)]
    r = bench.readings_of(bench.frame_surfaces([f]), 1)(0)
    assert sum(q == 0 and abs(d - BACK) < 100 for q, d in r.values()) > len(r) / 2
    r = bench.readings_of(bench.frame_surfaces([f]), 1, empty=True)(0)      # nothing to measure in an empty sky
    assert not any(q == 0 and abs(d - NEAR) > 100 for q, d in r.values())

def test_a_rate_after_the_case_gives_the_same_movement_with_more_pictures():
    (a, _, slow), (b, _, fast) = bench.make('runner:hard:50', 200), bench.make('runner:hard:50@60', 200)
    assert abs(len(fast) - 2 * len(slow)) <= 1 and a.where(400) == b.where(400)

def test_the_walker_passes_behind_something_fixed_for_that_long():
    w, _, times = bench.make('walkhidden:hard:800', 200)
    seen = [w.frame(t).visible for t in times]
    gone = [t for t, v in zip(times, seen) if not v]
    assert seen[0] and seen[-1] and abs(gone[-1] - gone[0] - 800) < 80
    assert len(gone) == sum(gone[0] <= t <= gone[-1] for t in times)
    assert w.front(0) == w.front(900) and w.subject(gone[-1])[0] != w.subject(gone[0])[0]

def test_picture_noise_of_a_bird_case():
    std = lambda case: bench.bird_frames(case, 200)[0].image[40:80, :40, 1].std()
    assert std('bird:clear:35:0.5') < 1 < std('bird:clear:35')

def test_a_case_can_have_another_picture_noise():
    clean, usual = (bench.make(c, 1)[0].frame(0).image.astype(float) for c in ('turn:hard:60%0.5', 'turn:hard:60'))
    assert .5 < (usual - clean).std() < 3 and bench.make('turn:hard:60@60%0.5', 1)[2][1] < 17
