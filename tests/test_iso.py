"""The ISO in use (mods/iso/, docs/iso-in-use.md): the logic on the PC; the hooks with the firmware's own functions in Unicorn, with the camera's rights. The whole camera:
emulator/iso.py. Needs LONG_FILE=1 all/build.sh."""
import copy, importlib.util, os, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-long')
sys.path.insert(0, os.path.join(ROOT, 'mods'))
import hooks
FACTS = hooks.load(os.path.join(ROOT, 'mods', 'iso', 'xt2-441.json'))
SEGMENTS = {0x40000: 'seg_060000.bin', 0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror iso.c test.c -o /tmp/t && /tmp/t'
    folder = os.path.join(ROOT, 'mods', 'iso')
    run = ['bash', '-c', f'cd {folder} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{folder}:/src:ro', '-w', '/src', 'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True)
    assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'iso.h', 'iso.c':
        with open(os.path.join(ROOT, 'mods', 'iso', name)) as f:
            text = f.read()
        assert '0x' not in text and 'fuji' not in text.lower() and 'x-t' not in text.lower() and '6400' not in text

MOVABLE = """e92d4818 push {r3,r4,fp,lr}|e92d4ff0 push {r4-fp,lr}|e28db00c add fp,sp,#12|e24dd010 sub sp,sp,#16|e1a0c00d mov ip,sp|e5903000 ldr r3,[r0]|e58d000f str r0,[sp,#15]|e7903001 ldr r3,[r0,r1]
e3a0000f mov r0,#15|e35000ff cmp r0,#255|e3500001 cmp r0,#1|e1500001 cmp r0,r1|e30f1234 movw r1,#0xf234|e34f1fff movt r1,#0xffff|e0823001 add r3,r2,r1|e0823f81 add r3,r2,r1,lsl#31|e0010392 mul r1,r2,r3
e1d030bf ldrh r3,[r0,#15]|e1c02fdf ldrd r2,[r0,#255]|e8900006 ldm r0,{r1,r2}|ed2d8b02 vpush {d8}|ed90fb00 vldr d15,[r0]|ee30fb0f vadd.f64 d15,d0,d15"""
FIXED = """ea000000 b|0a000000 beq|eb012b83 bl|fa000000 blx|e12fff1e bx lr|e12fff33 blx r3|e1a0f00e mov pc,lr|e59f0004 ldr r0,[pc,#4]|e79f0001 ldr r0,[pc,r1]|e790000f ldr r0,[r0,pc]|e59ff000 ldr pc,[pc]
e51ff004 ldr pc,[pc,#-4]|e5b0f004 ldr pc,[r0,#4]!|e58df004 str pc,[sp,#4]|e28f0004 adr r0|e24f0008 adr r0|e3a0f000 mov pc,#0|e1a0000f mov r0,pc|e080000f add r0,r0,pc|e08f0000 add r0,pc,r0|e0810f12 add r0,r1,r2,lsl pc
e15f0000 cmp pc,r0|e8bd8010 pop {r4,pc}|e92d8000 push {pc}|e89f0003 ldm pc,{r0,r1}|e1df00b4 ldrh r0,[pc,#4]|e1cf00d4 ldrd r0,[pc,#4]|e19000bf ldrh r0,[r0,pc]|ed9f0b02 vldr d0,[pc,#8]|f5dff000 pld [pc]
ee00fa10 vmov s0,pc|ec4f0b10 vmov d0,r0,pc|ef000000 svc|e7f000f0 udf|e320f000 nop"""
def words(text): return [x for line in text.splitlines() for x in line.split('|')]

def with_entry(*stock):
    f = copy.deepcopy(FACTS); f['hooks']['text']['stock'] = ['0x' + w for w in stock]
    return f

@pytest.mark.parametrize('word', words(MOVABLE))
def test_words_that_can_run_elsewhere(word):
    assert '0x' + word[:8] in hooks.hooks(with_entry('e92d4818', word[:8]))

@pytest.mark.parametrize('word', words(FIXED))
@pytest.mark.parametrize('first', (0, 1))
def test_words_that_depend_on_their_place_are_refused(word, first):
    stock = [word[:8], 'e92d4818']
    with pytest.raises(ValueError, match='text.*' + word[:8]):
        hooks.hooks(with_entry(*stock[::-1] if first else stock))

unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A7
if not os.path.exists(os.path.join(BUILT, 'mod-iso.bin')):
    pytest.skip('run LONG_FILE=1 all/build.sh first', allow_module_level=True)

def files_of(folder):
    """all/files.py for one build, by itself: other tests in the same run use it for another one."""
    with pytest.MonkeyPatch.context() as m:
        m.setenv('ALL_BUILT', folder); m.setenv('LONG_FILE', '1'); m.syspath_prepend(os.path.join(ROOT, 'all'))
        before = sys.modules.pop('make', None)
        spec = importlib.util.spec_from_file_location('files_for_iso', os.path.join(ROOT, 'all', 'files.py'))
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        sys.modules.pop('make', None)
        if before:
            sys.modules['make'] = before
    return module
FILES = files_of(BUILT)
SETTING, CLOCK, STACK, END = 0x3000000, 0x3000008, 0x3100000, 0x3200000
READING, ITEM, TEXT, OUT = 0x1c21ac4, 0x16058dc, 0x24f9d5c, 0x2262d54          # the firmware's reading; its handler; its text of the ISO and where that goes
FIXED_NUMBER, STATUS, SCREEN = 0x10c62b4, 0x10c62b0, 0x119162c                  # pointers to what the ui takes the number and the state from
PRESSED, VIEW = 0x22e7b78, 0x1180b20
RETURN = 0xe12fff1e

class Camera:
    """The three segments with the changes that all/files.py makes, or as they were."""
    def __init__(s, ours=True):
        s.uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); s.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
        s.uc.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20); s.uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        s.uc.mem_map(0, 0x3400000)
        for at, name in SEGMENTS.items():
            with open(os.path.join(ROOT, 'work', name), 'rb') as f:
                s.uc.mem_write(at, f.read())
        s.sym = {n: int(a, 16) for a, _, n in (l.split() for l in open(os.path.join(BUILT, 'mod-iso.sym')))}
        if ours:
            s.uc.mem_write(s.sym['CODE'], open(os.path.join(BUILT, 'mod-iso.bin'), 'rb').read())
            for at, (old, new) in hooks.changes(FACTS, s.sym, FILES.jump).items():
                assert s.word(at) == old
                s.put(at, new)
        s.drawn, s.stored = [], []
        # what stands behind the firmware's own functions: a setting, the clock; the function that stores a reading, and the message, are only counted
        s.put(0x13dd5e4, 0xe3a01000, 0xe59f0004, 0xe5900000, RETURN, SETTING)               # mov r1, #0; ldr r0, =SETTING; ldr r0, [r0]; bx lr
        s.put(0xd19570, 0xe3a00403, 0xe5900008, RETURN)                                     # mov r0, #0x3000000; ldr r0, [r0, #8]; bx lr
        for at, seen in (0x16506fc, s.stored), (0x1638a38, s.drawn):
            s.put(at, RETURN)
            s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, a, n, d, seen=seen: seen.append((uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1))), begin=at, end=at)
        for pointer, to in (FIXED_NUMBER, 0x10c72dc), (STATUS, 0x120d8a0), (SCREEN, 0x1191640):
            s.put(pointer, to)
        s.put(0x10c72dc + 0x3bc, 0); s.put(PRESSED, 0, 0)
        s.setting, s.ms = 5, 5000                                                           # AUTO, up to 6400
    def put(s, at, *words): s.uc.mem_write(at, struct.pack(f'<{len(words)}I', *words))
    def word(s, at): return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def run(s, at, r0=0):
        s.put(SETTING, s.setting); s.put(CLOCK, s.ms)
        for r, v in (UC_ARM_REG_R0, r0), (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, END):
            s.uc.reg_write(r, v)
        s.count = 0
        h = s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: setattr(s, 'count', s.count + 1))
        s.uc.emu_start(at, END, count=200_000); s.uc.hook_del(h)
        assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_SP) == STACK
        return s.uc.reg_read(UC_ARM_REG_R0)
    def read(s, sensitivity, held=0, parts=(0, 0, 0)):
        """A reading comes, as in the firmware: its handler (0x16058dc) is run. True: something is to be drawn again."""
        s.uc.mem_write(READING, bytes(11) + bytes([held]) + struct.pack('<4h', sensitivity, *parts)); n = len(s.drawn); s.ms += 73
        assert s.run(ITEM) == 1 and s.stored[-1][0] == READING
        assert all(d == (0x8033, 0) for d in s.drawn)
        return len(s.drawn) - n
    def text(s):
        s.uc.mem_write(OUT, bytes(32)); s.run(TEXT, OUT)
        return bytes(s.uc.mem_read(OUT, 32)).split(b'\0')[0].decode()
    def fixed(s, number, pressed=1):
        s.put(0x10c72dc + 0x3bc, number); s.put(PRESSED, 0, 0x40 * pressed)

