import dataclasses, json, math, os, shutil, sys
import numpy as np
import pytest
ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, os.path.join(ROOT, 'scene'))
import recompose as rc
import scene3d

OLD_PLAIN = 'plain-f35-v100-fps30-sh150-hor-66ecd4ea8d'
OLD_CLASSROOM = 'classroom-f35-v240-fps60-sh500-diag-08f89afd6d'

def test_shutter_is_the_exposure_as_a_fraction_of_the_frame():
    assert rc.shutter_fraction(1 / 150, 30) == pytest.approx(0.2)
    assert rc.shutter_fraction(1 / 150, 60) == pytest.approx(0.4)
    assert rc.shutter_fraction(1 / 500, 30, rolling=0.02) == pytest.approx(0.66)
    with pytest.raises(ValueError):
        rc.shutter_fraction(1 / 30, 60)

def test_focal_length_in_pixels_and_framing():
    assert rc.focal_px(35) == pytest.approx(35 / 23.6 * 640)
    assert rc.Params().distance == pytest.approx(2.0)
    assert rc.Params(focal=200).distance == pytest.approx(2.0 * 200 / 35)     # same subject size
    assert rc.Params(focal=200, distance=5).distance == 5

def test_eased_move_peaks_at_the_requested_speed():
    p = rc.Params(speed=120)
    t = np.linspace(0, rc.duration(p), 2001)
    ang = np.array([np.hypot(*rc.pose(p, x)[1:]) for x in t])
    assert math.degrees(np.max(np.diff(ang) / np.diff(t))) == pytest.approx(120, rel=1e-4)
    assert rc.pose(p, -1)[1:] == (0, 0)
    assert rc.n_frames(p) == p.warm + math.ceil(rc.duration(p) * p.fps) + p.tail

def test_projection_is_the_pinhole_formula_with_y_down():
    f = rc.focal_px(35)
    u, v, z = rc.project((0, -2, 0), 0, 0, (0.1, 0, 0.05), 35)
    assert (u, v, z) == pytest.approx((320 + f * 0.05, 240 - f * 0.025, 2))
    assert rc.project((0, -2, 0), 0.1, 0, (0, 0, 0), 35)[0] > 320      # turn left: subject goes right
    assert rc.project((0, -2, 0), 0, 0.1, (0, 0, 0), 35)[1] > 240      # tilt up: subject goes down

def test_truth_starts_centred_and_ends_at_the_offset():
    for diagonal in (False, True):
        p = rc.Params(diagonal=diagonal, hand=0.0, speed=50)
        a, b = rc.truth(p, 0), rc.truth(p, rc.n_frames(p) - 1)
        assert (a['x'], a['y']) == pytest.approx((320, 240))
        assert a['size'] == pytest.approx(rc.focal_px(35) * rc.SUBJECT_WIDTH / 2)
        du, dv = rc.offset(p)
        assert (b['x'] - 320, b['y'] - 240) == pytest.approx((du, dv), abs=3)
        assert b['visible'] and b['time_ms'] > 0

def test_cache_name_covers_every_parameter():
    base = rc.Params(shake=1.0, hand=0.0)         # without shake the seed does not matter
    names = {rc.cache_name(base)}
    for f in dataclasses.fields(rc.Params):
        v = getattr(base, f.name)
        other = not v if isinstance(v, bool) else {'scene': 'classroom', 'mask': 'marker', 'subject': 'fern'}[f.name] \
            if isinstance(v, str) else v + 0.5 if f.name == 'phase' else v + 1
        names.add(rc.cache_name(dataclasses.replace(base, **{f.name: other, **({'shake': 0.0} if f.name == 'hand' else {})})))
    assert len(names) == len(dataclasses.fields(rc.Params)) + 1

def test_frames_rendered_before_the_outdoor_scene_keep_their_cache_names():
    assert rc.cache_name(rc.Params()) == OLD_PLAIN
    assert rc.cache_name(rc.Params('classroom', speed=240.0, fps=60.0, exposure=1 / 500, diagonal=True, samples=8)) == OLD_CLASSROOM

