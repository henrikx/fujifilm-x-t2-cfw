"""4K without the battery grip may last 15 minutes, as Full HD (docs/recording-limit.md, docs/port.md): the firmware's own two functions that cut a recording's length, in
Unicorn, with the table of changes of the build and without. The adjustments are the factory defaults of the update."""
import os, struct, sys
import pytest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'tools')]
import files
unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import *
if not os.path.exists(os.path.join(files.BUILT, 'ffboot.bin')):
    pytest.skip('run all/build.sh first', allow_module_level=True)
from cfg import D
FULL_HD, FOUR_K, HD = 5, 6, 3
CARD, SETTINGS, OUT, RECORDER, INFO, BACK = 0x3a30000, 0x3a20000, 0x3a21000, 0x3a00000, 0x3a10000, 0x80

class Camera:
    def __init__(s, changed):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
        uc.mem_map(0, 0x4000000)
        for at, d in files.menu.segments().items():
            uc.mem_write(at, d)
        for c in files.changes() if changed else ():
            for at, (_, new) in c.items():
                uc.mem_write(at, struct.pack('<I', new))
        uc.mem_write(0x3800000, D); uc.mem_write(0x1025344, struct.pack('<I', 0x3800000))
        uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | 0xf << 20); uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        uc.hook_add(unicorn.UC_HOOK_CODE, s.library, begin=0x100, end=0xb50000)
    def back(s, *result):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), result):
            s.uc.reg_write(r, v & 0xffffffff)
        s.uc.reg_write(UC_ARM_REG_PC, s.uc.reg_read(UC_ARM_REG_LR))
    def library(s, uc, at, *_):
        a = [uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if at == 0x5ae00:                                           # 64 bit division
            q, m = divmod(a[0] | a[1] << 32, a[2] | a[3] << 32)
            s.back(q, q >> 32, m, m >> 32)
        else:
            assert at == 0x593b0, hex(at)                           # memset
            uc.mem_write(a[0], bytes([a[1] & 255]) * a[2]); s.back(a[0])
    def call(s, f, *a, answers={}):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), a):
            s.uc.reg_write(r, v)
        s.uc.mem_write(0x3f00000, struct.pack('<4I', *(a[4:] + (0,) * 4)[:4]))
        s.uc.reg_write(UC_ARM_REG_SP, 0x3f00000); s.uc.reg_write(UC_ARM_REG_LR, BACK)
        hooks = [s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, *_: s.back(answers[at], answers[at] >> 32), begin=x, end=x) for x in answers]
        s.uc.emu_start(f, BACK, count=20_000_000)
        for h in hooks:
            s.uc.hook_del(h)
        assert s.uc.reg_read(UC_ARM_REG_PC) == BACK
        return s.uc.reg_read(UC_ARM_REG_R0)
    def recorder(s, size, rate, grip):
        """Seconds at the start of the recorder."""
        s.uc.mem_write(RECORDER, bytes(0x6000)); s.uc.mem_write(INFO, bytes(0x200))
        for at, v in (0x58b4, size), (0x466, rate), (0x467, rate), (0x80e, grip):
            s.uc.mem_write(RECORDER + at, bytes([v]))
        s.uc.mem_write(RECORDER + 0x3af0, struct.pack('<I', INFO))
        s.call(0x16ea0a8, RECORDER)
        return struct.unpack('<H', s.uc.mem_read(INFO + 0xec, 2))[0]
    def settings(s, mode):
        s.call(0x166689c, mode, SETTINGS)
        s.uc.mem_write(SETTINGS + 3, b'\0'); s.uc.mem_write(SETTINGS + 6, b'\2\2')
    def before(s, mode, grip, free=60 * 10 ** 9):
        """Seconds that a recording may last with so many bytes free on the card."""
        s.settings(mode)
        s.call(0x17036f0, 0x41, SETTINGS, grip, OUT, OUT + 4, answers={0x1702e5c: 0, 0x1703588: 9999, 0x1702fc4: free})
        return struct.unpack('<I', s.uc.mem_read(OUT, 4))[0]
    def file(s, mode):
        s.settings(mode)
        return s.call(0x1703540, SETTINGS)
    def everything(s):
        out = {('recorder', size, rate, grip): s.recorder(size, rate, grip) for size in (FOUR_K, FULL_HD, HD) for rate in range(1, 5 if size == FOUR_K else 7) for grip in (0, 1)}
        out |= {('before', mode, grip): s.before(mode, grip) for mode in range(16) for grip in (0, 1)}
        return out | {('file', mode): s.file(mode) for mode in range(16)}

@pytest.fixture(scope='module')
def both():
    return Camera(False), Camera(True)

def test_only_4k_without_grip_changes(both):
    old, new = (c.everything() for c in both)
    changed = {k for k in old if old[k] != new[k]}
    assert {k for k in changed if k[0] == 'recorder'} == {('recorder', FOUR_K, rate, 0) for rate in range(1, 5)}
    assert len(changed) == 8 and not any(k[0] == 'file' or k[-1] for k in changed)
    for k in changed:
        assert old[k] in (599, 600) and new[k] in (899, 900) and new[k[:-1] + (1,)] == old[k[:-1] + (1,)] in (1797, 1799)

def test_a_full_card_still_ends_it(both):
    mode = next(m for m in range(16) if both[0].before(m, 0) in (599, 600))
    for free in (2 * 10 ** 9, 5 * 10 ** 9):
        assert both[0].before(mode, 0, free) == both[1].before(mode, 0, free) == both[1].before(mode, 1, free) < 599
    assert 599 < both[1].before(mode, 0, 10 * 10 ** 9) < 899 <= both[1].before(mode, 0, 16 * 10 ** 9) <= 900

def test_no_adjustment_is_written():
    """The new words are numbers of adjustments that the camera has already; only the two tables in memory change."""
    movie = {at: w for c in files.changes() for at, w in c.items() if 0x199f560 <= at < 0x199f900 or 0x1a9c4d4 <= at < 0x1a9cc00}
    assert movie == files.MOVIE and len(movie) == 8 and {new for _, new in movie.values()} == {0x8e86, 0x8e88}
