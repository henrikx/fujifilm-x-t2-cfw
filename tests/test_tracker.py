"""The original ARM code must behave as read in the code. Needs the firmware-derived files in work/."""
import pytest
import tracker
from tracker import Tracker, Emulator, EmuError

IDS = (0x50c0, 0x50c1, 0x50c2, 0x4e96, 0x4e98, 0x50f2, 0x5088, 0x3ffff)

def test_config_reader_returns_factory_bytes():
    e, blob = Emulator(), tracker.factory_blob()
    assert [e.cfg(i) for i in IDS] == [blob[i] for i in IDS]

def test_config_override():
    assert Emulator({0x50c1: 9}).cfg(0x50c1) == 9

@pytest.mark.parametrize('sensitivity,hold', list(enumerate([1, 343, 707, 1093, 1500])))
def test_hold_time(sensitivity, hold):
    t = Tracker(sensitivity=sensitivity)
    t.step(1000, 2000)
    assert t.hold_ms == hold

def test_static_subject_is_steady():
    t = Tracker()
    out = [t.step(1000 + f * 125, 2000) for f in range(30)]
    assert {r.position for r in out} == {2000}
    assert {r.state for r in out[1:]} == {0}

def obstacle(sensitivity):
    t = Tracker(sensitivity=sensitivity)
    return [t.step(1000 + f * 125, 3000 if 10 <= f < 30 else 2000).position for f in range(30)]

def test_obstacle_hold_grows_with_sensitivity():
    frames_held = [next(i for i, p in enumerate(obstacle(s)[10:]) if p != 2000) for s in range(5)]
    assert frames_held[0] == 0
    assert frames_held == sorted(set(frames_held))

def test_identical_runs_give_identical_results():
    def run():
        t = Tracker()
        return [t.step(1000 + f * 125, 2000 + f * f) for f in range(40)]
    assert run() == run()

def test_runs_past_the_ring_of_100_records():
    t = Tracker()
    out = [t.step(1000 + f * 125, 2000 + f * 10) for f in range(230)]
    assert abs(out[-1].position - (2000 + 230 * 10)) <= 10

def test_unmapped_access_raises_with_pc_and_lr():
    e = Emulator()
    with pytest.raises(EmuError, match=r'unmapped.*PC=0x[0-9a-f]+ LR=0x[0-9a-f]+'):
        e.call(0xce323c, 0x20000000)      # reads blob + id, far outside every mapping