def test_phase_moves_the_frames_relative_to_the_movement():
    a, b = rc.Params(fps=60, phase=0.0), rc.Params(fps=60, phase=0.5)
    assert rc.frame_time(b, 7) - rc.frame_time(a, 7) == pytest.approx(0.5 / 60)
    assert rc.pose(b, rc.frame_time(b, b.warm - 1))[1] == 0          # the warm frames stay still
    assert rc.pose(b, rc.frame_time(b, rc.n_frames(b) - b.tail)) == rc.pose(b, 99)
    with pytest.raises(ValueError):
        rc.Params(phase=1.0)

def test_outdoor_subjects_have_their_own_width():
    assert rc.Params('outdoor').subject == 'flowers' and rc.Params('plain').subject == ''
    for name, width in rc.OUTDOOR_WIDTHS.items():
        p = rc.Params('outdoor', subject=name, hand=0.0)
        assert 0.2 <= width <= 0.4
        assert rc.truth(p, 0)['size'] == pytest.approx(rc.focal_px(35) * width / 2)
    with pytest.raises(ValueError):
        rc.Params('outdoor', subject='monkey')

def test_outdoor_frames_have_the_cameras_picture_area():
    img = np.full((426, 640, 3), 200, np.uint8)
    full = rc.letterbox(img)
    assert full.shape == (480, 640, 3) and full.dtype == np.uint8
    assert not full[:27].any() and not full[453:].any() and (full[27:453] == 200).all()
    assert np.isnan(rc.letterbox(np.ones((426, 640), np.float32), np.nan)[26]).all()

def folder_of(tmp_path, n):
    np.savez(tmp_path / 'frames.npz', rgb=np.arange(n, dtype=np.uint8)[:, None, None, None] * np.ones((1, 480, 640, 3), np.uint8))
    np.savez(tmp_path / 'depth.npz', depth=np.full((n, 426, 640), 2.5, np.float16) + np.arange(n, dtype=np.float16)[:, None, None])
    truth = [dict(time_ms=round(1000 * i / 60), x=320.0, y=240.0, size=90.0, visible=True) for i in range(n)]
    (tmp_path / 'truth.json').write_text(json.dumps(dict(frames=truth)))
    return str(tmp_path)

def test_30_fps_is_every_second_frame_of_60(tmp_path):
    path = folder_of(tmp_path, 7)
    assert [f.time for f in scene3d.load(path, noise=0)] == [0, 17, 33, 50, 67, 83, 100]
    a, b = (scene3d.load(path, noise=0, step=2, start=k) for k in (0, 1))
    assert [f.time for f in a] == [0, 33, 67, 100] and [f.time for f in b] == [17, 50, 83]
    assert [f.image[0, 0, 0] for f in b] == [1, 3, 5]

def test_noise_leaves_the_black_bands_of_outdoor_frames_alone(tmp_path):
    rgb = rc.letterbox(np.full((426, 640, 3), 100, np.uint8))
    np.savez(tmp_path / 'frames.npz', rgb=rgb[None])
    (tmp_path / 'truth.json').write_text(json.dumps(dict(params=dict(scene='outdoor'),
        frames=[dict(time_ms=0, x=0, y=0, size=1, visible=True)])))
    y = scene3d.load(str(tmp_path), noise=2)[0].image[..., 0]
    assert not y[:27].any() and not y[453:].any() and y[27:453].std() > 0.5

def test_depth_loader_lines_up_with_the_frames(tmp_path):
    d = scene3d.load_depth(folder_of(tmp_path, 5), step=2, start=1)
    assert d.shape == (2, 480, 640) and d.dtype == np.float32
    assert (d[0, 27:453] == 3.5).all() and (d[1, 27:453] == 5.5).all() and np.isnan(d[:, :27]).all() and np.isnan(d[:, 453:]).all()

