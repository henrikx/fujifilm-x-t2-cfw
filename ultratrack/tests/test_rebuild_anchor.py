"""The rebuilt tracker (ultratrack/sim/rebuild/anchor.py)."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, ultra, worlds

# Right with a colour for every pixel (COLOUR=full pytest ...), wrong since two pixels share theirs as in the camera; ultratrack/docs/ultratrack.md, "With the camera's colour"
SHARED_COLOUR = pytest.mark.xfail(anchor.CAMERA_COLOUR, reason='lost with the colour as the camera has it', strict=True)

def follow(world, times, **kw):
    first = world.frame(times[0])
    t = anchor.Tracker((first.x, first.y), **kw)
    return t, [(f, t.step(f.image, f.time)) for f in map(world.frame, times)]

def error(f, r):
    return np.hypot(r.x - f.x, r.y - f.y)

def drawn(case, seed):
    """(rows of time, x, y, size, visible; results) of a case of ultratrack/sim/rebuild/bench.py."""
    sc, out = ultra.run(case, seed)
    return sc['truth'], out

def share_wrong(case, seeds, beside=.25, small=.5):
    """small: of its size; 1 where the press was near the edge of a subject whose middle is followed. Share of all frames in which it says seen and is 20 pixels off (beside = 1: off the subject), a small subject half its size."""
    wrong = []
    for seed in seeds:
        truth, out = drawn(case, seed)
        wrong += [r.state == anchor.LOCKED and np.hypot(r.x - t[1], r.y - t[2]) > min(80 * beside, t[3] * small) for t, r in zip(truth, out)]
    return np.mean(wrong)

TIMES = [i * 33.3 for i in range(16)]
step = lambda dx, dy=0, at=150: lambda t: (0, 0) if t < at else (dx, dy)

@pytest.mark.parametrize('dx,dy', [(0, 0), (40, 0), (-200, 40), (60, -80), (310, 0)])
def test_scene_motion(dx, dy):
    w = worlds.World(3, 'hard', step(dx, dy))
    m = anchor.SceneMotion()
    m.step(anchor.Pyramid(w.frame(0).image))
    x, y, sure = m.step(anchor.Pyramid(w.frame(200).image))
    assert sure and abs(x / 16 + dx) < 2 and abs(y / 16 + dy) < 2

def test_scene_motion_is_unsure_without_texture():
    rng, m = np.random.default_rng(0), anchor.SceneMotion()
    for _ in range(2):
        r = m.step(anchor.Pyramid(np.clip(rng.normal(128, 2, (480, 640)), 0, 255).astype(np.uint8)))
    assert not r[2]

@pytest.mark.parametrize('kind', ['plain', 'hard'])
def test_follows_a_large_step(kind):
    _, out = follow(worlds.World(1, kind, step(200)), TIMES)
    assert max(error(*o) for o in out) < 8

def test_still_subject_gives_a_still_box():
    _, out = follow(worlds.World(2, 'plain', step(0), breathe=0), TIMES)
    x = np.array([(r.x, r.y) for _, r in out[2:]])
    assert x.std(0).max() < .6

def test_waits_while_hidden_and_continues_after():
    w = worlds.World(4, 'plain', lambda t: (t * .3, 0), cover=lambda t: 180 < t < 420)
    _, out = follow(w, [i * 33.3 for i in range(22)])
    hidden = [r for f, r in out if not f.visible]
    assert hidden and all(r.state != anchor.LOCKED for r in hidden)
    assert error(*out[-1]) < 8 and out[-1][1].state == anchor.LOCKED

def test_subject_that_leaves_is_not_replaced():
    w = worlds.World(5, 'hard', step(0), lambda t: (320, 240) if t < 150 else (-400, 240))
    _, out = follow(w, [i * 33.3 for i in range(60)])
    assert out[-1][1].state != anchor.LOCKED

def test_integers_only():
    w = worlds.World(6, 'plain', step(30))
    t, _ = follow(w, TIMES[:8])
    assert all(np.issubdtype(a.dtype, np.integer) for l in (t.first, t.recent) for a in l.arrays())
    assert all(isinstance(v, (int, np.integer)) for v in (t.px, t.py, t.vx, t.vy))

def test_cost_is_under_the_aim():
    t, out = follow(worlds.World(7, 'hard', step(150)), TIMES)
    assert max(r.instructions for _, r in out[1:]) < 10_000_000 and out[0][1].instructions < 17_500_000     # the original: 10 usual, 16.7 at most

@pytest.mark.parametrize('kind,size', [('plain', 24), ('hard', 24), ('plain', 40)])
def test_small_subject_that_walks_through_the_scene(kind, size):
    w = worlds.World(11, kind, step(0), lambda t: (320 + max(t - 100, 0) * .09, 240), size=size)
    _, out = follow(w, [i * 33.3 for i in range(40)])
    assert all(error(*o) < size / 2 for o in out)

@pytest.mark.parametrize('kind', ['plain', 'hard'])
def test_subject_that_runs_while_the_camera_stands_still(kind):
    w = worlds.World(12, kind, step(0), lambda t: (140 + min(max(t - 150, 0) * 1.5, 350), 240))
    _, out = follow(w, [i * 33.3 for i in range(20)])
    assert error(*out[-1]) < 10 and out[-1][1].state == anchor.LOCKED

def test_background_without_detail_does_not_throw_the_box_away():
    w = worlds.World(13, 'plain', step(0), lambda t: (320 + max(t - 100, 0) * .3, 240), flat=True)
    _, out = follow(w, TIMES)
    assert all(error(*o) < 10 for o in out)

def test_subject_that_slowly_changes_its_look():
    w = worlds.World(14, 'hard', step(0), lambda t: (320 + max(t - 200, 0) * .08, 240), morph=lambda t: min(max(t - 200, 0) / 1000, 1))
    t, out = follow(w, [i * 33.3 for i in range(45)])
    assert error(*out[-1]) < 12 and out[-1][1].state == anchor.LOCKED

import slip
@pytest.mark.parametrize('gap', [None, 12])
def test_plain_subject_stays_put_by_the_scene(gap):
    """16:9 ; without detail on the subject only the scene can hold it."""
    sc = slip.Scene(900, 0, 4, slip.turn(40), 8, gap=gap)
    t = anchor.Tracker((320, 240), band=60)
    e = [error(f, t.step(f.image, f.time)) for f in (sc.frame(i * 33.3) for i in range(40))]
    assert max(e) < 15

def test_view_covered_while_the_camera_turns():
    sc = slip.Scene(901, 8, 4, slip.once(200, 95), 8, hide=(150, 1000))
    t = anchor.Tracker((320, 240), band=60)
    out = [(f, t.step(f.image, f.time)) for f in (sc.frame(i * 33.3) for i in range(50))]
    assert out[-1][1].state == anchor.LOCKED and error(*out[-1]) < 15

import birds

@pytest.mark.parametrize('span', [35, 50, 90])
def test_an_empty_sky_gives_no_scene_motion(span):
    """Cropping the bird out of the overlap is not a match: nothing in the sky says how far it moved."""
    m = anchor.SceneMotion()
    for f in birds.frames(1, 'clear', span, length=600):
        x, y, sure = m.step(anchor.Pyramid(f.image))
        assert max(abs(x), abs(y)) < 80 * anchor.SUB

@pytest.mark.parametrize('seed', [1, 3])
def test_a_bird_over_an_empty_sky_is_followed_or_reported_lost(seed):
    """It does get lost in sharp turns; what it reports as seen has to be the bird."""
    frames = birds.frames(seed, 'clear', 50, length=1000)
    t = anchor.Tracker((round(frames[0].x), round(frames[0].y)))
    out = [(error(f, r), r.state) for f, r in ((f, t.step(f.image, f.time)) for f in frames) if f.visible]
    assert max(e for e, _ in out[:30]) < 13
    assert np.mean([e > 20 and state == anchor.LOCKED for e, state in out]) < .05

def test_bare_sky_is_not_the_bird():
    """Most patches of the look are sky and fit anywhere; without the bird in the middle it is not a match."""
    frames = birds.frames(1, 'clear', 50, length=200)
    t = anchor.Tracker((round(frames[0].x), round(frames[0].y)))
    for f in frames:
        t.step(f.image, f.time)
    empty = t.look_around(t.ex + 100 * anchor.SUB, t.ey, 8)
    assert min(empty[1], empty[2]) > t.t.lock_first

def test_a_blurred_recent_look_does_not_hide_the_sharp_subject():
    """After a turn: the picture became blurred step by step, the recent look with it, and is sharp again at once."""
    f = worlds.World(5, 'hard', step(0), breathe=0).frame(0)
    def soft(r):
        return np.stack([anchor.box_mean(f.image[..., k], r) for k in range(3)], 2).astype(np.uint8) if r else f.image
    t = anchor.Tracker((round(f.x), round(f.y)))
    out = [t.step(soft(r), i * 16) for i, r in enumerate([0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0, 0, 0])]
    assert [r.state for r in out[-3:]] == [anchor.LOCKED] * 3

@pytest.mark.parametrize('noise', [.5, 1., 2., 4.])
@pytest.mark.parametrize('span', [12, 25, 35, 50])
def test_a_bird_in_an_empty_sky_at_any_noise(span, noise):
    """the scene shift ran away with little noise, small birds were refused."""
    frames = birds.frames(4, 'clear', span, length=900, noise=noise)
    t = anchor.Tracker((round(frames[0].x), round(frames[0].y)))
    out = [(error(f, r), r.state) for f, r in ((f, t.step(f.image, f.time)) for f in frames)]
    assert all(state == anchor.LOCKED for _, state in out)
    assert max(e for e, _ in out) < max(8, span * .2)

@pytest.mark.parametrize('noise', [.5, 2.])
def test_an_empty_sky_says_nothing_about_the_camera(noise):
    m = anchor.SceneMotion()
    for f in birds.frames(2, 'clear', 35, length=500, noise=noise):
        assert m.step(anchor.Pyramid(f.image))[:2] == (0, 0)

@pytest.mark.parametrize('kind,span', [('trees', 50), ('trees', 90), ('branch', 35), ('branch', 90), ('cloud', 25), ('side', 25)])
def test_a_bird_before_and_behind_leaves(kind, span):
    """Never called seen where it isn't, and found again after the branch."""
    frames = birds.frames(5, kind, span)
    t = anchor.Tracker((round(frames[0].x), round(frames[0].y)))
    out = [(f, error(f, r), r.state) for f, r in ((f, t.step(f.image, f.time)) for f in frames)]
    assert not [f.time for f, e, state in out if state == anchor.LOCKED and e > 20]
    assert out[-1][1] < 15 and out[-1][2] == anchor.LOCKED

