"""ULTRATRACK in the AF MODE lists of AF-S too (menu/ with SINGLE=1, ultratrack/docs/ultratrack-af-s.md): kept as single point, and a byte of its own says that it was chosen. The rules of AF-C, all of
test_menu.py but what says that there is no such entry in S, hold as well."""
import importlib.util, os, sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
BUILT = os.environ.get('MENU_SINGLE_BUILT') or os.path.join(HERE, '..', 'work', 'menu-single')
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

# ---- the page ULTRATRACK under AF/MF SETTING, menu/page.S
PAGE, OFFSET = t.menu.symbols('page'), 0xd03
VALUES = [*range(0, PAGE['HIGHEST'] + 1, 2)]     # of AF-S ON RELEASE: MOVE POINT, MOVE + FOCUS, FOCUS + RETURN (menu/page.S). 1 was STAY until version 36, and like 3 it is no value now
PROPERTY, RELEASE, AF_MF = 0x303, t.menu.SLOT + OFFSET, 0xecdd44
def words(uc, at, n): import struct; return struct.unpack(f'<{n}I', uc.mem_read(at, 4 * n))
class Page(t.List):
    """The value's list open. was: the stored byte."""
    def __init__(s, was=0, **kw):
        super().__init__(0, S, **kw)
        for a in (RELEASE, RELEASE + t.OTHER_BANK, t.KEPT + OFFSET): s.uc.mem_write(a, bytes([was]))
    def choose(s, v): t.call(s.uc, 0x154b700, PROPERTY, v); assert s.uc.reg_read(t.UC_ARM_REG_SP) == t.STACK; return s
    def bytes(s): return [s.uc.mem_read(a, 1)[0] for a in (RELEASE, RELEASE + t.OTHER_BANK, t.KEPT + OFFSET)]
    def shown(s): return t.call(s.uc, 0x15568d8, 1, 1, 0x44, PROPERTY)[0]

@pytest.mark.parametrize('was', (0, 1, 2, 3, 4, 0x80, 0xff))
def test_the_page_s_value_is_kept_with_ok_and_not_with_back(was):
    for v in VALUES:
        l = Page(was).choose(v); assert l.bytes()[0] == v and l.shown() == v
        l.end(); assert l.bytes() == [v] * 3
        l = Page(was).choose(v); l.end(back=1); assert l.bytes()[0] == l.bytes()[1] == was
def test_an_unknown_value_is_move_point():
    assert [Page(v).shown() for v in range(256)] == [v if v in VALUES else 0 for v in range(256)]
    for v in 1, 3, VALUES[-1] + 1, VALUES[-1] + 2, 9, 0x7ffffffe: assert Page(1 + v % 2).choose(v).bytes() == [1 + v % 2] * 3
def test_the_page_changes_no_other_byte():
    l = Page(0); before = bytes(l.uc.mem_read(t.menu.SLOT, 3 * 0x1724)); l.choose(2); after = bytes(l.uc.mem_read(t.menu.SLOT, 3 * 0x1724))
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [OFFSET]
def test_the_tab_has_its_16_rows_and_ours():
    uc, stock = Page().uc, t.machine(False)
    (values, rows), (old_values, old_rows) = words(uc, AF_MF + 0x10, 2), words(stock, AF_MF + 0x10, 2)
    assert words(uc, values, 32) == words(stock, old_values, 32) and words(uc, rows, 192) == words(stock, old_rows, 192)
    assert words(uc, values + 128, 4) == (0xe0, PAGE['page'], 0x7ffffffe, 0) and words(uc, rows + 768, 3) == (0x60f, 0xb56, 0)
    assert 0xe0 not in words(stock, old_values, 32)[::2]
def test_the_lists_are_whole():
    uc = Page().uc
    for node, up, n in (PAGE['page'], AF_MF, 1), (PAGE['leaf'], PAGE['page'], len(VALUES)):
        kind, rows, none, parent, values, texts = words(uc, node, 6)
        assert (kind & 0xffff, rows, none, parent) == (0x344, 8, 0, up)
        assert words(uc, values + 8 * n, 2) == (0x7ffffffe, 0) and words(uc, texts + 48 * n, 12) == (0xffffffff,) * 12
        for v in words(uc, values, 2 * n)[::2]: assert t.call(uc, 0x15579ec, kind >> 16, v)[0] == 0                # can be chosen
    assert t.call(uc, 0x15579ec, 6, 0xe0)[0] == 0
def test_the_ui_gets_our_page_only_while_it_is_open():
    import struct
    uc, stock = Page().uc, t.machine(False)
    for open_ in PAGE['page'], PAGE['leaf'], AF_MF, 0xea756c, t.MENU_LIST, 0:
        uc.mem_write(t.LIST, struct.pack('<I', open_))
        for number in range(0x9c):
            want = PAGE['page'] if number == 0x44 and open_ in (PAGE['page'], PAGE['leaf']) else t.call(stock, 0xbf6014, number)[0]
            assert t.call(uc, 0xbf6014, number)[0] == want
