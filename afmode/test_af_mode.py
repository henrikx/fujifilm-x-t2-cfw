"""The firmware's own code for reading and writing a setting, with the patches of af_mode.py, in Unicorn.

  tools/timed fuji-af-mode-tests work/venv/bin/python -m pytest -q afmode      after afmode/build.sh
"""
import os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_mode
from af_mode import RECORD, RECORD_LEN, OLD, NEW

S, C, M = 0x17, 0x18, 0x19                  # the firmware's names of the switch positions
FOCUS, ALL, ALL_FOCUS = 0x232, 0x23e, 0x235
DEFAULT = 0x1affffff

class Firmware:
    """GET 0xb510b8 and SET 0xb51098, the calls all other code uses. The keys and the settings memory behind them are ours."""
    def __init__(s, patched=True):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, arm_const as A
        s.A, s.uc, s.at, s.saved = A, Uc(UC_ARCH_ARM, UC_MODE_ARM), S, {}
        s.uc.mem_map(0xb00000, 0x1500000)
        for base, name in ((0xb51000, 'seg_230000'), (0x13d4000, 'seg_440000')):
            with open(os.path.join(af_mode.ROOT, 'work', name + '.bin'), 'rb') as f:
                s.uc.mem_write(base, f.read())
        s.uc.mem_write(RECORD, bytes(2 * RECORD_LEN))
        s.uc.mem_map(0x7000000, 0x10000)
        if patched:
            for address, data in af_mode.patches():
                s.uc.mem_write(address, data)
        for a, f in ((0xc1b8c8, lambda: s.at), (0xbbc870, lambda: 0), (0xbbc700, s._save)):
            s.uc.hook_add(UC_HOOK_CODE, lambda uc, pc, size, f: s._return(f()), f, a, a)
        s.stored = None

    def _return(s, value):
        s.uc.reg_write(s.A.UC_ARM_REG_R0, value)
        s.uc.reg_write(s.A.UC_ARM_REG_PC, s.uc.reg_read(s.A.UC_ARM_REG_LR))

    def _save(s):
        s.stored = s.record()
        return 0

    def record(s, bank=0):
        return bytes(s.uc.mem_read(RECORD + bank * RECORD_LEN, RECORD_LEN))

    def call(s, address, *args):
        A, keep = s.A, [getattr(s.A, f'UC_ARM_REG_R{k}') for k in range(4, 12)]
        for k, r in enumerate(keep):
            s.uc.reg_write(r, 0x1110 + k)
        for k, v in enumerate(args):
            s.uc.reg_write(getattr(A, f'UC_ARM_REG_R{k}'), v)
        s.uc.reg_write(A.UC_ARM_REG_SP, 0x7008000)
        s.uc.reg_write(A.UC_ARM_REG_LR, 0x7000000)
        s.uc.emu_start(address, 0x7000000, count=20000)
        assert s.uc.reg_read(A.UC_ARM_REG_PC) == 0x7000000 and s.uc.reg_read(A.UC_ARM_REG_SP) == 0x7008000
        assert [s.uc.reg_read(r) for r in keep] == [0x1110 + k for k in range(8)]
        return s.uc.reg_read(A.UC_ARM_REG_R0)

    def get(s, setting, bank=0):
        return s.call(0xb510b8, setting, bank)

    def set(s, setting, value, bank=0):
        s.call(0xb51098, setting, value, bank)

    def turn(s, at):
        s.at = at
        return s

    def mode(s):
        return s.get(ALL), s.get(ALL_FOCUS), s.get(FOCUS)

    def choose(s, *mode):
        for setting, value in zip((ALL, ALL_FOCUS, FOCUS), mode):
            s.set(setting, value)

@pytest.fixture
def camera():
    f = Firmware()
    f.choose(0, 2, 2)
    f.uc.mem_write(RECORD + NEW, bytes(9))          # as on a camera that never had the change
    return f

def test_original_has_one_mode_for_both():
    f = Firmware(patched=False)
    f.choose(1, 2, 2)
    f.turn(C).choose(0, 2, 0)
    assert f.turn(S).mode() == (0, 2, 0)

def test_each_position_keeps_its_own(camera):
    camera.turn(S).choose(1, 1, 2)
    camera.turn(C).choose(0, 2, 0)
    for _ in range(3):
        assert camera.turn(S).mode() == (1, 1, 2)
        assert camera.turn(C).mode() == (0, 2, 0)

def test_before_the_first_choice_c_has_what_the_camera_had(camera):
    camera.uc.mem_write(RECORD + 0x131, b'\3')
    assert camera.turn(C).mode() == (0, 2, 3)
    camera.turn(S).choose(1, 1, 0)                  # a choice in S must not reach C any more
    assert camera.turn(C).mode() == (0, 2, 3)

def test_manual_focus_has_the_mode_of_s(camera):
    camera.turn(C).choose(0, 2, 0)
    assert camera.turn(M).mode() == camera.turn(S).mode() == (0, 2, 2)

def test_one_position_leaves_the_other_alone(camera):
    camera.turn(C).choose(1, 0, 3)
    assert camera.record()[0x131:0x135] == bytes((2, 0, 0, 2))
    c = camera.record()[NEW:NEW + 9]
    camera.turn(S).choose(1, 3, 1)
    assert camera.record()[NEW:NEW + 9] == c

def test_only_these_bytes_change_and_they_are_stored(camera):
    before = camera.record()
    camera.turn(C).choose(1, 0, 3)
    after = camera.record()
    assert {k for k in range(RECORD_LEN) if before[k] != after[k]} <= set(range(NEW, NEW + 9)) and before != after
    assert camera.stored == after
    assert NEW + 9 <= 0xe84                         # the part that is written to flash

def test_reset_sets_both(camera):
    camera.turn(S).choose(1, 1, 0)
    camera.turn(C).choose(1, 0, 3)
    camera.choose(DEFAULT, DEFAULT, DEFAULT)
    assert camera.mode() == camera.turn(S).mode() == (0, 2, 2)

def test_every_orientation_and_both_copies(camera):
    for k, setting in enumerate(OLD):
        for bank in (0, 1):
            camera.turn(S).set(setting, (k + 1) % 2, bank)
            camera.turn(C).set(setting, k % 2, bank)
    for k, setting in enumerate(OLD):
        for bank in (0, 1):
            assert camera.turn(S).get(setting, bank) == (k + 1) % 2 and camera.turn(C).get(setting, bank) == k % 2

def test_defaults_as_the_firmware_gives_them(camera):
    stock = Firmware(patched=False)
    camera.turn(C).choose(1, 0, 3)
    for setting in OLD:
        assert camera.call(0xbeb9a8, setting, 0, 1, 7) == stock.call(0xbeb9a8, setting, 0, 1, 7)

def test_unreadable_value_counts_as_not_set(camera):
    camera.uc.mem_write(RECORD + NEW, b'\xff' * 9)
    assert camera.turn(C).mode() == (0, 2, 2)

def test_other_settings_as_before(camera):
    stock = Firmware(patched=False)
    data = bytes((7 * k + 3) % 5 for k in range(2 * RECORD_LEN))
    for f in (stock, camera):
        f.uc.mem_write(RECORD, data)
        f.turn(C)
    for setting in (0x231, 0x238, 0x239, 0x23a, 0x336, 0x338, 0x340, 0x343, 0x346, 0x349):
        assert camera.get(setting) == stock.get(setting), hex(setting)
        for f in (stock, camera):
            f.set(setting, 1)
    assert camera.record() == stock.record()