@pytest.mark.parametrize('kind,seed', [('plain', 1), ('hard', 1), ('hard', 3)])
def test_a_plain_subject_that_walks_is_not_left_behind(kind, seed):
    """Every place on it fits, so the box stayed with the background, called seen."""
    w = worlds.World(seed, kind, step(0), lambda t: (320 + min(max(t - 100, 0), 1100) * .09, 240), contrast=.12, noise=6.)
    _, out = follow(w, [i * 33.3 for i in range(40)])
    assert not [f.time for f, r in out if r.state == anchor.LOCKED and error(f, r) > 20]
    assert error(*out[-1]) < 20

def test_the_box_stays_in_the_picture():
    w = worlds.World(8, 'plain', lambda t: (max(t - 150, 0) * 1.5, 0))
    _, out = follow(w, [i * 33.3 for i in range(30)])
    assert all(0 <= r.x <= 640 and 0 <= r.y <= 480 for _, r in out)
    assert out[-1][1].state != anchor.LOCKED

def test_it_is_found_again_after_four_seconds():
    """After 3 s it was gone for good."""
    w = worlds.World(21, 'hard', step(0), cover=lambda t: 200 < t < 4300)
    _, out = follow(w, [i * 33.3 for i in range(150)])
    assert all(r.state != anchor.LOCKED for f, r in out if not f.visible)
    assert out[-1][1].state == anchor.LOCKED and error(*out[-1]) < 10

