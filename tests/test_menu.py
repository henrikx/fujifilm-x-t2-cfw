"""The second tracking in the AF MODE lists (menu/): each changed function in Unicorn, against the original. The menu itself: menu/try_menu.py."""
import os, struct, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'menu'))
import patches as menu
unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_SP
if not os.path.exists(os.path.join(menu.BUILT, 'menu.bin')):
    pytest.skip('run menu/build.sh first', allow_module_level=True)

END, STACK = 0x10000000, 0x100f0000
KEPT = 0x122064c                                        # the copy that goes to flash
AF_MODE, CHOICE, LIST = 0x232, menu.SLOT + menu.CHOICE, 0x11802c0
PATCHES, SYM = menu.patches(), menu.symbols()
MENU_LIST, BUTTON_LIST, Q_MENU = 0xea7884, 0xee5a10, 0xf9c4e0           # what LIST points to: in the Q menu it is the node of all 16 fields

def unlocked(uc):
    """Without the kernel's lock around the settings and without the write of their head to its own chip."""
    uc.mem_write(0xceed8c, struct.pack('<II', 0xe3a00001, 0xe12fff1e))                  # mov r0, #1; bx lr
    for a in (0xcef4ac, 0xcef4f8, 0xce8c98):
        uc.mem_write(a, struct.pack('<I', 0xe12fff1e))

def remote(uc, focus):
    """Under remote control the firmware takes the focus switch from this number."""
    uc.mem_write(0x119f7b7, b'\1'); uc.mem_write(0x119f2bc, bytes([focus]))

def machine(patched=True):
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
    uc.mem_map(0, 0x3000000); uc.mem_map(END, 0x100000)
    for base, data in menu.segments().items():
        uc.mem_write(base, data)
    for a, b in PATCHES.items() if patched else ():
        uc.mem_write(a, b)
    uc.mem_write(LIST, struct.pack('<I', MENU_LIST))
    return uc

def call(uc, address, *args, until=END):
    """Returns r0 to r3 at `until`, by default after the function has returned."""
    for i, v in enumerate(args):
        uc.reg_write(UC_ARM_REG_R0 + i, v)
    uc.reg_write(UC_ARM_REG_SP, STACK); uc.reg_write(UC_ARM_REG_LR, END)
    uc.emu_start(address, until, count=100000)
    return [uc.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]

S, C, M = 1, 5, 0                                       # focus switch and AF mode in one number (0x119f2bc), here with Wide/Tracking
SINGLE, ZONE, WIDE, OWN, ALL = 2, 3, 0, 9, 7            # values in the list
CURSOR, REMOTE, TURNED, IN_ALL = 0xf000, 0xf001, 0xf002, 0              # who sends the message that a value was chosen
OTHER_BANK = 0x1724                                     # the settings as confirmed

def stored(own):
    """The byte for an entry: 0 ULTRATRACK (own 1), 1 WIDE/TRACKING (own 0). Other values of `own` go in as they are."""
    return {0: 1, 1: 0}.get(own, own)

class List:
    """The AF MODE list open; the firmware's own functions fetch, keep and copy the settings. choice: 1 ULTRATRACK, 0 WIDE/TRACKING."""
    def __init__(s, choice=0, focus=C, on_screen=MENU_LIST):
        s.uc = machine(); unlocked(s.uc)
        s.uc.mem_write(LIST, struct.pack('<I', on_screen))
        for a in (CHOICE, CHOICE + OTHER_BANK, KEPT + menu.CHOICE):
            s.uc.mem_write(a, bytes([stored(choice)]))
        for a in (menu.SLOT + 0x131, menu.SLOT + OTHER_BANK + 0x131, KEPT + 0x131):
            s.uc.mem_write(a, b'\3')
        s.turn(focus)
    def turn(s, focus):
        remote(s.uc, focus)
    def move(s, *values, sender=CURSOR):
        for value in values:
            s.uc.mem_write(0x1217d78, struct.pack('<I', sender))
            assert call(s.uc, 0x154b700, AF_MODE, value, until=0x154b704)[:2] == [AF_MODE, WIDE if value == OWN else value]
            assert s.uc.reg_read(UC_ARM_REG_SP) == STACK - 36 and s.uc.reg_read(UC_ARM_REG_LR) == END
        return s
    def end(s, back=0):
        call(s.uc, 0xbbc924, back)
        assert s.uc.reg_read(UC_ARM_REG_SP) == STACK
        return s
    def cursor(s):
        return call(s.uc, 0x15568d8, 1, 0x1b, 0x21, AF_MODE)[0]
    def choice(s):
        """In use, as confirmed, and in the copy that goes to flash: always the same."""
        three = {s.uc.mem_read(a, 1)[0] for a in (CHOICE, CHOICE + OTHER_BANK, KEPT + menu.CHOICE)}
        assert len(three) == 1
        return stored(three.pop())

