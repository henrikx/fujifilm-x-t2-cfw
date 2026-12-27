"""The combined prototype around the original follower and point choice (ultratrack/sim/guard.py)."""
import types
import numpy as np
import pytest
import guard, guard_bench as gb, session, worlds
import point_choice as pc
from session import Camera, World, frame_times, point_xy

START = point_xy((6, 3))
LAX = {0x53b9: 0xff, 0x53ba: 0xff}          # the original accepts almost anything
DEPTH = pc.DEPTH

def world(cam=lambda t: (0, 0), subj=None, kind='hard', seed=0, **kw):
    return World(seed, kind, cam, subj or (lambda t: START), **kw)

def run(w, times, parts, point=(6, 3), readings=None, **kw):
    c = guard.camera(point, parts, **kw)
    out = []
    for t in times:
        if readings and c.prototype:
            c.prototype.measured(t, readings(t))
        out.append((w.frame(t), c.live_frame(w.frame(t))))
    return c, out

def error(out):
    return max(np.hypot(r.x - f.x, r.y - f.y) for f, r in out)

def same(a, b):
    return [(r.x, r.y, r.score, r.lost) for _, r in a] == [(r.x, r.y, r.score, r.lost) for _, r in b]

# --- parts ------------------------------------------------------------------------------------------

def test_no_parts_is_stock():
    w, T = world(lambda t: (t * .8, 0)), frame_times(400)
    c = Camera()
    assert same(run(w, T, ())[1], [(w.frame(t), c.live_frame(w.frame(t))) for t in T])

def test_unknown_part_is_refused():
    with pytest.raises(ValueError):
        guard.camera((6, 3), ('lok',))

def test_first_look_accepts_a_slow_turn():
    w = world(lambda t: (t * .5, 0))
    c, out = run(w, frame_times(300), ('look',))
    assert c.prototype.rejected == 0 and error(out) < 10

GONE = lambda t: START if t < 42 else (-300, 0)

def test_first_look_turns_a_jump_to_the_background_into_a_loss():
    w, T = world(subj=GONE), frame_times(150)
    assert not run(w, T, (), cfg_overrides=LAX)[1][-1][1].lost
    c, out = run(w, T, ('look',), cfg_overrides=LAX)
    assert out[-1][1].lost and (out[-1][1].x, out[-1][1].y) == (out[1][1].x, out[1][1].y)

def test_a_refused_match_leaves_the_old_template():
    w, T = world(subj=lambda t: START if t < 42 or t > 142 else (-300, 0)), frame_times(250)
    c, out = run(w, T, ('look',), cfg_overrides=LAX)
    assert c.prototype.rejected and not out[-1][1].lost and error(out[-2:]) < 10

def test_plain_subject_is_told_from_plain_background_by_tone():
    # no texture on either: only brightness and colour differ
    flat = lambda y, cb, cr: np.stack([np.full((240, 320), v, np.float32) for v in (y, cb, cr)], 2)
    a = guard.Look.of(flat(60, 120, 160), 320, 240)
    assert a.difference(flat(60, 120, 160), 320, 240) < .1
    assert a.difference(flat(63, 120, 160), 320, 240) < guard.LIMIT      # a little darker or lighter is allowed
    assert a.difference(flat(90, 120, 160), 320, 240) > 1
    assert a.difference(flat(60, 120, 140), 320, 240) > 1

def test_the_renewed_look_follows_a_slow_change_and_stops_when_it_is_no_longer_the_subject():
    rng = np.random.default_rng(1)
    a, b = (np.repeat(np.repeat(rng.uniform(60, 200, (30, 40, 3)), 8, 0), 8, 1).astype(np.float32) for _ in 'ab')
    b[..., 1:] = a[..., 1:]
    p = guard.Looks(guard.Look.of(a, 320, 240))
    for k in np.linspace(0, .3, 60):
        p.accept(a + k * (b - a), 320, 240)
    assert p.recent.difference(a + .3 * (b - a), 320, 240) < .5 * p.first.difference(a + .3 * (b - a), 320, 240)
    before = p.recent
    p.accept(b, 320, 240)
    assert p.recent is before

def test_a_jump_of_the_distance_alone_does_not_lose_the_subject():
    w = world(lambda t: (t * .5, 0))
    far = lambda t: {p: (0, 2000 if t < 100 else 1000) for p in pc.POINTS}
    c, out = run(w, frame_times(300), ('look', 'distance'), readings=far)
    assert not any(r.lost for _, r in out)

def test_restart_finds_the_subject_far_away_and_never_starts_on_the_last_point():
    away = lambda t: START if t < 142 else (-500, 0) if t < 1000 else (START[0] - 230, START[1])
    w, T = world(subj=away, seed=2), frame_times(1500)
    c, out = run(w, T, ('look', 'restart'))
    assert len(c.starts) == 1
    gone = [r for f, r in out if 200 < f.time < 990]
    assert all(r.lost for r in gone)
    assert not out[-1][1].lost and error(out[-10:]) < 10

def test_movement_part_follows_a_step_beyond_the_radius():
    w, T = world(lambda t: (0, 0) if t < 42 else (200, 0), kind='plain'), frame_times(150)
    assert run(w, T, ())[1][-1][1].lost
    assert error(run(w, T, ('look', 'movement'))[1][-3:]) < 10

def test_new_press_starts_fresh_at_once():
    w, T = world(subj=lambda t: START if t < 42 else (-300, 0)), frame_times(150)
    c, out = run(w, T, guard.ALL)
    assert out[-1][1].lost
    c.press((3, 3))                             # the background there is a subject as good as any
    r = c.live_frame(w.frame(160))
    assert not r.lost and c.following and np.hypot(r.x - point_xy((3, 3))[0], r.y - point_xy((3, 3))[1]) < 20
    assert not c.live_frame(w.frame(177)).lost

# --- wait --------------------------------------------------------------------------------------------

def points(subject=2000, back=1000, invalid=(), size=1):
    """The subject around (6, 3), `size` points to each side."""
    return {p: (2, 0) if p in invalid else (0, subject if abs(p[0] - 6) <= size and abs(p[1] - 3) <= size else back) for p in pc.POINTS}

SUBJECT = [p for p in pc.POINTS if abs(p[0] - 6) <= 1 and abs(p[1] - 3) <= 1]

def choose(wait, given, step=33):
    c = pc.Choice(prevention=wait)
    return [c.step(1000 + step * i, g, (6, 3)) for i, g in enumerate(given)]

def test_wait_takes_a_neighbour_at_the_same_distance():
    r = choose(guard.Wait(), [points()] * 6 + [points(invalid=[(6, 3)])] * 8)
    assert all(x.valid and x.point == (6, 3) for x in r[:6])
    assert all(x.valid and x.point in SUBJECT for x in r[6:])