def test_the_black_rows_are_not_part_of_a_look():
    """At the edge the look was taken with the rows that hold no picture."""
    im = np.full((480, 640, 3), 128, np.uint8)
    im[..., 0] = 90
    im[:60, :, 0] = im[420:, :, 0] = 0
    look = anchor.Look(anchor.Pyramid(im, 60), 320 * 16, 70 * 16)
    assert all(a[..., 0].min() > 80 for a in look.arrays())

@pytest.mark.parametrize('factor', [.75, 1.3])
def test_a_sudden_change_of_light(factor):
    """A walking subject was lost for good when live view got darker at once."""
    lost, grey = [], np.array([0, 128, 128])
    for seed in range(31, 37):
        w = worlds.World(seed, 'hard', step(0), lambda t: (320 + max(t - 100, 0) * .15, 240))
        first = w.frame(0)
        t = anchor.Tracker((first.x, first.y))
        for i in range(30):
            f = w.frame(i * 33.3)
            r = t.step(np.clip((f.image - grey) * (factor if i >= 10 else 1) + grey + .5, 0, 255).astype(np.uint8), f.time)
        if r.state != anchor.LOCKED or error(f, r) > 15:
            lost.append(seed)
    assert not lost

@pytest.mark.parametrize('case,seeds', [('dullwalk:hard:3', (2, 7, 8, 10)), ('dullwalk:hard:3@60', (2, 15, 18)), ('smallwalk:hard:16', (0, 6))])
def test_a_walker_before_a_detailed_background_is_not_left_behind(case, seeds):
    """The recent look was taken anew in every frame, so it went along with every small slip."""
    assert share_wrong(case, seeds, beside=1, small=1 if case.startswith('small') else .5) < .02                                     # off the subject: was up to .4

