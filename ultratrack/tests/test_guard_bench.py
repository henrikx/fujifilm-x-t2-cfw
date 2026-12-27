"""The bench around the combined prototype: movement, units, start points, the scan (ultratrack/sim/guard_bench.py)."""
import dataclasses
import numpy as np
import pytest
import guard_bench as gb, guard, session
import point_choice as pc

@pytest.mark.parametrize('case', gb.SCENES)
def test_the_user_presses_on_the_subject(case):
    for seed in range(4):
        frames, times, point, readings, spot, scan, near = gb.scene(case, seed, count=1)
        f = frames[0]
        x, y = session.point_xy(point)
        assert abs(x - f.x) <= f.size / 2 * .8 and abs(y - f.y) <= f.size / 2 * .8, (case, seed)
        assert spot(f)[:2] == pytest.approx((x, y))

def test_the_hand_moves_the_camera_once():
    import bench
    w, _, times = gb.hand_scene('turn:hard:60', 1)
    v, _, _ = bench.make('turn:hard:60', 1)
    assert [w.camera(t) for t in times] == [v.camera(t) for t in times]

def test_smooth_is_smooth(monkeypatch):
    monkeypatch.setattr(gb, 'STRENGTH', 0.)
    w, _, times = gb.hand_scene('turn:hard:60', 1)
    x = np.array([w.camera(t) for t in np.arange(0, times[-1], 5)])
    assert w.roll is None or not any(w.roll(t) for t in times)
    assert np.abs(np.diff(x, 3, axis=0)).max() < 1

@pytest.mark.parametrize("focal", (35., 200.))
def test_depth_readings_use_the_cameras_unit(focal):
    r = gb.DepthReadings([0], [np.full((480, 640), 2. if focal == 35 else 11.4)], 0, focal, invalid=0, noise=0)
    metres = 2. if focal == 35 else 11.4
    position = r(0)[6, 3][1]
    c = pc.Choice(focal=focal)
    assert position == int(r.position(metres)) and abs(c.distance_cm(position) - 100 * metres) <= 1
    assert r.position(metres) * .43e-3 == pytest.approx(focal ** 2 / (1000 * metres), rel=.001)       # mm behind the focal plane

def test_a_spot_follows_the_rendered_pose():
    """A point beside the centre: the same as the truth for the centre, and exact under roll."""
    rc = gb.scene3d.rc
    p = rc.Params('outdoor', 35., None, 120., 60., 1 / 500, 2.8, 0., True, 0., 32, subject='fern', shake=1., seed=3)
    centre = gb.Spot(p, 0, 320, 240, rc.truth(p, 0)['distance'])
    for i in (5, 20, 40):
        t = rc.truth(p, i)
        assert centre.at(i)[:2] == pytest.approx((t['x'], t['y']), abs=.01)
    beside = gb.Spot(p, 0, 380, 200, 2.)
    assert beside.at(0)[:2] == pytest.approx((380, 200), abs=.01)

def test_the_scan_sends_the_original_message_with_the_users_point():
    frames, times, point, readings, spot, scan, near = gb.scene('scan:hard:60', 0)
    assert scan
    sent = []
    loop = gb.Loop('stock', point)
    old = loop.camera.new_start
    loop.camera.new_start = lambda p: sent.append(p) or old(p)
    for f, t in zip(frames, times):
        loop.frame(f, readings, t, scan)
    assert sent == [point] and len(loop.camera.starts) >= 2

def test_judge_does_not_reward_giving_up_and_counts_updates():
    class R: x, y, lost = 300, 240, True
    f = session.Frame(np.zeros((1, 1, 3), np.uint8), 0, 300, 240, 80, True)
    records = [gb.Record(dataclasses.replace(f, time=33 * i), R, (point_, None)) for i, point_ in enumerate([(6, 3)] * 9)]
    s = gb.judge(records, lambda f: (300, 240, True), lambda t: 2000)
    assert s.outcome == 'lost' and s.updates == 0 and s.right == 0

def test_a_new_press_moves_to_the_new_subject():
    case, out = gb.press_job(('press:near', 0, ['stock', 'all+move']))
    assert out['stock']['last'] and out['all+move']['last'] and out['all+move']['worst'] < 200

def test_only_35_mm_is_tested():
    jobs = gb.turn_jobs(0, 1, ['stock'], False)
    assert {j[1]['focal'] for j in jobs} == {35.} and {j[1]['speed'] for j in jobs} == {60., 120., 180., 240.}

def test_a_subject_moves_in_depth_and_its_size_with_it():
    frames, times, _, readings, spot, _, near = gb.scene('comes:hard:30', 0)
    assert near(0) == gb.NEAR and near(1400) == gb.NEAR + 30 * gb.DEPTH
    assert frames[-1].size / frames[0].size == pytest.approx(near(1400) / gb.NEAR, rel=.08)
    q, d = readings(times[-1])[session.nearest_point(*spot(frames[-1])[:2])]
    assert q == 2 or abs(d - near(1400)) < 6 * gb.DEPTH