def test_outdoor_rates_come_from_one_60_fps_render():
    p, step = scene3d.rendered(rc.Params('outdoor', fps=30.0))
    assert (p.fps, step) == (60, 2) and scene3d.rendered(p) == (p, 1)
    q = rc.Params('classroom', fps=30.0)
    assert scene3d.rendered(q) == (q, 1)
    with pytest.raises(ValueError):
        scene3d.rendered(rc.Params('outdoor', fps=40.0))

def test_loader_gives_full_range_ycc_frames(tmp_path):
    rgb = np.zeros((2, 480, 640, 3), np.uint8)
    rgb[0] = (255, 0, 0)
    rgb[1] = 128
    np.savez(tmp_path / 'frames.npz', rgb=rgb)
    truth = [dict(time_ms=33 * i, x=320.0, y=240.0, size=90.0, visible=True) for i in range(2)]
    (tmp_path / 'truth.json').write_text(json.dumps(dict(frames=truth)))
    a, b = scene3d.load(str(tmp_path), noise=0)
    assert a.image.shape == (480, 640, 3) and a.image.dtype == np.uint8
    assert tuple(a.image[0, 0]) == (76, 85, 255)
    assert tuple(b.image[0, 0]) == (128, 128, 128)
    assert (b.time, b.x, b.size, b.visible) == (33, 320.0, 90.0, True)

def test_set_takes_single_bytes_and_bad_ones_are_not_reported_as_a_refusal():
    assert scene3d.overrides(['0x5310=90', '0x53ba=0xff']) == {0x5310: 90, 0x53ba: 255}
    with pytest.raises(ValueError, match='one byte'):
        scene3d.overrides(['0x53b9=0xffff'])

@pytest.mark.skipif(not shutil.which('flatpak') or not scene3d.have_blender(), reason='no Blender')
def test_rendered_subject_centre_matches_truth():
    p = rc.Params(speed=100, mask='marker', samples=4, warm=1, tail=0, diagonal=True)
    errors = scene3d.verify(p)
    assert len(errors) >= 3 and max(errors) < 1.0

@pytest.mark.skipif(not shutil.which('flatpak') or not scene3d.have_blender() or not os.path.isdir(rc.OUTDOOR),
                    reason='no Blender or outdoor files')
@pytest.mark.parametrize('subject', ['flowers', 'fern'])
def test_rendered_outdoor_subject_matches_truth(subject):
    p = rc.Params('outdoor', speed=360, fps=60.0, exposure=1 / 500, mask='silhouette', samples=4, warm=1, tail=0, diagonal=True, subject=subject)
    errors = scene3d.verify(p)
    assert len(errors) >= 3 and np.mean(errors) < 2.0

def _run(errors, size=120, lost=False):
    """(frame, result) pairs with the result `errors` pixels to the side of a subject `size` wide."""
    from types import SimpleNamespace as N
    return [(N(x=300.0, y=200.0, size=size), N(x=300.0 + e, y=200.0, lost=lost)) for e in errors]

def test_verdict_tells_a_slip_beside_a_wide_subject_from_a_lock():
    assert scene3d.verdict(_run([0, 3, 3]))[0] == 'kept'
    assert scene3d.verdict(_run([0, 3, 50, 50])) == ('slip', 2, 4, 50.0)     # still within half of 120 px, but it left its place
    assert scene3d.verdict(_run([0, 50, 3]))[0] == 'back'
    assert scene3d.verdict(_run([0, 90, 90]))[0] == 'drift'
    assert scene3d.verdict(_run([0, 90, 90], lost=True))[0] == 'lost'

def test_verdict_is_stricter_for_a_small_subject():
    assert scene3d.verdict(_run([0, 12, 12], size=20))[0] == 'drift'
    assert scene3d.verdict(_run([0, 8, 8], size=20))[0] == 'kept'
