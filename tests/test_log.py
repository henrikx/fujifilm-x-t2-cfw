"""The log on the card (mods/log/, docs/card-log.md): the logic on the PC; our code with a made-up camera in Unicorn. What it writes is read by log/read_state.py.
The whole camera: all/try_log.py, all/try_log_raw.py, store/try_store.py log. Needs MODS="iso highlight zebra log" LONG_FILE=1 all/build.sh, or ALL_BUILT."""
import os, random, re, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-log-long')
FOLDER = os.path.join(ROOT, 'mods', 'log')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('mods', 'log', 'all')]
import hooks, read_state, rights
FACTS = hooks.load(os.path.join(FOLDER, 'xt2-441.json'))
V = {n: v['is'] if isinstance(v['is'], int) else int(v['is'], 16) for n, v in FACTS['values'].items()}
F = {n: int(v['at'], 16) for n, v in FACTS['functions'].items()}
def text_of(*path):
    with open(os.path.join(ROOT, *path)) as f: return f.read()

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror log.c test.c -o /tmp/log-t && /tmp/log-t'
    run = ['bash', '-c', f'cd {FOLDER} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{FOLDER}:/src:ro', '-w', '/src',
                                                                              'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True); assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'log.h', 'log.c':
        t = text_of('mods', 'log', name); assert '0x' not in t and 'fuji' not in t.lower()

def fields(t):
    """The 32 bit fields of a C struct's body in turn: {name: word}."""
    out, at = {}, 0
    for d in re.sub(r'/\*.*?\*/', '', t, flags=re.S).split(';')[:-1]:
        d = re.sub(r'^\s*(volatile\s+)?(uint32_t|int32_t|int)\s+', '', d)
        for name in re.findall(r'\w+(?:\[[^]]+\])*', d):
            n = 1
            for x in re.findall(r'\[([^]]+)\]', name): n *= {'COLOURS': 3, 'ZONES': 64, 'WORDS': 192}[x]
            out[name.split('[')[0]] = at; at += n
    return out, at

def test_the_places_in_the_memory_of_the_others():
    t, own = text_of('mods', 'highlight', 'ours.c'), text_of('mods', 'log', 'ours.c')
    plan = fields(re.search(r'static struct \{ [^\n]*\n(((?!^\}).)*)^\} plan;', t, re.S | re.M)[1]); fresh = fields(re.search(r'static struct \{ [^\n]*full = 0:[^\n]*\n(((?!^\}).)*)^\} fresh;', t, re.S | re.M)[1])
    assert plan == (dict(good=0, own=1, aperture=2, ms=3, photo=4, sensitivity=5, shutter=6, place=7), 8) and 'enum { GOOD, OWN, PLAN_APERTURE, PLAN_MS, PHOTO, SENSITIVITY, SHUTTER, PLACE };' in own
    assert fresh == (dict(full=0, count=1, all=193, ms=196, brighter=197), 198) and 'COUNT = 1, ALL = COUNT + FM_Highlight_COLOURS * FM_Highlight_ZONES, COUNTED = ALL + FM_Highlight_COLOURS, BRIGHTER' in own
    assert 'struct numbers { uint32_t sum[WORDS], count[WORDS]; };' in t and re.search(r'WORDS = COLOURS \* ZONES', t)
    shared = re.search(r'^struct shared \{\n(.*?)^\};', text_of('ultratrack', 'follow', 'follow.h'), re.S | re.M)[1]
    names = re.findall(r'\b(\w+)(?=[,;])', re.sub(r'/\*.*?\*/', '', shared.split('volatile struct')[0], flags=re.S)); assert names[:7] == ['pressed', 'rescanned', 'missed', 'sure', 'active', 'choice', 'followed'], names

unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A7
if not os.path.exists(os.path.join(BUILT, 'mod-log.bin')):
    pytest.skip('run MODS="iso highlight zebra log" LONG_FILE=1 all/build.sh first', allow_module_level=True)
def symbols(name): return {n: int(a, 16) for a, _, n in (l.split() for l in text_of(BUILT, name + '.sym').splitlines())}
def binary(name):
    with open(os.path.join(BUILT, name + '.bin'), 'rb') as f: return f.read()
SYM, HIGH, ZEBRA = symbols('mod-log'), symbols('mod-highlight'), symbols('mod-zebra')
STACK, END, NEW, TABLE = 0x3100000, 0x3200000, 0x3201000, 0x3202000
TASK, MESSAGE, TIMED_OUT = 0x86, 0x3000100, -50
RING, NAMES, SLOT = 0x9ae7c0, 0x98d200, 0x100000                # the firmware's own, read in its code (docs/card-log.md), not taken from the facts
REGS = UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

def test_nothing_can_reach_the_flash():
    """As for the other mods, tests/test_zebra.py: it jumps within itself, to the functions its facts name, to hook_text of menu/, and back into what it hooks. The setting is stored by the firmware."""
    code = binary('mod-log'); known = set(F.values()) | {symbols('menu')['hook_text'], V['ROW_VALUE']}; flash = {0xce3da4, 0xce3f28, 0xce3d40, 0xce457c}; assert not known & flash
    assert not flash & set(struct.unpack(f'<{len(code) // 4}I', code[:len(code) // 4 * 4]))
    jumps = [int(m[1], 16) for m in re.finditer(r'\tbl?(?:eq|ne|cs|cc|mi|pl|hi|ls|ge|lt|gt|le)?\t([0-9a-f]+) ', text_of(BUILT, 'mod-log.asm'))]
    assert len(jumps) > 100 and all(SYM['CODE'] <= to < SYM['CODE'] + len(code) or to in known for to in jumps)

def test_zebra_waits_through_it_and_is_the_same_else():
    t = text_of(BUILT, 'mod-zebra.asm'); assert re.search(r'\tbl?x?\t%x ' % SYM['log_receive'], t) or re.search(r'mov\tr\d+, #%d\t' % SYM['log_receive'], t); assert '%08x' % F['RECEIVE'] not in t and 'cefb60' not in t

def test_what_is_changed_in_the_firmware():
    assert {int(d['at'], 16) for d in FACTS['words']} == {0xe9d5b4} | set(range(0xea5904, 0xea5934, 4)) and len(FACTS['hooks']) == 1

class Camera:
    """slow: the card's answers come only with s.answer()."""
    def __init__(s, on=True, slow=False):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7); uc.mem_map(0, 0x3c00000); uc.reg_write(UC_ARM_REG_CPSR, 0x13)
        uc.mem_write(SYM['CODE'], binary('mod-log'))
        s.lens = dict(PLACES=lambda *_: 19, ZOOMS=lambda *_: 2, ZOOM=lambda *_: 1, TABLE=lambda p, z: 1667 + 1000 * p // 3 + z, APERTURE=lambda p, z: 180 + 100 * p // 3)       # what they really give: tests/test_highlight.py
        s.ms, s.calls, s.waits, s.writes, s.low, s.file, s.asked, s.error, s.slow, s.each, s.messages = 5000, [], [], [], STACK, None, [], {}, slow, None, []
        s.put(V['FILES'], TABLE); s.put(TABLE + V['NEW_FILE'], NEW); s.settings = {V['PROPERTY']: 0 if on else 1}; s.row = V['ROW_VALUE']
        s.put(V['LOADED'], 0xf7aa001e); s.switch(on); s.byte(V['STATE_LIVE'], 4)
        for name, at in (F | {'NEW': NEW, 'END': END}).items():
            s.put(at, 0xe12fff1e)
            if name != 'END': uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_, name=name: s.firmware(name), begin=at, end=at)
        def write(uc, access, at, size, value, _):
            if STACK - 0x4000 <= at < STACK: s.low = min(s.low, at)
            else: s.writes.append((at, size))
        uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, write)
    def put(s, at, v): s.uc.mem_write(at, struct.pack('<I', v & 0xffffffff))
    def byte(s, at, v): s.uc.mem_write(at, bytes([v]))
    def word(s, at): return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def name(s, at): return bytes(s.uc.mem_read(at, 40)).split(b'\0')[0]
    def switch(s, on):
        for at in V['SWITCH'], V['SWITCH_KEPT']: s.byte(at, 0 if on else 1)
    def firmware(s, name):
        r = [s.uc.reg_read(k) for k in REGS]; back = 0
        if name == 'CLOCK_MS': back = s.ms
        elif name == 'RECEIVE':
            s.waits.append(tuple(r[:3])); back = TIMED_OUT
            if s.messages and s.messages[0] - s.ms <= r[2]: s.ms, back = max(s.ms, s.messages.pop(0)), 0
            else: s.ms += r[2]
        elif name == 'GET': back = s.settings[r[0]] | 0xab00
        elif name == 'SET': s.settings[r[0]] = r[1]; s.calls.append((name, *r[:3]))
        elif name == 'TICKED': back = s.row
        elif name in s.lens: back = s.lens[name](r[0], r[1])
        elif name == 'FLUSH': s.calls.append((name, r[0], r[1]))
        else:
            s.calls.append((name, s.ms, s.name(r[1]) if name in ('OPEN_FILE', 'NEW') else r[1]))
            data = bytes(s.uc.mem_read(r[3], r[2])) if name == 'WRITE_FILE' else None
            s.asked.append((name, r[0], r[2], data))
        s.uc.reg_write(UC_ARM_REG_R0, back & 0xffffffff)
    def call(s, at, *args, sp=STACK):
        for r, v in zip(REGS, args): s.uc.reg_write(r, v & 0xffffffff)
        s.uc.reg_write(UC_ARM_REG_SP, sp); s.uc.reg_write(UC_ARM_REG_LR, END); s.uc.emu_start(at, END, count=400000); assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_SP) == sp
        v = s.uc.reg_read(UC_ARM_REG_R0); return v - (v >> 31 << 32)
    def answer(s):
        """The firmware's task for files answers what was asked, on another stack."""
        while s.asked:
            name, then, n, data = s.asked.pop(0); e = s.error.get(name, 0)
            if name == 'OPEN_FILE': args = (e, 0) if e else (6, 0) if s.file is None else (0, 77)
            elif name == 'NEW':
                args = (e, 0) if e else (0, 77)
                if not e: s.file = b''
            elif name == 'WRITE_FILE':
                args = (e, 0) if e else (0, n)
                if not e: s.file += data
            else: args = (e, 0)
            s.call(then, *args, sp=STACK - 0x2000)
    def go(s, ms):
        """The histogram's task: mods/zebra/ waits 250 ms at a time."""
        end = s.ms + ms
        while s.ms < end:
            s.call(SYM['log_receive'], TASK, MESSAGE, 250)
            if not s.slow: s.answer()
            if s.each: s.each()
    def menu(s): s.byte(V['MENU_OPEN'], 1); s.go(1000); s.byte(V['MENU_OPEN'], 0); s.go(500)
    def picture(s, n=0, name=b'A:\\DCIM\\100_FUJI\\DSCF0012.JPG', slot=0):
        """As 0x954130 puts it into the ring of the card's own driver, which has 0x600 places (0x9541dc)."""
        ring = RING + SLOT * slot; end = s.word(ring); s.uc.mem_write(NAMES + SLOT * slot + 0x58 * end, name + b'\0'); s.put(ring, (end + 1) % 0x600)
    def saved(s, slot=0): s.put(RING + SLOT * slot + 4, s.word(RING + SLOT * slot))
    def command(s, slot=0):
        """A step of a file that is written piece by piece (film): 10 places (0x951320), behind the pictures' ring of the same driver."""
        ring = RING + SLOT * slot + 8; end = s.word(ring); s.uc.mem_write(0x9ae1f8 + SLOT * slot + 0x68 * end, b'\x07' * 0x60); s.put(ring, (end + 1) % 10)
    def commanded(s, slot=0): s.put(RING + SLOT * slot + 12, s.word(RING + SLOT * slot + 8))
    def dearest(s, what):
        """(what it gives, instructions of the dearest look during it): from one wait of the firmware's to the next."""
        n, most = [0], [0]
        def count(uc, at, size, _):
            n[0] += 1
            if at == F['RECEIVE']: most[0] = max(most[0], n[0]); n[0] = 0
        h = s.uc.hook_add(unicorn.UC_HOOK_CODE, count); out = what(); s.uc.hook_del(h); return out, most[0]
    def records(s):
        good, bad = read_state.read(s.file or b''); assert s.file is None or not bad, bad; return good if s.file else []
    def only_own(s): assert all(SYM['STATE'] <= at and at + n <= SYM['STATE_END'] for at, n in s.writes); assert STACK - s.low < 0x2000 + 700
    def text(s, m=V['ROW_TEXT']):
        at = s.call(SYM['log_text'], m); return at and bytes(s.uc.mem_read(at, 80)).decode('utf-16-le').split('\0')[0]

def test_off_it_only_hands_on():
    """The same question, the same answer, and not a byte written but on the stack: whatever happens."""
    c = Camera(on=False); c.messages = [5100]
    assert c.call(SYM['log_receive'], TASK, MESSAGE, 250) == 0 and c.ms == 5100; assert c.call(SYM['log_receive'], TASK, MESSAGE, 0xffffffff) == TIMED_OUT
    assert c.waits == [(TASK, MESSAGE, 250), (TASK, MESSAGE, 0xffffffff)]
    c.ms = 6000; c.menu(); c.picture(); c.go(1000); c.saved(); c.go(1000)
    assert not c.writes and not c.calls and not any(c.uc.mem_read(SYM['STATE'], SYM['STATE_END'] - SYM['STATE'])); assert c.text() == 'SAVE LOG TO CARD'

@pytest.mark.parametrize('at, v', [(V['LOADED'], 0), (V['SWITCH'], 1), (V['SWITCH_KEPT'], 1), (V['SWITCH'], 255)])
def test_off_until_the_settings_are_there_and_both_say_so(at, v):
    c = Camera(); (c.put if at == V['LOADED'] else c.byte)(at, v); c.menu(); assert not c.writes and not c.calls

def test_a_message_goes_on_at_once_and_the_wait_is_as_long():
    c = Camera(); c.messages = [5000 + 130]; assert c.call(SYM['log_receive'], TASK, MESSAGE, 250) == 0 and c.ms == 5130
    begin = c.ms; assert c.call(SYM['log_receive'], TASK, MESSAGE, 250) == TIMED_OUT and 250 <= c.ms - begin <= 290
    begin = c.ms; assert c.call(SYM['log_receive'], TASK, MESSAGE, 10) == TIMED_OUT and c.ms - begin == 10
    assert all(w[:2] == (TASK, MESSAGE) and 0 < w[2] <= 40 for w in c.waits); c.only_own()

def test_the_menu_makes_one_record_with_what_was_before_it():
    c = Camera(); c.uc.mem_write(HIGH['marks'] + 4, struct.pack('<I', 1)); c.put(HIGH['plan'], 1); c.put(HIGH['plan'] + 16, -900)
    c.uc.mem_write(V['LIVE_SHUTTER'], struct.pack('<2h', 1500, 640)); c.byte(V['ALERT_WISH'], 1); c.go(3000); assert not c.calls
    c.uc.mem_write(HIGH['given'], struct.pack('<2I', 2, c.ms) + struct.pack('<192H', *range(1, 193)))
    c.put(HIGH['fresh'] + 4 * 194, 1000); c.uc.mem_write(HIGH['fresh'] + 4 * 65, struct.pack('<64I', *range(1000, 936, -1))); c.put(HIGH['fresh'] + 4 * 196, c.ms); c.put(HIGH['fresh'] + 4 * 197, 1)
    c.byte(V['SETTINGS'] + V['RAW_RECORDED'], 1); c.menu(); r, = c.records()
    assert (r['event'][0]['kind'], r['event'][0]['look']['why'], r['event'][0]['look']['darker'], r['number']) == ('ASKED', 1, -40, 1) and len(r['event']) == 1
    assert r['share'] == {k: list(range(1 + 64 * n, 65 + 64 * n)) for n, k in enumerate('RGB')} and r['last'] == [10 * k for k in range(64)] and r['count']['BRIGHT'] == 1 and r['set']['RAW'] == 1
    assert 'brighter than the photo' in read_state.why(r); assert [x[0] for x in c.calls] == ['FLUSH', 'OPEN_FILE', 'NEW', 'WRITE_FILE', 'CLOSE_FILE'] and c.calls[1][2] == b'A:\\XT2STATE.TXT'
    c.go(5000); assert len(c.records()) == 1 and c.text() == 'SAVE LOG TO CARD, 1 SAVED'; c.menu(); assert [x['number'] for x in c.records()] == [1, 2] and [x[0] for x in c.calls][5:] == ['FLUSH', 'OPEN_FILE', 'WRITE_FILE', 'CLOSE_FILE']; c.only_own()

def test_the_photo_s_exposure_and_the_lens():
    """The exposure as mods/highlight/ got it, whatever message lies at 0x1c21ac4 now; and the numbers by which the two apertures are compared."""
    c = Camera(); c.uc.mem_write(HIGH['plan'] + 20, struct.pack('<2iI', 600, 850, 1)); c.uc.mem_write(V['LIVE_SHUTTER'], struct.pack('<2hB', 715, 600, 9)); r = random.Random(1); c.each = lambda: c.uc.mem_write(0x1c21ac4, r.randbytes(36))
    c.go(3000); c.menu(); r, = c.records(); assert all((x['photo_iso'], x['photo_time'], x['photo_aperture'], x['live_aperture']) == (600, 850, 1, 9) for x in r['rest'])
    assert r['lens'] == dict(PLACES=19, ZOOMS=2, ZOOM=1, PHOTO=1, LIVE=9, AVPHOTO=213, AVLIVE=480) and r['table'] == [1668 + 1000 * p // 3 for p in range(19)] and r['effect'] == [180 + 100 * p // 3 for p in range(19)]
    assert 'photo f/2.0, live view f/5.0: the photo gets +2.67 stops' in read_state.show(r), read_state.show(r); c.only_own()
    c = Camera(); c.lens |= dict(PLACES=lambda *_: 31, TABLE=lambda *_: 0, APERTURE=lambda *_: 73); c.uc.mem_write(HIGH['plan'] + 28, struct.pack('<I', 40)); c.go(1000); c.menu(); assert 'WHICH CAN NOT BE' in read_state.show(c.records()[0])

def test_what_was_odd_and_the_faults():
    """struct FM_Highlight_Log of mods/highlight/: nothing odd is said, too; then the last odd result, the first and the last fault."""
    c = Camera(); c.go(500); c.menu(); r, = c.records(); assert r['failed'] == dict(FAULTS=0, ODD=0, AWAY=0, FAILS=0) and not {'first', 'fault', 'odd'} & set(r)
    def odd(ms, form, *w): return struct.pack('<8I', ms, form, *w)
    old, new = odd(c.ms - 4000, 0x24 << 24 | 372 << 12 | 102, 4095, 9, 18, 32, 30, 0), odd(c.ms, 0x26 << 24 | 186 << 12 | 123, 0, 8, 500, 64, 64, 64)
    c.uc.mem_write(HIGH['odds'], struct.pack('<2I', 7, 2) + new + old + new); c.put(HIGH['turns'] + 4 * 25, 2); c.put(HIGH['turns'] + 4 * 22, 1); c.go(500); c.menu(); r = c.records()[1]
    assert r['failed'] == dict(FAULTS=2, ODD=7, AWAY=1, FAILS=2) and r['odd'] == r['fault'] and {k: v for k, v in r['first'].items() if k != 'MS'} == dict(MODE=36, WIDE=372, HIGH=102, LIMIT=4095, R=32, G=30, B=0, CALM=9, GAP=18)
    assert r['fault']['MS'] - r['first']['MS'] == 4000 and -2000 < r['fault']['MS'] < 0 and (r['fault']['MODE'], r['fault']['WIDE'], r['fault']['HIGH'], r['fault']['GAP']) == (38, 186, 123, 500); assert 'the first fault' in read_state.show(r); c.only_own()

def test_the_build_is_named():
    c = Camera(); c.go(100); c.put(SYM['BUILD_SUM'], 0xdeadbeef); c.menu(); assert c.records()[0]['build'] == 0xdeadbeef

def test_a_photo_and_not_while_it_is_being_saved():
    c = Camera(); c.go(2000); c.byte(V['STATE_LIVE'], 8); c.go(500); c.byte(V['STATE_LIVE'], 1); c.picture(); c.picture(name=b'A:\\DCIM\\100_FUJI\\DSCF0012.RAF'); c.go(4000); assert not c.calls
    c.saved(); c.go(1000); assert not c.calls, 'live view is not back'
    c.byte(V['STATE_LIVE'], 3); back = c.ms; c.go(1000); r, = c.records(); e, = r['event']
    assert (e['kind'], e['folder'], e['file'], e['files']) == ('PHOTO', 100, 12, 3) and c.calls[1][1] - back >= 260; assert e['look']['live'] == 4; c.only_own()

def test_a_series_is_one_record():
    c = Camera(); c.go(1000)
    for n in range(1, 31): c.picture(name=b'A:\\DCIM\\123ABCDE\\_DSF%04d.JPG' % n); c.go(250)
    c.saved(); c.go(2000); r, = c.records(); assert [x['file'] for x in r['event']] == list(range(1, 25)) and r['more'] == 6 and {x['folder'] for x in r['event']} == {123}
    c.only_own()

@pytest.mark.parametrize('letter', (b'A', b'B'))
def test_a_photo_on_card_2(letter):
    """The other card has a driver and a ring of its own. Our writing waits for it, too."""
    c = Camera(); c.go(1000); c.picture(name=letter + b':\\DCIM\\100_FUJI\\DSCF0040.RAF', slot=1); c.go(2000); assert not c.calls
    c.saved(1); c.go(1000); r, = c.records(); e, = r['event']; assert (e['kind'], e['folder'], e['file'], e['files']) == ('PHOTO', 100, 40, 32); c.only_own()

def test_both_cards_have_the_same_photo():
    c = Camera(); c.go(1000); c.picture(); c.picture(slot=1); c.go(200); c.saved(); c.saved(1); c.go(1000); r, = c.records(); e, = r['event']; assert (e['file'], e['files']) == (12, 17)

@pytest.mark.parametrize('slot', (0, 1))
def test_the_ring_of_the_pictures_begins_again(slot):
    c = Camera(); ring = RING + SLOT * slot; c.uc.mem_write(NAMES + SLOT * slot, b'A:\\DCIM\\199_FUJI\\DSCF0999.JPG'.ljust(0x58, b'\0') * 0x600)
    c.put(ring, 0x5fd); c.saved(slot); c.go(500)
    def photos():
        for n in range(6): c.picture(name=b'A:\\DCIM\\100_FUJI\\DSCF%04d.JPG' % (n + 1), slot=slot)
        c.saved(slot); c.go(1000); return c.records()
    (r,), most = c.dearest(photos); assert [x['file'] for x in r['event']] == [1, 2, 3, 4, 5, 6] and r['more'] == 0; assert c.word(ring) == 3; c.only_own(); print('dearest look', most)

@pytest.mark.parametrize('slot', (0, 1))
def test_film_is_no_photo(slot):
    """The queue of 10 behind it says that something is being written, no more."""
    c = Camera(); c.uc.mem_write(NAMES, b'A:\\DCIM\\199_FUJI\\DSCF0999.JPG'.ljust(0x58, b'\0') * 0x600); c.go(500)
    def film():
        for n in range(25): c.command(slot); c.go(80); c.commanded(slot); c.go(80)
        c.go(2000)
    _, most = c.dearest(film); assert not c.calls and most < 6000, most
    c.command(slot); c.menu(); c.go(1000); assert not c.calls; c.commanded(slot); c.go(1000); r, = c.records(); assert [x['kind'] for x in r['event']] == ['ASKED']; c.only_own()

@pytest.mark.parametrize('slot', (0, 1))
@pytest.mark.parametrize('to', (0, 4, 0x400))
def test_a_ring_that_is_set_back(slot, to):
    """The firmware does so when it takes pictures out of the list again (0x9527cc): what lies behind is old."""
    c = Camera(); ring = RING + SLOT * slot; c.uc.mem_write(NAMES + SLOT * slot, b'A:\\DCIM\\199_FUJI\\DSCF0999.JPG'.ljust(0x58, b'\0') * 0x600); c.put(ring, 0x405); c.saved(slot); c.go(500)
    def back(): c.put(ring, to); c.saved(slot); c.go(1000)
    _, most = c.dearest(back); assert not c.calls and most < 6000, most
    c.picture(slot=slot); c.saved(slot); c.go(1000); r, = c.records(); assert [x['file'] for x in r['event']] == [12]

def test_many_at_once_are_cheap_and_none_is_lost():
    c = Camera(); r = random.Random(1); c.uc.mem_write(HIGH['given'], struct.pack('<2I', 2, 5000) + struct.pack('<192H', *[65535] * 192)); c.uc.mem_write(HIGH['fresh'] + 4, struct.pack('<196I', *[1] * 192, *[65535] * 3, 5000))
    def other(): c.uc.mem_write(V['LIVE_SHUTTER'], r.randbytes(4)); c.byte(V['STATE_LIVE'], r.choice((4, 7)))
    c.each = other; c.go(70000); c.each = None; c.byte(V['STATE_LIVE'], 4)
    def photos():
        for n in range(20): c.picture(name=b'A:\\DCIM\\100_FUJI\\DSCF%04d.JPG' % (n + 1)); c.picture(name=b'A:\\DCIM\\100_FUJI\\DSCF%04d.RAF' % (n + 1), slot=1)
        c.saved(); c.saved(1); c.byte(V['FILM'], 1); c.go(600)
    _, most = c.dearest(photos); print('dearest look, with a text made and all of it full', most); assert most < 130000 and c.records() == []
    _, most = c.dearest(lambda: (c.command(), c.go(1000), [c.picture(slot=k) for _ in range(20) for k in (0, 1)], c.go(1000))); print('dearest look, a text is there already', most); assert most < 12000
    c.commanded(); c.saved(); c.saved(1)
    c.byte(V['FILM'], 0); _, most = c.dearest(lambda: c.go(1000)); print('dearest look, given to the card', most); assert most < 130000
    r, = c.records(); assert [(x['file'], x['files']) for x in r['event']] == [(n + 1, 33 if n != 11 else 49) for n in range(20)]

def test_names_and_places_that_make_no_sense():
    c = Camera(); c.go(500)
    for name in b'\xff' * 60, b'', b'A:\\DCIM\\000_FUJI\\DSCF0001.JPG', b'A:\\DCIM\\100_FUJI\\DSCF0000.JPG', b'A:\\DCIM\\100_FUJI\\DSCFx001.JPG': c.picture(name=name)
    c.saved(); c.go(1000); assert not c.calls, 'no such photo'
    c.put(RING, 0xffffffff); c.saved(); c.go(500); c.put(RING, 7); c.saved(); c.go(1000); assert not c.calls; c.picture(); c.saved(); c.go(1000); assert len(c.records()) == 1; c.only_own()

def test_two_quick_photos_and_whose_the_zones_are():
    c = Camera(); given = lambda number, share: c.uc.mem_write(HIGH['given'], struct.pack('<2I', number, c.ms) + struct.pack('<192H', *[share] * 192)); given(2, 11); c.go(1000)
    c.picture(); c.go(400); given(4, 22); c.go(300); c.picture(name=b'A:\\DCIM\\100_FUJI\\DSCF0013.JPG'); c.go(300); c.saved(); c.go(1000)
    r, = c.records(); a, b = r['event']; assert r['share']['G'] == [11] * 64 and a['ms'] == r['made'] < b['ms']; text = read_state.show(r); assert 'zone numbers: only of photo 100-0012' in text, text

def test_the_zones_of_a_photo_that_had_to_wait():
    """While the record before it is at the card, no text is made: its zones are those of later."""
    c = Camera(slow=True); c.go(1000); c.menu(); c.picture(); c.saved(); c.go(3000); c.slow = False; c.go(2000); r = c.records()[1]; e, = r['event']; assert r['made'] - e['ms'] >= 2900
    assert re.search(r'zone numbers: from \d\.\d s after photo 100-0012', read_state.show(r)), read_state.show(r)

def test_shares_that_are_written_while_it_reads():
    """Odd: the other core is at it. Never one half of each."""
    c = Camera(); c.go(500); new = struct.pack('<192H', *[7] * 192); c.uc.mem_write(HIGH['given'], struct.pack('<2I', 2, c.ms) + struct.pack('<192H', *[5] * 192)); seen = []
    def write(uc, access, at, size, value, _):
        seen.append(at)
        if len(seen) == 100: uc.mem_write(HIGH['given'] + 8, new); c.put(HIGH['given'], 4)
    c.uc.hook_add(unicorn.UC_HOOK_MEM_READ, write, begin=HIGH['given'] + 8, end=HIGH['given'] + 391); c.menu(); r, = c.records(); assert r['share'] == {k: [7] * 64 for k in 'RGB'}
    c = Camera(); c.go(500); c.put(HIGH['given'], 5); c.menu(); assert len(c.records()) == 1, 'it does not wait for ever'

def test_these_run_with_the_camera_s_rights():
    c = Camera(); assert unicorn.Uc.emu_start is not rights.real; c.go(100); may = {(a, b): m for a, b, m in c.uc.mem_regions()}
    for at, want in (0x100, 0), (SYM['CODE'], 7), (SYM['STATE'], 7), (RING, 7), (F['OPEN_FILE'], 5), (F['RECEIVE'], 5), (V['LEAF_ROWS'], 1), (V['SWITCH'], 3): assert next(m for (a, b), m in may.items() if a <= at <= b) == want, hex(at)
    c.put(END + 0x100, 0xe5900000); c.put(END + 0x104, 0xe12fff1e)                  # ldr r0, [r0]; bx lr
    with pytest.raises(unicorn.UcError): c.call(END + 0x100, V['NEW_FILE'])

@pytest.mark.parametrize('none', ('the pointer', 'the function'))
def test_no_functions_for_files(none):
    c = Camera(); c.go(100); c.put(V['FILES'] if none == 'the pointer' else TABLE + V['NEW_FILE'], 0); c.menu(); c.go(5000); assert not c.records() and c.text() == 'SAVE LOG TO CARD, NOT SAVED' and all(x[0] in ('FLUSH', 'OPEN_FILE') for x in c.calls)

def test_a_card_that_does_not_answer_is_said():
    c = Camera(slow=True); c.go(100); c.menu(); assert c.text() == 'SAVE LOG TO CARD'; c.go(6000); assert c.text() == 'SAVE LOG TO CARD, NO ANSWER'
    c.answer(); c.go(300); assert c.text() == 'SAVE LOG TO CARD, 1 SAVED'; c.switch(False); assert c.text() == 'SAVE LOG TO CARD'

@pytest.mark.parametrize('where', ('OPEN_FILE', 'NEW', 'WRITE_FILE', 'CLOSE_FILE'))
def test_three_tries_and_then_it_is_said(where):
    c = Camera(); c.go(100); c.error = {where: 3}; c.menu(); c.go(5000); opened = [x[1] for x in c.calls if x[0] == 'OPEN_FILE']
    assert len(opened) == 3 and all(b - a >= 1000 for a, b in zip(opened, opened[1:])) and c.text() == 'SAVE LOG TO CARD, NOT SAVED'; assert (where == 'WRITE_FILE') == any(x[0] == 'DROP_FILE' for x in c.calls)
    c.error = {}; c.file = None; c.menu(); assert len(c.records()) == 1 and c.text() == 'SAVE LOG TO CARD, 1 SAVED'; c.only_own()

def test_an_answer_that_never_comes_and_one_that_comes_after_it_was_unticked():
    c = Camera(slow=True); c.go(100); c.menu(); assert len(c.asked) == 1; c.menu(); c.go(20000); assert len(c.asked) == 1 and len([x for x in c.calls if x[0] == 'OPEN_FILE']) == 1
    c.switch(False); c.go(500); body = bytes(c.uc.mem_read(SYM['card'], 200)); c.switch(True); c.go(500); c.menu(); assert bytes(c.uc.mem_read(SYM['card'], 200)) == body, 'the text is the card\'s until it answers'
    c.answer(); assert len(c.records()) == 1; c.slow = False; c.go(2000); assert len(c.records()) == 2; c.only_own()

def test_unticked_nothing_old_is_kept():
    c = Camera(); c.go(5000); c.picture(); c.go(300); c.switch(False); c.go(500); assert not any(c.uc.mem_read(SYM['all'], 0x900)); n = len(c.writes); c.go(5000); assert len(c.writes) == n
    c.saved(); c.switch(True); c.go(2000); assert not c.records(), 'a photo from before'; c.menu(); assert len(c.records()) == 1

def test_the_box():
    c = Camera(on=False)
    for want in 0, 1, 0: assert c.call(SYM['on_ticked']) == V['ROW_VALUE'] and c.calls[-1] == ('SET', V['PROPERTY'], want, 0)
    n = len(c.calls)
    for row in [*range(0x1c), 0xffffffff]: c.row = row; assert c.call(SYM['on_ticked']) & 0xffffffff == row
    assert len(c.calls) == n and not c.writes

def test_the_text_of_the_row_and_no_other():
    c = Camera(on=False); c.uc.mem_write(symbols('menu')['hook_text'], bytes.fromhex('0100a0e31eff2fe1')); hook = SYM['hook_log']            # mov r0, #1; bx lr
    c.uc.reg_write(UC_ARM_REG_R1, 5); assert c.call(hook, V['ROW_TEXT'], 5) == SYM['row'] and c.uc.reg_read(UC_ARM_REG_R1) == 5; assert c.call(hook, V['ROW_TEXT'] + 1, 5) == 1 and not c.text(0xc61)
    c = Camera(); c.put(SYM['turn'] + 12, 0xffffffff); assert c.text() == 'SAVE LOG TO CARD, 4294967295 SAVED'

def test_the_list_is_the_firmwares_and_one_row_more():
    c = Camera(); leaf = struct.unpack('<6I', c.uc.mem_read(SYM['LEAF'], 24)); rows = struct.unpack('<60I', c.uc.mem_read(SYM['VALUES'], 240)); assert leaf[0] == V['PROPERTY'] << 16 | 0x35d and leaf[3:] == (0xe9d5a4, V['LEAF_VALUES'], V['LEAF_ROWS'])
    assert sorted(rows[0:56:2]) == list(range(0x1c)) and rows[56:] == (V['ROW_VALUE'], SYM['LEAF'], 0x7ffffffe, 0)
    import files
    assert files.menu.original(files.menu.segments(), 0xea7624, 224) == struct.pack('<56I', *rows[:56])

@pytest.mark.parametrize('seed', range(6))
def test_whatever_stands_in_the_memory(seed):
    """Everything it reads is noise, another one each time: it writes only its own memory, the text keeps its place and can be read."""
    r = random.Random(seed); c = Camera()
    where = [(a, 4) for n, a in V.items() if 0x1000000 < a < 0x3000000 and n not in ('SWITCH', 'SWITCH_KEPT', 'LOADED', 'FILES', 'SETTINGS')] + [(V['SETTINGS'], 0x3f40), (RING, 16), (NAMES, 4000), (RING + SLOT, 16), (NAMES + SLOT, 4000), (HIGH['STATE'], 0x1800), (ZEBRA['STATE'], 0x200), (symbols('follower')['shared'], 28)]
    def noise():
        for at, n in where: c.uc.mem_write(at, r.choice((r.randbytes(n), b'\xff' * n, bytes(n))))
        for at in V['SWITCH'], V['SWITCH_KEPT']: c.byte(at, 0)
        c.byte(V['STATE_LIVE'], r.choice((3, 4, 7, 1))); c.byte(V['FILM'], r.random() < .2); c.byte(V['MENU_OPEN'], r.random() < .5)
    c.each = noise; noise(); c.go(40000); c.each = None
    c.uc.mem_write(RING, bytes(16)); c.uc.mem_write(RING + SLOT, bytes(16)); c.byte(V['FILM'], 0); c.byte(V['STATE_LIVE'], 4); c.byte(V['MENU_OPEN'], 0); c.go(1000); c.menu(); records = c.records(); assert len(records) > 1
    assert max(len(x) for x in read_state.parts(c.file)) <= 9216; c.only_own()
    for x in records: read_state.show(x, True)