LIMIT = 'AUTO', '400', '800', '1600', '3200', '6400', '12800'

@pytest.fixture(scope='module')
def built():
    return FILES

def test_the_original_shows_the_limit(built):
    c = Camera(ours=False)
    for c.setting, limit in enumerate(LIMIT):
        c.read(766); assert c.text() == limit
    c.fixed(640); assert c.text() == '640'

def test_the_number_in_use(built):
    c = Camera()
    assert c.text() == '6400'                                           # nothing read yet: as the original
    assert c.read(766) == 1 and c.text() == '640'
    assert c.read(767) == 0 and c.read(600) == 0 and c.text() == '640' and c.read(767) == 0       # one reading that is off
    for number, sensitivity in ((200, 600), (12800, 1200), (51200, 1400), (100, 500), (1000, 830)):
        assert (c.read(sensitivity), c.read(sensitivity)) == (0, 1) and c.text() == str(number)
    c.read(700, 1, (33, 67, -100)); assert c.text() == '400'         # the sum counts, as in the original
    for c.setting in range(7):
        assert c.text() == '400'

def test_every_sensitivity_as_the_firmware_shows_it(built):
    """Against the text of a fixed exposure, for which the original's own functions do the rounding."""
    c, original = Camera(), Camera(ours=False)
    for v in range(300, 1420, 3):
        c.read(v, held=1); number = original.run(0xd02ad4, v)
        original.fixed(number); assert c.text() == original.text() == str(number), v

