"""UltraTrack started by a button set to AF-ON: may the ui draw boxes that move? Its own function (0x24f76e4) with our changes against the original, in Unicorn."""
import itertools, os, struct, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'all'))
import files
unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP
if not os.path.exists(os.path.join(files.BUILT, 'ffboot.bin')):
    pytest.skip('run all/build.sh first', allow_module_level=True)
MOVING, END, STACK = 0x24f76e4, 0x3000000, 0x30f0000
STATE, BOXES, STATUS = 0x2f00000, 0x2f10000, 0x2f20000           # what the ui's three pointers lead to
HALF, STARTS, BUTTON, NOTHING = 1, 0x2000, 0x80, 0x4000000        # what the ui is in: AF at half press, its start, AF by the button
WIDE, SINGLE = 5, 0
SCREEN, FULL, NORMAL, INFORMATION = 8, 12, 13, 5

def machine(patched):
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
    uc.mem_map(0, END); uc.mem_map(END, 0x100000)
    for at, d in files.menu.segments().items():
        uc.mem_write(at, d)
    if patched:
        for at, d in files.parts().values():
            uc.mem_write(at, d)
        for at, (_, new) in ((a, w) for c in files.changes() for a, w in c.items()):
            uc.mem_write(at, struct.pack('<I', new))
    for at, to in (0x119162c, STATE), (0x10c62b4, BOXES), (0x10c62b0, STATUS):
        uc.mem_write(at, struct.pack('<I', to))
    return uc

OURS, ORIGINAL = machine(True), machine(False)

def moving(uc, ui, af=0, ultra=1, runs=1, area=WIDE, view=SCREEN, measured=2, mode=2, without=0, place=True):
    """af: 0 nothing, 1 searching, 2 in focus. ultra: one_box, runs: the follower, place: UltraTrack has told one in this press."""
    uc.mem_write(0x22e7b78, struct.pack('<I', ui))
    uc.mem_write(0x17fef8, struct.pack('<I', ultra)); uc.mem_write(0x1cfb148 + 0x250, bytes([runs]))
    uc.mem_write(files.symbols('follower')['square_side'], struct.pack('<I', 33 | 1 << 8 | place * (640 << 10 | 480 << 21)))
    uc.mem_write(STATE + 0x60, bytes([area])); uc.mem_write(STATE + 0x9f, bytes([view])); uc.mem_write(STATE + 0xd0, bytes([without]))
    uc.mem_write(BOXES + 0x325, bytes([measured])); uc.mem_write(STATUS + 0xc935, bytes([af])); uc.mem_write(STATUS + 0xd3b5, bytes([mode]))
    uc.reg_write(UC_ARM_REG_SP, STACK); uc.reg_write(UC_ARM_REG_LR, END)
    uc.reg_write(UC_ARM_REG_R4, 0x1234); uc.reg_write(UC_ARM_REG_R5, 0x5678)
    uc.emu_start(MOVING, END, count=2000)
    assert (uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_R4), uc.reg_read(UC_ARM_REG_R5)) == (STACK, 0x1234, 0x5678)
    return uc.reg_read(UC_ARM_REG_R0)

def test_the_original_stops_the_boxes_while_the_button_searches():
    """Why the square stood still: at half press it moves whatever the focus does, with the button only once the ui has "in focus"."""
    assert [moving(ORIGINAL, HALF, af) for af in (0, 1, 2)] == [1, 1, 1]
    assert [moving(ORIGINAL, BUTTON, af) for af in (0, 1, 2)] == [0, 0, 1]

@pytest.mark.parametrize('ui', (HALF, STARTS, BUTTON))
@pytest.mark.parametrize('view', (SCREEN, FULL, NORMAL))
def test_the_square_moves_as_long_as_ultratrack_follows(ui, view):
    for af, mode in itertools.product((0, 1, 2), (1, 2)):
        assert moving(OURS, ui, af, view=view, mode=mode) == 1
        assert moving(OURS, ui, af, view=view, mode=mode, place=False) == 0             # a new press: the frame of the start point until the square has a place in it

def test_with_the_focus_let_go_the_square_is_gone():
    """AF-ON let go, the half press still held and only the exposure locked: the original leaves its boxes where they were. One place on the edge is a place, too."""
    for ui, af, view, mode in itertools.product((HALF, STARTS, BUTTON, NOTHING), (0, 1, 2), (SCREEN, FULL, NORMAL), (1, 2)):
        assert moving(OURS, ui, af, runs=0, view=view, mode=mode) == 0
    assert moving(ORIGINAL, HALF, 0, runs=0, mode=1) == 1

def test_everything_else_is_the_original():
    for ui, af, area, view, measured, mode, without in itertools.product((HALF, STARTS, BUTTON, NOTHING), (0, 1, 2), (WIDE, SINGLE), (SCREEN, FULL, INFORMATION), (0, 1, 2), (1, 2), (0, 1)):
        now = dict(area=area, view=view, measured=measured, mode=mode, without=without)
        for ultra, runs in ((0, 1), (0, 0)) + ((1, 0),) * (area != WIDE):       # WIDE/TRACKING, before the start, other area modes
            assert moving(OURS, ui, af, ultra=ultra, runs=runs, **now) == moving(ORIGINAL, ui, af, **now)

def test_a_view_without_boxes_stays_without():
    assert moving(OURS, BUTTON, 2, without=1) == moving(ORIGINAL, BUTTON, 2, without=1) == 0

def test_the_texts_still_find_their_way():
    """The changed place of the ui and that of the texts share one jump out of the menus."""
    menu = files.symbols('menu')
    hooks = [OURS.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, *_: seen.append(at), begin=menu['hook_text'], end=menu['hook_text'])]
    seen = []
    OURS.reg_write(UC_ARM_REG_R0, 0xc61); OURS.reg_write(UC_ARM_REG_SP, STACK); OURS.reg_write(UC_ARM_REG_LR, END)
    OURS.emu_start(0x2759098, END, count=2000)
    for h in hooks: OURS.hook_del(h)
    assert seen and OURS.mem_read(OURS.reg_read(UC_ARM_REG_R0) & ~1, 24).decode('utf-16le').find('ULTRATR') >= 0