@pytest.mark.parametrize('on_screen', [MENU_LIST, BUTTON_LIST, Q_MENU])
@pytest.mark.parametrize('before', [0, 1])
@pytest.mark.parametrize('way, choice', [((SINGLE,), None), ((ZONE,), None), ((WIDE,), 0), ((OWN,), 1), ((ALL,), None), ((SINGLE, ZONE, WIDE, OWN, ALL), None),
                                         ((ALL, OWN, WIDE, ZONE), None), ((WIDE, OWN), 1), ((ALL, OWN, WIDE), 0)])
def test_only_a_confirmed_tracking_entry_changes_the_choice(way, choice, before, on_screen):
    m = List(before, on_screen=on_screen)
    kept = bytes(m.uc.mem_read(KEPT, 0xe84))
    m.move(*way)
    assert m.choice() == before
    m.end()
    assert m.choice() == (before if choice is None else choice)
    now = bytes(m.uc.mem_read(KEPT, 0xe84))
    assert [i for i in range(16, 0xe84) if now[i] != kept[i]] == ([menu.CHOICE] if choice not in (None, before) else [])
    assert bytes(m.uc.mem_read(menu.SLOT, OTHER_BANK)) == bytes(m.uc.mem_read(menu.SLOT + OTHER_BANK, OTHER_BANK))
    assert m.end().choice() == (before if choice is None else choice)      # nothing is left over for the next menu

@pytest.mark.parametrize('before', [0, 1])
def test_back_leaves_the_choice(before):
    for value in (WIDE, OWN):
        m = List(before).move(value).end(back=1)
        assert m.choice() == before and m.end().choice() == before
        assert not any(m.uc.mem_read(a + 1, 1)[0] for a in (CHOICE, CHOICE + OTHER_BANK, KEPT + menu.CHOICE))

@pytest.mark.parametrize('before', [0, 1])
@pytest.mark.parametrize('focus', [S, M])
def test_in_s_and_m_nothing_changes_the_choice(focus, before):
    for way in ((WIDE,), (SINGLE, ZONE, WIDE, ALL), (ALL, WIDE), (OWN,)):
        assert List(before, focus).move(*way).end().choice() == before
    m = List(before).move(WIDE if before else OWN)
    m.turn(focus)
    assert m.end().choice() == before                   # moved in C, turned, OK
    m.turn(C)
    assert m.end().choice() == before

@pytest.mark.parametrize('before', [0, 1])
def test_a_turn_of_the_switch_is_not_a_choice(before):
    """The firmware sends the mode of the new position as if it were chosen, before it draws the list anew."""
    m = List(before, S).move(WIDE)
    m.turn(C); m.move(WIDE, sender=TURNED)
    assert m.cursor() == (OWN if before else WIDE)
    assert m.end().choice() == before

def test_the_cursor_stays_on_the_entry_it_was_moved_to():
    for before in (0, 1):
        for value in (WIDE, OWN):
            assert List(before).move(value).cursor() == value
        assert List(before).move(OWN, ALL).move(WIDE).end(back=1).cursor() == (OWN if before else WIDE)

@pytest.mark.parametrize('sender', [REMOTE, TURNED, IN_ALL])
@pytest.mark.parametrize('noted', [(), (OWN,), (WIDE,)])
def test_a_mode_set_without_a_list_leaves_the_choice(sender, noted):
    for before in (0, 1):
        for value in (SINGLE, ZONE, WIDE):
            assert List(before).move(*noted).move(value, sender=sender).end().choice() == before

@pytest.mark.parametrize('held, setting', [(0, 0x232), (1, 0x233), (2, 0x234)])
def test_one_choice_for_every_way_the_camera_is_held(held, setting):
    """STORE AF MODE BY ORIENTATION on: the mode has a setting of its own for each, the list and the choice are the same."""
    for before, value in ((1, WIDE), (0, OWN)):
        m = List(before)
        for kind, now in ((0x23a, 1), (0x23b, held)):
            call(m.uc, 0xb51098, kind, now, 0)
        assert call(m.uc, 0xc19d38, AF_MODE)[0] == setting
        assert m.cursor() == (OWN if before else WIDE)
        assert m.move(value).cursor() == value and m.choice() == before
        assert m.end().choice() == 1 - before

def test_other_settings_are_no_choice():
    m = List(1)
    m.uc.mem_write(0x1217d78, struct.pack('<I', CURSOR))
    assert call(m.uc, 0x154b700, 0x238, 0, until=0x154b704)[:2] == [0x238, 0]
    assert m.end().choice() == 1

