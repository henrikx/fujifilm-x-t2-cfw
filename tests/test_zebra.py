"""The zebra stripes (mods/zebra/, docs/zebra.md): the logic on the PC; our code with a made-up picture and layer in Unicorn, with the camera's rights.
The whole camera: emulator/zebra.py. Needs MODS="iso highlight zebra" LONG_FILE=1 all/build.sh, or ALL_BUILT."""
import ctypes, os, random, re, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-long')
FOLDER = os.path.join(ROOT, 'mods', 'zebra')
sys.path.insert(0, os.path.join(ROOT, 'mods'))
import hooks
FACTS = hooks.load(os.path.join(FOLDER, 'xt2-441.json'))
V = {n: v['is'] if isinstance(v['is'], int) else int(v['is'], 16) for n, v in FACTS['values'].items()}
F = {n: int(v['at'], 16) for n, v in FACTS['functions'].items()}

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror zebra.c test.c -o /tmp/zebra-t && /tmp/zebra-t'
    run = ['bash', '-c', f'cd {FOLDER} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{FOLDER}:/src:ro', '-w', '/src',
                                                                              'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True)
    assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'zebra.h', 'zebra.c':
        with open(os.path.join(FOLDER, name)) as f:
            text = f.read()
        assert '0x' not in text and 'fuji' not in text.lower() and 'x-t' not in text.lower()

def test_no_register_is_known():
    assert all(v < 0x40000000 for v in V.values() if v not in (V['PAINTED_00'], V['PAINTED_20'])) and 'fff' not in open(os.path.join(FOLDER, 'ours.c')).read().lower()

def test_the_build_refuses_it_without_highlight():
    r = subprocess.run(['bash', os.path.join(ROOT, 'all', 'build.sh')], capture_output=True, text=True, env={**os.environ, 'LONG_FILE': '1', 'MODS': 'iso zebra', 'INTO': 'refused'})
    assert r.returncode == 1 and 'zebra needs highlight' in r.stderr and not os.path.exists(os.path.join(ROOT, 'work', 'refused'))

unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A7
if not os.path.exists(os.path.join(BUILT, 'mod-zebra.bin')):
    pytest.skip('run MODS="iso highlight zebra" LONG_FILE=1 all/build.sh first', allow_module_level=True)
SYM = {n: int(a, 16) for a, _, n in (l.split() for l in open(os.path.join(BUILT, 'mod-zebra.sym')))}
GIVEN = next(int(l.split()[0], 16) for l in open(os.path.join(BUILT, 'mod-highlight.sym')) if l.split()[2] == 'STATE')           # number, ms, 3 x 64 shares
BRIGHTER = GIVEN + 392                                                  # when live view was brighter last
STACK, STACK_2, END, SIZE, RETURN, STOCK = 0x3100000, 0x3110000, 0x3200000, 0x3000000, 0xe12fff1e, SYM['STATE'] - 16
INK, FAINT, LAYERS, RECEIVE, BLINK = 0x01020180, next(int(m, 16) for m in re.findall(r'\bFAINT = (0x\w+)', open(os.path.join(FOLDER, 'ours.c')).read()) or ['0x01020140']), (V['LAYER_1'], V['LAYER_2']), 0xcefb60, 0x187b3a0
REAR, FINDER, WIDE = (0, 720, 480, 0, 0, 720, 480, 0, 0, 720), (1, 1024, 768, 0, 43, 1024, 682, 0, 43, 1024), (0, 720, 480, 0, 37, 720, 405, 0, 0, 720)

@pytest.mark.parametrize('mod', ('zebra', 'highlight'))
def test_nothing_can_reach_the_flash(mod):
    """Everything that is erased and written goes through four functions (docs/port.md, "The write lock"). No jump of the mod's and no number in it leads there: it jumps within itself, to the firmware's functions
    that its facts name, and back into what it hooks."""
    if not os.path.exists(os.path.join(BUILT, f'mod-{mod}.bin')): pytest.skip('not in this build')
    facts = hooks.load(os.path.join(ROOT, 'mods', mod, 'xt2-441.json')); code = open(os.path.join(BUILT, f'mod-{mod}.bin'), 'rb').read()
    start = next(int(l.split()[0], 16) for l in open(os.path.join(BUILT, f'mod-{mod}.sym')) if l.split()[2] == 'CODE')
    known = {int(f['at'], 16) for f in facts['functions'].values()} | {int(h[k], 16) for h in facts['hooks'].values() for k in ('at', 'to', 'goes_on') if k in h}
    flash = {0xce3da4, 0xce3f28, 0xce3d40, 0xce457c}; assert not known & flash
    assert not flash & set(struct.unpack(f'<{len(code) // 4}I', code[:len(code) // 4 * 4]))
    jumps = [int(m[1], 16) for m in re.finditer(r'\tbl?(?:eq|ne|cs|cc|mi|pl|hi|ls|ge|lt|gt|le)?\t([0-9a-f]+) ', open(os.path.join(BUILT, f'mod-{mod}.asm')).read())]
    assert len(jumps) > 50 and all(start <= to < start + len(code) or to in known for to in jumps), [hex(to) for to in jumps]

class Camera:
    """The layer with some texts, a picture, and the two tasks. between: called at each waiting of the looks, by its number."""
    def __init__(s, view=REAR):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
        uc.mem_map(0, 0x3c00000); uc.mem_map(V['PICTURES'] & ~0xffff, 0xb00000); uc.reg_write(UC_ARM_REG_CPSR, 0x13)
        uc.mem_write(SYM['CODE'], open(os.path.join(BUILT, 'mod-zebra.bin'), 'rb').read())
        if os.path.exists(os.path.join(BUILT, 'mod-log.bin')):              # it waits through mods/log/ then; that is off here, as before the settings are loaded
            uc.mem_write(next(int(l.split()[0], 16) for l in open(os.path.join(BUILT, 'mod-log.sym')) if l.split()[2] == 'CODE'), open(os.path.join(BUILT, 'mod-log.bin'), 'rb').read())
        s.ms, s.paint, s.most_stack, s.shown, s.random, s.counting, s.until = 5000, 1, 0, 1, random.Random(1), False, None
        for at in F['CLOCK_MS'], RECEIVE, BLINK: s.put(at, RETURN)
        def back(v): uc.reg_write(UC_ARM_REG_R0, v & 0xffffffff)
        uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: back(s.ms), begin=F['CLOCK_MS'], end=F['CLOCK_MS'])
        uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: back(s.paint), begin=BLINK, end=BLINK)
        def receive(*_):
            wait = uc.reg_read(UC_ARM_REG_R2); assert uc.reg_read(UC_ARM_REG_R0) == 0x86 and uc.reg_read(UC_ARM_REG_R1) == 0x1234
            s.waits.append(wait); assert 1 <= wait <= 250; end = s.until is not None and s.ms + wait >= s.until; s.ms = s.until if end else s.ms + wait; s.costs.append(s.count); s.count = 0; back(7 if end or len(s.waits) > s.looks_ else V['TIMED_OUT'])
        uc.hook_add(unicorn.UC_HOOK_CODE, receive, begin=RECEIVE, end=RECEIVE)
        def writes(uc, kind, at, n, value, _):
            if s.stack - 0xc00 <= at < s.stack: s.most_stack = max(s.most_stack, s.stack - at); return
            if SYM['STATE'] <= at < SYM['STATE_END']: return
            assert any(l <= at < l + 4 * s.wide * s.high for l in LAYERS) and n == 4 and at % 4 == 0 and value in (0, INK, FAINT), hex(at)
            assert s.word(at) in (0, INK, FAINT); s.touched.add(at)
        uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, writes); s.touched = set(); s.wide = s.high = 0
        for name, v in dict(ALERT_WISH=1, MENU_OPEN=0, FILM=0, INFORMATION=0, OTHER_VIEW=0, STATE_LIVE=4, MODE=0).items(): s.byte(name, v)
        s.number = 0; s.raw(0)
        s.view(view)
    def put(s, at, *w): s.uc.mem_write(at, struct.pack(f'<{len(w)}I', *w))
    def word(s, at): return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def byte(s, name, v): s.uc.mem_write(V[name], bytes([v]))
    def raw(s, v, which=0):
        """The settings: a RAW file is recorded. The copy that does not count says the opposite."""
        s.put(V['SETTINGS_WHICH'], which)
        for k in 0, 1: s.uc.mem_write(V['SETTINGS'] + k * V['SETTINGS_COPY'] + V['RAW_RECORDED'], bytes([v if k == which else not v]))
    def give(s, share, ms=None):
        """mods/highlight/ has counted: [colour][row][column], 0 to 1; None: nothing can be said."""
        s.number += 2
        if share is None: s.put(GIVEN + 4, 0); s.put(BRIGHTER, 0)
        else: s.uc.mem_write(GIVEN, struct.pack('<2I', s.number, (s.ms if ms is None else ms) | 1) + np.round(np.asarray(share) * 65535).astype('<u2').tobytes())
    def brighter(s, ms=None):
        """It has counted, but live view is brighter than the raw file will be, and has full points."""
        s.put(BRIGHTER, (s.ms if ms is None else ms) | 1)
    def show(s, p):
        """A picture of Y Cb Cr, as large as its place on the screen."""
        left, top, w, h, x, y, row = s.geometry; buffer = np.zeros((top + h - y, row, 2), np.uint8); part = buffer[top - y:, left - x:left - x + w]
        part[..., 0] = p[..., 0]; part[:, ::2, 1] = p[:, ::2, 1]; part[:, 1::2, 1] = p[:, ::2, 2]; buffer = buffer.reshape(len(buffer), -1, 4)[..., [0, 2, 1, 3]]; s.uc.mem_write(s.at, buffer.tobytes())
    def view(s, view):
        s.which, s.wide, s.high, *s.geometry = view; s.geometry = tuple(s.geometry); s.picture(V['PICTURES'])
    def picture(s, at, geometry=None):
        left, top, w, h, x, y, row = geometry or s.geometry; s.at = at
        s.uc.mem_write(V['SHOWN'] + V['SHOWN_LEFT'], struct.pack('<7H', left, top, w, h, x, y, row)); s.put(V['SHOWN'] + V['SHOWN_PICTURE'], at)
    def light(s, white):
        """white(x, y) of the buffer's points: 255, else 100."""
        row, high = s.geometry[6], s.geometry[1] + s.geometry[3] - s.geometry[5]
        s.uc.mem_write(s.at, b''.join(bytes(v for x in range(0, row, 2) for v in (255 if white(x, y) else 100, 255 if white(x + 1, y) else 100, 128, 128)) for y in range(high)))
    def run(s, name, *args, stack=STACK, until=None):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): s.uc.reg_write(r, v)
        s.uc.reg_write(UC_ARM_REG_SP, stack); s.uc.reg_write(UC_ARM_REG_LR, END); s.stack, s.count = stack, 0
        s.go(SYM[name])
        return s.uc.reg_read(UC_ARM_REG_R0)
    def go(s, at):
        h = s.counting and s.uc.hook_add(unicorn.UC_HOOK_BLOCK, lambda uc, at, size, _: setattr(s, 'count', s.count + size // 4)); s.uc.emu_start(at, END, timeout=60_000_000); h and s.uc.hook_del(h)
        assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_SP) == s.stack
    def look(s, n=1):
        """n looks in the task's waiting, then a message of the camera's."""
        s.looks_, s.waits, s.costs = n, [], []; assert s.run('on_receive', 0x86, 0x1234, 0xffffffff) == 7; return s.costs[1:]
    def draw(s, stack=STACK_2):
        """The camera draws its texts into the other buffer, and shows it."""
        s.shown = 3 - s.shown; at = LAYERS[s.shown - 1]; r = s.random
        texts = [0] * (s.wide * s.high)
        for _ in range(40):
            x, y = r.randrange(s.wide - 40), r.randrange(s.high - 12)
            for k in range(12): texts[(y + k) * s.wide + x:(y + k) * s.wide + x + 40] = [r.choice((0, 0xffffffff, 0x56, 0x2040c0ff))] * 40
        s.uc.mem_write(at, struct.pack(f'<{len(texts)}I', *texts)); s.texts = texts
        s.uc.mem_write(SIZE, struct.pack('<2H', s.wide, s.high)); assert s.run('on_layer', s.which, SIZE, at, stack=stack) == 0; return s.count
    def layer(s): return struct.unpack(f'<{s.wide * s.high}I', s.uc.mem_read(LAYERS[s.shown - 1], 4 * s.wide * s.high))
    def should(s, white=None, blocks=None, ink=INK):
        """What the layer has to look like: by white(x, y), or by blocks[pair of rows from the picture's first on, block]."""
        left, top, w, h, x0, y0, _ = s.geometry; block = 3 if s.wide == 720 else 4; period = 4 * block; out = list(s.texts)
        for y in range(top, top + h):
            pair = y // 2 * 2; row = max(pair, top) - y0; into = pair % period; first = -into if into else -period
            for k in range(170):
                x = first + k // 2 * period + k % 2 * block; middle = x + block // 2 - x0
                if left <= middle + x0 < left + w and (blocks[y // 2 - top // 2, k] if white is None else white(middle & ~1, row) and white(middle | 1, row)) if k < 160 else 0:
                    for p in range(max(x - y % 2, left), min(x - y % 2 + block, left + w)):
                        if not out[y * s.wide + p]: out[y * s.wide + p] = ink
        return tuple(out)
    def sparse(s, white, ink=INK):
        """Only some of the stripes, but each of them whole."""
        now, all_ = s.layer(), s.should(white, ink=ink); block = 3 if s.wide == 720 else 4; there, away = set(), set()
        for i, (p, q, t) in enumerate(zip(now, all_, s.texts)):
            if q == ink: (there if p == ink else away).add((i // s.wide + i % s.wide) // (4 * block))
            elif p != t: return False
        return bool(there) and not there & away
    def clean(s): return s.layer() == tuple(s.texts)
import numpy as np
class Screen(ctypes.Structure): _fields_ = [(n, ctypes.c_int32) for n in ('wide', 'high', 'left', 'top', 'right', 'bottom')]
class Counts(ctypes.Structure): _fields_ = [('green', ctypes.c_uint16 * 64), ('second', ctypes.c_uint16 * 64), ('red', ctypes.c_uint32 * 2)]

@pytest.fixture(scope='module')
def lib(tmp_path_factory):
    out = str(tmp_path_factory.mktemp('zebra') / 'zebra.so')
    subprocess.run(['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fsanitize=undefined,bounds-strict', '-fsanitize-undefined-trap-on-error', '-shared', '-fPIC', os.path.join(ROOT, 'mods/zebra/zebra.c'), '-o', out], check=True)
    return ctypes.CDLL(out)

def invented(seed, w, h):
    """Slopes, white windows, a red and a blue lamp, noise: Y Cb Cr"""
    r = np.random.default_rng(seed); y, x = np.mgrid[:h, :w]; Y = 60 + 120 * x / w + 20 * np.sin(y / 23); B = np.full((h, w), 128.); R = B.copy()
    for _ in range(5): cx, cy, rx, ry = r.integers(0, w), r.integers(0, h), r.integers(8, w // 4), r.integers(8, h // 3); Y = np.maximum(Y, 290 - 90 * np.maximum(abs(x - cx) / rx, abs(y - cy) / ry))
    for a, b in ((R, B), (B, R)): cx, cy = r.integers(0, w), r.integers(0, h); d = np.hypot(x - cx, y - cy) / r.integers(12, 60); on = d < 1; a[on] = 250 - 40 * d[on]; b[on] = 90; Y[on] = 130 - 50 * d[on]
    p = np.stack([Y + r.normal(0, 1.5, Y.shape), B, R], 2).clip(0, 255).round().astype(np.uint8); p[:, 1::2, 1:] = p[:, ::2, 1:]; return p

class Looks:
    def __init__(s, lib, view):
        s.lib, (wide, high, left, top, w, h) = lib, view; s.screen = Screen(wide, high, left, top, left + w, top + h); s.want = np.zeros((384, 5), np.uint32); s.level = np.full((64, 2), 255, np.uint8); s.work = (ctypes.c_uint8 * 4096)()
    def look(s, p, count):
        share = np.round(np.asarray(count) * 65535).astype(np.uint16).reshape(3, 64).copy(); c = Counts(); s.lib.FM_Zebra_counts(ctypes.byref(c), share.ctypes.data_as(ctypes.c_void_p))
        raw = np.zeros((p.shape[0], p.shape[1], 2), np.uint8); raw[..., 0] = p[..., 0]; raw = raw.reshape(p.shape[0], -1, 4); raw = np.stack([p[:, ::2, 0], p[:, 1::2, 0], p[:, ::2, 1], p[:, ::2, 2]], 2).copy()
        for z in range(64): s.lib.FM_Zebra_full(s.want.ctypes.data_as(ctypes.c_void_p), s.level[z:].ctypes.data_as(ctypes.c_void_p), s.work, raw.ctypes.data_as(ctypes.c_void_p), p.shape[1] * 2, ctypes.byref(s.screen), ctypes.byref(c), z)
        return (s.want[:, np.arange(160) // 32] >> (np.arange(160) % 32).astype(np.uint32) & 1).astype(bool)

def counts(seed): r = np.random.default_rng(seed); return np.where(r.random((3, 8, 8)) < .5, r.random((3, 8, 8)) ** 4, 0)
def disk(x, y): return (x - 300) ** 2 + (y - 200) ** 2 < 80 ** 2
def everywhere(x, y): return True

@pytest.mark.parametrize('view', (REAR, FINDER, WIDE))
def test_stripes_only_where_they_should_be(view):
    c = Camera(view); c.light(disk); before = c.uc.mem_read(c.at, 0x180000)
    c.draw(); c.look(16); should = c.should(disk); assert c.layer() == should and should.count(INK) > 7000 and set(c.waits[1:]) == {10, 20}
    for _ in range(4):
        c.draw(); assert c.layer() == c.should(disk)                        # there before the layer is shown
        c.look(12); assert c.layer() == c.should(disk)
    c.light(everywhere); c.look(40); assert c.sparse(everywhere)
    c.light(lambda x, y: False); c.look(40); assert c.clean()
    c.light(disk); assert c.uc.mem_read(c.at, 0x180000) == before             # the picture was only read

@pytest.mark.parametrize('raw', (0, 1))
@pytest.mark.parametrize('what', ('ALERT_WISH 0', 'MENU_OPEN 1', 'FILM 1', 'INFORMATION 2', 'INFORMATION 1', 'OTHER_VIEW 1', 'STATE_LIVE 0', 'STATE_LIVE 10', 'STATE_LIVE 11', 'STATE_LIVE 14', 'STATE_LIVE 255', 'MODE 255', 'MODE 9'))
def test_everything_else_is_as_without_us(what, raw):
    c = Camera(); c.raw(raw); c.give(np.full((3, 8, 8), .3)); c.light(disk); c.draw(); c.look(16); assert not c.clean() and c.run('on_blink', 1) == 0 and c.run('on_blink_again', 1) == 0
    name, v = what.split(); c.byte(name, int(v))
    assert c.run('on_blink', 1) == 1                                        # at once, not after the next look
    c.look(16); assert c.clean() and c.waits[-1] == 250; c.draw(); assert c.clean() and c.run('on_blink', 1) == 1

@pytest.mark.parametrize('raw', (0, 1))
@pytest.mark.parametrize('what', ('STATE_LIVE 2', 'STATE_LIVE 1', 'STATE_LIVE 9', 'STATE_LIVE 15', 'place'))
def test_the_cameras_paint_does_not_flash_while_live_view_changes(what, raw):
    """For a moment of a press, of letting go or of a photo nobody knows where the picture is. The paint stays off then, at every look and between them; after half a second at most all is as without us, and at once if something else comes in. Away for a photo it may take as long as the exposure does, while the looks go on."""
    name, _, v = what.partition(' '); share = np.zeros((3, 8, 8)); share[1, 3, 3] = .1
    def go(on): c.byte(name, int(v) if on else dict(STATE_LIVE=6, MODE=0)[name]) if v else c.picture(V['PICTURES'] if not on else 0)
    def blinks(): return c.run('on_blink', 1), c.run('on_blink_again', 1)
    for ms in 105, 280, 3000:
        for sleeps in 0, 1:
            c = Camera(); c.raw(raw); c.give(share); c.light(disk); c.draw(); c.look(16); there = c.layer(); assert c.word(LAYERS[c.shown - 1]) in (0, *c.texts); go(1); at = c.ms
            away = what in ('STATE_LIVE 1', 'STATE_LIVE 9', 'STATE_LIVE 15')
            while c.ms < at + ms:
                if sleeps: c.ms += 15                                       # the looks are held up: whoever asks gets the same answer
                else: c.look(1)
                early = c.ms - at < 470 or away and not sleeps; assert blinks() == (0, 0) if early else c.ms - at < 510 or blinks() == (1, 1), c.ms - at
                if early and not away and not sleeps: assert c.layer() == there; c.draw(); there = c.layer(); assert not c.clean()      # and our stripes don't flicker, with a new layer neither
                if c.ms - at > 100 and away and not sleeps: assert c.clean(); c.draw(); assert c.clean()
            go(0); c.byte('STATE_LIVE', 6)
            if not sleeps: assert ms > 460 and not away or blinks() == (0, 0); c.look(3); assert blinks() == (0, 0); c.look(30); assert c.layer() == c.should(disk, ink=FAINT if raw else INK)
    for other in 'MENU_OPEN 1', 'FILM 1', 'INFORMATION 2', 'OTHER_VIEW 1', 'STATE_LIVE 11':
        c = Camera(); c.raw(raw); c.give(share); c.light(disk); c.draw(); c.look(16); go(1); c.look(1); assert blinks() == (0, 0); n, v2 = other.split(); c.byte(n, int(v2)); assert blinks() == (1, 1); c.look(16); assert c.clean() and blinks() == (1, 1)

@pytest.mark.parametrize('looks', (2, 60, 400))
def test_no_paint_after_a_photo_or_a_long_exposure(looks):
    """In the emulator live view is told that the alert is off while it is away. That is not the photographer's choice."""
    c = Held(); c.look(30); c.byte('STATE_LIVE', 8); c.look(20)
    for _ in range(3):                                                      # alone, or a series: 2 is the last of each, for 100 ms on the camera
        for live in 15, 1, 9, 2:
            c.byte('STATE_LIVE', live); c.byte('ALERT_WISH', live == 15)
            for _ in range(min(looks, 10) if live == 2 else looks): assert c.run('on_blink', 1) == 0, (live, c.ms); c.look(1); assert c.run('on_blink', 1) == 0, (live, c.ms)
    c.byte('STATE_LIVE', 4); c.byte('ALERT_WISH', 1); assert c.run('on_blink', 1) == 0; seen = c.go_on(1000, draw=0); assert 'blinks' not in seen and seen[-1] == 'faint'
    c.byte('ALERT_WISH', 0); assert c.run('on_blink', 1) == 1; c.look(30); assert c.clean()

def test_nothing_known_is_not_covered_by_a_change():
    """With DR AUTO the alert blinks. A change of live view does not stop it, and when the last count grows old in one it is back."""
    c = Held(); c.give(None); c.look(30); assert c.run('on_blink', 1) == 1; c.byte('STATE_LIVE', 2); c.look(3); assert c.run('on_blink', 1) == 1; c.byte('STATE_LIVE', 4); c.look(3); assert c.run('on_blink', 1) == 1

def test_the_cameras_alert_is_back_when_the_looks_stay_away():
    c = Camera(); c.light(disk); assert c.run('on_blink', 1) == 1; c.draw(); assert c.run('on_blink', 1) == 1; c.look(2); assert c.run('on_blink', 1) == 0
    c.ms += 600; assert c.run('on_blink', 1) == 1; c.look(1); assert c.run('on_blink', 1) == 0
    c.paint = 0; assert c.run('on_blink', 1) == 0

BAD = [(0, REAR[3:]), (1, REAR[3:]), (0xa7d6002, REAR[3:]), (0x3d9ce000, REAR[3:]), (0xb256000, REAR[3:]), (0xb255000, REAR[3:]), (0xffffffff, REAR[3:])] + [(0xa7d6000, g) for g in (
    (0,) * 7, (65535,) * 7, (0, 0, 720, 482, 0, 0, 720), (0, 0, 722, 480, 0, 0, 720), (2, 0, 720, 480, 0, 0, 720), (0, 0, 720, 480, 2, 0, 720), (0, 0, 720, 480, 0, 1, 720), (1, 0, 700, 480, 0, 0, 720),
    (0, 0, 720, 480, 0, 0, 0), (0, 0, 720, 480, 0, 0, 1024), (0, 0, 63, 480, 0, 0, 720), (40000, 0, 40000, 480, 0, 0, 720))]
@pytest.mark.parametrize('at, geometry', BAD)
def test_places_that_make_no_sense(at, geometry):
    c = Camera(); c.light(disk); c.picture(at, geometry); c.draw(); c.look(12); assert c.clean() and c.run('on_blink', 1) == 1
    c.picture(V['PICTURES']); c.look(12); assert c.layer() == c.should(disk); c.picture(at, geometry); c.look(60); assert c.clean() and c.run('on_blink', 1) == 1

def test_a_layer_that_is_not_ours():
    """HDMI, another size, another buffer: nothing is touched, and the camera's alert blinks."""
    c = Camera(); c.light(disk); c.draw(); c.look(16); c.touched.clear()
    for which, w, h, buffer in (2, 1920, 1080, LAYERS[0]), (0, 1024, 768, LAYERS[0]), (1, 720, 480, LAYERS[1]), (0, 720, 480, 0), (0, 720, 480, LAYERS[0] + 4), (0, 0, 0, LAYERS[0]), (5, 720, 480, LAYERS[1]):
        c.uc.mem_write(SIZE, struct.pack('<2H', w, h)); c.run('on_layer', which, SIZE, buffer); c.look(12); assert not c.touched and c.run('on_blink', 1) == 1 and c.waits[-1] == 250

def test_from_the_screen_to_the_viewfinder_and_back():
    c = Camera()
    for view in (REAR, FINDER, REAR, WIDE, FINDER, WIDE) * 2:
        c.view(view); c.light(disk); c.draw(); assert all(p in (INK, t) for p, t in zip(c.layer(), c.texts)); c.draw(); c.look(30); assert c.layer() == c.should(disk)

@pytest.mark.parametrize('every', (201, 100, 30, 5))
def test_a_message_comes_before_we_wake_up(every):
    """The RGB histogram: a message each 201 ms. The looks go on from one message to the next, and stripes go away with the light."""
    c = Camera(); c.light(disk); c.draw(); end = 0
    def receive():
        nonlocal end
        end = c.ms + every; c.until = end; c.look(10 ** 6)
    for _ in range(3000 // every): receive()
    assert c.layer() == c.should(disk) and c.run('on_blink', 1) == 0
    c.light(lambda x, y: False)
    for _ in range(3000 // every): receive()
    assert c.clean(); c.draw(); assert c.clean() and c.run('on_blink', 1) == 0

def test_old_stripes_are_not_laid_again():
    c = Camera(); c.light(disk); c.draw(); c.look(16); c.ms += 600; c.draw(); assert c.clean() and c.run('on_blink', 1) == 1

def test_hdmi_beside_the_screen():
    """0xccea40, kinds 0xb and 0xe: the layer of the rear screen, and at once that of HDMI. The screen is left alone, and the camera's alert blinks."""
    c = Camera(); c.light(disk); c.draw(); c.look(16); assert not c.clean()
    def both(between=0):
        c.draw(); between and c.look(between); c.uc.mem_write(SIZE, struct.pack('<2H', 1920, 1080)); c.run('on_layer', c.other, SIZE, 0x4000000)
    for c.other in 4, 6:
        both()
        for k in range(12):
            c.ms += 120; both(k % 3); assert c.clean() and c.run('on_blink', 1) == 1; c.look(2); assert c.clean() and c.run('on_blink', 1) == 1
    c.ms += 2100; c.draw(); c.look(16); assert c.layer() == c.should(disk) and c.run('on_blink', 1) == 0        # the cable is out

def test_another_shape_without_a_new_layer():
    c = Camera(); c.light(everywhere); c.draw(); c.look(40); assert not c.clean()
    c.geometry = WIDE[3:]; c.picture(c.at); c.look(60); assert c.sparse(everywhere)

@pytest.mark.parametrize('view', (REAR, FINDER, WIDE))
@pytest.mark.parametrize('part', (.05, .3, .6, 1))
@pytest.mark.parametrize('ink', (INK, FAINT))
def test_no_flicker_when_the_layer_is_drawn_anew(view, part, ink):
    """Before the new layer is shown it has every stripe that the old one had, however much is white."""
    c = Camera(view); ink == FAINT and (c.raw(1), c.byte('STATE_LIVE', 6)); top = c.geometry[1] - c.geometry[5]; white = lambda x, y: y < top + part * c.geometry[3]; c.light(white); c.draw(); c.look(60)
    for _ in range(4):
        assert c.sparse(white, ink); c.draw(); assert c.sparse(white, ink); c.look(3); assert c.sparse(white, ink)

@pytest.mark.parametrize('at', (0, 1, 40, 80))
@pytest.mark.parametrize('draws', (1, 2, 3))
def test_drawn_anew_in_the_middle_of_a_look(at, draws):
    """The look is held up in a row; the ui draws the layer anew, once or more often, so that also the very buffer of the look comes again. Whatever that look still does, the next ones put right."""
    c = Camera(); c.light(disk); c.draw(); c.look(16); c.light(lambda x, y: disk(x - 100, y - 30)); seen = [0]
    def in_between(uc, *_):
        seen[0] += 1
        if seen[0] == at + 1: uc.emu_stop()
    c.uc.ctl_flush_tb(); h = c.uc.hook_add(unicorn.UC_HOOK_CODE, in_between, begin=SYM['FM_Zebra_paint'], end=SYM['FM_Zebra_paint'])
    with pytest.raises(AssertionError): c.look(1)
    c.uc.hook_del(h); c.uc.ctl_flush_tb(); assert c.uc.reg_read(UC_ARM_REG_PC) == SYM['FM_Zebra_paint'] and seen[0] == at + 1
    then, state = c.uc.context_save(), (c.stack, c.looks_, c.waits, c.costs)
    for _ in range(draws): c.draw()
    c.uc.context_restore(then); c.stack, c.looks_, c.waits, c.costs = state; c.go(SYM['FM_Zebra_paint'])
    c.look(12); assert c.layer() == c.should(lambda x, y: disk(x - 100, y - 30))
    c.draw(); c.draw(); c.look(12); assert c.layer() == c.should(lambda x, y: disk(x - 100, y - 30))
    c.byte('ALERT_WISH', 0); c.look(16); assert c.clean(); c.draw(); assert c.clean()

# ---- a RAW file is recorded: by the counts

SQUARE, FINDER_WIDE = (0, 720, 480, 120, 0, 480, 480, 0, 0, 720), (1, 1024, 768, 0, 96, 1024, 576, 0, 43, 1024)
VIEWS = {'3:2': REAR, '16:9': WIDE, '1:1': SQUARE, 'finder': FINDER, 'finder, 16:9': FINDER_WIDE}
def few(seed): n = counts(seed) * .02; n[:, :2] = n[:, 6:] = 0; return n      # not so many stripes that they are thinned

@pytest.fixture(scope='module', autouse=True)
def on_the_pc(lib): Raw.lib = lib

class Raw(Camera):
    """A picture with colours, and counts that hold."""
    def __init__(s, view=REAR, seed=0):
        super().__init__(view); s.raw(1); s.new(seed)
    def new(s, seed, share=None):
        s.p = invented(seed, s.geometry[2], s.geometry[3]); s.show(s.p); s.share = few(seed) if share is None else share; s.give(s.share)
    def looks(s, n=1):
        """The count comes again and again, as on the camera. 6 looks at least each time: the same picture has settled then."""
        for _ in range(n):
            s.give(s.share); k = 0
            while k < 6: s.look(5); k += s.waits[1:].count(20); assert set(s.waits[1:]) <= {10, 20}
    def rule(s):
        """What zebra.c gives on the PC from many looks at this picture alone."""
        left, top, w, h = s.geometry[:4]; one = Looks(s.lib, (s.wide, s.high, left, top, w, h))
        for _ in range(12): blocks = one.look(s.p, s.share)
        return s.should(blocks=blocks[top // 2:])
    def right(s): assert not s.word(SYM['thin']); return s.layer() == s.rule()

@pytest.mark.parametrize('view', VIEWS)
@pytest.mark.parametrize('seed', (0, 3))
def test_raw_the_stripes_are_those_of_the_rule(view, seed):
    c = Raw(VIEWS[view], seed); before = c.uc.mem_read(c.at, 0x180000); c.draw(); c.looks(); assert c.right() and c.layer().count(INK) > 500 and c.run('on_blink', 1) == 0
    for _ in range(3): c.draw(); assert c.right(); c.looks(); assert c.right()
    assert c.uc.mem_read(c.at, 0x180000) == before

def test_raw_white_that_is_safe_has_no_stripe():
    c = Raw(); c.light(everywhere); c.share = np.zeros((3, 8, 8)); c.draw(); c.looks(); assert c.clean() and c.run('on_blink', 1) == 0
    c.raw(0); c.look(40); assert c.sparse(everywhere)

def test_raw_on_and_off_while_live():
    """Each time the stripes are those of the file that is recorded; the other ones are all gone."""
    c = Raw(); c.light(disk); c.raw(0); c.draw(); c.look(16); assert c.layer() == c.should(disk)
    c.new(0); c.raw(1, which=1); c.looks(); assert c.right(); c.draw(); assert c.right()
    c.raw(0, which=1); c.light(disk); c.looks(); assert c.layer() == c.should(disk) and c.run('on_blink', 1) == 0
    c.new(1); c.raw(1); c.draw(); assert not c.clean(); c.looks(); assert c.right()          # a new layer in between has the old ones until the next look takes their place: never an empty moment
    c.raw(1, which=2); assert c.run('on_blink', 1) == 1; c.look(16); assert c.clean()         # settings that make no sense
    c.raw(2); c.look(16); assert c.clean() and c.run('on_blink', 1) == 1

def test_raw_without_a_count():
    """No stripe by the brightness, and the camera's own alert: DR AUTO, a fault, just switched on."""
    c = Camera(); c.raw(1); c.light(everywhere); c.draw(); c.look(16); assert c.clean() and c.run('on_blink', 1) == 1
    c = Raw(); c.draw(); c.looks(); assert not c.clean(); c.give(None); assert c.run('on_blink', 1) == 1 and c.run('on_blink_again', 1) == 1; c.draw(); assert c.clean(); c.look(16); assert c.clean() and c.waits[-1] == 250
    c.looks(); assert c.right() and c.run('on_blink', 1) == 0

def test_raw_a_count_gets_too_old():
    c = Raw(); c.draw(); c.looks(); c.give(c.share); at = c.ms | 1; c.until = None
    while c.ms - at < 1700: c.look(1); assert c.run('on_blink', 1) == 0; c.ms % 7 or c.draw(); assert c.right()
    c.ms = at + 2000; assert c.run('on_blink', 1) == 0; c.ms = at + 2001; assert c.run('on_blink', 1) == 1; c.look(16); assert c.clean()
    for _ in range(3): c.draw(); assert c.clean(); c.look(3)
    c.give(c.share, ms=c.ms + 500); c.look(40); assert c.right()               # counted a moment after our look at the clock

class Held(Raw):
    """White corners that are safe in the raw file, and a lamp that is not: the two rules differ, and share the lamp."""
    def __init__(s, view=REAR):
        super().__init__(view); s.light(s.white); s.share = np.zeros((3, 8, 8)); s.share[1, 3:5, 3:5] = .15; s.give(s.share); s.draw(); s.seen = []
    def white(s, x, y): return s.lamp(x, y) or y < 60 and x < 200 or y >= s.geometry[1] + s.geometry[3] - s.geometry[5] - 40 and x < 70
    def safe(s, points):
        """The rows with the white that is safe, above and below."""
        end = s.geometry[1] + s.geometry[3]; return points[:s.wide * 60] + points[s.wide * (end - 40):s.wide * end]
    def lamp(s, x, y): return (x - s.wide // 2) ** 2 + (y - s.high // 2) ** 2 < 45 ** 2
    def kind(s):
        """Which stripes there are on the layer: raw, jpeg, faint (the JPEG's, faint), none, or else some of each."""
        now = s.layer(); return 'none' if now == tuple(s.texts) else 'jpeg' if now == s.should(s.white) else 'faint' if now == s.should(s.white, ink=FAINT) else 'raw' if FAINT not in now and INK not in s.safe(now) else 'mixed'
    def go_on(s, ms, draw=4, count=False, also=lambda: None):
        """What is seen after each slice of a look, and with a layer that is drawn anew now and then. There always is one of the two, and never both."""
        end, seen = s.ms + ms, []
        while s.ms < end:
            if count: s.give(s.share)
            also(); s.look(1); draw and len(seen) % draw == 0 and s.draw(); ink = any(p in (INK, FAINT) and t != p for p, t in zip(s.layer(), s.texts)); assert ink != s.run('on_blink', 1), (s.ms, ink); seen.append(s.kind() if ink else 'blinks')
        s.seen = [k for n, k in enumerate(seen) if not n or k != seen[n - 1]]; return s.seen

@pytest.mark.parametrize('live', (5, 6, 7, 8))
@pytest.mark.parametrize('view', ('3:2', 'finder', '16:9'))
def test_raw_a_press_is_held(live, view):
    """At once the faint stripes of the JPEG, as long as the press is held, and until there is a count from after it. Never the camera's alert, and never nothing."""
    c = Held(VIEWS[view]); c.look(30); assert c.go_on(300, count=True) == ['raw']; c.byte('STATE_LIVE', live); at = c.ms
    while c.kind() != 'faint': c.go_on(1); assert c.ms - at <= 80
    assert c.go_on(6000) == ['faint']; c.byte('STATE_LIVE', 4); assert c.go_on(1500) == ['faint']; c.give(c.share); at = c.ms
    while c.kind() != 'raw': c.go_on(1); assert c.ms - at <= 120
    assert c.go_on(500, count=True) == ['raw']

def test_raw_short_presses():
    """The count from before the press is young still, but not taken up again: it belongs to another moment."""
    c = Held(); c.look(30)
    for _ in range(4):
        c.give(c.share); c.byte('STATE_LIVE', 6); c.go_on(100); assert c.go_on(300) == ['faint']; c.byte('STATE_LIVE', 4); assert c.go_on(400) == ['faint']
        c.give(c.share); c.go_on(150); assert c.go_on(300) == ['raw']

@pytest.mark.parametrize('live', (6, 8))
@pytest.mark.parametrize('at_once', (True, False))
def test_raw_held_while_nothing_can_be_said(live, at_once):
    """The camera's alert blinks at DR AUTO, a fault (at once), or in the dark (the last count is old). Held it is the faint stripes of the JPEG, let go the alert again: at once, or when no count has come for two seconds."""
    c = Held(); c.look(30); c.give(None if at_once else c.share); c.look(20 if at_once else 200); assert c.clean() and c.run('on_blink', 1) == 1
    for _ in range(3):
        c.byte('STATE_LIVE', live); c.look(6); assert c.go_on(3000) == ['faint']; c.byte('STATE_LIVE', 4)
        if not at_once: assert c.go_on(1800) == ['faint']; c.look(30)
        c.look(4); assert c.go_on(1000) == ['blinks']

def test_raw_a_photo_or_a_series_in_between():
    """Live view is gone for a while (15, 1, 9, 2 in the emulator). After it the JPEG's faint stripes, held or not, until there is a count; but not after a menu or playback."""
    for after in 6, 4:
        c = Held(); c.look(30); c.byte('STATE_LIVE', 6); c.look(40); c.byte('STATE_LIVE', 15); c.look(3)
        for k in range(12): c.byte('STATE_LIVE', (1, 9, 2)[k % 3]); c.look(20); assert c.clean()
        c.byte('STATE_LIVE', after); c.look(3); assert c.run('on_blink', 1) == 0; c.look(5); assert c.kind() == 'faint'; assert c.go_on(1200) == ['faint']
    c.byte('MENU_OPEN', 1); c.look(4); c.byte('MENU_OPEN', 0); c.ms += 2100; c.look(12); assert c.clean() and c.run('on_blink', 1) == 1

def test_jpeg_only_a_press_changes_nothing():
    c = Held(); c.raw(0); c.look(30)
    for live in 6, 4, 8, 4: c.byte('STATE_LIVE', live); assert c.go_on(2500) == ['jpeg']

def test_raw_live_view_is_brighter():
    """Nothing held. The last count is kept until it is old, then faint stripes take its place, for as long as that is the reason; with a count strong ones again. No blinking before nothing at all has come for two seconds."""
    c = Held(); c.look(30); every = lambda: c.ms % 300 < 25 and c.brighter()
    for _ in range(2):
        assert c.go_on(1300, also=every) == ['raw']; c.go_on(1000, also=every); assert c.go_on(4000, also=every) == ['faint']
        c.give(c.share); at = c.ms
        while c.kind() != 'raw': c.go_on(1); assert c.ms - at <= 120
        c.go_on(200, also=every)
    c.go_on(2300, also=every); c.go_on(200, count=True); assert c.go_on(1500, count=True) == ['raw']; c.go_on(2300, also=every); assert c.go_on(1500) == ['faint']; c.look(60); assert c.clean() and c.run('on_blink', 1) == 1
    c.brighter(); c.look(8); assert c.go_on(1000) == ['faint']; c.give(None); assert c.run('on_blink', 1) == 1; c.look(16); assert c.clean()         # DR AUTO

@pytest.mark.parametrize('before', (True, False))
def test_raw_let_go_where_live_view_is_brighter(before):
    """Faint before, while held, and after it; also if there never was a count (DR400 from the start)."""
    c = Held(); before or (c.give(None), c.look(30)); c.brighter(); c.look(20); c.ms += 0 if not before else 2100; c.brighter(); c.look(16); assert c.go_on(1000) == ['faint']
    for held in 300, 3000:
        c.byte('STATE_LIVE', 6); assert c.go_on(held) == ['faint']; c.byte('STATE_LIVE', 4); assert c.go_on(1200) == ['faint']; c.brighter(); assert c.go_on(1500) == ['faint']

@pytest.mark.parametrize('view', ('3:2', 'finder', '16:9'))
@pytest.mark.parametrize('draw', (1, 3, 0))
def test_from_strong_to_faint_and_back(view, draw):
    """The points themselves change, none of the old strength is left, in neither buffer. And where the JPEG is white but the raw file is not full there is never a strong point on the way, however often the layer is drawn anew."""
    c = Held(VIEWS[view]); c.look(30)
    for k in range(6):
        c.byte('STATE_LIVE', 6 if k % 2 == 0 else 4); k % 2 and c.give(c.share)
        for n in range(24): c.look(1); draw and n % draw == 0 and c.draw(); assert not any(p == INK and t != INK for p, t in zip(c.safe(c.layer()), c.safe(tuple(c.texts)))), (k, n)
        assert c.kind() == ('faint', 'raw')[k % 2]; c.draw(); assert c.kind() == ('faint', 'raw')[k % 2]
    for raw in 0, 1, 0: c.raw(raw); c.byte('STATE_LIVE', 6); c.look(16); assert c.kind() == ('jpeg', 'faint')[raw]; c.draw(); assert c.kind() == ('jpeg', 'faint')[raw]
    c.byte('ALERT_WISH', 0); c.look(30); assert c.clean()

@pytest.mark.parametrize('at', (0, 1, 7, 40, 80))
@pytest.mark.parametrize('to', ('faint', 'raw'))
def test_drawn_anew_while_the_strength_changes(at, to):
    """As test_drawn_anew_in_the_middle_of_a_look: what the look that was held up still lays may be of either strength."""
    c = Held(); c.look(30); c.byte('STATE_LIVE', 6 if to == 'raw' else 4); c.look(16); c.byte('STATE_LIVE', 4 if to == 'raw' else 6); c.give(c.share); seen = [0]
    def in_between(uc, *_):
        seen[0] += 1
        if seen[0] == at + 1: uc.emu_stop()
    for name in 'FM_Zebra_paint', 'turn', 'FM_Zebra_thinned':
        seen[0] = 0; c.uc.ctl_flush_tb(); h = c.uc.hook_add(unicorn.UC_HOOK_CODE, in_between, begin=SYM[name], end=SYM[name])
        with pytest.raises(AssertionError): c.look(20)
        c.uc.hook_del(h); c.uc.ctl_flush_tb(); assert c.uc.reg_read(UC_ARM_REG_PC) == SYM[name]
        then, state = c.uc.context_save(), (c.stack, c.looks_, c.waits, c.costs)
        for _ in range(2): c.draw(); assert INK not in c.safe(c.layer()), name          # never strong on what is only white in the JPEG
        c.uc.context_restore(then); c.stack, c.looks_, c.waits, c.costs = state; c.go(SYM[name]); c.look(16); assert c.kind() == to; c.draw(); c.draw(); c.look(16); assert c.kind() == to
        c.byte('ALERT_WISH', 0); c.look(16); assert c.clean(); c.byte('ALERT_WISH', 1); c.look(16); c.byte('STATE_LIVE', 6 if to == 'raw' else 4); c.give(c.share); c.look(16); c.byte('STATE_LIVE', 4 if to == 'raw' else 6); c.give(c.share)

@pytest.mark.parametrize('view', (REAR, FINDER))
@pytest.mark.parametrize('at', (0, 3, 50))
@pytest.mark.parametrize('held', (0, 1))
def test_the_light_goes_while_a_look_is_held_up(view, at, held):
    """In the middle of a pair of rows, as wide as the screen. The layer is drawn anew twice, so it is the same buffer; the look then lays the rest of that row, and nobody wants it any more: all of it goes, the
    halves of stripes at the ends of a word too, in either ink."""
    c = Camera(view); c.raw(held); held and c.byte('STATE_LIVE', 6); c.light(lambda x, y: False); c.draw(); c.look(16); c.light(lambda x, y: y < 70); seen = [0]
    def in_between(uc, *_):
        seen[0] += 1
        if seen[0] == at + 1: uc.emu_stop()
    c.uc.ctl_flush_tb(); h = c.uc.hook_add(unicorn.UC_HOOK_CODE, in_between, begin=SYM['turn'], end=SYM['turn'])
    with pytest.raises(AssertionError): c.look(20)
    c.uc.hook_del(h); c.uc.ctl_flush_tb(); assert c.uc.reg_read(UC_ARM_REG_PC) == SYM['turn']
    then, state = c.uc.context_save(), (c.stack, c.looks_, c.waits, c.costs); c.light(lambda x, y: False); c.draw(); c.draw()
    c.uc.context_restore(then); c.stack, c.looks_, c.waits, c.costs = state; c.go(SYM['turn']); c.look(16); assert c.clean(); c.draw(); c.draw(); c.look(16); assert c.clean()

# ---- mods/highlight/ and mods/zebra/ together: the made-up statistics unit of tests/test_highlight.py counts, and what it gives goes to the stripes

class Together(Held):
    """darker: by how much live view is darker than the raw file to come, 1/100 stop; below 0 it is brighter. The lamp is full in the count."""
    def __init__(s, range_, darker):
        import test_highlight
        s.unit = test_highlight.Camera(1, range_, darker); s.unit.counting = False; s.unit.full = {(1, z): 900 for z in (27, 28, 35, 36)}; s.darker = darker; super().__init__(); s.unit.ms = s.ms
    def go(s, *a):
        """The unit's results of the time that has gone by, before our code goes on."""
        s.unit.results((s.ms - s.unit.ms) // 18); s.uc.mem_write(GIVEN, bytes(s.unit.uc.mem_read(GIVEN, 396))); super().go(*a)
    def settle(s, n=120):
        for _ in range(n): s.look(1)
    def exposure(s, darker): s.unit.live(600, 600 + darker - s.darker)

@pytest.mark.parametrize('range_', (1, 2, 3))
def test_a_little_brighter(range_):
    """0.05 stop is what the two exposures may differ, 0.06 is too much."""
    for darker, kind in (-5, 'raw'), (-6, 'faint'), (45, 'raw'), (-150, 'faint'):
        c = Together(range_, darker); c.settle(); assert c.go_on(4000) == [kind], darker

@pytest.mark.parametrize('range_', (3, 1))
@pytest.mark.parametrize('every, darker', ((60, (4, -10)), (150, (4, -10)), (150, (8, -20)), (400, (8, -20)), (1100, (30, -40)), (3000, (8, -20)), (5000, (8, -20))))
def test_dr400_at_the_limit(range_, every, darker):
    """The live view's exposure goes to and fro across the limit. No blinking and no taking turns with it (on_blink is asked after each slice); and strong and faint change at most once in two seconds.
    One step of live view's exposure is 14. Two or more each 60 ms are not the limit's matter: nothing is ever counted then, whatever the brightness, and after two seconds the alert blinks."""
    c = Together(range_, 0); c.settle(); n = [0]
    def light(): c.exposure(darker[c.ms // every % 2])
    seen = []; end = c.ms + (12000 if every < 2000 else 21000)
    while c.ms < end:
        c.go_on(200, also=light); k = c.kind()
        if k != 'mixed' and (not seen or seen[-1] != k): seen.append(k); n[0] += 1
    print(range_, every, seen); assert set(seen) <= {'raw', 'faint'} and n[0] <= 13

def test_dr400_held_and_let_go_and_dr_auto():
    c = Together(3, -60); c.settle()
    for held in 400, 3000:
        assert c.go_on(1000) == ['faint']; c.byte('STATE_LIVE', 6); c.unit.mode(0x42); c.unit.size(8, 8); assert c.go_on(held) == ['faint']
        c.byte('STATE_LIVE', 4); c.unit.mode(0x24); c.unit.size(102, 372); c.unit.olds = []; assert c.go_on(4000) == ['faint']
    c.unit.auto(1); c.settle(30); assert c.clean() and c.go_on(1000) == ['blinks']; c.byte('STATE_LIVE', 6); c.settle(10); assert c.go_on(1000) == ['faint']; c.byte('STATE_LIVE', 4); c.settle(10); assert c.go_on(1000) == ['blinks']
    c.unit.auto(0); c.settle(60); assert c.go_on(1000) == ['faint']; c.unit.photo(500); c.settle(30); assert c.go_on(1000) == ['blinks']

def test_raw_a_row_of_zones_comes_at_once():
    """on_layer takes want[] at any time: what is known of a row of zones changes only when all of the row is done."""
    c = Raw(seed=1); c.draw(); c.looks(); c.new(2); at, seen = [None, None], set()
    def zone(*_):
        k, want = c.word(SYM['zone']), bytes(c.uc.mem_read(SYM['want'], 384 * 20))
        if at[0] == k // 8: assert want == at[1], k; seen.add(k // 8)
        at[:] = k // 8, want
    c.uc.ctl_flush_tb(); c.uc.hook_add(unicorn.UC_HOOK_CODE, zone, begin=SYM['FM_Zebra_full'], end=SYM['FM_Zebra_full']); c.looks(); assert len(seen) > 3 and c.layer().count(INK) > 500

@pytest.mark.parametrize('row', (0, 100, 391))
def test_raw_a_count_that_is_written_while_it_is_read(row):
    """The writer is on the other core. A mix of two counts is never used."""
    c = Raw(seed=1); c.draw(); c.looks(); other = few(5); new = np.round(other * 65535).astype('<u2').tobytes(); done = []
    def write(uc, kind, at, *_):
        if not done and at >= GIVEN + 8 + (row // 2 * 2 if row < 391 else 382):
            done.append(at); c.number += 2; uc.mem_write(GIVEN, struct.pack('<2I', c.number, c.ms | 1) + new)
    used = []; c.uc.ctl_flush_tb()
    h = c.uc.hook_add(unicorn.UC_HOOK_MEM_READ, write, begin=GIVEN + 8, end=GIVEN + 391)
    c.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: used.append(bytes(c.uc.mem_read(SYM['counts'], 128))), begin=SYM['FM_Zebra_full'], end=SYM['FM_Zebra_full'])
    old = np.round(c.share[1] * 65535).astype('<u2').tobytes(); c.look(12); assert done and set(used) <= {old, new[128:256]} and new[128:256] in used

def test_raw_a_count_that_is_being_written():
    """The writer was held up in the middle: the stripes stay until it goes on, or the count is too old."""
    c = Raw(); c.draw(); c.looks(); c.give(c.share); c.put(GIVEN, c.number + 1); c.uc.mem_write(GIVEN + 8, bytes(384)); c.look(20); assert c.right() and set(c.waits[2:]) <= {10, 20} and c.run('on_blink', 1) == 0
    c.ms += 2100; c.look(16); assert c.clean() and c.run('on_blink', 1) == 1

def test_raw_another_picture_between_two_looks():
    """The old level goes when it no longer fits; what is left of the old picture is less than a quarter."""
    c = Raw(); c.draw(); c.looks()
    for seed in 11, 12, 13, 14:
        c.new(seed, few(0)); c.looks(); now, fresh = c.layer(), c.rule(); assert sum(a != b for a, b in zip(now, fresh)) < .25 * fresh.count(INK)
    c.p = np.full_like(c.p, 128); c.show(c.p); c.share = np.zeros((3, 8, 8)); c.looks(); assert c.clean()

def test_raw_no_flicker_when_the_layer_is_drawn_anew_in_the_middle_of_a_zone():
    """At any moment of a look on the other core the new layer has all stripes, the red ones too, which the look takes away and lays again in its own memory."""
    c = Raw(seed=2, view=REAR); c.share = few(2); c.share[0, 2:6] += .01; c.share[2] = 0; c.draw(); c.looks(); want = c.rule(); assert c.right(); seen = [0]
    for name in 'FM_Zebra_full', 'forget', 'FM_Zebra_paint':
        for at in (0, 3, 17) if name in SYM else ():
            seen[0] = 0
            def in_between(uc, *_):
                seen[0] += 1
                if seen[0] == at + 1: uc.emu_stop()
            c.give(c.share); c.uc.ctl_flush_tb(); h = c.uc.hook_add(unicorn.UC_HOOK_CODE, in_between, begin=SYM[name], end=SYM[name])
            with pytest.raises(AssertionError): c.look(12)
            c.uc.hook_del(h); c.uc.ctl_flush_tb(); assert c.uc.reg_read(UC_ARM_REG_PC) == SYM[name]
            then, state = c.uc.context_save(), (c.stack, c.looks_, c.waits, c.costs)
            c.draw(); assert c.right()
            c.uc.context_restore(then); c.stack, c.looks_, c.waits, c.costs = state; c.go(SYM[name]); c.looks(); assert c.right()

@pytest.mark.parametrize('raw', (1, 0))
def test_raw_from_one_view_to_the_other(raw):
    c = Raw(); c.raw(raw)
    for k, name in enumerate(('3:2', 'finder', '16:9', '1:1', 'finder, 16:9', '3:2', '16:9')):
        c.view(VIEWS[name]); c.new(k % 3)
        if not raw: c.light(disk)
        c.draw(); assert all(p in (INK, t) for p, t in zip(c.layer(), c.texts)); c.draw(); c.looks(); assert c.right() if raw else c.layer() == c.should(disk)
        c.geometry = (c.geometry[0], c.geometry[1] + 20, c.geometry[2], c.geometry[3] - 40, *c.geometry[4:]); c.picture(c.at)          # another shape without a new layer
        if raw: c.new(k % 3); c.looks(); assert c.right()

def test_whatever_happens_it_ends_right():
    for seed in range(12):
        r = random.Random(seed); c = Camera(r.choice((REAR, FINDER, WIDE))); c.random = r; c.light(disk); c.draw()
        for _ in range(25):
            k = r.randrange(9)
            if k == 0: c.byte('ALERT_WISH', r.randrange(2))
            elif k == 1: c.byte('MENU_OPEN', r.randrange(2))
            elif k == 2: c.view(r.choice((REAR, FINDER, WIDE))); c.light(disk); c.draw()
            elif k == 3: c.draw()
            elif k == 4: c.raw(r.randrange(2), r.randrange(2))
            elif k == 5: c.give(r.choice((None, few(1), few(2)))); r.randrange(2) and c.brighter()
            elif k == 6: c.byte('STATE_LIVE', r.choice((4, 6)))
            else: c.look(r.randrange(1, 4))
        c.byte('ALERT_WISH', 1); c.byte('MENU_OPEN', 0); c.raw(0); c.look(30); assert c.layer() == c.should(disk), seed
        c.raw(1); c.byte('STATE_LIVE', 6); c.look(30); assert c.layer() == c.should(disk, ink=FAINT), seed; c.byte('STATE_LIVE', 4)
        c.byte('ALERT_WISH', 0); c.look(30); assert c.clean(), seed

def code(name):
    """The instructions of one of our functions, from the built code."""
    with open(os.path.join(BUILT, 'mod-zebra.asm')) as f: return re.search(rf'<{name}>:\n(.*?)(?:\n\n|\Z)', f.read(), re.S)[1]
DMB = 'f57ff05f'
def test_barriers_and_the_cache_are_in_the_built_code():
    """Unicorn has one core and no cache, so nothing else here would see them missing. A barrier between a number or an owner and what it guards: twice around the counts, after `inside` and before it is
    0 again, after `front` is 0 and before it is set, in look() and on_layer(). Each line of the picture that is read is forgotten before and after."""
    look, layer, forget = code('on_receive'), code('on_layer'), code('forget')
    assert look.count(DMB) >= 12 and layer.count(DMB) >= 4 and code('able').count(DMB) >= 1
    lines = look.split('\n'); k = next(k for k, l in enumerate(lines) if '<FM_Zebra_counts>' in l); assert any(DMB in l for l in lines[k - 8:k]) and any(DMB in l for l in lines[k + 1:k + 4])
    assert re.search(r'mcr\s+15, 0, r\d+, cr7, cr14, \{1\}', forget) and 'f57ff04f' in forget
    calls = [m.start() for m in re.finditer(r'\tbl\t[0-9a-f]+ <(?:forget|FM_Zebra_look|FM_Zebra_full)>', look)]; names = [re.search('<(.*?)>', look[k:])[1] for k in calls]
    assert names.count('forget') >= 3, names                                  # both around FM_Zebra_look, and the loop around FM_Zebra_full
    k = names.index('FM_Zebra_look'); assert names[k - 1] == names[k + 1] == 'forget', names

def test_cost():
    """Instructions, without what the waiting for memory costs (docs/zebra.md). The task's stack is 0xc00 bytes."""
    most = {}
    for name, view in ('rear', REAR), ('finder', FINDER):
        c = Camera(view); c.counting = True; c.light(everywhere); c.draw(); most['first'] = max(c.look(30)); most['all white'] = c.look(6); most['layer'] = c.draw(); most['laid then'] = c.layer().count(INK)
        c.light(lambda x, y: (x + 16 * y) % 16 < 4); c.look(30); most['much and small'] = max(c.look(6)); most['layer then'] = c.draw()
        c.light(disk); c.look(40); c.light(lambda x, y: False); c.look(30); most['dark'] = c.look(6); most['layer, dark'] = c.draw()
        c.byte('ALERT_WISH', 0); most['taken away'] = max(c.look(12)); most['off'] = c.look(2)[1]; most['layer, off'] = c.draw(); most['stack'] = c.most_stack; print(name, most)
        assert most['first'] < 500_000 and most['layer'] < 400_000 and most['layer then'] < 400_000 and most['off'] < 25_000 and most['stack'] < 0x400

def test_cost_by_the_counts():
    """The same limit for a slice; and how many slices a look has when each zone has its count in both colours."""
    for name, view in ('rear', REAR), ('finder', FINDER):
        c = Raw(view); c.counting = True; c.share = np.full((3, 8, 8), .05); c.share[0] = .1; c.draw(); most = {'first': max(c.look(1) + c.look(30))}
        c.give(c.share); costs = c.look(60); rests = [k for k, w in enumerate(c.waits) if w == 20]; most |= {'slice': max(costs), 'slices': rests[2] - rests[1], 'look': sum(costs[rests[1]:rests[2]])}
        c.light(everywhere); c.give(c.share); most['all white'] = max(c.look(40)); most['layer'] = c.draw()
        c.share = few(0); c.new(0); c.look(30); c.give(c.share); costs = c.look(40); rests = [k for k, w in enumerate(c.waits) if w == 20]; most |= {'usual slices': rests[2] - rests[1], 'usual look': sum(costs[rests[1]:rests[2]])}
        c.share = np.zeros((3, 8, 8)); c.give(c.share); c.look(30); c.give(c.share); costs = c.look(30); rests = [k for k, w in enumerate(c.waits) if w == 20]; most |= {'nothing full, look': sum(costs[rests[1]:rests[2]]), 'stack': c.most_stack}
        print(name, most); assert max(most[k] for k in ('first', 'slice', 'all white')) < 500_000 and most['layer'] < 400_000 and most['stack'] < 0x600

@pytest.mark.parametrize('view', VIEWS)
def test_the_dearest_slice(view):
    """Counts that differ from zone to zone, in one colour or both, and pictures that change under them; the change to the JPEG's rule and back."""
    c = Raw(VIEWS[view]); c.counting = True; c.draw(); most = {}
    for seed in range(8):
        r = np.random.default_rng(seed); share = np.where(r.random((3, 8, 8)) < (.3, .6, 1)[seed % 3], r.random((3, 8, 8)) ** 3 * .5, 0)
        c.new(seed, share); most['raw'] = max(most.get('raw', 0), *c.look(45))
        c.new(seed + 20, share[:, ::-1]); most['changed'] = max(most.get('changed', 0), *c.look(30)); c.raw(0); most['to jpeg'] = max(most.get('to jpeg', 0), *c.look(12)); c.raw(1); c.byte('STATE_LIVE', 6); most['to faint'] = max(most.get('to faint', 0), *c.look(12)); c.light(everywhere); most['faint, all white'] = max(most.get('faint, all white', 0), *c.look(12)); most['layer, faint'] = max(most.get('layer, faint', 0), c.draw()); c.raw(0); most['faint to strong'] = max(most.get('faint to strong', 0), *c.look(12)); c.raw(1); c.byte('STATE_LIVE', 4); c.give(c.share)
    print(view, most); assert max(most.values()) < 500_000
