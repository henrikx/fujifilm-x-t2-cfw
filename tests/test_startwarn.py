"""The warning at start (mods/startwarn/, docs/start-warning.md): the logic on the PC; the built layer in Unicorn with the camera's rights, the firmware's drawing only counted; the row in the menu and the changes
of the firmware. The whole camera: emulator/startwarn.py. Needs LONG_FILE=1 MODS="iso highlight zebra log startwarn" all/build.sh; ALL_BUILT names another build of these mods."""
import importlib.util, json, os, random, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-log-warn-long')
sys.path[:0] = [os.path.join(ROOT, 'mods'), os.path.dirname(__file__)]
import hooks
MOD = os.path.join(ROOT, 'mods', 'startwarn')
FACTS, LOG = (hooks.load(os.path.join(ROOT, 'mods', n, 'xt2-441.json')) for n in ('startwarn', 'log'))
V = {n: hooks.number(d['is']) for n, d in FACTS['values'].items()} | {n: hooks.number(d['at']) for n, d in FACTS['functions'].items()}

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror startwarn.c test.c -o /tmp/t && /tmp/t'
    run = ['bash', '-c', f'cd {MOD} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{MOD}:/src:ro', '-w', '/src', 'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True)
    assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'startwarn.h', 'startwarn.c':
        text = open(os.path.join(MOD, name)).read()
        assert '0x' not in text and 'fuji' not in text.lower() and 'x-t' not in text.lower()

def test_instead_of_another_mod():
    both = {'startwarn': FACTS, 'log': LOG}
    assert len(hooks.instead(both)) == 14 and hooks.instead({'log': LOG}) == set()
    with pytest.raises(ValueError, match='needs log'):
        hooks.instead({'startwarn': FACTS})
    with pytest.raises(ValueError, match='does not change'):
        hooks.instead({'startwarn': FACTS | {'instead': {'of': 'log', 'at': ['0x1234']}}, 'log': LOG})

unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A7
if not os.path.exists(os.path.join(BUILT, 'mod-startwarn.bin')):
    pytest.skip('run LONG_FILE=1 MODS="iso highlight zebra log startwarn" all/build.sh first', allow_module_level=True)

def files_of(folder):
    """all/files.py for one build, by itself: other tests in the same run use it for another one."""
    with pytest.MonkeyPatch.context() as m:
        m.setenv('ALL_BUILT', folder); m.setenv('LONG_FILE', '1'); m.syspath_prepend(os.path.join(ROOT, 'all'))
        before = sys.modules.pop('make', None)
        spec = importlib.util.spec_from_file_location('files_for_startwarn', os.path.join(ROOT, 'all', 'files.py'))
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        sys.modules.pop('make', None)
        if before:
            sys.modules['make'] = before
    return module
FILES = files_of(BUILT)
SYM = FILES.symbols('mod-startwarn')
SEGMENTS = {0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
STACK, END, RETURN = 0x2e00000, 0x2f00000, 0xe12fff1e
SHOWN, RECORDING, LENS = 0x10c72dc, 0x1191640, 0x2d00000
ON = {'LOADED': 0xf7aa001e, 'MODE': 1, 'MODE_NEXT': 3, 'SCREEN': 0x26, 'RECORD_MODE': 0x21, 'FOCUS_MODE': 1, 'LENS_WORKS': 1, 'LENS_KNOWN': 1}      # all else 0: all on auto
SIZE = {'LOADED': 'I', 'SCREEN': 'H', 'COMPENSATION': 'b', 'ZOOM_STEP': 'h', 'SHOWN': 'I', 'RECORDING': 'I'}

class Camera:
    def __init__(s, **given):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
        uc.mem_map(0x20000, 0x2fe0000)                                  # nothing below: a pointer that is 0 stops the test
        for at, name in SEGMENTS.items():
            uc.mem_write(at, open(os.path.join(ROOT, 'work', name), 'rb').read())
        uc.mem_write(SYM['CODE'], FILES.read('mod-startwarn.bin'))
        s.ms, s.dials, s.texts, s.asked, s.turned, s.calls = 5000, 0x21, [], 0, [], []
        def give(at, does):
            s.uc.mem_write(at, struct.pack('<I', RETURN))
            uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, a, n, d: (s.calls.append(at), uc.reg_write(UC_ARM_REG_R0, (does() or 0) & 0xffffffff), [uc.reg_write(r, 0xdeadbeef) for r in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]), begin=at, end=at)
        reg = uc.reg_read
        def element():
            d = bytes(uc.mem_read(reg(UC_ARM_REG_R0), 84)); assert d[:8] == bytes(8) and d[12:16] == b'\x0d\0\0\0'
            s.texts.append((s.text(struct.unpack_from('<I', d, 8)[0]), *struct.unpack_from('<hh', d, 16), d[0x3f:0x3c:-1].hex()))
        def width():
            assert reg(UC_ARM_REG_R0) == 0 and reg(UC_ARM_REG_R2) == 0
            uc.mem_write(struct.unpack('<I', uc.mem_read(reg(UC_ARM_REG_SP) + 4, 4))[0], struct.pack('<H', len(s.text(reg(UC_ARM_REG_R1))) * reg(UC_ARM_REG_R3) // 2))
        def ask():
            assert (reg(UC_ARM_REG_R0), reg(UC_ARM_REG_R1)) == (0x8033, 0); s.asked += 1
        for name, does in ('CLOCK_MS', lambda: s.ms & 0xffffffff), ('ELEMENT', element), ('TEXT_WIDTH', width), ('DRAW_AGAIN', ask), ('DIALS_MODE', lambda: s.dials), ('UPRIGHT', lambda: s.turned.append(reg(UC_ARM_REG_R0))):
            give(V[name], does)
        give(hooks.number(FACTS['hooks']['tick']['to']), lambda: reg(UC_ARM_REG_R0) + 1)
        s.set(SHOWN=SHOWN, RECORDING=RECORDING); uc.mem_write(0x1025344, struct.pack('<I', LENS - 0x1a0000)); s.lens(); s.set(**ON); s.set(**given)
    def text(s, at): return bytes(s.uc.mem_read(at, 16)).split(b'\0')[0].decode()
    def set(s, **to):
        for n, v in to.items():
            if n == 'shutter': s.uc.mem_write(SHOWN + V['SHOWN_SHUTTER'], struct.pack('<i', v))
            elif n == 'aperture': s.uc.mem_write(SHOWN + V['SHOWN_APERTURE'], struct.pack('<H', v))
            elif n == 'bulb': s.uc.mem_write(RECORDING + V['BULB'], struct.pack('<i', v))
            else: s.uc.mem_write(V[n], struct.pack('<' + SIZE.get(n, 'B'), v))
    def lens(s, *lengths): s.uc.mem_write(LENS + 0xf80, bytes([len(lengths)])); s.uc.mem_write(LENS + 0x2134, struct.pack(f'<{len(lengths)}H', *lengths) or b'\xff\xff')
    def run(s, at, r0=0):
        for r, v in (UC_ARM_REG_R0, r0), (UC_ARM_REG_R4, 0x44444444), (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, END): s.uc.reg_write(r, v)
        s.count = 0; h = s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: setattr(s, 'count', s.count + 1))
        s.uc.emu_start(at, END, count=100_000); s.uc.hook_del(h)
        assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_SP) == STACK and s.uc.reg_read(UC_ARM_REG_R4) == 0x44444444
        return s.uc.reg_read(UC_ARM_REG_R0)
    def goes(s, *modes):
        """The camera goes from the first state to the next ones."""
        for a, b in zip(modes, modes[1:]):
            s.set(MODE=a, MODE_NEXT=b); assert s.run(SYM['on_mode']) == 0; s.set(MODE=b)
        return s
    def draw(s):
        """'ISO 400y|...' of one drawing."""
        s.texts = []; assert s.run(SYM['on_drawn']) == 0; out = []
        for text, x, y, colour in s.texts:
            if colour == 'ffffff': out.append(text)
            else: out[-1] += ' ' + text + {'ffdc00': 'y', 'ff3020': 'r'}[colour]
        return '|'.join(out)
    def tick(s): n = s.asked; assert s.run(SYM['on_tick'], 41) == 42; return s.asked - n

def started(**given): return Camera(**given).goes(1, 3)

def test_all_on_auto():
    c = started(); assert c.draw() == '' and not c.turned
    assert c.goes(3, 4, 3).draw() == ''

EACH = [(dict(SENSITIVITY=0xe), 'ISO 400y'), (dict(SENSITIVITY=0x16), 'ISO 2500y'), (dict(SENSITIVITY=0x17), 'ISO 3200r'), (dict(SENSITIVITY=7), 'ISO 64y'), (dict(SENSITIVITY=0x20), 'ISO 125y'), (dict(SENSITIVITY=0x1f), 'ISO 51200r'),
        (dict(SENSITIVITY=0x21), ''), (dict(SENSITIVITY=6), ''), (dict(DRIVE_MODE=1, SPEED=2), 'DRIVE CLy'), (dict(DRIVE_MODE=1, SPEED=5), 'DRIVE CHy'), (dict(DRIVE_MODE=4), 'DRIVE AE BKTy'), (dict(DRIVE_MODE=5), 'DRIVE FILM BKTy'),
        (dict(DRIVE_MODE=6), 'DRIVE DR BKTy'), (dict(DRIVE_MODE=7), ''), (dict(DRIVE_MODE=8), 'DRIVE ISO BKTy'), (dict(DRIVE_MODE=9), 'DRIVE WB BKTy'), (dict(DRIVE_MODE=10), 'DRIVE FOCUS BKTy'), (dict(DRIVE_MODE=11), ''), (dict(DRIVE_MODE=3), ''),
        (dict(RECORD_MODE=0x22, shutter=6000), 'SS 1/60y'), (dict(RECORD_MODE=0x22, shutter=5000), 'SS 1/50r'), (dict(RECORD_MODE=0x22, shutter=-100), 'SS 1sr'), (dict(RECORD_MODE=0x22, shutter=25000, bulb=-1), 'SS BULBr'),
        (dict(RECORD_MODE=0x22, shutter=25000, NO_SHUTTER=1), ''), (dict(shutter=5000, aperture=560), ''), (dict(RECORD_MODE=0x23, aperture=560, shutter=5000), 'F 5.6y'), (dict(RECORD_MODE=0x23, aperture=560, NO_APERTURE=1), ''),
        (dict(RECORD_MODE=0x23, aperture=560, LENS_WORKS=0), ''), (dict(RECORD_MODE=0x24, aperture=560, shutter=25000, COMPENSATION=3), 'SS 1/250y|EV +1y|F 5.6y'),
        (dict(RECORD_MODE=0x24, aperture=560, shutter=25000, COMPENSATION=3, SENSITIVITY=9), 'ISO 100y|SS 1/250y|F 5.6y'), (dict(COMPENSATION=-4), 'EV -1.3y'), (dict(COMPENSATION=-5), 'EV -1.7r'), (dict(COMPENSATION=16), ''),
        (dict(FOCUS_MODE=0), 'FOCUS Mr'), (dict(OIS_THERE=1), 'OIS OFFr'), (dict(OIS_THERE=1, OIS_MODE=1), ''), (dict(OIS_THERE=1, LENS_WORKS=0), ''), (dict(BALANCE=1), 'WB FINEy'), (dict(BALANCE=0xb, TEMPERATURE=0), 'WB 2500Ky'),
        (dict(BALANCE=0xb, TEMPERATURE=6), 'WB 2950Ky'), (dict(BALANCE=0xb, TEMPERATURE=30), 'WB 10000Ky'), (dict(BALANCE=0xb, TEMPERATURE=31), 'WB KELVINy'), (dict(BALANCE=12), ''),
        (dict(RECORD_MODE=0x2c, SENSITIVITY=0xe, FOCUS_MODE=0, COMPENSATION=9), 'MOVIE'), (dict(RECORD_MODE=0x1d), 'DRIVE PANORAMAy'), (dict(RECORD_MODE=0x1f), 'DRIVE MULTIy'), (dict(RECORD_MODE=0x20), 'DRIVE ADVy'), (dict(RECORD_MODE=0x50), '')]
@pytest.mark.parametrize('given, text', EACH)
def test_each(given, text):
    assert started(**given).draw() == text

def test_the_dials_where_the_mode_does_not_say_it():
    c = Camera(RECORD_MODE=0x1f, shutter=25000, aperture=800); c.dials = 0x24
    assert c.goes(1, 3).draw() == 'DRIVE MULTIy|SS 1/250y|F 8.0y'
    c = started(RECORD_MODE=0x22, shutter=25000); assert V['DIALS_MODE'] not in c.calls     # not asked otherwise

def test_all_temperatures():
    """In the order of the firmware's own function."""
    c = started(BALANCE=0xb); got = []
    for k in range(31): c.set(TEMPERATURE=k); got.append(int(c.draw()[3:-2]))
    assert got == sorted(got) and (got[0], got[24], got[30]) == (2500, 6300, 10000) and len(set(got)) == 31

def test_the_focal_length_now():
    c = started(RECORD_MODE=0x22, shutter=16000)
    assert c.draw() == 'SS 1/160y'
    c.lens(350); assert c.draw() == 'SS 1/160y'
    c.lens(2000); assert c.draw() == 'SS 1/160r'
    c.set(shutter=20000); assert c.draw() == 'SS 1/200y'
    c.set(shutter=16000, LENS_KNOWN=0); assert c.draw() == 'SS 1/160y'
    c.set(LENS_KNOWN=1); c.lens(550, 900, 2000); texts = []
    for step in 0, 1, 2, 3, -1: c.set(ZOOM_STEP=step); texts.append(c.draw())
    assert texts == ['SS 1/160y', 'SS 1/160y', 'SS 1/160r', 'SS 1/160y', 'SS 1/160y']       # places the lens doesn't have: not known
    c.lens(); c.set(ZOOM_STEP=0); assert c.draw() == 'SS 1/160y'

@pytest.mark.parametrize('pointer', [0, 1, 0x1000, 0x10c72dd, 0x3000000, 0xfffffff0, 0x80000000])
def test_pointers_that_lead_nowhere(pointer):
    assert started(RECORD_MODE=0x24, SHOWN=pointer, RECORDING=pointer, SENSITIVITY=0xe).draw() == 'ISO 400y'

@pytest.mark.parametrize('modes, shown', [((1, 3), 1), ((1, 2, 3), 1), ((3, 0xd, 3), 1), ((0xe, 3), 1), ((1, 4, 3), 0), ((1, 5, 3), 0), ((1, 7, 3), 0), ((1, 3, 4, 3), 0), ((1, 3, 0xd), 0), ((1, 3, 3), 1), ((3, 6, 3), 0), ((0, 3), 0)])
def test_which_changes_are_a_start(modes, shown):
    assert bool(Camera(SENSITIVITY=0xe).goes(*modes).draw()) == bool(shown)

def test_asleep_in_the_middle():
    c = started(SENSITIVITY=0xe); assert c.draw(); c.ms += 500
    c.goes(3, 0xd); assert not c.draw() and not c.tick(); c.set(SENSITIVITY=0x17); c.ms += 100; c.goes(0xd, 3); assert c.draw() == 'ISO 3200r'; c.ms += 9999; assert c.draw(); c.ms += 1; assert not c.draw()

@pytest.mark.parametrize('ms', [5000, 0xffffffff - 1000, 0xfffffffe, 0x7ffffff0])
def test_ten_seconds_with_the_clock(ms):
    c = Camera(SENSITIVITY=0xe); c.ms = ms; c.goes(1, 3); assert c.draw(); gone = 0; start = c.ms; asked = 0
    for _ in range(280):
        c.ms += 73
        if c.tick(): asked += 1; gone = gone or (not c.draw() and c.ms - start)
    assert 10000 <= gone < 10080 and asked <= 41 and not c.draw()

@pytest.mark.parametrize('button', [dict(HALF=1), dict(AF_ON=2)])
def test_pressed(button):
    c = started(SENSITIVITY=0xe); assert c.draw(); c.ms += 100; c.tick(); c.ms += 73; assert not c.tick(); c.set(**button); c.ms += 73
    assert c.tick() == 1 and not c.draw(); c.set(HALF=0, AF_ON=0); assert not c.draw() and not c.tick()

@pytest.mark.parametrize('given', [dict(SWITCH=1), dict(SWITCH_KEPT=1), dict(LOADED=0), dict(SCREEN=0xf7), dict(SCREEN=0), dict(SCREEN=0x43), dict(SCREEN=0x90), dict(MENU_OPEN=1), dict(OUTPUT=3), dict(OUTPUT=4), dict(OUTPUT=255)])
def test_nothing_is_drawn(given):
    assert started(SENSITIVITY=0xe, **given).draw() == ''

FREE = {0: (720, 480), 1: (640, 480)}
@pytest.mark.parametrize('output', [0, 1, 2])
@pytest.mark.parametrize('screen, over', [(0x26, 0), (0x27, 0), (0x27, 1), (8, 0), (0x82, 0), (0x8a, 1)])
def test_places(output, screen, over):
    """All at once and as long as they get: inside, none on another, none on the focus frame in the middle."""
    upright = screen in (0x27, 8, 0x8a); wide, high = FREE[min(output, 1)]; size = 25 if output else 30
    if upright: wide, high = high, wide
    for given in dict(SENSITIVITY=0x1f, shutter=25000), dict(SENSITIVITY=0xe, shutter=800000):
        c = started(OUTPUT=output, SCREEN=screen, TURNED_OVER=over, DRIVE_MODE=10, RECORD_MODE=0x24, aperture=2200, FOCUS_MODE=0, OIS_THERE=1, BALANCE=8, **given)
        c.draw(); boxes = []
        assert c.turned == ([0x5a, 0] if upright else [])
        for (name, x, y, _), (value, x2, y2, _) in zip(c.texts[::2], c.texts[1::2]):
            end = x2 + (0 if upright else len(value) * size // 2); start = x - (len(name) * size // 2 if upright else 0)
            assert y == y2 and 40 <= start < end <= wide - 40 and 80 <= y and y + size <= high - (60 if output and not upright else 78), (name, start, end, y)
            boxes.append((start, y, end, y + size, name))
        boxes.append((wide // 2 - 38, high // 2 - 38, wide // 2 + 38, high // 2 + 38, 'frame')); assert len(boxes) == 8
        for i, a in enumerate(boxes):
            for b in boxes[:i]: assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (a, b)

def test_panorama():
    c = started(RECORD_MODE=0x1d, SENSITIVITY=0xe); c.draw()
    assert [(t[0], t[2]) for t in c.texts] == [('ISO', 58), ('400', 58), ('DRIVE', 124), ('PANORAMA', 124)]     # beside the box at y 100 to 116

def test_which_screens_are_upright():
    """As the firmware's own functions for them say: those that turn what they draw. Found in the table of the screens."""
    data = open(os.path.join(ROOT, 'work', 'seg_820000.bin'), 'rb').read(); base = 0x24b7000; words = struct.unpack(f'<{len(data) // 4}I', data[:len(data) // 4 * 4])
    draws = {n: words[(0x27865ac + 28 * (n - 1) + 4 - base) // 4] for n in range(1, 0x160)}; begin = sorted(set(draws.values()) - {0}); turns = set()
    for i, w in enumerate(words):
        if w == 0xe3a0005a and any(x >> 24 == 0xeb and (base + 4 * (i + k) + 8 + ((x & 0xffffff ^ 0x800000) - 0x800000) * 4) == V['UPRIGHT'] for k, x in enumerate(words[i:i + 7])):
            turns.add(max(b for b in begin if b <= base + 4 * i))
    live = [n for n in draws if n <= 0x42 or 0x47 <= n <= 0x66 or 0x79 <= n <= 0x8f]; c = started()
    c.set(SENSITIVITY=0xe)
    for n in live:
        c.set(SCREEN=n); c.turned.clear(); assert c.draw() and bool(c.turned) == (draws[n] in turns), hex(n)

def test_only_its_own_memory_is_written_and_no_flash():
    c, writes = Camera(), set(); rnd = random.Random(1)
    c.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda uc, kind, at, n, *_: writes.add(at))
    c.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, *_: c.calls.append('flash') if at in (0xce3da4, 0xce3f28, 0xce3d40, 0xce457c) else None, begin=0xce3d40, end=0xce457c)
    bytes_ = 'RECORD_MODE DRIVE_MODE SPEED FOCUS_MODE SENSITIVITY BALANCE TEMPERATURE OIS_MODE OIS_THERE LENS_WORKS LENS_KNOWN OUTPUT HALF AF_ON TURNED_OVER NO_SHUTTER NO_APERTURE'.split(); most = {}
    for _ in range(1500):                                               # any values in all it reads
        c.goes(rnd.choice([1, 2, 0xd, rnd.randrange(256)]), rnd.choice([3, 3, 3, rnd.randrange(256)])); now = {n: rnd.choice([0, 1, rnd.randrange(12), rnd.randrange(256)]) for n in bytes_}
        now |= dict(RECORD_MODE=rnd.choice([0x21, 0x22, 0x23, 0x24, 0x1f, now['RECORD_MODE']]), SCREEN=rnd.choice([0x26, 0x27, rnd.randrange(65536)]), shutter=rnd.choice([25000, -100, rnd.randrange(-2**31, 2**31)]), aperture=rnd.randrange(65536), COMPENSATION=rnd.randrange(-128, 128), ZOOM_STEP=rnd.randrange(-32768, 32768), bulb=rnd.choice([0, -1]))
        writes_before = set(writes); c.set(**now); c.lens(*(rnd.randrange(65536) for _ in range(rnd.randrange(8)))); c.ms = rnd.randrange(2**32); c.draw(); most['draw'] = max(most.get('draw', 0), c.count); c.ms += rnd.randrange(3000); c.tick(); most['tick'] = max(most.get('tick', 0), c.count); c.draw()
    print('instructions at most', most)
    assert {a for a in writes if not STACK - 0x800 <= a < STACK and not SYM['STATE'] <= a < SYM['STATE_END']} == set() and 'flash' not in c.calls
    assert min(a for a in writes if a >= STACK - 0x800) >= STACK - 700 and most['draw'] < 12000 and most['tick'] < 200
    c.goes(3, 4); c.draw(); assert c.count < 100                        # all the time later on

def test_what_was_not_read_for_certain_does_not_run():
    """The hooks give back what the original needs: its arguments, and 0 to go on with it."""
    c = started(); c.uc.mem_write(0x24c66bc, struct.pack('<I', RETURN)); c.uc.mem_write(0xc10f38, struct.pack('<I', RETURN)); assert SYM['entry_drawn'] and SYM['entry_mode']
    for name, at in ('drawn', 0x24c66bc), ('mode', 0xc10f38):
        d = FACTS['hooks'][name]; assert hooks.number(d['goes_on']) == at and all(hooks.movable(hooks.number(w)) for w in d['stock'])

# ---- the menu and the changes of the firmware

def changed():
    out = {}
    for part in FILES.changes(): out |= part
    return out

def test_the_changes():
    new = changed(); old = files_of(os.environ['WITHOUT']) if os.environ.get('WITHOUT') else None
    assert new[0xe9d5b4][1] == SYM['VALUES'] and new[0xe9d5b8] == (0xea53c4, SYM['ROWS']) and 0xea5904 not in new and new[0x1541910][1] == FILES.jump(0x1541910, SYM['on_ticked'], 0xeb)
    assert new[0x1650710][1] == FILES.jump(0x1650710, SYM['on_tick'], 0xeb) and new[0xc10f34][1] == SYM['entry_mode'] and new[0x24c66b8][1] == (FILES.symbols('mod-formatguard')['entry_drawn'] if os.path.exists(os.path.join(BUILT, 'mod-formatguard.sym')) else SYM['entry_drawn'])     # it stands in front of ours, and calls it
    assert len(FILES.table()) <= FILES.symbols('early')['TABLE_END'] - FILES.symbols('early')['TABLE']
    if old:
        before = {}
        for part in old.changes(): before |= part
        assert {a for a in before.keys() | new.keys() if before.get(a) != new.get(a)} == {0xe9d5b4, 0xe9d5b8, 0x1541910, 0x1650710, 0xc10f30, 0xc10f34, 0x24c66b4, 0x24c66b8, *range(0xea5904, 0xea5934, 4)}
        for name, (at, code) in old.parts().items():                    # and the other mods are the same, but for the one word of the follower that leads to the texts
            now = FILES.parts()[name]
            assert now[0] == at and [k for k in range(0, len(code), 4) if code[k:k + 4] != now[1][k:k + 4]] == ([] if name != 'follower' else [FILES.symbols('follower')['text_hook'] - at]), name

def test_the_rows_of_the_menu():
    """The firmware's own list in front, then the log's row and ours."""
    data = open(os.path.join(ROOT, 'work', 'seg_230000.bin'), 'rb').read(); w = lambda at, n: struct.unpack_from(f'<{n}I', data, at - 0xb51000)
    code = FILES.read('mod-startwarn.bin'); mine = lambda name, n: struct.unpack_from(f'<{n}I', code, SYM[name] - SYM['CODE']); log = FILES.symbols('mod-log')
    assert mine('VALUES', 56) == w(0xea7624, 56) and mine('VALUES', 62)[56:] == (0x40, log['LEAF'], 0x41, SYM['LEAF'], 0x7ffffffe, 0)
    assert mine('ROWS', 28 * 12) == w(0xea53c4, 28 * 12) and mine('ROWS', 31 * 12)[28 * 12:] == (0x8cb, 0, 0xc63, *[0] * 9, 0x8cb, 0, 0xc62, *[0] * 9, *[0xffffffff] * 12)
    ours, its = mine('LEAF', 6), struct.unpack_from('<6I', FILES.read('mod-log.bin'), log['LEAF'] - log['CODE'])
    assert ours[0] == 0x2fb << 16 | 0x35d and ours[1:] == its[1:]

def test_the_text_of_the_row():
    c = Camera(); L = FILES.symbols('mod-log')['hook_log']; seen = []
    c.uc.mem_write(L, struct.pack('<I', RETURN)); c.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, *_: seen.append((uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1))), begin=L, end=L)
    at = c.run(SYM['hook_warn'], 0xc62); assert bytes(c.uc.mem_read(at, 28)).decode('utf-16le') == 'START WARNING\0' and not seen
    for other in 0xc61, 0xc63, 0, 0xffffffff: assert c.run(SYM['hook_warn'], other) == other
    assert [r for r, _ in seen] == [0xc61, 0xc63, 0, 0xffffffff]
