"""The hook of ultratrack/square/ alone: where it puts the box, and when it leaves it (work/square/square.bin from ultratrack/square/build.sh)."""
import os, struct, sys
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, arm_const as A

BIN = os.environ.get('SQUARE_BIN') or os.path.join(os.path.dirname(__file__), '..', '..', 'work', 'square', 'square.bin')
pytestmark = pytest.mark.skipif(not os.path.exists(BIN), reason='ultratrack/square/build.sh was not run')
GO_ON, SETTINGS, BOXES, AREA, FP, UI = 0x24f8df8, 0x10cd5e0, 0x10c62b4, 0x1c75c74, 0x30000800, 0x3000000
ASKED, PLACE, ONE_BOX, SHAPE = 0xce323c, 0x24f6770, 0x17fef8, 0x1c75c0c

NEWEST = 0x10c2fe0
SCREEN, FULL, FULL_SQUARE, NORMAL = (360, 240, 50.4, 50), (512, 384, 71.68, 72), (512, 384, 80.64, 81), (512, 384, 60.48, 60)       # views: middle, pixels between
                                                                                                                                      # focus points, a point's box
SYMBOLS = {n: int(a, 16) for a, _, n in (x.split() for x in open(BIN[:-4] + '.sym'))} if os.path.exists(BIN[:-4] + '.sym') else {}
FRAME = SYMBOLS.get('hook_frame')                                                                    # only in the build with the long file: the frame of AF-S
in_af_s = pytest.mark.skipif(not FRAME, reason='SQUARE_BIN=work/all-locked-long/square.bin')
CODE = 0x23b40 if FRAME else 0x23d80        # ultratrack/square/square.ld; the size for the square is at CODE
HOOK = CODE + 4

def point(uc, view, frame=False):
    """What the firmware's own function answers, for the views above: the box of a focus point. In AF-S its rows are half as far apart."""
    fp, sp = uc.reg_read(A.UC_ARM_REG_R11), uc.reg_read(A.UC_ARM_REG_SP)
    kind, one, two, column = (uc.reg_read(A.UC_ARM_REG_R0 + i) for i in range(4))
    row, *out = struct.unpack('<i4I', uc.mem_read(sp, 20))
    assert (one, two, out) == (0x51, 0x52, [fp - 0x30, fp - 0x34, fp - 0x38, fp - 0x3c]) and sp % 8 == 0 and (kind in (2, 3) if frame else kind == 20)
    x, y, pitch, size = view
    if frame:
        row /= 2
    uc.mem_write(fp - 0x3c, struct.pack('<4i', size, size, int(y - row * pitch - size / 2 + .5), int(x + column * pitch - size / 2 + .5)))
    for r in range(4):
        uc.reg_write(A.UC_ARM_REG_R0 + r, 0xdead)
    uc.reg_write(A.UC_ARM_REG_R12, 0xdead)

