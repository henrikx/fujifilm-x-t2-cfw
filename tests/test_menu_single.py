"""ULTRATRACK in the AF MODE lists of AF-S too (menu/ with SINGLE=1, ultratrack/docs/ultratrack-af-s.md): kept as single point, and a byte of its own says that it was chosen. The rules of AF-C, all of
test_menu.py but what says that there is no such entry in S, hold as well."""
import importlib.util, os, sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
BUILT = os.path.join(HERE, '..', 'work', 'menu-single')
if not os.path.exists(os.path.join(BUILT, 'menu.bin')):
    pytest.skip('run SINGLE=1 menu/build.sh first', allow_module_level=True)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, *path))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module
was = sys.modules.get('patches')
sys.modules['patches'] = load('patches_single', ('..', 'menu', 'patches.py')); sys.modules['patches'].BUILT = BUILT
t = load('menu_single', ('test_menu.py',))
sys.modules.pop('patches') if was is None else sys.modules.update(patches=was)
S, C, M, SINGLE, ZONE, WIDE, OWN, ALL, CURSOR, REMOTE, TURNED, IN_ALL = 2, 5, 0, 2, 3, 0, 9, 7, 0xf000, 0xf001, 0xf002, 0
HERE_S = t.CHOICE + 2                                   # the byte for AF-S

class List(t.List):
    """The list open in AF-S with single point. own: what the byte says."""
    def __init__(s, own=0, focus=S, **kw):
        super().__init__(0, focus, **kw)
        for a in (HERE_S, HERE_S + t.OTHER_BANK, t.KEPT + t.menu.CHOICE + 2): s.uc.mem_write(a, bytes([own]))
    def move(s, *values, sender=CURSOR, plain=SINGLE):
        import struct
        for v in values:
            s.uc.mem_write(0x1217d78, struct.pack('<I', sender))
            assert t.call(s.uc, 0x154b700, t.AF_MODE, v, until=0x154b704)[:2] == [t.AF_MODE, plain if v == OWN else v]
            assert s.uc.reg_read(t.UC_ARM_REG_SP) == t.STACK - 36 and s.uc.reg_read(t.UC_ARM_REG_LR) == t.END
        return s
    def byte(s):
        three = {s.uc.mem_read(a, 1)[0] for a in (HERE_S, HERE_S + t.OTHER_BANK, t.KEPT + t.menu.CHOICE + 2)}
        assert len(three) == 1
        return three.pop()

@pytest.mark.parametrize('was', (0, 1, 0xa5))
def test_confirming_an_entry_in_s_is_the_choice_there(was):
    assert List(was).move(OWN).end().byte() == 1
    assert List(was).move(SINGLE).end().byte() == 0
    assert List(was).move(SINGLE, OWN).end().byte() == 1 and List(was).move(OWN, SINGLE).end().byte() == 0

@pytest.mark.parametrize('was', (0, 1))
def test_anything_else_is_no_choice(was):
    for l in (List(was).move(OWN).end(back=1), List(was).move(OWN, ZONE).end(), List(was).move(OWN, WIDE).end(), List(was).move(ALL).end(), List(was).end(),
              *(List(was).move(v, sender=who).end() for v in (OWN, SINGLE) for who in (REMOTE, TURNED, IN_ALL))):
        assert l.byte() == was
    l = List(was).move(1 - was and OWN or SINGLE); l.turn(M)
    assert l.end().byte() == was

def test_s_and_c_don_t_touch_each_other():
    l = List(0).move(OWN).end()
    assert (l.byte(), l.uc.mem_read(t.CHOICE, 1)[0]) == (1, 1)              # 1 there is WIDE/TRACKING, as it was
    l = List(1, focus=C).move(OWN, plain=WIDE).end()
    assert (l.byte(), l.uc.mem_read(t.CHOICE, 1)[0]) == (1, 0)

def test_the_cursor():
    assert List(0).cursor() == SINGLE and List(1).cursor() == OWN and List(0xa5).cursor() == SINGLE           # nothing chosen: as before
    assert List(0).move(OWN).cursor() == OWN and List(1).move(SINGLE).cursor() == SINGLE
    assert List(1, focus=3).cursor() == ZONE and List(1, focus=1).cursor() == WIDE         # the mode in use, 2 is single point

def test_the_row_is_there_in_s_and_c():
    for focus, plain in (S, SINGLE), (C, WIDE):
        uc, stock = List(focus=focus).uc, t.machine(False); t.unlocked(stock); t.remote(stock, focus)
        assert t.call(uc, 0x15579ec, t.AF_MODE, OWN)[0] == t.call(stock, 0x15579ec, t.AF_MODE, plain)[0]
    uc = List(focus=M).uc
    assert t.call(uc, 0x15579ec, t.AF_MODE, OWN)[0] == 3

def test_what_the_choice_does_to_the_menu_is_single_point_s():
    for focus, plain in (S, SINGLE), (C, WIDE):
        l = List(focus=focus)
        r = t.call(l.uc, 0x1551584, 1, t.AF_MODE, OWN, until=0x1551588)
        assert r[:3] == [1, t.AF_MODE, plain] and l.uc.reg_read(t.UC_ARM_REG_SP) == t.STACK - 16

OTHER = 0x2d40000                                       # the camera's own text for 0x3b4, "AF MODE", in a small table of messages
def text(uc, number, on_screen):
    import struct
    uc.mem_write(t.LIST, struct.pack('<I', on_screen)); uc.mem_write(0x2a1cd74, struct.pack('<I', 0x2d00000))
    uc.mem_write(0x2d00000 + 8 * 0x3b4, struct.pack('<II', 1, 0x2d10000)); uc.mem_write(0x2d10000, struct.pack('<I', OTHER))
    at = t.call(uc, 0x2759098, number, 0)[0]
    assert uc.reg_read(t.UC_ARM_REG_SP) == t.STACK
    return at if at == OTHER else bytes(uc.mem_read(at, 60)).decode('utf-16le', 'replace').split('\0')[0]

def test_the_name_in_s_and_in_c():
    for focus, name in (S, 'ULTRATRACK (AF-S)'), (C, 'ULTRATRACK'):
        uc = List(1, focus=focus).uc
        for a in (t.CHOICE, t.CHOICE + t.OTHER_BANK): uc.mem_write(a, b'\0')                            # ULTRATRACK in C
        assert [text(uc, t.menu.OWN_TEXT, l) for l in (t.MENU_LIST, t.BUTTON_LIST, t.Q_MENU)] == ['\uf2dc' + name, name, '\uf2dc' + name]
        assert text(uc, 0x3b4, t.Q_MENU) == '\uf2dc' + name and text(uc, 0x3b4, t.MENU_LIST) == OTHER
    assert text(List(0).uc, 0x3b4, t.Q_MENU) == OTHER                                                 # single point

# All of AF-C's own tests hold for this build too, but those that say there is no such entry in S or read it with S and Wide/Tracking
NOT_HERE = 'test_in_s_and_m_nothing_changes_the_choice', 'test_the_new_entry_is_left_out_in_s_and_m', 'test_the_list_starts_on_the_choice', 'test_the_text_and_no_change_to_other_texts', \
    'test_the_picture_is_only_in_front_of_the_name_where_there_is_no_other'
globals().update({n: f for n, f in vars(t).items() if n.startswith('test_') and n not in NOT_HERE})
