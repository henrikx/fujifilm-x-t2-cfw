"""FORMAT stops once at the card the camera was started from (mods/formatguard/, docs/format-guard.md): the logic on the PC; the built layer in Unicorn with the camera's rights (tests/rights.py, by tests/conftest.py); the changes of the firmware. The
whole camera: emulator/formatguard.py. Needs LONG_FILE=1 MODS="iso highlight zebra log startwarn formatguard" all/build.sh; ALL_BUILT names another build of these mods."""
import importlib.util, os, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-log-warn-format-long')
sys.path[:0] = [os.path.join(ROOT, 'mods'), os.path.dirname(__file__)]
import hooks, rights
MOD = os.path.join(ROOT, 'mods', 'formatguard')
FACTS, WARN, LOG = (hooks.load(os.path.join(ROOT, 'mods', n, 'xt2-441.json')) for n in ('formatguard', 'startwarn', 'log'))
V = {n: hooks.number(d['is']) for n, d in FACTS['values'].items()} | {n: hooks.number(d['at']) for n, d in FACTS['functions'].items()}

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror formatguard.c test.c -o /tmp/t && /tmp/t'
    run = ['bash', '-c', f'cd {MOD} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{MOD}:/src:ro', '-w', '/src', 'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True)
    assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'formatguard.h', 'formatguard.c':
        text = open(os.path.join(MOD, name)).read()
        assert '0x' not in text and 'fuji' not in text.lower() and 'x-t' not in text.lower()

def test_the_drawing_is_shared():
    left_out = hooks.instead({'formatguard': FACTS, 'startwarn': WARN, 'log': LOG})
    assert {x for x in left_out if x[0] != 'log'} == {('startwarn', 0x24c66b4), ('startwarn', 0x24c66b8)}

unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R11, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A7
if not os.path.exists(os.path.join(BUILT, 'mod-formatguard.bin')):
    pytest.skip('run LONG_FILE=1 MODS="iso highlight zebra log startwarn formatguard" all/build.sh first', allow_module_level=True)
with pytest.MonkeyPatch.context() as m:                                 # all/files.py for this build, by itself: other tests in the same run use it for another one
    m.setenv('ALL_BUILT', BUILT); m.setenv('LONG_FILE', '1'); m.syspath_prepend(os.path.join(ROOT, 'all'))
    before = sys.modules.pop('make', None)
    spec = importlib.util.spec_from_file_location('files_for_formatguard', os.path.join(ROOT, 'all', 'files.py'))
    FILES = importlib.util.module_from_spec(spec); spec.loader.exec_module(FILES)
    sys.modules.pop('make', None)
    if before: sys.modules['make'] = before
SYM = FILES.symbols('mod-formatguard')
SEGMENTS = {0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
STACK, END, RETURN, THEN, WORD = 0x2e00000, 0x2f00000, 0xe12fff1e, 0x2f00100, 0x1954af0
ORDER, DRAWN, ORDERED = 0xced7e8, 0x24c66b4, 0xced7f0
OURS, OTHER = bytes.fromhex('aa0178563412103054524956434dfe00'), bytes.fromhex('aa0178563512103054524956434dfe00')

class Camera:
    def __init__(s, card=OURS):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
        uc.mem_map(0x20000, 0x2fe0000)                                  # nothing below: a pointer that is 0 stops the test
        for at, name in SEGMENTS.items(): uc.mem_write(at, open(os.path.join(ROOT, 'work', name), 'rb').read())
        uc.mem_write(SYM['CODE'], FILES.read('mod-formatguard.bin'))
        for at, (old, new) in hooks.changes(FACTS, SYM, FILES.jump).items():
            assert struct.unpack('<I', uc.mem_read(at, 4))[0] == old; uc.mem_write(at, struct.pack('<I', new))
        s.ms, s.calls, s.texts, s.screens, s.depth = 5000, [], [], [], 1
        reg = uc.reg_read
        def text():
            d = bytes(uc.mem_read(reg(UC_ARM_REG_R0), 84)); assert d[:8] == bytes(8) and d[12:16] == b'\x0d\0\0\0' and d[0x48:] == bytes(12)
            x, y, *_, w, h = struct.unpack_from('<8h', d, 16); assert x >= 0 and x + w <= 640 and y > 264 and y + h <= 436        # below the rows, also in the viewfinder
            s.texts.append(bytes(uc.mem_read(struct.unpack_from('<I', d, 8)[0], 40)).split(b'\0')[0].decode())
        def give(at, name, does=lambda: 0):
            uc.mem_write(at, struct.pack('<I', RETURN))
            uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, a, n, d: (s.calls.append(name), uc.reg_write(UC_ARM_REG_R0, (does() or 0) & 0xffffffff), uc.reg_write(UC_ARM_REG_R1, 0xdeadbeef)), begin=at, end=at)
        for name, does in ('CLOCK_MS', lambda: s.ms), ('ELEMENT', text), ('SCREEN', lambda: s.screens.append(reg(UC_ARM_REG_R0))), ('DEPTH', lambda: s.depth), ('QUESTION', lambda: -1): give(V[name], name, does)
        give(SYM['S_on_drawn'], 'startwarn'); give(THEN, 'then', lambda: s.calls.append(reg(UC_ARM_REG_R0)))
        def goes_on():
            """Back in the firmware behind its first two words, push {fp, lr} and add fp, sp, #4: all as if we had not been there."""
            assert [reg(r) for r in (UC_ARM_REG_SP, UC_ARM_REG_R11)] == [STACK - 8, STACK - 4] and struct.unpack('<2I', uc.mem_read(STACK - 8, 8)) == (0xbbbbbbbb, END)
            assert [reg(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)] == s.given; s.went_on = True
        give(ORDERED, 'ordered', goes_on); give(DRAWN + 8, 'drawn', goes_on)
        uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda uc, kind, at, n, v, d: s.writes.append(at))
        s.writes = []; s.set(LIST=V['FORMAT_LIST'], MENU_OPEN=1, MENU_STATE=3, ROW_NOW=0); s.card(card); s.drawn(); s.drawn()
    def set(s, **to):
        for n, v in to.items(): s.uc.mem_write(V[n], struct.pack('<' + {'MENU_OPEN': 'B', 'MENU_STATE': 'H'}.get(n, 'I'), v))
    def card(s, number): s.uc.mem_write(V['CARD'], number)
    def run(s, at, r0=0x11111111, r1=0):
        s.calls.clear(); s.texts.clear(); s.screens.clear(); s.writes.clear()
        s.given, s.went_on = [r0, r1, 0x22222222, 0x33333333], False
        for r, v in *zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), s.given), (UC_ARM_REG_R4, 0x44444444), (UC_ARM_REG_R11, 0xbbbbbbbb), (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, END): s.uc.reg_write(r, v)
        s.uc.emu_start(at, END, count=20000)
        assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_R4) == 0x44444444
        if not s.went_on: assert (s.uc.reg_read(UC_ARM_REG_SP), s.uc.reg_read(UC_ARM_REG_R11)) == (STACK, 0xbbbbbbbb)
        ours = lambda w: SYM['STATE'] <= w < SYM['STATE_END'] or SYM['line'] <= w < SYM['line'] + 84
        assert all(ours(w) or STACK - 256 <= w < STACK + 32 for w in s.writes), [hex(w) for w in s.writes]
        r = s.uc.reg_read(UC_ARM_REG_R0); return r - (r >> 31 << 32)
    def drawn(s):
        s.run(DRAWN); assert s.calls[0] == 'startwarn' and s.calls[-1] == 'drawn'; return bool(s.texts)
    def press(s, ms=1000):
        """1: the question comes"""
        s.ms += ms; r = s.run(struct.unpack('<I', s.uc.mem_read(WORD, 4))[0])
        assert (r, 'QUESTION' in s.calls, len(s.screens)) in ((-1, True, 0), (0, False, 1)); return r == -1
    def order(s, drive=ord('A'), then=THEN):
        """1: it goes on to the firmware"""
        s.run(ORDER, then, drive); on = 'ordered' in s.calls
        assert s.calls == (['ordered'] if on else ['then', 1] if then else []); return on