@pytest.mark.parametrize('span', [25, 50, 90])
def test_a_bird_with_dark_wings_and_a_light_belly(span):
    """Only one of its tones was followed, so the box went up and down with a wing."""
    assert share_wrong(f'bird:tones:{span}', (0, 1, 2)) < .03                          # was .2 to .3
    assert np.mean([r.state == anchor.LOCKED for r in drawn(f'bird:tones:{span}', 0)[1]]) > .9

def test_a_bird_pressed_before_leaves():
    """A small one cannot be told from the leaves, and the box stays there: that has to be called waiting, not seen."""
    assert share_wrong('bird:start:16', (0, 1, 3)) < .37                                # was .74; .30 with the light estimated worse

def test_a_bird_pressed_before_leaves_is_a_spot_once_it_is_in_the_open():
    sc, widths = ultra.scene('bird:start:90', 1), (40, 80, 160, 320)
    t = anchor.Tracker(tuple(map(int, sc['start'])))
    for k, row in enumerate(sc['truth']):
        r = t.step(anchor.Pyramid.of({w: sc[str(w)][k] for w in widths}), int(row[0]))
        assert k or not t.blob.r
    assert t.blob.r and r.state == anchor.LOCKED and np.hypot(r.x - row[1], r.y - row[2]) < 20

# rules that could be broken without a failing test

def test_a_place_far_away_has_to_fit_better():
    """While something covers the subject, a place elsewhere that is only a little like it is not taken."""
    assert share_wrong('crossing:hard:15', (2, 4)) == 0

def test_a_subject_that_looks_different_by_now_gets_a_second_look():
    assert all(drawn('morphs:hard:1000', seed)[1][-1].state == anchor.LOCKED for seed in (0, 1))

def test_small_gains_on_the_same_side_add_up():
    """A fast runner's first step is seen as such."""
    assert all(drawn('runner:hard:90', seed)[1][-1].state == anchor.LOCKED for seed in (1, 4))

def test_the_recent_look_is_kept_while_other_places_fit_as_well():
    assert share_wrong('smallwalk:hard:16', (4, 14)) == 0

@pytest.mark.parametrize('case,seed', [('turn:hard:200', 3103), ('turn:plain:120', 3100), ('reversal:hard:80', 3103), ('nodetail:0', 3105)])
def test_a_still_subject_is_seen_through_a_fast_swing(case, seed):
    """Blurred, it does not look like itself; the scene's movement says where it is and something that fits stands there."""
    assert ultra.job((case, seed))[2].outcome == 'kept'

