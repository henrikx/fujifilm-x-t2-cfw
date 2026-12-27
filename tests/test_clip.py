import subprocess
import numpy as np
import clip, slip

def write(path, scene, frames, rate=60):
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv444p', '-s', '640x360', '-r', str(rate),
                          '-i', '-', '-vf', 'scale=1920:1080', '-c:v', 'libx264', '-crf', '12', '-pix_fmt', 'yuv420p', path],
                         stdin=subprocess.PIPE)
    for k in range(frames):
        p.stdin.write(np.moveaxis(scene.frame(k * 1000 / rate).image[60:420], 2, 0).tobytes())
    p.stdin.close()
    assert p.wait() == 0

def test_a_plain_video_file_is_followed_from_the_given_point(tmp_path):
    scene = slip.Scene(2, contrast=25, noise=2, path=slip.turn(20))
    write(str(tmp_path / 'a.mp4'), scene, 24)
    rows = clip.follow(str(tmp_path / 'a.mp4'), (310, 170), marked=str(tmp_path / 'b.mp4'))
    assert len(rows) == 24 and abs(rows[-1].time - 23000 / 60) < 1
    for r in rows:
        f = scene.frame(r.time)
        assert abs(r.x - (f.x - 0)) < 25 and abs(r.y - (f.y - 60)) < 25 and not r.lost
    assert (tmp_path / 'b.mp4').stat().st_size > 1000

def test_frames_can_be_skipped_and_a_part_chosen(tmp_path):
    write(str(tmp_path / 'a.mp4'), slip.Scene(2, contrast=25, noise=2), 24)
    rows = clip.follow(str(tmp_path / 'a.mp4'), (320, 180), rate=30, begin=.1, length=.2)
    assert len(rows) == 6 and abs(rows[1].time - 1000 / 30) < .1

def test_picture_formats():
    assert clip.layout('16:9') == (640, 360, 60) and clip.layout('3:2') == (640, 426, 27)