def test_two_presses_and_the_order():
    s = Camera(); assert not s.drawn()
    assert not s.press() and s.screens == [0x407] and s.drawn() and s.texts[0].startswith('THIS CARD') and len(s.texts) == 3
    assert not s.press(100) and s.press() and s.drawn()
    s.set(MENU_STATE=10); assert not s.drawn()
    s.set(MENU_STATE=11); assert not s.drawn()
    assert s.order(); assert s.order() and s.press()

def test_a_second_press_before_the_text_was_drawn():
    s = Camera(); assert not s.press() and not s.press() and not s.press() and not s.order()
    assert s.drawn() and s.press()

def test_these_run_with_the_camera_s_rights():
    """tests/conftest.py puts them on for every test (tests/rights.py)."""
    s = Camera(); assert unicorn.Uc.emu_start is not rights.real
    may = lambda at: next(m for a, b, m in s.uc.mem_regions() if a <= at <= b)
    assert [may(at) for at in (V['CARD'], ORDER, SYM['CODE'], V['MENU_STATE'], 0x1188000)] == [3, 5, 7, 3, 0]

@pytest.mark.parametrize('away', [dict(MENU_OPEN=0), dict(LIST=0xea756c), dict(LIST=0), dict(ROW_NOW=1), dict(MENU_STATE=0)])
def test_forgotten(away):
    s = Camera(); assert not s.press() and s.drawn()
    s.set(**away); assert not s.drawn()
    s.set(LIST=V['FORMAT_LIST'], MENU_OPEN=1, MENU_STATE=3, ROW_NOW=0); assert not s.drawn() and not s.press() and s.drawn() and not s.order()

def test_the_other_slot():
    s = Camera(); s.set(ROW_NOW=1); assert s.press() and s.order(ord('B')) and s.order(0x4142) and not s.order()

def test_another_card():
    s = Camera(); s.card(OTHER); assert s.press() and s.order()
    s.card(OURS); assert not s.press() and not s.order()
    for k in range(16):
        s.card(OURS[:k] + bytes([OURS[k] ^ 0x10]) + OURS[k + 1:]); assert s.press(), k

def test_no_card_was_read():
    s = Camera(bytes(16)); assert s.press() and s.order()

def test_an_order_from_elsewhere():
    s = Camera(); assert not s.order() and not s.order(then=0) and not s.order(0xffffff41)

def test_the_screen_of_a_deeper_list():
    s = Camera(); s.depth = 3; assert not s.press() and s.screens == [0x457]

def test_changes():
    new = FILES.changes(); word = lambda at: next(c[at][1] for c in new if at in c)
    assert word(WORD) == SYM['on_question'] and word(ORDER + 4) == SYM['entry_order'] and word(DRAWN + 4) == SYM['entry_drawn']
    assert SYM['CODE_END'] == FILES.symbols('page')['CODE'] and SYM['CODE'] - FILES.STACKS_END >= 0xc00          # docs/room.md