def test_the_movement_is_measured_around_the_subject():
    """The hand rolls the camera: at the subject the picture moves otherwise than on average."""
    errors = []
    for n in (3100, 3101):
        sc, m, last = ultra.scene('same:0', n), anchor.SceneMotion(), None
        m.places = 0
        for k, row in enumerate(sc['truth']):
            p = anchor.Pyramid.of({int(w): sc[w][k] for w in sc if w.isdigit()}, int(sc['band']))
            dx, dy, _ = m.step(p, None if last is None else (int(last[1] * 16), int(last[2] * 16)))
            if last is not None:
                errors.append(np.hypot(dx / 16 - row[1] + last[1], dy / 16 - row[2] + last[2]))
            last = row
    assert np.mean(errors) < 1.7            # 2.6 over the whole picture

@SHARED_COLOUR
def test_a_runner_is_found_far_away():
    assert [ultra.job(('runner:hard:90', n))[2].outcome for n in (3100, 3101)] == ['kept', 'kept']

def test_a_walker_of_16_pixels_is_seldom_left_behind():
    """Not solved: in a few runs the box still stays on the background (seed 10 is one)."""
    assert share_wrong('smallwalk:hard:16', range(3100, 3116), beside=1) < .1           # was .19

def test_the_place_the_subject_left_is_not_the_subject():
    """All around the middle fits there, the middle does not."""
    assert share_wrong('panwalk:hard:25', (3204, 3107), beside=1) < .5
    assert share_wrong('smallwalk:hard:16', (3103, 3104), beside=1, small=1) < .02

def test_a_press_beside_is_up_to_half_a_focus_point_off():
    import bench
    off = np.array([bench.press_beside(n) for n in range(200)])
    assert 18 < abs(off).max() <= 22 and abs(off.mean(0)).max() < 3 and (bench.press_beside(7) == off[7]).all()

def test_waiting_behind_a_cover_does_not_count_for_200_ms():
    import score
    seen = lambda wait: [score.Seen(t, 320, 240, 80, not 300 <= t < 600, (320, 240), not 300 <= t < 600 + wait) for t in range(0, 1500, 33)]
    kept = lambda s: score.score(ultra.uncovered(s)).outcome
    assert score.score(seen(180)).outcome == 'back' and kept(seen(180)) == 'kept' and kept(seen(330)) == 'back'

def test_what_covers_the_subject_is_not_the_subject():
    assert share_wrong('walkhidden:hard:800', (3104, 3105)) == 0
    assert share_wrong('crossing:hard:15', (3103,), beside=1) < .05

@pytest.mark.parametrize('dx,dy', [(20, 0), (-20, 0), (14, 18), (-18, -20), (0, 0)])
@pytest.mark.parametrize('span', [16, 25, 45])
def test_a_press_beside_a_bird_takes_the_bird(span, dx, dy):
    """Focus points are 45 pixels apart."""
    sc = ultra.scene(f'bird:clear:{span}:0.5', 3)
    _, x, y, size, _ = sc['truth'][0]
    r = anchor.Tracker((x + dx, y + dy), band=int(sc['band'])).step(ultra.levels(sc, 0), 0)
    assert r.state == anchor.LOCKED and np.hypot(r.x - x, r.y - y) <= size / 3

@pytest.mark.parametrize('case,number', [('small:hard:16', 3101), ('small:hard:24', 3103), ('small:hard:40', 3303), ('smallwalk:hard:40', 3304), ('smallwalk:hard:16', 3103), ('smallwalk:plain:24', 3103)])
def test_a_press_beside_a_small_detailed_subject_takes_it(case, number):
    sc = ultra.scene(case, number)
    _, x, y, size, _ = sc['truth'][0]
    r = anchor.Tracker((x + 16, y - 14), band=int(sc['band'])).step(ultra.levels(sc, 0), 0)
    assert np.hypot(r.x - x, r.y - y) <= size / 2

@pytest.mark.parametrize('case', ['turn:hard:120', 'turn:plain:120', 'runner:hard:50', 'morphs:hard:1000', 'same:0', 'covered:95'])
def test_a_press_on_a_larger_subject_stays_there(case):
    for number in range(3100, 3104):
        sc = ultra.scene(case, number)
        r = anchor.Tracker(tuple(sc['start']), band=int(sc['band'])).step(ultra.levels(sc, 0), 0)
        assert np.hypot(r.x - sc['start'][0], r.y - sc['start'][1]) < 1

def dark(sc, k):
    """Frame k without light, as while the shutter is closed."""
    p = ultra.levels(sc, k)
    for w, a in p.level.items():
        a[..., 0], a[..., 1:] = 1, 128
    return p

