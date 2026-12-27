"""The camera's frame task and follower together, frame timing and focus points (ultratrack/sim/session.py)."""
import numpy as np
import pytest
import chase, session
from session import Camera, nearest_point, point_xy, window, in_window

def test_bands_replace_only_the_rows_outside_the_picture():
    img = np.full((480, 640), 90, np.uint8)
    out = chase.add_bands(img, 5)
    assert (out[:27, :, 0] == 5).all() and (out[453:, :, 0] == 5).all() and (out[27:453, :, 0] == 90).all()

# --- timing

def test_steady_frames_at_60_per_second():
    t = session.frame_times(1000)
    assert len(t) == 60 and t[0] == 0 and t[6] == pytest.approx(100)

def test_burst_gaps_remove_the_frames_inside_them():
    t = session.frame_times(1000, burst_at=100, gap=80, shots=8)
    assert not [x for x in t if 100 <= x < 180 or 225 <= x < 305 or 350 <= x < 430]
    assert [x for x in t if 180 <= x < 225]
    assert t == sorted(t)

def test_live_view_restarts_at_the_end_of_the_gap():
    t = session.frame_times(400, burst_at=100, gap=90, shots=8)
    assert 190 in t and 315 in t

def test_a_gap_that_fills_the_shot_interval_is_refused():
    with pytest.raises(ValueError):
        session.frame_times(1000, burst_at=0, gap=125, shots=8)

def test_dropped_frames_are_repeatable():
    a, b = (session.frame_times(1000, drop=0.3, seed=4) for _ in range(2))
    assert a == b and 30 < len(a) < 55 and a[0] == 0

# --- focus points, checked against the original code

def test_points_and_windows_agree_with_the_original_code():
    c = Camera()
    # (cell borders can differ by a pixel: the original rounds tenths of a pixel)
    for x, y in [(0, 0), (320, 240), (639, 479), (71, 126), (76, 130), (500, 300), (298, 262), (610, 60)]:
        p = c.original_point(x, y)
        assert nearest_point(x, y) == p, (x, y)
        assert window(p) == c.original_window(p)

def test_window_membership():
    assert in_window((6, 3), (8, 5)) and not in_window((6, 3), (9, 3))
    assert in_window((12, 6), (12, 6)) and in_window((12, 6), (8, 2)) and not in_window((12, 6), (7, 6))

# --- frame task

def scene(cam=lambda t: (0, 0), subj=None, seed=0, **kw):
    return session.World(seed, 'plain', cam, subj or (lambda t: point_xy((6, 3))), **kw)

def run(w, times, **kw):
    c = Camera(**kw)
    return c, [(w.frame(t), c.live_frame(w.frame(t))) for t in times]

def test_start_uses_the_chosen_point_and_the_original_message():
    w = scene(); c = Camera((6, 3)); r = c.live_frame(w.frame(0))
    assert c.following and abs(r.x - 320) <= 2 and abs(r.y - 240) <= 2 and c.starts == [(0, (319, 239))]
    c = Camera((9, 1)); c.live_frame(w.frame(0))
    x, y = point_xy((9, 1))
    assert abs(c.starts[0][1][0] - x) <= 1 and abs(c.starts[0][1][1] - y) <= 1

def test_frame_task_gives_the_same_result_as_the_plain_simulator():
    w = scene(lambda t: (t * 1.0, 0))
    plain = chase.Chase(start=(319, 239), picture='3:2')
    _, out = run(w, session.frame_times(200))
    for f, r in out:
        p = plain.step(f)
        assert (p.x, p.y, p.score, p.status) == (r.x, r.y, r.score, r.status)

def test_restart_after_the_loss_at_the_reported_point():
    w = scene(lambda t: (0, 0) if t < 50 else (250, 0))     # one step beyond the radius
    c, out = run(w, session.frame_times(900))
    assert len(c.starts) == 2
    t, xy = c.starts[1]
    assert 500 < t < 700 and np.hypot(xy[0] - 320, xy[1] - 240) <= 32
    assert not out[-1][1].lost and abs(out[-1][1].x - out[-1][0].x) > 100      # settled on the background

def test_restart_position_can_be_set():
    w = scene(lambda t: (0, 0) if t < 50 else (250, 0))
    c, out = run(w, session.frame_times(900), restart_point=lambda c, t: nearest_point(70, 240))
    assert len(c.starts) == 2 and abs(c.starts[1][1][0] - 51) <= 1 and abs(out[-1][1].x - 51) < 10

def test_stale_point_makes_it_restart_at_its_own_last_position():
    w = scene(lambda t: (0, 0) if t < 50 else (250, 0))
    c, _ = run(w, session.frame_times(1900), restart_point=lambda c, t: (12, 0) if t < 20 else None,
               cfg_overrides={0x16504: 100, 0x16505: 0})
    assert len(c.starts) >= 2 and abs(c.starts[1][1][0] - 320) <= 4

def test_new_start_goes_to_the_requested_point():
    w = scene(); c = Camera()
    for t in session.frame_times(100):
        c.live_frame(w.frame(t))
    c.new_start((2, 3))
    for t in (100, 117, 134):
        c.live_frame(w.frame(t))
    assert abs(c.starts[-1][1][0] - point_xy((2, 3))[0]) <= 1

def test_state_survives_a_burst_gap():
    w = scene(lambda t: (t * .5, 0))
    c, out = run(w, session.frame_times(500, burst_at=100, gap=80))
    assert len(c.starts) == 1 and all(np.hypot(r.x - f.x, r.y - f.y) < 8 for f, r in out)

def test_scene_moves_with_time_not_with_frames():
    w = scene(lambda t: (t * 1.0, 0))
    assert w.frame(150).x - w.frame(250).x == pytest.approx(100)
    assert w.frame(200).time == 200