def box(area, kind=20, mode=5, count=1, one=1, side=0, shape=2, place=(0, 0), unsure=0, colour=(0, 195, 0), view=SCREEN, newest=0, other=5, frame=None):
    """The rectangle (x, y, w, h) after the hook; before it is 344, 224, 33, 33. frame: the hook of AF-S instead, and what single_tick() answers: 0 the firmware's frame, 1 our square, else the colour of the frame."""
    go_on = GO_ON if frame is None else 0x24f8f98
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for a, n in ((0x23000, 0x1000), (ASKED & ~0xfff, 0x1000), (0x17f000, 0x1000), (0x10c0000, 0x10000), (0x1c75000, 0x1000), (0x24f6000, 0x3000),
                 (UI, 0x20000), (0x30000000, 0x1000)):
        uc.mem_map(a, n)
    with open(BIN, 'rb') as f:
        code = f.read()
    assert CODE + len(code) <= 0x24000 and code[:4] == bytes(4)
    uc.mem_write(CODE, code)
    uc.mem_write(CODE, struct.pack('<I', side // 2 | place[0] << 10 | place[1] << 21 | unsure << 8))
    uc.mem_write(ASKED, struct.pack('<2I', 0xe2800001, 0xe12fff1e))             # add r0, r0, #1; bx lr
    uc.mem_write(PLACE, struct.pack('<I', 0xe12fff1e)); uc.hook_add(UC_HOOK_CODE, lambda uc, *_: point(uc, view, frame is not None), begin=PLACE, end=PLACE)
    if frame is not None:                                           # Thumb code: movs r0, #frame; bx lr, and all it may change is changed
        tick = struct.unpack('<I', next(code[i:i + 4] for i in range(0, len(code), 4) if int.from_bytes(code[i:i + 4], 'little') == SYMBOLS['single_tick'] | 1))[0] & ~1
        uc.mem_map(tick & ~0xfff, 0x1000); uc.mem_write(tick, struct.pack('<6HI', 0x21de, 0x22de, 0x23de, 0x468c, 0x4800, 0x4770, frame))
    uc.mem_write(FP - 0xc8, struct.pack('<2I', 0x51, 0x52))
    uc.mem_write(ONE_BOX, bytes([one])); uc.mem_write(SHAPE, bytes([shape]))
    uc.mem_write(NEWEST, struct.pack('<I', newest))
    for k, m in ((newest, mode), (1 - newest, other)):              # the firmware keeps two copies of its settings, which take turns
        uc.mem_write(SETTINGS + k * 0x1fa0 + 0xa5, bytes([m]))
    uc.mem_write(BOXES, struct.pack('<I', UI)); uc.mem_write(UI + 0x38e, bytes([count]))
    uc.mem_write(AREA, struct.pack('<4i', *(area or (0, 0, 0, 0)))); uc.mem_write(FP - 0xc0, bytes([kind])); uc.mem_write(FP - 0x3c, struct.pack('<4i', 33, 33, 224, 344))
    uc.mem_write(FP - 0xb5, bytes((7, 0, 195, 0, 9)))
    uc.reg_write(A.UC_ARM_REG_R11, FP)
    kept = [A.UC_ARM_REG_R4, A.UC_ARM_REG_R10, A.UC_ARM_REG_SP]          # r5 to r9 are loaded anew behind the hook
    for i, r in enumerate(kept):
        uc.reg_write(r, 0x30000100 + 8 * i)
    uc.emu_start(HOOK if frame is None else FRAME, go_on, count=600)
    assert uc.reg_read(A.UC_ARM_REG_PC) == go_on and uc.reg_read(A.UC_ARM_REG_R0) == 0x5929              # what the replaced call answers
    assert [uc.reg_read(r) for r in kept] == [0x30000100 + 8 * i for i in range(3)]
    assert uc.mem_read(FP - 0xb5, 5) == bytes((7, *colour, 9))
    h, w, y, x = struct.unpack('<4i', uc.mem_read(FP - 0x3c, 16))
    return x, y, w, h

def test_the_box_is_around_the_followers_place():
    assert box((304, 224, 336, 256)) == (344, 224, 33, 33)
    assert box((104, 264, 136, 296)) == (119, 269, 33, 33)      # middle 120, 280 of 640x480: 135, 285 on the screen

@pytest.mark.parametrize('side, drawn', [(24, 27), (30, 33), (32, 36), (60, 67), (120, 135)])
@pytest.mark.parametrize('shape', [0, 1, 2, 3])
def test_its_size_is_the_one_given_and_its_middle_stays(side, drawn, shape):
    assert box((304, 224, 336, 256), side=side, shape=shape) == (360 - drawn // 2, 240 - drawn // 2, drawn, drawn)
    if shape != 1:                              # else it is cut off above and below
        assert box((304, 224, 336, 256), side=360, shape=shape) == (360 - 202, 240 - 202, 405, 405)       # the largest
    assert box((204, 264, 236, 296), side=side, shape=shape) == (247 - drawn // 2, 285 - drawn // 2, drawn, drawn)

def edges(*a, **k):
    x, y, w, h = box(*a, **k)
    return x, y, x + w, y + h

def test_in_the_viewfinder_it_lies_where_the_firmwares_own_boxes_do():
    for view in FULL, NORMAL:
        k = view[2] / 50.4
        for x, y in (320, 240), (100, 280), (600, 100), (320, 420):
            left, top, w, h = box((x - 16, y - 16, x + 16, y + 16), side=60, view=view)
            assert w == h and abs(w - 67.5 * k) <= 1
            assert abs(left + w / 2 - 512 - (x - 320) * 9 / 8 * k) <= 1.5 and abs(top + h / 2 - 384 - (y - 240) * 9 / 8 * k) <= 1.5

@pytest.mark.parametrize('shape, view, left, top, right, bottom', [(2, FULL, 0, 43, 1023, 724), (1, FULL, 0, 96, 1023, 671), (3, FULL_SQUARE, 128, 0, 895, 767), (2, NORMAL, 80, 96, 943, 671)])
def test_the_edges_in_the_viewfinder(shape, view, left, top, right, bottom):
    first, last = (edges((-16, -16, 17, 17), side=120, shape=shape, view=view, place=p) for p in ((1, 1), (1279, 959)))
    assert max(map(abs, (first[0] - left, first[1] - top, last[2] - right, last[3] - bottom))) <= 2, (first, last)

MEMORY = os.path.join(os.path.dirname(__file__), '..', '..', 'work', 'emu-out', 'square', 'memory.bin')
@pytest.mark.skipif(not os.path.exists(MEMORY), reason='emulator/python.sh ultratrack/emulator/square.py memory was not run')
@pytest.mark.parametrize('ratio, shape, top, bottom', [(1, 2, 27, 453), (2, 1, 60, 420), (3, 3, 27, 453)])      # 3:2, 16:9, 1:1; edges of the picture
@pytest.mark.parametrize('viewfinder, view', [(0, 2), (0, 5), (1, 2), (1, 12), (1, 13), (1, 11), (1, 5)])       # as the ui numbers them: 12 full, 13 normal, 11 dual, 5 information
def test_against_the_firmwares_own_function(ratio, shape, top, bottom, viewfinder, view):
    """All focus points that lie in the picture: the square around the place of one lies on the firmware's own box."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    with open(MEMORY, 'rb') as f:
        at, sp = struct.unpack('<2I', f.read(8))
        memory = f.read()
    uc.mem_map(0, len(memory)); uc.mem_write(0, memory)
    uc.reg_write(A.UC_ARM_REG_C1_C0_2, 0xf << 20); uc.reg_write(A.UC_ARM_REG_FPEXC, 1 << 30)
    word = lambda a: struct.unpack('<I', uc.mem_read(a, 4))[0]
    state = word(0x119162c)
    def look_at(viewfinder, view):
        uc.mem_write(0x119e445, bytes([viewfinder])); uc.mem_write(state + 0x9f, bytes([view]))
    uc.mem_write(state + 0x66, bytes([ratio]))
    with open(BIN, 'rb') as f:
        uc.mem_write(CODE, f.read())
    uc.mem_write(ONE_BOX, b'\1'); uc.mem_write(SHAPE, bytes([shape])); uc.mem_write(word(BOXES) + 0x38e, b'\1')
    rect = lambda: struct.unpack('<4i', uc.mem_read(at - 0x3c, 16))[::-1]
    def run(start, end):
        uc.reg_write(A.UC_ARM_REG_R11, at); uc.reg_write(A.UC_ARM_REG_SP, sp)
        uc.emu_start(start, end, count=200000)
        assert uc.reg_read(A.UC_ARM_REG_PC) == end
    def own(column, row):
        uc.mem_write(sp, struct.pack('<i4I', row, at - 0x30, at - 0x34, at - 0x38, at - 0x3c))
        for r, v in enumerate((20, word(at - 0xc8), word(at - 0xc4), column & 0xffffffff)):
            uc.reg_write(A.UC_ARM_REG_R0 + r, v)
        uc.reg_write(A.UC_ARM_REG_LR, 0x24f8dc0)
        run(PLACE, 0x24f8dc0)
        x, y, w, h = rect()
        return x + w / 2, y + h / 2
    points, seen = [(column, row) for column in range(-6, 7) for row in range(-3, 4)], 0
    look_at(0, 2)                           # the rear screen shows 9/8 of the working picture
    places = [(320 + (x - 360) * 8 / 9, 240 + (y - 240) * 8 / 9) for x, y in (own(*p) for p in points)]
    look_at(viewfinder, view)
    for p, place in zip(points, places):
        x, y = own(*p)
        uc.mem_write(CODE, struct.pack('<I', 24 | round(2 * place[0]) << 10 | round(2 * place[1]) << 21))
        run(HOOK, GO_ON)
        left, up, wide, high = rect()
        if wide == high and top + 14 < place[1] < bottom - 14:
            seen += 1
            assert abs(left + wide / 2 - x) <= 3 and abs(up + high / 2 - y) <= 3, p
    assert seen >= 65

def test_at_the_edge_what_is_outside_the_picture_is_cut_off():
    assert edges((0, 27, 32, 59), side=120) == (0, 0, 86, 86)                               # middle 18, 18
    assert edges((608, 421, 640, 453), side=120) == (635, 395, 719, 479)
    assert edges((612, 394, 644, 426), side=120) == (640, 364, 719, 479)                    # an area that is partly outside
    assert edges((0, 60, 32, 92), side=120, shape=1) == (0, 38, 86, 123)                    # 16:9 has a black band above and below
    assert edges((608, 388, 640, 420), side=120, shape=1) == (635, 358, 719, 441)
    assert edges((110, 224, 130, 256), side=120, shape=3) == (120, 173, 203, 308)           # 1:1 at the sides

@pytest.mark.parametrize('area', [(304, 224, 336, 256), (0, 0, 0, 0), (1000, 200, 1236, 1700)])
def test_ultratrack_gives_the_place_too(area):
    """Twice the middle, in the same word as the side, whatever the follower's area is."""
    assert box(area, side=60, place=(240, 560)) == (135 - 33, 285 - 33, 67, 67)
    assert box(area, side=30, place=(1, 0)) == box((0, 0, 1, 0), side=30)
    assert box(area, kind=0, side=60, place=(240, 560), unsure=1) == (344, 224, 33, 33)

def test_white_while_it_is_not_sure():
    assert box((104, 264, 136, 296), side=30, place=(240, 560), unsure=1, colour=(255, 255, 255)) == (119, 269, 33, 33)
    assert box((104, 264, 136, 296), side=30, unsure=1, colour=(255, 255, 255)) == (119, 269, 33, 33)

@pytest.mark.parametrize('other', [dict(kind=0), dict(mode=1), dict(count=5), dict(one=0), dict(area=(0, 0, 0, 0)), dict(area=(1000, 200, 1236, 1700)),
                                   dict(area=(303, 223, 1934, 1446)), dict(area=(300, 400, 340, 600))])
def test_other_boxes_stay_where_they_are(other):
    assert box(**{'area': (104, 264, 136, 296), 'side': 60, **other}) == (344, 224, 33, 33)

def trail(box, subject):
    pytest.importorskip('numpy')
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'emulator'))
    import square
    return square.trail(box, subject, ms=10)

def test_a_box_that_trails_by_two_frames():
    path = [0, 0, 0, 10, 20, 30, 40, 50, 50, 50]
    box = [0, 0] + path[:-2]
    got = trail(box, path)
    assert [round(d) for d, _ in got] == [b - p for b, p in zip(box, path)]
    assert [ago and round(ago) for _, ago in got][5:9] == [20, 20, 20, 20]

def test_no_box_and_a_box_off_the_path():
    assert trail([None, 500], [0, 10]) == [(None, None), (490, None)]

@pytest.mark.parametrize('y', [0, 107, 240, 480])
def test_a_square_picture_never_puts_the_box_above_or_below_the_viewfinder(y):
    left, top, right, bottom = edges((304, 224, 336, 256), side=192, shape=3, place=(640, 2 * y or 1), view=FULL_SQUARE)
    assert 0 <= top < bottom <= 768

def test_a_view_without_a_size_leaves_the_firmwares_box():
    x, y, w, h = box((104, 264, 136, 296), side=60, view=(512, 384, 0, 72))
    assert (x, y, w, h) == (476, 348, 72, 72)

@pytest.mark.parametrize('newest', [0, 1])
def test_the_copy_of_the_settings_that_counts_is_asked(newest):
    """After power-on the first copy is empty until a setting changes: a camera then drew the firmware's box on the focus point, hopping and in one size, until one opened a menu."""
    drawn = 360 - 67 // 2, 240 - 67 // 2, 67, 67
    assert box((304, 224, 336, 256), side=60, newest=newest, other=0) == drawn
    assert box((304, 224, 336, 256), side=60, newest=newest, mode=0) == (344, 224, 33, 33)

@in_af_s
@pytest.mark.parametrize('kind', [2, 3])
def test_the_frame_of_af_s_is_our_square(kind):
    for area in (304, 224, 336, 256), (104, 264, 136, 296), (500, 60, 532, 92):
        x, y = (area[k] + area[k + 2] for k in (0, 1))                 # twice the middle
        for side in 32, 60, 120:
            assert box(None, kind, 2, 0, 0, side, place=(x, y), frame=1) == box(area, side=side)
    assert box(None, kind, 2, 0, 0, 32, place=(640, 480), frame=1, unsure=1, colour=(255, 255, 255))

@in_af_s
def test_the_frame_of_af_s_stays_fujis():
    assert box(None, 2, 2, 0, 0, 32, place=(120, 280), frame=0) == (344, 224, 33, 33)          # not following
    assert box(None, 2, 2, 0, 0, 0, frame=1) == (344, 224, 33, 33)                              # no place yet
    for kind in 0, 1, 4, 5, 19, 21:
        assert box(None, kind, 2, 0, 0, 32, place=(120, 280), frame=1) == (344, 224, 33, 33)
    for kind in 2, 3:                                                                           # the hook of AF-C goes on at its own place
        assert box((104, 264, 136, 296), kind) == (344, 224, 33, 33)

GREEN, WHITE, ORANGE = (0, 195, 0), (255, 255, 255), (255, 150, 0)      # red, green, blue
@pytest.mark.parametrize('bits, colour', [(0, GREEN), (1, WHITE), (2, ORANGE), (3, WHITE)])     # bit 8: not seen, which wins; bit 9: not in focus
def test_the_colour_of_the_box(bits, colour):
    if not FRAME:
        pytest.skip('only the build with the long file has orange')
    box((304, 224, 336, 256), unsure=bits, colour=colour)
    box((304, 224, 336, 256), kind=3, frame=1, side=40, place=(640, 480), unsure=bits, colour=colour)

@in_af_s
def test_our_square_is_red_where_our_search_found_nothing():
    """Bit 31, only of single_tick(): the place is as without it."""
    for place in (640, 480), (900, 300), (300, 748): assert box(None, 3, frame=1, side=40, place=place, unsure=1 << 23 | 2, colour=(230, 0, 0)) == box(None, 3, frame=1, side=40, place=place)

@in_af_s
@pytest.mark.parametrize('value, colour', [(0x0096ff, ORANGE), (0x0000e6, (230, 0, 0)), (0x00c300, GREEN)])
def test_the_firmware_s_frame_in_our_colours(value, colour):
    """AF-S searching or gave up, with no square of ours: the frame stays where and as large as the firmware has it."""
    assert box((304, 224, 336, 256), kind=3, frame=value, side=40, place=(640, 480), colour=colour) == (344, 224, 33, 33)
