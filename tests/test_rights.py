"""tests/rights.py: Unicorn stops where the camera would stand still, and the list is the firmware's table."""
import os, sys
import numpy as np
import pytest
import rights
import unicorn
ROOT = os.path.join(os.path.dirname(__file__), '..')
RAM = os.path.join(ROOT, 'work', 'emu-out', 'ram.bin')         # of any emulator run after the start

@pytest.mark.parametrize('code, at, stops', [
    (0xe5901000, 0x8c, True), (0xe5901000, 0x4000, False),          # ldr r1, [r0]
    (0xe5801000, 0xb51000, True), (0xe5801000, 0xdf8000, True), (0xe5901000, 0xdf8000, False), (0xe5801000, 0x1b31870, False),      # str r1, [r0]
    (0xe5901000, 0x1188000, True), (0xe12fff10, 0x1b31870, True), (0xe12fff10, 0xdf8000, True)])       # bx r0
def test_what_the_camera_forbids_stops(code, at, stops):
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.mem_map(0, 0x3000000)
    uc.mem_write(0x24000, code.to_bytes(4, 'little') + b'\x1e\xff\x2f\xe1'); uc.mem_write(at, b'\x1e\xff\x2f\xe1')
    uc.reg_write(unicorn.arm_const.UC_ARM_REG_R0, at); uc.reg_write(unicorn.arm_const.UC_ARM_REG_LR, 0x30000)
    if stops:
        with pytest.raises(unicorn.UcError):
            uc.emu_start(0x24000, 0x24004 if code != 0xe12fff10 else 0x30000, count=10)
    else:
        uc.emu_start(0x24000, 0x24004, count=10)

@pytest.mark.parametrize('code, at, stops', [
    (0xe5901000, 0x40200000, False), (0xe5801000, 0x40200000, True), (0xe5801000, 0x7ffff000, True), (0xe12fff10, 0x40200000, True),
    (0xe5901000, 0x80000000, True), (0xe5801000, 0x80000000, True), (0xe5901000, 0xeffff000, True), (0xe5901000, 0xf0000000, False), (0xe5801000, 0xf0000000, False)])
def test_above_the_memory(code, at, stops):
    """A pointer that is rubbish. Without the rights Unicorn stops only where nothing is mapped: here something is."""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.mem_map(0, 0x3000000); uc.mem_map(at, 0x1000)
    uc.mem_write(0x24000, code.to_bytes(4, 'little')); uc.mem_write(at, b'\x1e\xff\x2f\xe1')
    uc.reg_write(unicorn.arm_const.UC_ARM_REG_R0, at); uc.reg_write(unicorn.arm_const.UC_ARM_REG_LR, 0x30000)
    if stops:
        with pytest.raises(unicorn.UcError):
            uc.emu_start(0x24000, 0x24004 if code != 0xe12fff10 else 0x30000, count=10)
    else:
        uc.emu_start(0x24000, 0x24004, count=10)

def test_places_of_the_tests_own():
    sys.path.insert(0, os.path.join(ROOT, 'ultratrack', 'sim'))
    import tracker
    assert rights.OURS[:3] == ((tracker.STACK, tracker.STACK + tracker.STACK_LEN), (tracker.BLOB, tracker.BLOB + tracker.BLOB_RAM), (tracker.END, tracker.END + 0x1000))

@pytest.mark.skipif(not os.path.exists(RAM), reason='no memory image of the emulator')
def test_the_list_is_the_firmwares_table():
    sys.path.insert(0, os.path.join(ROOT, 'room'))
    import places
    want = np.zeros(1 << 20, int); got = np.zeros(1 << 20, int)
    for a, b, may in rights.RIGHTS:
        want[a >> 12:b >> 12] = may
    for a, b, may, _ in places.rights(np.memmap(RAM, '<u4', 'r')):
        got[a >> 12:b >> 12] = 0 if may == 'nobody' else sum(n for n, c in ((1, 'r'), (2, 'w'), (4, 'x')) if c in may.split()[0])
    ours = slice(0x2c67, 0x40000)                               # the tests' own code is there
    assert (got[ours] == 3).all()
    got[ours] = 7
    assert (want == got).all()