def test_wait_does_not_learn_from_the_points_beside_the_subject():
    """A narrow post before ground that comes nearer step by step: its own reading still fits when it is back."""
    given = [points()] * 8 + [{**points(2000 + 2 * DEPTH * (1 + i // 4)), (6, 3): (2, 0)} for i in range(16)] + [{**points(2000 + 8 * DEPTH), (6, 3): (0, 2000)}] * 2
    r = choose(guard.Wait(), given)
    assert all(x.valid and x.point == (6, 3) for x in r[-2:]), [x.point for x in r]

def test_wait_believes_the_subjects_own_point_in_the_end_whatever_is_beside_it():
    r = choose(guard.Wait(), [points()] * 8 + [{**points(), (6, 3): (0, 1000)}] * 8)
    assert all(x.valid and x.point in SUBJECT and x.point != (6, 3) for x in r[9:12])
    assert r[-1].valid and r[-1].point == (6, 3)

def test_wait_does_not_refuse_a_nearer_subject_because_its_look_has_changed():
    w = guard.Wait()
    c = pc.Choice(prevention=w)
    for i in range(8):
        c.step(1000 + 33 * i, points(), (6, 3))
    w.sure_of_it = False
    r = [c.step(1264 + 33 * i, points(subject=2600), (6, 3)).valid for i in range(6)]
    assert not r[0] and r[-1]

def test_wait_never_takes_the_background():
    r = choose(guard.Wait(), [points()] * 6 + [points(invalid=SUBJECT)] * 40)
    assert not any(x.valid for x in r[6:])

def test_wait_follows_a_subject_that_comes_closer():
    given = [points(2000 + 20 * max(i - 5, 0) * 2, invalid=[(6, 3)] if i % 3 else []) for i in range(40)]
    lag = 0                                     # records of 1 depth each; only every third one has a reading of the follower's point
    for x in choose(guard.Wait(), given)[6:]:
        lag = 0 if x.valid else lag + 1
        assert (x.point in SUBJECT or not x.valid) and lag <= 9

def test_wait_treats_a_lost_follower_as_no_reading():
    w = guard.Wait()
    c = pc.Choice(prevention=w)
    for i in range(6):
        c.step(1000 + 33 * i, points(), (6, 3))
    w.lost = True                               # what is on the point now is the background
    assert not any(c.step(1200 + 33 * i, points(subject=1000), (6, 3), lost=True).valid for i in range(20))

def test_wait_believes_a_different_distance_only_after_a_while():
    r = choose(guard.Wait(), [points()] * 8 + [points(subject=1000)] * 12)      # another subject
    assert not r[10].valid and r[-1].valid and r[-1].point == (6, 3)

def test_light_that_changes_everywhere_is_allowed_and_a_darker_patch_alone_is_not():
    rng = np.random.default_rng(1)
    a = np.repeat(np.repeat(rng.uniform(60, 200, (30, 40, 3)), 8, 0), 8, 1).astype(np.float32)
    dark = (a - guard.GREY) * .55 + guard.GREY
    look = guard.Look.of(a, 320, 240)
    assert look.difference(dark, 320, 240) > guard.LIMIT
    look.light = .55, 1.
    assert look.difference(dark, 320, 240) < .1 and look.difference(a, 320, 240) < .1
    assert look.scan(dark[::2, ::2], 320, 240, 60)[0] == (320, 240)

def test_wait_believes_four_nearer_readings_in_a_row():
    near = {**points(), (6, 3): (0, 3000)}              # the neighbours still give the old distance
    r = choose(guard.Wait(), [points()] * 8 + [near] * 6)       # 100 ms, sooner than a farther one
    assert all(x.point != (6, 3) for x in r[8:11]) and all(x.point == (6, 3) for x in r[11:])

# --- faults found earlier -----------------------------------------------------------------

def test_wait_keeps_the_focus_however_long_the_follower_is_lost():
    w = guard.Wait()
    c = pc.Choice(prevention=w)
    for i in range(6):
        c.step(1000 + 33 * i, points(), (6, 3))
    w.lost = True
    for behind in (5, 12, 45):
        assert not any(c.step(1200 + 100 * i, points(subject=2000 - behind * DEPTH), (6, 3), lost=True).valid for i in range(60))
    w.lost = False                              # it is back on the subject, which has the old distance
    assert c.step(30000, points(), (6, 3)).valid

def test_wait_holds_after_a_long_time_without_a_reading():
    w = guard.Wait()
    c = pc.Choice(prevention=w)
    for i in range(6):
        c.step(1000 + 33 * i, points(), (6, 3))
    for t in range(1300, 40000, 1000):
        assert not c.step(t, points(invalid=SUBJECT), (6, 3)).valid
    assert c.step(40000, points(), (6, 3)).valid

def test_wait_takes_a_farther_distance_much_later_while_the_follower_is_unsure():
    w = guard.Wait()
    c = pc.Choice(prevention=w)
    for i in range(6):
        c.step(1000 + 33 * i, points(), (6, 3))
    w.sure_of_it = False
    r = [c.step(1200 + 33 * i, points(subject=1000), (6, 3)).valid for i in range(60)]
    assert not any(r[:35]) and r[-1]            # over a second; but no refusal lasts as long as the button is held
    w.sure_of_it = False
    assert not any(c.step(3180 + 33 * i, points(subject=300), (6, 3)).valid for i in range(12))
    w.sure_of_it = True
    r = [c.step(3576 + 33 * i, points(subject=300), (6, 3)).valid for i in range(12)]
    assert not r[0] and r[-1]

@pytest.mark.parametrize('speed', (-50, 12, 50))
def test_wait_follows_a_subject_that_moves_in_depth(speed):
    c = pc.Choice(prevention=guard.Wait())
    rng = np.random.default_rng(1)
    for i in range(60):
        t, d = 33.3 * i, int(3000 + speed * DEPTH * .0333 * i)
        r = c.step(int(1000 + t), points(subject=d, back=500, invalid=[p for p in SUBJECT if i and rng.random() < .5]), (6, 3))
        assert r.point in SUBJECT or not r.valid
        if r.valid:
            held = d
        assert abs(held - d) <= 14 * DEPTH      # a quarter of a second, while half of the readings fail
    assert abs(held - d) <= 5 * DEPTH

def test_a_restart_after_a_scan_does_not_take_the_background_for_the_subject():
    w, T = world(lambda t: (max(t - 100, 0) * .5, 0) if t < 500 else (200, 0)), frame_times(800)
    c = guard.camera((6, 3), guard.MOVE)
    first, out = None, []
    for t in T:
        if t > 550 and len(c.starts) == 1:
            first = c.prototype.looks.first
            c.new_start((6, 3))                 # the firmware does this itself; the user's point now shows the background
        out.append((w.frame(t), c.live_frame(w.frame(t))))
    assert c.prototype.looks.first is first and not out[-1][1].lost and error(out[-5:]) < 10

def test_a_restart_after_a_scan_while_lost_goes_on_searching():
    w, T = world(subj=lambda t: START if t < 100 else (-300, 0)), frame_times(500)
    c, again = guard.camera((6, 3), guard.MOVE), False
    for t in T:
        if t > 300 and not again:
            c.new_start((6, 3))
            again = True
        r = c.live_frame(w.frame(t))
    assert r.lost

def test_a_press_goes_through_the_original_stop_and_start():
    w = world(lambda t: (t * .2, 0))
    c = Camera()
    for t in frame_times(200):
        c.live_frame(w.frame(t))
    c.press((3, 3))
    r = c.live_frame(w.frame(217))
    assert len(c.starts) == 2 and np.hypot(r.x - point_xy((3, 3))[0], r.y - point_xy((3, 3))[1]) < 20
    assert not c.live_frame(w.frame(233)).lost

def test_movement_is_kept_through_a_restart_after_a_loss():
    """The original refuses the subject after a change of light; while it is started again the camera goes on turning."""
    m = guard.Moved(27)
    m.moved_on = lambda *_: (30, 0)
    image = np.zeros((480, 640, 3), np.uint8)
    class C: following, now = False, 0
    for _ in range(4):
        m.new_frame(C, image)
    assert tuple(m.total) == (120, 0)
    m.matched()
    assert tuple(m.total) == (0, 0)

@pytest.mark.parametrize('picture, band', [('4:3', 0), ('3:2', 27), ('16:9', 60)])
def test_guard_sees_only_the_picture(picture, band):
    w = world()
    c = guard.camera((6, 3), guard.MOVE, picture=picture)
    f = w.frame(0)
    c.live_frame(f)
    s = c.prototype
    if band:
        assert (s.image[:band // 2] == (0, 128, 128)).all() and (s.image[-(band // 2):] == (0, 128, 128)).all()
    look = guard.Look.of(s.image, 320, 0, band)
    assert np.array_equal(look.patch, s.image[-(-band // 2):-(-band // 2) + 16, 152:168])
    assert all(band + 16 <= y <= 480 - band - 16 for _, y in s.looks.first.scan(s.small, 320, 0, 500))
    c.live_frame(w.frame(17))
    assert not c._result().lost

def test_16_9_picture_is_followed_like_3_2():
    w = world(lambda t: (t * .5, 0))
    for parts in ((), guard.MOVE):
        c, out = run(w, frame_times(300), parts, picture='16:9')
        assert error(out) < 10
    a = c.uc.mem_read(session.ASPECT, 4)
    assert bytes(a) == b'\x09\x00\x10\x00'

def test_turning_towards_bright_sky_is_not_a_change_of_light():
    from session import W, H
    rng = np.random.default_rng(4)
    wide = np.repeat(np.repeat(rng.uniform(40, 90, (60, 200)), 8, 0), 8, 1)
    wide[:, 700:] += 140                        # the sky
    frame = lambda x, k=1: np.stack([np.clip(wide[:, x:x + W] * k, 0, 255).astype(np.uint8)] + [np.full((H, W), 128, np.uint8)] * 2, 2)
    g = guard.Light(27)
    for x in range(0, 640, 32):
        g.new_frame(frame(x))
    assert .93 < g.level < 1.07
    for i in range(10):
        g.new_frame(frame(640, 1 - .04 * (i + 1)))
    assert .52 < g.level < .7

def test_the_renewed_look_gets_the_light_allowance_too():
    a = np.random.default_rng(1).uniform(60, 200, (240, 320, 3)).astype(np.float32)
    looks = guard.Looks(guard.Look.of(a, 320, 240))
    looks.recent = guard.Look(looks.first.patch.copy())
    looks.lit(.6)
    assert looks.first.light == looks.recent.light == (.6, 1.)
    for _ in range(60):
        looks.renewed(.6, 1 / 8)
    looks.lit(.6)
    assert looks.first.light == (.6, 1.) and looks.recent.light[0] > .95

def test_three_odd_readings_in_a_row_are_a_new_distance_and_two_are_not():
    v = guard.Vote()
    for t in range(0, 200, 33):
        v.accept(t, 2000)
    v.accept(200, 1000); v.accept(233, 1000); v.accept(266, 2000)
    assert not v.jumped(300, 2000) and v.jumped(300, 1000)
    for t in (300, 333, 366):
        v.accept(t, 1000)
    assert v.jumped(400, 2000) and not v.jumped(400, 1000)

def test_vote_allows_for_the_subjects_own_speed():
    v = guard.Vote()
    for t in range(0, 300, 33):
        v.accept(t, 2000 + t * 2)               # 50 depths of field per second
    assert not v.jumped(400, 2800) and v.jumped(400, 2300)

def test_the_search_grows_with_the_time_since_the_last_match():
    c, _ = run(world(), frame_times(40), guard.MOVE)
    p, reach = c.prototype, []
    p.looks.first.scan = lambda image, x, y, r, count=3, odd=None: reach.append(r) or []
    p.looks.recent = p.looks.first
    for since in (0, 120, 300, 700):
        p.matched = c.now - since
        assert p.wide(c) is None
    assert reach == [160, 240, 360, 800]

def test_a_new_press_forgets_the_old_distance():
    w = world()
    far = lambda t: {p: (0, 2000 if t < 100 else 1000) for p in pc.POINTS}
    c, _ = run(w, frame_times(99), guard.ALL, readings=far)
    c.press((6, 3))
    for t in (100, 133, 166):                   # a reading counts at the match after its own
        c.prototype.measured(t, far(t))
        c.live_frame(w.frame(t))
    assert [d for _, d in c.prototype.vote.seen] == [1000]          # not one of the press before

def test_a_press_that_starts_out_of_focus_is_followed_through_the_scan():
    for seed in (0, 1):
        frames, times, point, readings, spot, scan, near = gb.scene('scan:hard:20', seed)
        for parts in ('all', 'all+move', 'new'):
            s = gb.judge(gb.run(parts, point, frames, times, readings, scan=scan)[0], spot, lambda t: gb.NEAR)
            # lost for 3 frames, as the wide search and the original's take turns in doubt; never something else
            assert s.outcome in ('kept', 'back') and s.wrong == 0 and s.lost < .05, (seed, parts, s)

def test_the_first_look_is_fixed_once_the_press_is_over():
    w = world(lambda t: (t * .1, 0))
    c, _ = run(w, frame_times(guard.SHARPEN + 40), guard.ALL)
    first = c.prototype.looks.first
    for t in np.arange(guard.SHARPEN + 60, guard.SHARPEN + 200, 17.):
        c.live_frame(w.frame(t))
    assert c.prototype.looks.first is first and c.prototype.looks.recent is not first

def test_wait_takes_the_usual_distance_of_the_first_readings_not_the_first_or_the_nearest():
    given = [{**points(), (6, 3): (0, d)} for d in (1400, 2000, 2010, 2900, 1990, 2005, 2000, 2000)]
    r = choose(guard.Wait(), given + [points(invalid=[(6, 3)])] * 3 + [points()] * 3)
    assert all(x.valid and x.point in SUBJECT for x in r[8:])
    assert abs(r[-1].distance - 2000) < 3 * DEPTH if hasattr(r[-1], 'distance') else r[-1].point == (6, 3)

def test_a_press_learns_a_sharper_picture_but_not_a_smeared_one():
    rng = np.random.default_rng(1)
    sharp = np.repeat(np.repeat(rng.uniform(60, 200, (60, 80, 3)), 4, 0), 4, 1).astype(np.float32)
    soft = (sharp + np.roll(sharp, 1, 1) + np.roll(sharp, 2, 1)) / 3
    looks = guard.Looks(guard.Look.of(sharp, 320, 240))
    first = looks.first
    looks.accept(soft, 320, 240, 1., learning=True)
    assert looks.first is first
    looks = guard.Looks(guard.Look.of(soft, 320, 240))
    looks.accept(sharp, 320, 240, 1., learning=True)
    assert looks.first.contrast == pytest.approx(first.contrast, rel=.2) and looks.recent is looks.first

def test_a_press_learns_no_sharper_picture_that_does_not_look_like_the_subject(monkeypatch):
    """Seen on a runner that left in the first 400 ms: the background matched at .53, was sharper and became the first look for ever."""
    rng = np.random.default_rng(1)
    soft, sharp = rng.uniform(100, 140, (240, 320, 3)).astype(np.float32), rng.uniform(40, 220, (240, 320, 3)).astype(np.float32)
    for difference, learnt in ((.53, False), (.45, True)):
        looks = guard.Looks(guard.Look.of(soft, 320, 240))
        first = looks.first
        monkeypatch.setattr(first, 'difference', lambda *a: difference)
        looks.accept(sharp, 320, 240, 1., learning=True)
        assert (looks.first is not first) == learnt

@pytest.mark.parametrize('speed', (-60, -25, 25, 60))
def test_wait_keeps_up_when_a_still_subject_starts_to_move_in_depth(speed):
    c, rng, held = pc.Choice(prevention=guard.Wait()), np.random.default_rng(2), None
    for i in range(50):
        d = 2500 + speed * DEPTH * .0333 * max(i - 15, 0)
        near = {p: (0, int(d + rng.normal(0, .4 * DEPTH))) for p in SUBJECT}
        r = c.step(1000 + 33 * i, {**points(back=300), **near}, (6, 3))
        held = d if r.valid else held
        assert abs(held - d) <= (10 if i < 22 else 0) * DEPTH, i    # 170 ms behind at the start, then with it

@pytest.mark.parametrize('case', ('comes:hard:30', 'comes:hard:60', 'goes:hard:15'))
def test_a_subject_that_grows_as_it_comes_closer_is_kept(case):
    """The look is only good at the size it was taken at; the measured distance tells the size."""
    frames, times, point, readings, spot, scan, near = gb.scene(case, 0)
    s = gb.judge(gb.run(guard.PARTS, point, frames, times, readings)[0], spot, near)
    assert s.outcome in ('kept', 'back') and s.lost < .1, s

def test_wait_does_not_creep_from_leaf_to_leaf():
    """The next leaf is 4 depths behind: near enough to look like noise once, but not the thing that was pressed on."""
    c, held = pc.Choice(prevention=guard.Wait()), None
    for i in range(30):
        d = 2000 if i < 10 or i % 4 else 2000 - 4 * DEPTH
        r = c.step(1000 + 33 * i, points(subject=d), (6, 3))
        held = d if r.valid else held
        assert held == 2000, i

def test_a_leap_of_the_distance_does_not_take_a_new_look():
    """Readings that see the background for a while say nothing about the subject's size."""
    w = world(size=80)
    seen = lambda t: points(subject=2000 if t < 700 or t > 1200 else 1300)
    c, looks = guard.camera((6, 3), guard.MOVE), []
    for t in frame_times(1800, 30):
        c.prototype.measured(t, seen(t))
        c.live_frame(w.frame(t))
        looks.append(c.prototype.looks)
    assert looks[-1] is looks[15]

# --- rules from the from-scratch design --------------------------------------------------------------

def outcome(case, seed, version):
    import bench
    return bench.marks(bench.synthetic((case, seed, [f'guard={version}']))[1])[f'guard={version}']

@pytest.mark.parametrize('seed', (0, 1))
def test_near_does_not_leave_for_a_place_that_looks_the_same(seed):
    assert outcome('same:0', seed, 'all+move').outcome != 'kept'
    assert outcome('same:0', seed, 'near').outcome == 'kept'

def test_near_does_not_leave_a_plain_walker_behind():
    for seed in range(2):
        assert outcome('dullwalk:hard:3', seed, 'near').outcome == 'kept'

def test_a_far_place_must_look_better_and_the_allowance_grows():
    c, _ = run(world(), frame_times(99), guard.MOVE + ('near',))
    g = c.prototype
    g.near = np.array(START, float)
    assert g.away(c, START[0] + 10, START[1]) == 0 < g.away(c, START[0] + 60, START[1]) < g.away(c, START[0] + 120, START[1])
    before = g.away(c, START[0] + 120, START[1])
    g.matched -= 500
    assert g.away(c, START[0] + 120, START[1]) < before
    g.matched += 500
    g.movement.light.shift = 120, 0
    assert g.away(c, START[0] + 120, START[1]) < before

def test_the_search_radius_is_small_only_while_the_subject_is_seen_at_its_place():
    c, radii = guard.camera((6, 3), guard.MOVE + ('near',)), []
    w = world(subj=lambda t: START if t < 200 or t > 400 else (-300, 0))
    search = c.prototype.start_at
    c.prototype.start_at = lambda camera, deliver, *a: search(camera, lambda: (radii.append((w.frame_time, camera.radius)), deliver()), *a)
    for t in frame_times(600):
        w.frame_time = t
        c.live_frame(w.frame(t))
    usual = c.radius
    assert usual > guard.SEARCH and all(r < guard.LITTLE for t, r in radii if t < 190)
    assert all(r in (1, guard.SEARCH) for t, r in radii if 210 < t < 390)       # 1: not seen anywhere, so not worth a search

def hidden_in_a_turn(parts, away=False):
    """The subject is covered from 300 to 700 ms while the camera turns; away: by more than the picture."""
    from worlds import World
    w = World(3, 'hard', lambda t: (-(1.2 if away else .3) * max(t - 200, 0), 0), lambda t: START, cover=lambda t: 300 < t < 700)
    c, held = guard.camera((6, 3), parts), []
    for t in frame_times(700):
        f = w.frame(t)
        held.append((f, c.live_frame(f), c.focus_point))
    return [h for h in held if h[0].time > 320]

def test_unseen_holds_the_box_where_the_subject_must_be():
    held = hidden_in_a_turn(guard.MOVE + ('near', 'unseen'))
    assert all(r.lost for _, r, _ in held) and error([h[:2] for h in held]) < 30
    assert all(p == session.nearest_point(f.x, f.y) or np.hypot(*np.subtract(point_xy(p), (f.x, f.y))) < 1.5 * session.PITCH for f, _, p in held)
    assert error([h[:2] for h in hidden_in_a_turn(guard.MOVE + ('near',))]) > 60

def test_unseen_stays_inside_the_picture():
    held = hidden_in_a_turn(guard.MOVE + ('near', 'unseen'), away=True)
    assert held[-1][0].x > 640 and all(16 <= r.x <= 624 and 40 <= r.y <= 440 for _, r, _ in held)

def test_speed_is_the_subjects_own_and_goes_on_for_a_while():
    from worlds import World
    for own, turn in ((.1, 0), (0, .3), (.1, .3)):
        w = World(3, 'hard', lambda t: (turn * t, 0), lambda t: (START[0] + own * t, START[1]), cover=lambda t: t > 400)
        c = guard.camera((6, 3), guard.MOVE + ('near', 'unseen', 'speed'))
        for t in frame_times(800):
            f = w.frame(t)
            r = c.live_frame(f)
        assert r.lost and abs(r.x - f.x) < 25, (own, turn, r.x - f.x)

@pytest.mark.parametrize('first, learnt', ((.4, False), (.1, True)))
def test_speed_is_not_learnt_from_a_jump_to_a_place_that_is_not_clearly_the_subject(monkeypatch, first, learnt):
    w, T = world(), frame_times(200)
    c, out = run(w, T, guard.PARTS)
    g = c.prototype
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: first)
    g.speed, before = np.zeros(2), g.place + g.movement.total
    r = types.SimpleNamespace(x=before[0] + 77, y=before[1])
    c.now += 17
    g.taken(c, r)
    assert bool(np.hypot(*g.speed) > .1) == learnt

def test_stands_out_accepts_nothing_that_does_not_and_has_a_limit():
    rng = np.random.default_rng(1)
    a, b = (np.repeat(np.repeat(rng.uniform(60, 200, (60, 80, 3)), 4, 0), 4, 1).astype(np.float32) for _ in 'ab')
    look = guard.Look.of(a, 320, 240)
    assert look.stands_out(.6 * a + .4 * b, 320, 240)
    assert np.mean([look.stands_out(b, x, 240) for x in range(100, 540, 8)]) < .03
    look.exact, look.best = lambda *p: 2., lambda *p: (guard.MOST_OUT + .01, None, (320, 240))
    assert not look.stands_out(a, 320, 240)
    look.best = lambda *p: (guard.MOST_OUT - .01, None, (320, 240))
    assert look.stands_out(a, 320, 240)

def test_a_match_that_only_stands_out_is_not_sure_and_teaches_nothing(monkeypatch):
    c, out = run(world(), frame_times(300), guard.PARTS)
    g, r = c.prototype, out[-1][1]
    assert g.sure_of_it
    monkeypatch.setattr(guard.Look, 'difference', lambda s, *a: guard.LIMIT + .05 if s is g.looks.first else 0.)
    looks = g.looks.first, g.looks.recent
    monkeypatch.setattr(guard.Look, 'spread', lambda s, p: 1e6)          # sharper than the look: learnt so soon after a press otherwise
    c.now += 17
    g.taken(c, r)
    assert not g.sure_of_it and (g.looks.first, g.looks.recent) == looks

def test_only_near_the_expected_place_standing_out_is_enough(monkeypatch):
    c, out = run(world(), frame_times(300), guard.PARTS)
    monkeypatch.setattr(guard.Look, 'stands_out', lambda *a: True)
    x, y = c.prototype.expected(c)
    assert c.prototype.out(c, x, y) and not c.prototype.out(c, x + 60, y)

def test_take_goes_on_where_the_look_sees_the_subject():
    from worlds import World
    w = World(3, 'hard', lambda t: (0, 0), lambda t: START)
    strict = {0x53b9: 0, 0x53ba: 0}             # the original accepts nothing
    lost = lambda parts: [r.lost for _, r in run(w, frame_times(200), parts, cfg_overrides=strict)[1]][1:]
    assert any(lost(guard.MOVE + ('near',))) and not any(lost(guard.MOVE + ('near', 'take')))

def test_the_second_look_keeps_a_small_walker():
    assert outcome('smallwalk:plain:16', 2, 'new').outcome in ('kept', 'back')

def test_centre_keeps_a_small_subject_before_another_background():
    rng = np.random.default_rng(2)
    a, b = (np.repeat(np.repeat(rng.uniform(60, 200, (60, 80, 3)), 4, 0), 4, 1).astype(np.float32) for _ in 'ab')
    b[116:124, 156:164] = a[116:124, 156:164]               # 16 of 640 pixels wide
    for inner, seen in ((1, False), (guard.INNER, True)):
        look = guard.Look.of(a, 320, 240, inner=inner)
        assert (look.difference(b, 320, 240) <= guard.LIMIT) == seen
        assert look.difference(b, 380, 240) > guard.LIMIT and look.scan(a.reshape(120, 2, 160, 2, 3).mean((1, 3)), 320, 240, 100)[0] == (320, 240)

def test_a_subject_that_ran_away_is_found_again():
    assert outcome('runner:hard:90', 0, 'near').outcome in ('kept', 'back')

@pytest.mark.parametrize('case, seed', (('runner:hard:50', 704), ('turn:hard:200', 701), ('walkhidden:hard:800', 720), ('turn:hard:200', 725)))
def test_a_background_that_only_just_passes_is_left_again(case, seed):
    assert outcome(case, seed, 'new').outcome in ('kept', 'back')

@pytest.mark.parametrize('case, seed', (('smallwalk:hard:24', 720), ('smallwalk:plain:16', 721), ('bird:clear:35', 721), ('bird:cloud:50', 720), ('same:0', 720),
                                        ('returns:hard:20', 721), ('grows:hard:1.8', 720), ('lookalike:hard:60', 2103836878), ('lookalike:plain:20@60', 414088830)))
def test_looking_further_leaves_a_subject_that_only_just_passes(case, seed):
    assert outcome(case, seed, 'new').outcome == 'kept'

def test_places_that_only_just_pass_are_not_as_usual(monkeypatch):
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    n, good = len(g.alike), g.good
    assert good == g.matched and g.sure_of_it
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: .6)
    for k in range(20):
        g.taken(c, c._result())
        assert not g.sure_of_it
    assert len(g.alike) == n and g.good == good

def test_a_background_the_renewed_look_has_learnt_is_not_the_subject():
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    g.looks.first.difference, g.looks.recent.difference = lambda *a: .6, lambda *a: .05
    g.good = c.now - guard.DOUBT - 1
    g.taken(c, c._result())
    assert not g.sure_of_it
    g.looks.recent = guard.Look.of(g.image, 100, 100)
    g.wide = lambda camera: START
    g.search(c, lambda: None)
    assert np.abs(g.looks.recent.patch - g.looks.first.patch).mean() < 5

def test_nothing_is_learnt_after_a_jump_to_a_place_that_is_not_clearly_the_subject(monkeypatch):
    """Seen with a signpost and a hand-held camera: one corner of the post left the picture, another one was taken for it, and at the
    next change of the measured distance the look was taken anew there."""
    c, _ = run(world(), frame_times(500), guard.PARTS)
    g, r = c.prototype, c._result()
    looks, n = g.looks, len(g.alike)
    g.looks.distance, g.vote.seen = 1000, [(c.now, 2000)] * 4
    r.x += 60
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: .4)
    for k in range(3):
        g.taken(c, r)
        assert g.looks is looks and not g.sure_of_it and len(g.alike) == n
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: .1)
    g.taken(c, r)
    assert g.sure_of_it and g.looks is not looks

def test_after_a_jump_only_a_clear_match_keeps_the_search_small():
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g, seen = c.prototype, []
    g.start_at = lambda camera, deliver, place, near=False: seen.append(near)
    g.alike = [(c.now, .4)] * 8
    for d, g.jumped in ((.4, False), (.2, True), (.4, True)):
        g.looks.recent.best = lambda *a, **kw: (d, None, START)
        g.go(c, None, None)
    assert seen == [True, True, False]

@pytest.mark.parametrize('x, y', ((16, 240), (18, 240), (624, 240), (320, 44), (320, 437), (320, 240)))
def test_the_best_place_at_the_edge_is_where_the_subject_is(x, y):
    image = np.kron(np.random.default_rng(1).integers(0, 255, (120, 160, 3)), np.ones((2, 2, 1))).astype(np.float32)
    d, _, place = guard.Look.of(image, x, y, 27, 8).best(image, x, y, 8)
    assert d == 0 and np.abs(np.subtract(place, (x, y))).max() <= 2

@pytest.mark.parametrize('rate', (10, 30, 97))
def test_the_renewed_look_and_the_usual_difference_go_by_time(rate):
    c, _ = run(world(), [k * 1000 / rate for k in range(rate + 1)], guard.PARTS)
    g = c.prototype
    times = [t for t, _ in g.alike]
    assert 150 <= times[-1] - times[0] < guard.USUAL
    look = g.looks.first
    looks = guard.Looks(look)
    for k in range(rate // 5):                      # 0.2 s
        looks.accept(new_image := .95 * g.image, *START, ms=1000 / rate)
    share = np.abs(looks.recent.patch - look.patch).mean() / np.abs(guard.Look.at(new_image, *START) - look.patch).mean()
    assert .5 < share < .8

def test_what_only_the_renewed_look_knows_is_not_accepted_at_the_expected_place(monkeypatch):
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    g.near, g.looks.recent = np.array(START, float), guard.Look.of(g.image, *START)
    g.looks.first = guard.Look.of(g.image, 100, 100)
    monkeypatch.setattr(guard.Look, 'best', lambda s, image, x, y, reach=4: (.9 if s is g.looks.first else 0., None, (x, y)))
    monkeypatch.setattr(guard.Look, 'stands_out', lambda *a: False)
    assert not g.stays(c, 300, 300)

def test_a_jump_of_a_third_of_the_picture_with_brightening_is_measured_right():
    from numpy.lib.stride_tricks import sliding_window_view as windows
    for seed in range(12):
        big = windows(np.random.default_rng(seed).normal(0, 1, (136, 256)), (17, 17)).mean((2, 3))
        big = np.repeat((110 + 45 * big / big.std()).clip(20, 235)[..., None], 3, 2).astype(np.float32)
        light = guard.Light(27)
        light.new_frame(None, big[:, 56:216])
        light.new_frame(None, 1.3 * big[:, :160])
        assert light.shift == (224, 0) and 1.2 < light.level < 1.4, (seed, light.shift)

def test_a_loss_is_seen_when_the_original_does_not_count_it():
    """Frame task modes 7 and 8 set payload byte 0x3c; the original's count of lost frames then stays 0."""
    w = world(subj=lambda t: START if t < 200 else (-300, 0) if t < 500 else (START[0] + 150, START[1]))
    c, to = guard.camera((6, 3), guard.PARTS), guard.GuardedCamera._to_follower
    c._to_follower = lambda msg, payload: to(c, msg, payload[:0x3c] + b'\1' + payload[0x3d:] if msg == 0x174a else payload)
    missed = {}
    for t in frame_times(900):
        r = c.live_frame(w.frame(t))
        missed[t] = c.prototype.missed
        assert not r.lost
    assert all(missed[t] for t in missed if 250 < t < 480) and not c.prototype.missed
    assert c.prototype.found_far and abs(r.x - START[0] - 150) < 5

def test_the_wide_search_compares_half_the_places_and_still_finds_every_one():
    rng = np.random.default_rng(4)
    for k in range(8):
        image = np.repeat(np.repeat(rng.uniform(60, 200, (60, 80, 3)), 4, 0), 4, 1).astype(np.float32)
        look = guard.Look.of(image, 300, 200)
        moved = np.roll(image, (k, 3 * k), (0, 1))
        small = moved.reshape(120, 2, 160, 2, 3).mean((1, 3))
        for odd in (0, 1):
            tried = []
            tone = look.tone
            look.tone = lambda mean, g: tried.append(mean[..., 0].size) or tone(mean, g)
            places = look.scan(small, 320, 240, 800, odd=odd)
            assert tried[0] <= 153 * 57
            look.tone = tone
            assert min(look.best(moved, *p)[0] for p in places) < .1, (k, odd)

# --- found by the port (docs/port.md) -----------------------------------------------------------------

@pytest.mark.parametrize('speed', (.012, .04, .087, .2))         # pixels per ms: 1.2 to 20 degrees per second
def test_a_slow_turn_is_measured_as_far_as_it_goes(speed):
    w = world(lambda t: (speed * t, .3 * speed * t))
    m, seen = guard.Moved(27), []
    for t in frame_times(1000, 60):
        c = types.SimpleNamespace(now=t)
        m.new_frame(c, w.frame(t).image)
        seen.append(np.hypot(*(m.total + (speed * t, .3 * speed * t))))
    assert max(seen) <= max(6, .07 * speed * 1000), max(seen)

def test_a_slow_change_of_light_is_seen_at_a_high_frame_rate():
    a = np.random.default_rng(1).uniform(40, 120, (120, 160, 3)).astype(np.float32)
    light = guard.Light(27)
    for k in range(120):
        light.new_frame(None, a * 1.005 ** k)
    assert light.level == pytest.approx(1.005 ** 119, rel=.03)

def test_best_tries_every_place_also_from_an_odd_one(monkeypatch):
    image, tried, at = np.random.default_rng(1).uniform(0, 255, (240, 320, 3)).astype(np.float32), set(), guard.Look.at.__func__
    look = guard.Look.of(image, 320, 240)
    def seen(cls, image, x, y, band=0):
        p = at(cls, image, x, y, band)
        tried.add(p.__array_interface__['data'][0])
        return p
    monkeypatch.setattr(guard.Look, 'at', classmethod(seen))
    for place in ((301, 201), (303, 200), (300, 203), (300, 200)):
        tried.clear()
        look.best(image, *place)
        assert len(tried) == 25, place

def test_while_lost_and_not_seen_the_original_searches_almost_nothing(monkeypatch):
    w, seen, start = world(subj=lambda t: START if t < 200 else (-300, 0)), [], guard.Guard.start_at
    def start_at(s, camera, deliver, *a):
        start(s, camera, lambda: (seen.append((camera.now, camera.radius)), deliver()), *a)
    monkeypatch.setattr(guard.Guard, 'start_at', start_at)
    c, out = run(w, frame_times(700), guard.PARTS)
    late = [r for t, r in seen if t > 600]
    assert out[-1][1].lost and late and set(late) == {1} and c.radius > 1

def test_the_light_counts_from_the_press_on():
    a = np.random.default_rng(1).uniform(40, 120, (120, 160, 3)).astype(np.float32)
    light = guard.Light(27)
    light.new_frame(None, a)
    light.new_frame(None, 1.2 * a)
    light.reset()
    light.new_frame(None, 1.2 * a)
    assert light.level == pytest.approx(1, abs=.01)
    light.new_frame(None, 1.5 * a)
    assert light.level == pytest.approx(1.25, abs=.02)

def test_after_a_jump_the_subject_is_looked_for_elsewhere_until_a_match_is_clear(monkeypatch):
    """A signpost and a hand-held camera: its pressed corner had left the picture, another corner was taken and kept for 6 s after it was back."""
    c, out = run(world(), frame_times(300), guard.PARTS)
    g, good = c.prototype, c.prototype.good
    for first, renewed in ((.4, False), (.2, True)):
        monkeypatch.setattr(guard.Look, 'difference', lambda *a: first)
        c.now += 17
        x, y = g.expected(c)
        g.taken(c, types.SimpleNamespace(x=x + 60, y=y))
        assert (g.good == c.now) == renewed and (renewed or g.good == good)

# --- the choice alone, records made up -------------------------------------

WINDOW = pc.Choice.window_points((6, 3))
BESIDE = [p for p in SUBJECT if p != (6, 3)]

def records(rate, seconds, readings, seed=0, depth=DEPTH, wait=None):
    """[(ms, points allowed, what they measure)]. readings(ms, number, rng) -> ({point: distance}, sure)"""
    w, rng, out = wait or guard.Wait(), np.random.default_rng(seed), []
    choice = types.SimpleNamespace(depth=depth, window_points=pc.Choice.window_points)
    for i in range(int(seconds * rate)):
        t = int(1000 * i / rate)
        given, w.sure_of_it = readings(t, i, rng)
        given = {p: (0, given[p]) if p in given else (2, 0) for p in WINDOW}
        out.append((t, w(choice, 1000 + t, (6, 3), given, (6, 3)), given))
    return out

def around(rng, subject, back, own=1., depth=DEPTH):
    """What the points on and around the subject measure; its own point reads this share of the time."""
    out = {p: (subject if p in SUBJECT else back) + rng.normal(0, .5 * depth) for p in WINDOW}
    return out if rng.random() < own else {p: d for p, d in out.items() if p != (6, 3)}

RATES = pytest.mark.parametrize('rate', (7, 10, 30, 60, 97))

@RATES
def test_wait_follows_the_points_beside_a_subject_whose_own_point_reads_nothing(rate):
    speed = 5 * DEPTH / 1000
    out = records(rate, 4, lambda t, i, rng: (around(rng, 2500 + speed * max(t - 300, 0), 900, own=t < 300), True))
    assert all(allowed and allowed <= set(SUBJECT) for t, allowed, _ in out if t > 700)

@RATES
def test_wait_never_waits_for_ever_while_the_follower_is_unsure_now_and_then(rate):
    out = records(rate, 2, lambda t, i, rng: (around(rng, 2500 if t < 400 else 1300, 500), i % 3 != 0))
    assert min(t for t, allowed, _ in out if t >= 400 and allowed) < 1000

@RATES
def test_wait_finds_back_from_the_background_it_learnt_first(rate):
    late = []
    for seed in range(20):
        def readings(t, i, rng):
            out = around(rng, 900, 900)
            if t >= 400 and rng.random() < .5:
                out[6, 3] = 2500
            return out, True
        late.append(min(t for t, allowed, given in records(rate, 5, readings, seed) if (6, 3) in allowed and given[6, 3][1] == 2500) - 400)
    assert np.median(late) < 500 and max(late) < 2500, late

@RATES
def test_wait_does_not_go_to_the_background_for_one_wrong_reading_in_ten(rate):
    def readings(t, i, rng):
        out = around(rng, 2500, 900)
        if i and rng.random() < .1:
            out[6, 3] = 900
        return out, True
    for seed in range(20):
        assert all(given[p][1] > 2000 for _, allowed, given in records(rate, 5, readings, seed) for p in allowed), seed

@RATES
def test_wait_takes_noise_for_no_speed(rate):
    """The own point falls silent, 5 depths of field behind it is a background: that must not come into reach."""
    def readings(t, i, rng):
        out = around(rng, 2500 if t < 600 else 2500 - 5 * DEPTH, 2500 - 5 * DEPTH, own=t < 600)
        return out, True
    assert sum(any(allowed for t, allowed, _ in records(rate, 1.6, readings, seed) if t >= 600) for seed in range(40)) <= 10      # was 9 to 27

@pytest.mark.parametrize('depth', (12, 40, 160))
def test_wait_measures_in_the_lens_s_own_depth_of_field(depth):
    for off, fits in ((2, True), (8, False)):
        out = records(30, .8, lambda t, i, rng: ({(6, 3): 9000} if t < 500 else {(5, 3): 9000 - off * depth}, True), depth=depth)
        assert bool(out[-1][1]) == fits

def test_wait_starts_with_what_there_is_if_nothing_beside_the_follower_reads():
    far = {p: 900 for p in WINDOW if p not in SUBJECT}
    out = records(30, 1, lambda t, i, rng: (far if t < 500 else {**far, (6, 3): 2500}, True))
    assert min(t for t, allowed, _ in out if allowed) <= 134
    assert out[-1][1] == {(6, 3)} and min(t for t, allowed, _ in out if (6, 3) in allowed) < 540

def test_a_refusal_does_not_start_the_contrast_scan_and_a_blank_picture_still_does():
    """Without this rule's hold the original gives up phase detection after 58 records and moves the lens through its range."""
    blank = {p: (2, 0) for p in pc.POINTS}
    for later, lost, scan in ((points(subject=1000), True, False), (points(invalid=SUBJECT), False, False), (blank, False, True), (blank, True, True)):
        w = guard.Wait()
        c = pc.Choice(prevention=w)
        for i in range(10):
            c.step(1000 + 33 * i, points(), (6, 3))
        w.lost = lost
        phase = []
        for i in range(10, 160):
            assert not c.step(1000 + 33 * i, later, (6, 3), lost=lost).valid
            phase.append(c.uses_phase)
        assert (not all(phase)) == scan, (lost, scan)

def test_in_doubt_a_subject_is_only_left_for_a_place_that_looks_clearly_better(monkeypatch):
    """A fast runner sat at .3 to .4 after a jump and was left for a lookalike that looked no better."""
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    x, y = g.expected(c)
    for here, there, doubted, left in ((.38, .32, True, False), (.38, .2, True, True), (.6, .49, True, True), (.6, .52, True, False), (.38, .49, False, True)):
        g.here, g.doubted = here, doubted
        monkeypatch.setattr(guard.Look, 'scan', lambda *a, **kw: [(x + 5, y)])
        monkeypatch.setattr(guard.Look, 'best', lambda *a, **kw: (there, None, (x + 5, y)))
        assert (g.wide(c) is not None) == left, (here, there, doubted)

@pytest.mark.parametrize('kind', ('black', 'white', 'bright', 'covered'))
@pytest.mark.parametrize('count', (1, 5))
def test_a_frame_that_shows_nothing_or_something_else_does_not_move_the_subject(kind, count):
    """In a turn: a black frame around a picture, a flash, a hand before the lens. Afterwards the box is on the subject again within a frame."""
    w, T = world(lambda t: (max(t - 100, 0) * .6, 0)), frame_times(480)
    c, first, off = guard.camera((6, 3), guard.PARTS), 8, []
    for i, t in enumerate(T):
        f = w.frame(t)
        if first <= i < first + count:
            a = f.image.astype(np.float32)
            y, x = np.mgrid[:480, :640]
            a = {'black': a * 0 + (16, 128, 128), 'white': a * 0 + (250, 128, 128), 'bright': np.minimum(a * (4, 1, 1), 255),
                 'covered': np.stack([90 + 40 * np.sin(x / 70 + y / 90), a[..., 1] * 0 + 110, a[..., 2] * 0 + 150], -1)}[kind]
            f = types.SimpleNamespace(**{**vars(f), 'image': a.astype(np.uint8)})
        r = c.live_frame(f)
        off.append(np.hypot(r.x - f.x, r.y - f.y) if not r.lost else 999)
    assert max(off[first + count + 1:]) < 20, off

def test_a_picture_that_stays_dark_counts_again_after_a_while():
    a = np.random.default_rng(1).uniform(40, 120, (120, 160, 3)).astype(np.float32)
    light = guard.Light(27)
    light.new_frame(None, a, 0)
    levels = []
    for t in range(33, 900, 33):
        light.new_frame(None, .1 * np.roll(a, t // 33, 1), t)
        levels.append(light.level)
    assert levels[5] == 1 and levels[-1] < .3 and light.shift == (4, 0)

def test_a_blurred_subject_is_kept_where_the_movement_puts_it_only_in_a_fast_turn(monkeypatch):
    """In a fast turn the box was right to 7 pixels, but blur made the difference .69 to .77: lost for some frames. The search's own
    place may be 20 pixels off then, so the expected one is used, and nothing is learnt from it."""
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: .75)
    monkeypatch.setattr(guard.Look, 'stands_out', lambda *a: False)
    g.near, g.sighted = g.expected(c), None
    x, y = g.near
    for pace, lost, kept in ((4, False, True), (.5, False, False), (4, True, False)):
        g.pace, g.lost = pace, lost
        got = g.accepts(c, x + 18, y, 40000)
        assert (got is g.near) == kept and (kept or got is False), (pace, lost)
        got = g.takes(c)
        assert (got is g.near) == kept and (kept or got is False), (pace, lost)
    g.pace, g.lost, looks, good, speed = 4, False, g.looks, g.good, g.speed.copy()
    c.now += 33
    g.taken(c, types.SimpleNamespace(x=x + 10, y=y))
    assert not g.sure_of_it and g.good == good and (g.speed == speed).all()
    assert g.looks.first is looks.first and g.looks.recent is looks.recent

def test_after_a_poor_match_in_a_fast_turn_the_subject_is_looked_for_around_the_expected_place_at_once():
    """It is sharp again, but 20 to 40 pixels from where the movement puts it: before, the search went off to a background, or 100 ms passed."""
    for off in (0, 10, 20, 36):
        w = world()
        c, _ = run(w, frame_times(300), guard.PARTS)
        g = c.prototype
        g.here, g.place = .6, g.place + (off, 0)
        f = w.frame(333)
        search = g.search
        def fast(camera, deliver):
            g.pace, g.swung = 4, camera.now
            search(camera, deliver)
        g.search = fast
        r = c.live_frame(f)
        assert not r.lost and abs(r.x - f.x) <= 4 and abs(r.y - f.y) <= 4 and g.here < .3, off
        assert np.hypot(*(g.speed * 33)) < 2                                            # that was no movement of its own

def test_no_frame_has_two_full_searches(monkeypatch):
    """As in the camera's code, where both together would take too long: in doubt our wide search and the original's take turns."""
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g, wide, seen = c.prototype, [], []
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: .6)            # passes, but never good
    monkeypatch.setattr(guard.Look, 'best', lambda s, image, x, y, reach=4: (.6, s.patch, (x, y)))
    monkeypatch.setattr(g, 'wide', lambda camera: wide.append(camera.now))
    w = world()
    for t in range(333, 1000, 33):
        n = len(wide)
        f = w.frame(t)
        g.start_at = lambda camera, deliver, *a: guard.Guard.start_at(g, camera, lambda: (seen.append((len(wide) > n, camera.radius)), deliver()), *a)
        c.live_frame(f)
    late = [v for v in seen[8:]]
    assert {scanned for scanned, _ in late} == {True, False} and all(a[0] != b[0] for a, b in zip(late, late[1:])), seen
    assert all(r <= (guard.BESIDE if scanned else guard.SEARCH) for scanned, r in seen), seen

def test_a_badly_measured_movement_does_not_lose_a_subject_that_is_there():
    """Seen with birds before trees: one frame's movement measured as 128 pixels the other way; the original's search does not reach that far."""
    w = world(lambda t: (max(t - 100, 0) * .4, 0))
    *times, last = frame_times(420)
    c, _ = run(w, times, guard.PARTS)
    g, f = c.prototype, w.frame(last)
    moved_on = g.movement.moved_on
    def wrong(*a, **kw):
        shift = moved_on(*a, **kw)
        g.movement.light.shift = shift[0], shift[1] + 128
        return g.movement.light.shift
    g.movement.moved_on = wrong
    r = c.live_frame(f)
    assert not r.lost and np.hypot(r.x - f.x, r.y - f.y) < 8

def test_what_has_not_looked_right_for_a_second_is_given_up(monkeypatch):
    """A background taken for a small walker stayed the subject at .6 for the rest of the press."""
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    x, y = g.expected(c)
    monkeypatch.setattr(guard.Look, 'difference', lambda *a: .6)
    for since, kept in ((500, True), (1100, False)):
        g.good = c.now - since
        assert g.passes(c, x, y) == kept

@pytest.mark.parametrize('turn, walk', ((0, 0), (.15, 0), (0, .12), (.15, -.12)))
def test_what_looks_alike_beside_the_subject_at_the_press_is_not_taken_for_it_later(turn, walk):
    """A runner is blurred while he runs, a thing like him that stands in the scene is sharp: the wide search always liked that better."""
    x, y = START
    cam = lambda t: (max(t - 200, 0) * turn, 0)
    here = lambda t: (x, y) if t < 192 or t > 700 else (-900, 0)
    w = worlds.World(0, 'hard', cam, here, lookalike=lambda t: (x + 170 + walk * t, y + 60), likeness=1.)
    c, out = run(w, frame_times(1000), guard.PARTS)
    gone = [r for f, r in out if 230 < f.time < 690]
    assert all(r.lost for r in gone), [(r.x, r.y) for r in gone if not r.lost]
    assert not out[-1][1].lost and error(out[-3:]) < 10

def test_a_thing_that_looks_alike_is_forgotten_after_a_while():
    c, _ = run(world(), frame_times(300), guard.PARTS)
    g = c.prototype
    g.rivals, g.watched = [np.array(g.place)], c.now
    assert g.rival(c, *g.place)
    g.watched = c.now - guard.REMEMBERED - 1
    assert not g.rival(c, *g.place)

def test_after_a_badly_measured_movement_only_a_clear_match_is_the_subject_again(monkeypatch):
    """After six black frames in a turn a leaf at .4 to .5 was the subject for the rest of the press, and nothing searched any more."""
    for first, shaken, good in ((.41, True, False), (.2, True, True), (.41, False, True)):
        c, _ = run(world(), frame_times(300), guard.PARTS)
        g, r = c.prototype, c._result()
        monkeypatch.setattr(guard.Look, 'difference', lambda *a: first)
        g.good, g.shaken = 0, shaken
        g.taken(c, r)
        assert (g.good == c.now) == good and g.jumped != good and not g.shaken, first
        monkeypatch.undo()

def test_looking_around_for_things_alike_never_shares_a_frame_with_a_full_search(monkeypatch):
    """Both together would take too long in the camera."""
    c, scans, look = guard.camera((6, 3), guard.PARTS), [], guard.Look.scan
    monkeypatch.setattr(guard.Look, 'scan', lambda s, image, x, y, reach, *a, **kw: scans.append((reach, kw.get('odd'))) or look(s, image, x, y, reach, *a, **kw))
    w, both, times = world(lambda t: (t * .1, 0)), [], []
    for t in frame_times(1500):
        n = len(scans)
        c.live_frame(w.frame(t))
        g = c.prototype
        if g and g.looks and len(scans) > n:
            times.append(t)
            both.append(g.radius if len(times) > 1 else 0)           # the frame of the press searches nothing
    assert len(times) >= 4 and min(np.diff(times)) > guard.WATCH - 1
    assert max(both) < guard.SEARCH / 2 and all(odd is not None for _, odd in scans), (both, scans)

# --- the full press: a burst's records (kind 2) after the half press of the same press ------------------------
def burst(prevention, records, half=20, rate=125, before=None):
    """`half` records at half press with the subject at 2000, then those of a burst: [(points, lost)]. What the camera would do with each: (record, +0x158c)."""
    c, t, out = pc.Choice(prevention=prevention), 1000, []
    for given, lost in [(points(), False)] * half + (before or []):
        if prevention:
            prevention.lost, prevention.sure_of_it = lost, not lost
        c.step(t, given, (6, 3), lost=lost)
        t += 33
    c.mode = pc.BURST
    for given, lost in records:
        if prevention:
            prevention.lost, prevention.sure_of_it = lost, not lost
        out.append((c.step(t, given, (6, 3), lost=lost), c.uses_phase))
        t += rate
    return out

def test_in_a_burst_a_point_beside_the_silent_one_comes_before_the_background():
    silent = points(invalid=set(SUBJECT) - {(5, 4)})                 # one point of the subject's edge is left
    assert all(r.distance == 2000 for r, _ in burst(guard.Wait(), [(silent, False)] * 8))

def test_in_a_burst_a_lost_subject_is_left_to_the_original():
    gone = [(points(invalid=SUBJECT), True)]
    before = gone * 75                                          # 2.5 s at half press: held
    assert burst(guard.Wait(), gone * 10, before=before)[-1][0].distance == burst(None, gone * 10, before=before)[-1][0].distance
    assert all(phase for _, phase in burst(guard.Wait(), gone * 10, before=before))        # refused, the first picture would wait for a contrast scan

def test_a_burst_without_a_half_press_is_left_to_the_original():
    given = [({**points(), (6, 3): (0, 1000)}, False)] * 6
    w = guard.Wait()
    assert burst(w, given, half=0) == burst(None, given, half=0)
    assert w.since is None and w.asked is None

def test_nothing_is_held_in_a_burst():
    w = guard.Wait()
    blank = [(points(invalid=pc.POINTS), True)] * 5
    got = burst(w, blank, before=[(points(invalid=SUBJECT), True)] * 75)
    assert w.holds(1000 + 33 * 95) and not any(phase for _, phase in got)       # the original's own way out, within the second a refusal holds at half press

# --- the subject comes nearer, and the follower tells how much larger it is -------

def go_nearer(depths, ms, after=700, step=25, told=True, start=2000):
    """Distances and sizes of a subject that comes nearer by so many depths of field, at one speed, and stops; infinity is place 0."""
    out = []
    for t in range(0, 500 + ms + after, step):
        d = start + depths * DEPTH * min(max(t - 500, 0) / ms, 1)
        out.append((1000 + t, int(d), int(4096 * d / start) if told else 4096))
    return out

def approach(story, seen=lambda t: True, wrong=lambda t: 0, sure=lambda t: True):
    """Per record: how far the distance it goes to is from the subject, depths of field."""
    w = guard.Wait()
    c, out = pc.Choice(prevention=w), []
    for t, d, size in story:
        w.size, w.sure_of_it = size, sure(t)
        r = c.step(t, points(d + wrong(t) * DEPTH, 1000) if seen(t) else {p: (2, 0) for p in pc.POINTS}, (6, 3), lens=r.output if out else d)
        out.append((t, (r.output - d) / DEPTH, c.uses_phase))
    return out

def test_when_it_stops_after_it_came_nearer_that_is_believed_at_once():
    """Its own speed had it farther on (a walk from 3 m to 0.4 m: 1.3 s until the focus was there)."""
    for sure in lambda t: True, lambda t: t < 1700:                        # also if it no longer looks like itself
        late = [t for t, off, _ in approach(go_nearer(40, 800), lambda t: not 2200 <= t < 2450, sure=sure) if t >= 2450 + 350 and abs(off) > 3]     # the original's own calculation takes 300 ms
        assert not late, late

def test_a_leap_nearer_is_followed_when_it_is_as_much_larger():
    """Nothing could be read on the way: the readings start again 30 depths nearer."""
    blank = lambda t: not 1500 <= t < 1900
    ready = {told: [t for t, off, _ in approach(go_nearer(30, 400, told=told), blank) if t >= 1900 and abs(off) > 3] for told in (True, False)}
    assert len(ready[True]) <= 1 and len(ready[False]) >= 3

def test_while_nothing_can_be_read_the_lens_goes_where_the_size_says():
    out = approach(go_nearer(60, 1000), lambda t: t < 1600)
    assert all(abs(off) < 6 for t, off, _ in out if t < 2400)

@pytest.mark.parametrize('leap', (30, 15))
def test_something_nearer_in_front_of_it_is_not_believed_sooner(leap):
    """The size says that it has not moved."""
    out = approach([(t, 2000, 4096) for t in range(1000, 3000, 25)], wrong=lambda t: leap if 2000 <= t < 2090 else 0)
    assert all(abs(off) < 3 for _, off, _ in out)