@pytest.mark.parametrize('left_over', [3, 4, 0x80, 0xff])
@pytest.mark.parametrize('before', [0, 1])
def test_a_left_over_note_is_no_choice(left_over, before):
    m = List(before)
    m.uc.mem_write(CHOICE + OTHER_BANK + 1, bytes([left_over]))
    m.uc.mem_write(menu.SLOT + 0x131, b'\0')
    assert m.cursor() == (OWN if before else WIDE)
    assert m.end().choice() == before and m.uc.mem_read(CHOICE + OTHER_BANK + 1, 1) == b'\0'

@pytest.mark.parametrize('odd', [2, 9, 0xff])
def test_only_1_is_wide_tracking(odd):
    """Anything else, 0 as the original firmware leaves it too, is ULTRATRACK."""
    assert List(odd).cursor() == OWN
    assert [List(odd).move(v).end().choice() for v in (WIDE, OWN)] == [0, 1]

def test_wide_tracking_of_the_original_firmware_is_ultratrack_in_c():
    """A camera that has never had our menus: byte 0. In S the entry is the original's; turned to C, or started there, the list is on ULTRATRACK."""
    m = List(focus=S)
    for a in (CHOICE, CHOICE + OTHER_BANK, KEPT + menu.CHOICE):
        m.uc.mem_write(a, b'\0')
    assert m.cursor() == WIDE
    m.turn(C)
    assert m.cursor() == OWN
    assert m.end().cursor() == OWN and m.uc.mem_read(CHOICE, 1) == b'\0'
    assert m.move(WIDE).end().cursor() == WIDE and m.uc.mem_read(CHOICE, 1) == b'\1'

@pytest.mark.parametrize('address, first, sp', [(0x15579ec, (), 36), (0x1551584, (2,), 16)])
def test_the_new_entry_is_treated_as_wide_tracking(address, first, sp):
    uc = machine(); remote(uc, C)
    for kind, value, given in ((AF_MODE, 9, 0), (AF_MODE, 8, 8), (AF_MODE, 0, 0), (AF_MODE, 7, 7), (0x238, 9, 9)):
        assert call(uc, address, *first, kind, value, until=address + 4)[:len(first) + 2] == [*first, kind, given]
        assert uc.reg_read(UC_ARM_REG_SP) == STACK - sp

@pytest.mark.parametrize('focus', [S, M])
def test_the_new_entry_is_left_out_in_s_and_m(focus):
    """3 is the firmware's own answer for a row that is not shown and not counted, and that the cursor skips."""
    uc = machine(); remote(uc, focus); uc.mem_write(END, struct.pack('<I', 0xeafffffe))         # stays there after a return
    assert call(uc, 0x15579ec, AF_MODE, OWN, until=0x15579f0)[0] == 3
    uc = machine(); remote(uc, focus)
    for value in (SINGLE, ZONE, WIDE, ALL):
        assert call(uc, 0x15579ec, AF_MODE, value, until=0x15579f0)[:2] == [AF_MODE, value]
    uc.mem_write(LIST + 0x20, bytes([0, 0, 0, 3, 0]))
    assert call(uc, 0x13ddfa0, 0x43)[0] == 5 and call(uc, 0x13ddfa0, 0x44)[0] == 4
    for start, key, to in ((2, 0x1d, 4), (4, 0x1e, 2)):
        uc.mem_write(LIST + 8, struct.pack('<I', start)); uc.mem_write(LIST + 0x18, struct.pack('<I', 5))
        call(uc, 0x13de200, key)
        assert struct.unpack('<I', uc.mem_read(LIST + 8, 4))[0] == to

@pytest.mark.parametrize('mode, choice, shown', [(5, 0, 0), (5, 1, 9), (6, 1, 2), (7, 1, 3), (1, 1, 0), (1, 0, 0)])
def test_the_list_starts_on_the_choice(mode, choice, shown):
    """mode: the firmware's own AF mode (0x119f2bc); 5 and 1 are Wide/Tracking in AF-C and AF-S."""
    uc = machine(); uc.mem_write(CHOICE, bytes([stored(choice)])); remote(uc, mode)
    old = machine(False); remote(old, mode)
    now, stock = (call(m, 0x15568d8, 1, 0x1b, 0x21, AF_MODE)[0] for m in (uc, old))
    assert now == shown and stock == (0 if shown == OWN else shown)