def test_a_set_number_and_a_fixed_exposure_are_the_originals(built):
    c, original = Camera(), Camera(ours=False)
    c.read(460)                                                         # ISO 80, which can't be set
    for c.setting in [*range(7, 35), 0xffffffff]:
        original.setting = c.setting; assert c.text() == original.text() != '80', c.setting
    c.setting = 5; c.read(766, held=1); c.fixed(500)
    assert c.text() == '500'
    c.fixed(500, pressed=0); assert c.text() == '640'                   # half pressed with SHUTTER AE off: read as fixed, but the original would show the limit

@pytest.mark.parametrize('sensitivity, held', [(0, 0), (-1, 255), (299, 0), (1420, 0), (-10240, 0), (700, 2), (700, 255), (32767, 1)])
def test_no_reading(built, sensitivity, held):
    c = Camera()
    assert c.read(sensitivity, held) == 0 and c.text() == '6400'
    c.read(766); assert c.read(sensitivity, held) == 0 and c.text() == '640'
    c.ms += 2000; assert c.text() == '6400'                             # it does not keep the old one young

def test_old(built):
    c = Camera(); c.read(766); c.ms += 2000
    assert c.text() == '640'
    c.ms += 1; assert c.text() == '6400'
    assert c.read(766) == 1 and c.text() == '640'

def test_a_reading_that_comes_after_the_look_at_the_clock(built):
    """on_exposure may run between the clock and the state in on_text: the reading is then newer than the time."""
    c = Camera(); c.read(766); c.ms -= 1
    assert c.text() == '640'

def test_no_reading_at_all(built):
    c = Camera()
    c.run(c.sym['on_exposure'], 0); assert c.stored == [(0, 0)] and not c.drawn and c.text() == '6400'
    assert c.run(c.sym['on_text'], 0) == 0

def test_steady_light_is_drawn_once(built):
    c = Camera(); c.read(740)
    assert sum(c.read(v) for v in (748, 751, 749, 752, 830, 747, 830, 740) * 30) == 0

def test_writes_only_its_own(built):
    c, writes = Camera(), set()
    c.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda uc, kind, at, n, *_: writes.add(at))
    for v in 766, 767, 900: c.read(v)
    c.text()
    assert {a for a in writes if not STACK - 0x100 <= a < STACK and not OUT <= a < OUT + 6 and not c.sym['STATE'] <= a < c.sym['STATE'] + 20} == set()
    assert min(a for a in writes if a > STACK - 0x100) >= STACK - 128

def test_cost(built):
    c, original = Camera(), Camera(ours=False)
    c.read(766); original.read(766)
    c.read(766); original.read(766); reading = c.count - original.count
    c.text(); original.text(); print('a reading', reading, 'a text', c.count, 'original', original.count)
    assert reading < 150 and c.count - original.count < 250

def test_a_wrong_stock_word_is_refused(built):
    symbols = {n: int(a, 16) for a, _, n in (l.split() for l in open(os.path.join(BUILT, 'mod-iso.sym')))}
    for name, k in ('exposure', 0), ('text', 0), ('text', 1):
        f = copy.deepcopy(FACTS); f['hooks'][name]['stock'][k] = '0xe3a00000'
        with pytest.MonkeyPatch.context() as m, pytest.raises(ValueError, match='stock word|unexpected word'):
            m.setattr(built, 'facts', lambda mod, real=built.facts: f if mod == 'iso' else real(mod)); built.changes()
    assert hooks.changes(FACTS, symbols, built.jump).keys() == {0x16058e8, 0x24f9d5c, 0x24f9d60}