def test_back_goes_to_the_tab_from_our_page_and_out_of_the_menu_from_every_other():
    import struct
    for uc, open_, want in [(Page().uc, a, (0x17, 0x22) if a == PAGE['page'] else (2, 0x25)) for a in (PAGE['page'], AF_MF, 0xeac568, 0)] + [(t.machine(False), AF_MF, (2, 0x25))]:
        uc.mem_write(t.LIST, struct.pack('<I', open_)); uc.reg_write(t.UC_ARM_REG_SP, t.STACK); uc.emu_start(0x1474820, 0x153406c, count=400)
        import unicorn.arm_const as A
        assert (uc.reg_read(A.UC_ARM_REG_R1), uc.reg_read(A.UC_ARM_REG_R3)) == want
def test_the_value_beside_the_row():
    for v in range(256):
        assert t.call(Page(v).uc, 0x13dd5e4, PROPERTY)[0] == (v if v in VALUES else 0)
def test_out_of_the_menu_our_page_is_a_list_of_af_mf_setting():
    """0x1533fe0: what is shown changes. By USER SETTING's number the menus hung at PLAY."""
    import struct
    import unicorn, unicorn.arm_const; pages = PAGE['page'], PAGE['leaf']
    for ours, uc in (1, Page().uc), (0, t.machine(False)):
        for open_ in (*pages, AF_MF, 0xea756c, 0):
            for how in 2, 0x17, 1:
                seen = []
                uc.mem_write(t.LIST, struct.pack('<I', open_)); stops = {0xb520f0: 0x44, 0xbf7b88: 0}
                def stop(uc_, at, size, _):
                    if at in stops:
                        if at == 0xbf7b88: seen.append(tuple(uc.reg_read(t.UC_ARM_REG_R0 + k) for k in range(4)))
                        uc.reg_write(t.UC_ARM_REG_R0, stops[at]); uc.reg_write(unicorn.arm_const.UC_ARM_REG_PC, uc.reg_read(t.UC_ARM_REG_LR))
                hook = uc.hook_add(unicorn.UC_HOOK_CODE, stop); t.call(uc, 0x1533fe0, how, 0x23); uc.hook_del(hook)
                assert seen == [(0x1f, how, 0x30 if how == 2 and open_ in pages and ours else 0x44, 0x23)]
def test_the_page_s_texts():
    import struct
    uc = Page().uc
    uc.mem_write(0x2a1cd74, struct.pack('<I', 0x2d00000)); uc.mem_write(0x2d00000, struct.pack('<II', 1, 0x2d10000) * 0xc94); uc.mem_write(0x2d10000, struct.pack('<I', OTHER))
    def text(number, on_screen, screen=0xf4):
        uc.mem_write(t.LIST, struct.pack('<I', on_screen)); uc.mem_write(0x22e75ec, struct.pack('<H', screen)); at = t.call(uc, 0x2759098, number, 0)[0]; assert uc.reg_read(t.UC_ARM_REG_SP) == t.STACK
        return None if at == OTHER else bytes(uc.mem_read(at, 60)).decode('utf-16le', 'replace').split('\0')[0]
    rows = lambda node, n: [words(uc, words(uc, node, 6)[5] + 48 * k, 3) for k in range(n)]
    for open_ in PAGE['page'], PAGE['leaf']:
        assert [text(m, open_) for m in rows(PAGE['page'], 1)[0]][::2] == ['ULTRATRACK', 'AF-S ON RELEASE']
        assert [text(m[2], open_) for m in rows(PAGE['leaf'], len(VALUES))] == ['MOVE POINT', 'MOVE + FOCUS', 'FOCUS + RETURN'][:len(VALUES)]
        assert [text(m[1], open_) for m in rows(PAGE['leaf'], len(VALUES))] == ['MOVE POINT', 'MOVE+FOCUS', 'FOCUS+RET'][:len(VALUES)]
        assert [m for m in range(0xc94) if text(m, open_)] == sorted({0xb56, 0xc61, *rows(PAGE['page'], 1)[0][2:], *(m for r in rows(PAGE['leaf'], len(VALUES)) for m in r[1:])})
        for screen in 0x26, 0xc9, 0xf7, 0x148:                              # left with a half press: the firmware still points to the list then, but another screen is up (emulator)
            assert [m for m in range(0xc94) if text(m, open_, screen)] == [0xb56, 0xc61]
    for open_ in AF_MF, t.MENU_LIST, t.BUTTON_LIST, 0: assert [m for m in range(0xc94) if text(m, open_)] == [0xb56, 0xc61]
def test_what_a_value_of_the_page_does_to_the_menu_is_pre_af_s():
    uc, stock = Page().uc, t.machine(False)
    for question in 1, 2, 3:
        for v in range(3): assert t.call(uc, 0x1551584, question, PROPERTY, v)[0] == t.call(stock, 0x1551584, question, 0xc4, 0)[0]