def test_the_text_and_no_change_to_other_texts():
    uc, old = machine(), machine(False)
    for m in (uc, old):                                 # a small message table: a row (lines, entry) and entries (text, scale, colour)
        m.mem_write(0x2a1cd74, struct.pack('<I', 0x2d00000))
        for i in range(0xc8e):
            m.mem_write(0x2d00000 + 8 * i, struct.pack('<HBBI', 1, 1 + i % 3, 0, 0x2d10000 + 12 * i))
            m.mem_write(0x2d10000 + 12 * i, struct.pack('<IHHI', 0x2d40000 + i, i & 0xff, 100, i % 5))
    for i in (0, 1, 0x748, 0x74a, 0xbc6, 0xc60, 0xc62, 0xc8d, 0xc8e, 0xc93, 0xc94, 0xfe000000):
        assert call(uc, 0x2759098, i, 0)[0] == call(old, 0x2759098, i, 0)[0], hex(i)
    text = call(uc, 0x2759098, 0xc61, 0)[0]
    assert bytes(uc.mem_read(text, 24)).decode('utf-16le') == '\uf2dcULTRATRACK\0'

@pytest.mark.parametrize('on_screen, title', [(Q_MENU, True), (MENU_LIST, False), (BUTTON_LIST, False)])
def test_the_title_of_the_q_menu_names_ultratrack(on_screen, title):
    for choice, way, own in ((1, (), True), (0, (), False), (0, (OWN,), True), (1, (WIDE,), False), (1, (OWN, ZONE), False)):
        m = List(choice, on_screen=on_screen)
        m.uc.mem_write(0x2a1cd74, struct.pack('<I', 0x2d00000))
        m.uc.mem_write(0x2d00000 + 8 * 0x3b4, struct.pack('<II', 1, 0x2d10000)); m.uc.mem_write(0x2d10000, struct.pack('<I', 0x2d40000))
        remote(m.uc, C if not way or way[-1] != ZONE else 7); m.move(*way)
        assert call(m.uc, 0x2759098, 0x3b4, 0)[0] == (SYM['text'] if own and title else 0x2d40000)
        assert m.uc.reg_read(UC_ARM_REG_SP) == STACK

@pytest.mark.parametrize('on_screen, start', [(MENU_LIST, 0), (BUTTON_LIST, 2), (Q_MENU, 0)])
def test_the_picture_is_only_in_front_of_the_name_where_there_is_no_other(on_screen, start):
    uc = machine(); uc.mem_write(LIST, struct.pack('<I', on_screen))
    assert call(uc, 0x2759098, menu.OWN_TEXT, 0)[0] == SYM['text'] + start

@pytest.mark.parametrize('node', menu.LISTS)
def test_the_lists_keep_the_original_entries(node):
    d, uc = menu.segments(), machine()
    word = lambda a: struct.unpack('<I', uc.mem_read(a, 4))[0]
    assert bytes(uc.mem_read(node, 16)) == menu.original(d, node, 16)
    values = [struct.unpack('<II', uc.mem_read(word(node + 0x10) + 8 * i, 8)) for i in range(6)]
    stock, at = menu.LISTS[node][1], word(node + 0x14)
    rows = [bytes(uc.mem_read(at + 48 * i, 48)) for i in range(5)]
    assert at == stock and values.pop(3) == (OWN, 0)
    assert b''.join(struct.pack('<II', *v) for v in values) == menu.original(d, menu.LISTS[node][0], 40)
    own = struct.unpack('<12I', rows.pop(3))
    assert b''.join(rows) == menu.original(d, stock, 192)
    wide = struct.unpack('<12I', rows[2])
    assert [(a, b) for a, b in zip(wide, own) if a != b] == {0xeb1844: []}.get(node, [({0xee5a10: 0x35}.get(node, 0x74a), 0xc61)])
    assert uc.mem_read(at + 240, 4) == menu.original(d, stock + 240, 4)

def test_every_list_of_the_af_mode_is_changed():
    """No other node of this setting: +2 the setting, then pointers to values and rows."""
    d = menu.segments()[0xb51000]
    word = lambda a: struct.unpack_from('<I', d, a - 0xb51000)[0]
    found = {a for a in range(0xe80000, 0xfa0000, 4) if word(a) >> 16 == 0x232 and 0xe80000 <= word(a + 0x10) < 0xfa0000 and 0xe80000 <= word(a + 0x14) < 0xfa0000}
    assert found == set(menu.LISTS)

def test_the_stored_byte_is_zero_by_default_and_apart_from_arm():
    d = menu.segments()
    assert menu.original(d, menu.DEFAULTS + menu.CHOICE - menu.STORED, 1) == b'\0'
    built = os.path.join(menu.ROOT, 'work', 'arm', 'movement.bin')
    if os.path.exists(built):
        assert 0x13d4100 + os.path.getsize(built) <= SYM['CODE']