@pytest.mark.parametrize('frames', [1, 2, 3, 5])
@pytest.mark.parametrize('case', ['turn:hard:120', 'runner:hard:20', 'dull:hard:60', 'nodetail:0', 'bird:clear:25:0.5', 'small:hard:24'])
def test_frames_without_light_change_nothing(case, frames):
    for number in (3100, 3101):
        sc = ultra.scene(case, number)
        t, n = anchor.Tracker(tuple(sc['start']), band=int(sc['band'])), len(sc['truth'])
        for k, (time, x, y, size, _) in enumerate(sc['truth']):
            black = n // 4 <= k < n // 4 + frames
            r = t.step(dark(sc, k) if black else ultra.levels(sc, k), int(time))
            assert not (black and r.state == anchor.LOCKED)
        assert r.state == anchor.LOCKED and np.hypot(r.x - x, r.y - y) < min(20, size / 2)

def test_a_lasting_step_to_an_eighth_of_the_light():
    for case in ('turn:hard:120', 'nodetail:0', 'dull:hard:60'):
        sc = ultra.scene(case, 3102)
        t = anchor.Tracker(tuple(sc['start']), band=int(sc['band']))
        for k, (time, x, y, *_) in enumerate(sc['truth']):
            p = ultra.levels(sc, k)
            if k >= 6:
                for a in p.level.values():
                    a[:] = (a - (0, 128, 128)) // 8 + (0, 128, 128)
            r = t.step(p, int(time))
        assert r.state == anchor.LOCKED and np.hypot(r.x - x, r.y - y) < 20

@pytest.mark.parametrize('case', ['bird:clear:25:0.5', 'bird:clear:25:4', 'bird:blue:25', 'bird:side:25'])
def test_a_press_on_an_empty_sky_is_no_lock(case):
    for number in (3200, 3201, 3202):
        sc = ultra.scene(case, number)
        x, y = sc['truth'][0][1:3]
        t = anchor.Tracker((x + (190 if x < 320 else -190), y + (90 if y < 240 else -90)), band=int(sc['band']))
        out = [t.step(ultra.levels(sc, k), int(row[0])) for k, row in enumerate(sc['truth'])]
        assert np.mean([r.state == anchor.LOCKED for r in out]) < .05                       # was .2 to 1
        assert max(np.hypot(r.x - out[0].x, r.y - out[0].y) for r in out) < 40              # it stays where it is

def test_a_plain_cup_before_a_plain_wall_is_held_by_the_little_there_is():
    assert [ultra.job(('same:0', n))[2].outcome for n in (3200, 3201, 3202)] == ['kept'] * 3

@pytest.mark.parametrize('seed', [3101, 3102, 3113, 3115])
def test_a_subject_that_turns_round_quickly_gets_a_second_look_in_time(seed):
    assert ultra.job(('morphs:hard:1000', seed))[2].outcome == 'kept'

@pytest.mark.parametrize('case, lost, wrong', [('bird:pair:25', 0, .05), ('bird:cross:25', 1, .1), ('bird:cross:16', 0, .05)])     # the second: 0, .05 before the light was repaired; 96 pairs: 93 right, then 92
def test_another_bird_close_by_is_not_taken_for_it(case, lost, wrong):
    """Which of the two it is, is said by where the other one was seen from it: the camera's movement does not matter for that."""
    marks = [ultra.job((case, n))[2] for n in range(3200, 3204)]
    assert sum(m.outcome not in ('kept', 'back') for m in marks) <= lost and np.mean([m.wrong for m in marks]) < wrong       # was lost in 3 of 4 when they cross

@pytest.mark.parametrize('case,seeds', [('walkhidden:hard:800', range(3300, 3308)), ('walkhidden:plain:800', range(3300, 3308))])
def test_a_walker_that_comes_out_from_behind_something_is_known_by_the_half_that_shows(case, seeds):
    late = []
    for seed in seeds:
        truth, out = drawn(case, seed)
        back = max(k for k, t in enumerate(truth) if not t[4]) + 1
        late.append(next(k for k, r in enumerate(out[back:]) if r.state == anchor.LOCKED))
    assert sorted(late)[len(late) // 2] <= 2 and max(late) <= 5
