"""The highlight warning (mods/highlight/, docs/highlight-warning.md): the logic on the PC; our code with a made-up statistics unit in Unicorn, with the camera's rights.
The whole camera: emulator/highlight.py. Needs MODS="iso highlight zebra" LONG_FILE=1 all/build.sh, or ALL_BUILT."""
import os, random, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-long')
sys.path.insert(0, os.path.join(ROOT, 'mods'))
import hooks, rights
FACTS = hooks.load(os.path.join(ROOT, 'mods', 'highlight', 'xt2-441.json'))
V = {n: v['is'] if isinstance(v['is'], int) else int(v['is'], 16) for n, v in FACTS['values'].items()}
F = {n: int(v['at'], 16) for n, v in FACTS['functions'].items()}

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror highlight.c test.c -o /tmp/t && /tmp/t'
    folder = os.path.join(ROOT, 'mods', 'highlight')
    run = ['bash', '-c', f'cd {folder} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{folder}:/src:ro', '-w', '/src',
                                                                              'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True)
    assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'highlight.h', 'highlight.c':
        with open(os.path.join(ROOT, 'mods', 'highlight', name)) as f:
            text = f.read()
        assert '0x' not in text and 'fuji' not in text.lower() and 'x-t' not in text.lower() and 'DR4' not in text

def test_only_one_place_writes_to_the_unit():
    with open(os.path.join(ROOT, 'mods', 'highlight', 'ours.c')) as f:
        text = f.read()
    assert text.count('LIMIT_REGISTER') == 2 and text.count('*(volatile uint32_t *)LIMIT_REGISTER = limit;') == 1 and '0xfff' not in text.lower().replace('& 0xffff', '').replace('& 0xfff', '')

unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A7
if not os.path.exists(os.path.join(BUILT, 'mod-highlight.bin')):
    pytest.skip('run MODS="iso highlight zebra" LONG_FILE=1 all/build.sh first', allow_module_level=True)
SYM = {n: int(a, 16) for a, _, n in (l.split() for l in open(os.path.join(BUILT, 'mod-highlight.sym')))}
STACK, END, SETTINGS, READING, RETURN = 0x3100000, 0x3200000, 0x3000000, 0x3001000, 0xe12fff1e
OWN = {1: 4095, 2: 2175, 3: 1215}
HIGH, WIDE = 102, 372                                                   # as on the camera
ALL = [HIGH * WIDE * k // 36 for k in (8, 20, 8)]
MARKS, TURNS = '<3I', 'open age own ours delay form tries rest waited unread since last test spoiled kept calm before late dark fault'.split()

class Camera:
    """A unit that takes a new limit `delay` results late, and the firmware's ways with it. scene(limit) gives the counts, spoils(limit) the factor on what the limit is not for."""
    counting = True                                                     # the instructions, which takes most of the time
    def __init__(s, delay=1, range_=1, darker=45):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
        uc.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20); uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        uc.mem_map(0, 0x3400000); uc.mem_map(V['RESULTS'] & ~0xffff, 0x10000); uc.mem_map(0xfff54000, 0x1000)
        uc.mem_write(SYM['CODE'], open(os.path.join(BUILT, 'mod-highlight.bin'), 'rb').read())
        s.ms, s.n, s.delay, s.delay_line, s.full, s.rest, s.wrote = 5000, 0, delay, [], {}, 400, []
        s.oldest = 5; s.spoils, s.asked_for_table = (lambda limit: 1), 0
        s.mode(V['IDLE_FIRST'] + 1); s.byte('ALERT', 1); s.byte('MENU_OPEN', 0); s.range(range_); s.auto(0); s.byte('RANGE_OTHER', 0); s.byte('LIVE_APERTURE', 7)
        s.live(600, 600); s.photo(600); s.reading(600 - (200 if range_ == 3 else 100 if range_ == 2 else 0) - darker)
        s.size(HIGH, WIDE); s.camera_writes()
        def function(name, does):
            s.put(F[name], RETURN); uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, *_: does(*[uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]), begin=F[name], end=F[name])
        def back(value): uc.reg_write(UC_ARM_REG_R0, value & 0xffffffff)
        function('LIMIT', lambda mode, r, *_: back(OWN[r])); function('CLOCK_MS', lambda *_: back(s.ms))
        def aperture(place, zoom, *_): s.asked_for_table += 1; back(100 * place // 3)
        function('APERTURE', aperture); function('ZOOM', lambda *_: back(0))
        def writes(uc, kind, at, n, value, _):
            at &= 0xffffffff
            if at >= 0xfff54000: s.wrote.append((s.n, value)); assert at == V['LIMIT_REGISTER'] and n == 4 and 0 <= value <= 4095
            else: assert SYM['STATE'] <= at < SYM['STATE_END'] or STACK - 0x800 <= at < STACK or V['RESULTS'] <= at < V['RESULTS'] + 2 * V['RESULT_BYTES'], hex(at)
        uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, writes)
    def put(s, at, *w): s.uc.mem_write(at, struct.pack(f'<{len(w)}I', *w))
    def word(s, at): return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def byte(s, name, v): s.uc.mem_write(V[name], bytes([v]))
    def half(s, name, v): s.uc.mem_write(V[name], struct.pack('<h', v))
    def mode(s, v): s.byte('MODE', v)
    def range(s, r): s.dr = r; s.byte('RANGE', r)
    def auto(s, on, which=0):
        """DYNAMIC RANGE in the settings. AUTO is 0 there, and live view is told 1, as for DR100, and nothing else. The copy that does not count says the opposite."""
        s.put(V['SETTINGS_WHICH'], which)
        for k in 0, 1: s.uc.mem_write(V['SETTINGS'] + k * V['SETTINGS_COPY'] + V['RANGE_CHOSEN'], bytes([0 if on == (k == which) else s.dr]))
    def live(s, sensitivity, shutter): s.now = sensitivity - shutter; s.half('LIVE_SENSITIVITY', sensitivity); s.half('LIVE_SHUTTER', shutter)
    def size(s, high, wide): s.points = high, wide; s.put(SETTINGS + V['COUNT_HEIGHT'], high, wide)
    def reading(s, shutter, held=0, aperture=7): s.uc.mem_write(READING, struct.pack('<hhB', 0, shutter, aperture) + bytes(6) + bytes([held]))
    def photo(s, *parts, auto=False):
        """The photo's sensitivity: four parts in the reading. What live view is told, 0x1dadf28, is the set one, and 0 with AUTO ISO."""
        s.uc.mem_write(READING + 12, struct.pack('<4h', *parts, *[0] * (4 - len(parts)))); s.uc.mem_write(0x1dadf28, struct.pack('<h', 0 if auto else sum(parts)))
    def camera_writes(s): s.put(V['LIMIT_REGISTER'], OWN[s.dr])
    def register(s): return s.word(V['LIMIT_REGISTER'])
    def turns(s): return dict(zip(TURNS, struct.unpack('<20I', s.uc.mem_read(SYM['turns'], 80))))
    def run(s, name, *args):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args): s.uc.reg_write(r, v)
        s.uc.reg_write(UC_ARM_REG_SP, STACK); s.uc.reg_write(UC_ARM_REG_LR, END); s.count = 0
        h = s.counting and s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: setattr(s, 'count', s.count + 1)); s.uc.emu_start(SYM[name], END, count=400_000); h and s.uc.hook_del(h)
        assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_SP) == STACK
        return s.uc.reg_read(UC_ARM_REG_R0)
    def numbers(s, limit):
        """384 words, and what lies in front of them."""
        sums, counts = [], []; high, wide = s.points
        for colour, part in enumerate((8, 20, 8)):
            for z in range(64):
                every = high * wide * part // 36; top = min(every, s.full.get((colour, z), 0)); value = s.rest + (s.n * 5 + z) % 16; low = every - top
                sums.append((low * value if limit >= value else 0) + (top * 4095 if limit >= 4095 else 0)); counts.append((low if limit >= value else 0) + (top if limit >= 4095 else 0))
        return struct.pack('<384I', *sums, *counts), struct.pack('<1320I', *[int((1_000_000 + k + s.n) * s.spoils(limit)) for k in range(1320)])
    def result(s, read=None, status=0):
        """The next one: what the readers would have had without us, and what they get."""
        s.n += 1; s.ms += 18; at = V['RESULTS'] + s.n % 2 * V['RESULT_BYTES']
        s.delay_line.append(s.register()); limit = s.delay_line[-min(s.delay, len(s.delay_line))]
        s.used = limit; mine, rest = s.numbers(limit); s.own, s.own_rest = s.numbers(OWN[s.dr])
        s.uc.mem_write(at, rest); s.uc.mem_write(at + V['LIMITED'], mine); s.read = s.n % 4 < 2 if read is None else read; s.put(V['PARTS_ASKED'], V['LIMITED_ASKED'] * s.read)
        assert s.run('on_result', status, at, SETTINGS) == 0
        s.got, s.got_rest = bytes(s.uc.mem_read(at + V['LIMITED'], 1536)), bytes(s.uc.mem_read(at, 5280))
    def results(s, n, **k):
        """With a reading of the exposure after each fourth. Everything the readers get has to be the camera's own, of this result or of one of the last few."""
        olds = getattr(s, 'olds', [])
        for _ in range(n):
            s.result(**k); olds = [s.own] + olds[:s.oldest - 1]; assert s.got in olds; assert s.got_rest == s.own_rest or s.used == 0
            s.age = olds.index(s.got)
            if s.n % 4 == 0: s.run('on_reading', READING)
        s.olds = olds
    def said(s):
        """What was found, in short: 'R 4% G 12% B <1%', only the colours with full points; 'RAW ?1' if nothing can be said, with the reason; None: nothing is full, or it is too old."""
        _, why, any_, *zone, r, g, b, _, _, _, _, _, _, ms = struct.unpack('<19I', s.uc.mem_read(SYM['marks'], 76))
        if not any_ or s.ms - ms > 2000: return None
        if why: return f'RAW ?{why}'
        return ' '.join(f'{n} {"<1" if x < 100 else (x + 50) // 100}%' for n, x, k in zip('RGB', (r, g, b), range(3)) if zone[2 * k] | zone[2 * k + 1])
    def given(s):
        """What mods/zebra/ gets, at the beginning of our memory: when it was counted, 0: nothing can be said; shares of the zones, {(colour, zone): share}"""
        number, ms, *share = struct.unpack('<2I192H', s.uc.mem_read(SYM['STATE'], 392)); assert not number & 1
        return ms, {(k // 64, k % 64): v / 65535 for k, v in enumerate(share) if v}

def test_these_run_with_the_camera_s_rights():
    c = Camera(); assert unicorn.Uc.emu_start is not rights.real
    c.results(1); may = {(a, b): m for a, b, m in c.uc.mem_regions()}
    for at, want in (SYM['CODE'], 7), (V['LIMIT_REGISTER'], 7), (V['RESULTS'], 7), (V['ALERT'], 3), (F['LIMIT'], 5): assert next(m for (a, b), m in may.items() if a <= at <= b) == want

@pytest.mark.parametrize('delay', (1, 2, 3))
@pytest.mark.parametrize('range_', (1, 2, 3))
def test_the_warning_and_what_the_camera_reads(range_, delay):
    c = Camera(delay, range_); c.full = {(1, 27): 900, (0, 0): 3000}; ages = []
    c.results(120)
    assert c.turns()['delay'] == delay and c.turns()['own'] == OWN[range_] and abs(c.turns()['ours'] - 4095 / 2 ** .50) < 3 and not c.turns()['fault']
    assert c.said() == 'R <1% G <1%'
    for _ in range(200): c.results(1); ages.append(c.age)
    assert max(ages) <= delay + 2 and sum(1 for n, w in c.wrote if n > 120 and w not in OWN.values()) / (200 * .018) > 2
    c.full = {}; c.results(60); assert c.said() is None

def test_the_limit_is_that_of_the_raw_file():
    """The raw file of DR200 and DR400 is exposed 1 and 2 stops below the ISO that the camera says."""
    for range_, stops in (1, 0), (2, 1), (3, 2):
        for iso in 600, 700, 900, 1200:
            c = Camera(1, range_); c.photo(iso); c.reading(700); c.live(600, 750 + 100 * stops - (iso - 600)); c.results(100)
            # photo iso - 700 - 100 stops; live iso stops lower and 0.5 darker still: 600 - 750 - 100 stops + iso - 600
            assert abs(c.turns()['ours'] - 4095 / 2 ** .55) < 3, (range_, iso)

@pytest.mark.parametrize('parts', ((600,), (600, 133), (700, 100, 30, 3)))
def test_auto_iso(parts):
    """0x1dadf28 is 0 all the time then [E]: `RAW ?8` for ever before 2026-12-28."""
    c = Camera(); c.photo(*parts, auto=True); c.reading(sum(parts) - 100); c.live(600, 600); c.full = {(1, 27): 900}; c.results(100)
    assert c.said() == 'G <1%' and abs(c.turns()['ours'] - 4095 / 2 ** 1.05) < 3

# mode, AUTO ISO, compensation: photo's sensitivity and time, live view's. The emulated camera before a scene of fixed light (docs/highlight-warning.md, "Exposure compensation") [E]
EXPOSURES = [(mode, auto, compensation, iso, time, *live) for mode, auto, rows in (
    ('P', 0, ((600, 665), (600, 832), (600, 532))), ('A', 0, ((800, 865), (800, 1032), (800, 732))), ('A', 1, ((600, 665), (600, 832), (668, 600))),
    ('S', 0, ((600, 800), (600, 800), (600, 800))), ('S', 1, ((735, 800), (600, 800), (800, 800))), ('M', 0, ((800, 800), (800, 800), (800, 800))), ('M', 1, ((735, 800), (600, 800), (800, 800))))
    for (compensation, *live), (iso, time) in zip(((0, 600, 665), (-167, 600, 932), (133, 633, 665)), rows)]
@pytest.mark.parametrize('mode,auto,compensation,iso,time,sensitivity,shutter', EXPOSURES)
def test_exposure_compensation(mode, auto, compensation, iso, time, sensitivity, shutter):
    """It is in the photo's exposure and in live view's, once in each: the limit is what the two say, or live view is the brighter one."""
    c = Camera(); c.photo(iso, auto=auto); c.reading(time); c.live(sensitivity, shutter); c.full = {(1, 27): 900}; c.results(100); brighter = iso - time - sensitivity + shutter
    if brighter < 0: assert c.said() == 'RAW ?1'
    else: assert not c.said().startswith('RAW') and abs(c.turns()['ours'] - 4095 / 2 ** ((brighter + 5) / 100)) < 4

def test_another_aperture_in_live_view():
    c = Camera(); c.results(40); assert not c.asked_for_table
    c.reading(600 - 200 - 45, aperture=13); c.results(60)                   # the photo 2 stops more closed, and a time 2 stops longer
    assert c.asked_for_table and abs(c.turns()['ours'] - 4095 / 2 ** .5) < 3 and not c.turns()['fault']
    c.reading(600, aperture=40); c.results(8); assert c.said() == 'RAW ?4'

def test_what_cannot_be_said():
    c = Camera(darker=-60); c.full = {(2, 5): 400}; c.results(120); assert c.said() == 'RAW ?1'
    c.full = {}; c.results(60); assert c.said() is None                    # nothing full in the brighter one: nothing full in the darker one
    c.auto(1); c.results(8); assert c.said() == 'RAW ?3'
    c.auto(0); c.results(60); assert c.said() is None
    for iso in 500, 533, 567, 1233, 1300, 1400: c.photo(iso); c.results(8); assert c.said() == 'RAW ?7'           # ISO 100 to 160, and above 12800
    c.photo(600); c.results(60); assert c.said() is None
    c.live(600, 1200); c.full = {(1, 3): 9000}; c.results(12); assert c.said() == 'RAW ?6' and c.register() == 4095               # 5.55 stops darker

@pytest.mark.parametrize('what', ('sensitivity', 'reading', 'zones', 'light'))
def test_silence_never_means_that_we_don_t_know(what):
    c = Camera(); c.results(100); assert c.said() is None                  # nothing is full
    if what == 'sensitivity': c.photo(0)
    if what == 'reading': c.reading(555, held=255)
    if what == 'zones': c.size(100, 370)
    for k in range(160):
        if what == 'light': c.live(600, 600 + k % 2 * 40)
        c.result(); c.n % 4 or c.run('on_reading', READING)
        if k == 60: assert c.said() is None                                # not at once
    assert c.said() == 'RAW ?8'
    for _ in range(12): c.result(); c.n % 4 or c.run('on_reading', READING); assert c.said() == 'RAW ?8' or what == 'light'       # without a gap
    if what == 'sensitivity': c.photo(600)
    if what == 'reading': c.reading(555)
    if what == 'zones': c.size(HIGH, WIDE)
    c.live(600, 600); c.results(60); assert c.said() is None

def test_too_dark_for_the_test():
    c = Camera(); c.rest = 3; ages = []
    for _ in range(1000): c.results(1); ages.append(c.age)
    assert c.said() == 'RAW ?9' and not any(ages) and not c.wrote          # nothing is tried, nobody gets an old number
    c.rest = 400; c.results(100); assert c.said() is None and c.turns()['delay'] == 1

def test_a_unit_that_is_much_too_slow():
    for delay in 7, 8, 12, 30:
        c = Camera(delay); c.oldest = 40; c.results(400); assert c.said() == 'RAW ?2' and sum(w == 0 for _, w in c.wrote) == 1

@pytest.mark.parametrize('range_', (1, 3))
def test_another_mode_with_results_under_way(range_):
    """The unit was not started anew: ours stands, or is still seen. The zones have another size, so the kept numbers are scaled; not one point is missing in them for our limit."""
    for delay in 1, 2, 3:
        for known in 0, 1:
            for moment in range(6):
                for mode, size in (0x26, (123, 186)), (0x42, (8, 8)), (0x1e, (60, 90)):
                    c = Camera(delay, range_)
                    if known: c.results(150)
                    k = len(c.wrote)
                    while len(c.wrote) == k: c.results(1)
                    c.results(moment); c.mode(mode); c.size(*size); every = [size[0] * size[1] * k // 36 for k in (8, 20, 8)]
                    for _ in range(12):
                        c.result(); got, own = struct.unpack('<384I', c.got), struct.unpack('<384I', c.own)
                        assert all(abs(a - b) <= 1 for a, b in zip(got[192:], own[192:])) and all(abs(a - b) <= .05 * b + 20 * every[1] / 400 for a, b in zip(got[:192], own[:192])), (delay, known, moment, mode)
                    assert mode != 0x1e or c.register() == OWN[range_]

@pytest.mark.parametrize('what', ('alert', 'menu', 'film', 'half', 'reading', 'sensitivity', 'dummy'))
def test_stops_and_gives_back(what):
    """At each moment of a turn: one result later the limit is the camera's, and stays so."""
    for moment in range(1, 24):
        c = Camera(2); c.full = {(1, 27): 900}; c.results(96); assert c.said(); c.results(moment)
        if what == 'alert': c.byte('ALERT', 0)
        if what == 'menu': c.byte('MENU_OPEN', 1)
        if what == 'film': c.mode(0x1e)
        if what == 'half': c.mode(0x42); c.size(8, 8)
        if what == 'dummy': c.size(8, 8)
        if what == 'reading': c.reading(555, held=255)
        if what == 'sensitivity': c.photo(0)
        c.olds = []; k = len(c.wrote)
        for n in range(30):
            before = c.register(); c.result(); c.n % 4 or c.run('on_reading', READING)
            if n > 2: assert c.register() == before == 4095 or what in ('reading', 'sensitivity') and n < 9
            if n > 11: assert c.got == c.own
        if what in ('reading', 'sensitivity', 'dummy'): c.ms += 2001; c.run('on_reading', READING); assert c.said() == 'RAW ?8'
        else: assert c.said() is None
        assert all(v == 4095 for _, v in c.wrote[k + 1:])

def test_whatever_the_camera_does_it_gets_its_own_numbers():
    for seed in range(40):
        r = random.Random(seed); c = Camera(r.choice((1, 1, 2, 3)), r.choice((1, 2, 3))); olds = []
        for _ in range(500):
            was = c.dr, c.points
            k = r.random()
            if k < .02: c.full = {(r.randrange(3), r.randrange(64)): r.randrange(5000) for _ in range(r.randrange(6))}
            elif k < .04: c.byte('ALERT', r.random() < .8)
            elif k < .06: c.live(r.randrange(400, 900), r.randrange(400, 800))
            elif k < .07: c.camera_writes()                                 # a start of the unit
            elif k < .08: c.range(r.choice((1, 2, 3))); c.camera_writes()
            elif k < .09:                                                   # the unit stood still, and was started anew
                c.ms += r.choice((600, 5000)); c.camera_writes(); c.delay_line = []
            c.result(read=r.random() < .5, status=0); olds = [c.own] + olds[:9]
            assert c.got in olds or was[0] != c.dr or c.used in OWN.values(), (seed, c.n)          # right after a change of the range the unit itself gives numbers of the old one
            if r.random() < .25: c.run('on_reading', READING); c.said()
        assert not c.turns()['fault']

def test_a_limit_that_does_nothing():
    c = Camera(); own = OWN[1]; c.numbers = lambda limit, real=c.numbers: real(own); c.full = {(1, 3): 5000}
    c.results(1000); assert c.said() == 'RAW ?2'

def test_a_limit_that_changes_more_than_it_should():
    c = Camera(); c.spoils = lambda limit: 1 if limit >= 1215 else .01; c.full = {(1, 3): 5000}
    for _ in range(200):
        c.result(); assert sum(struct.unpack('<1320I', c.got_rest)) > .9 * sum(struct.unpack('<1320I', c.own_rest)); c.n % 4 or c.run('on_reading', READING)
    assert c.turns()['fault'] and c.said() == 'RAW ?5' and c.register() == 4095 and len(c.wrote) == 2         # its one test, and back

@pytest.mark.parametrize('status, at, settings', [(1, 0x3f480000, SETTINGS), (0, 0x3f480004, SETTINGS), (0, 0, SETTINGS), (0, 0x3f480000, 0), (0, 0x3f480000, SETTINGS + 1)])
def test_no_result(status, at, settings):
    c = Camera(); c.results(40); before = c.turns(); k = len(c.wrote); assert c.run('on_result', status, at, settings) == 0 and c.turns() == before and len(c.wrote) == k

def test_what_others_get():
    """The share of each marked zone, from the newest count; nothing of a zone that is not marked."""
    c = Camera(); c.full = {(0, 9): 900, (1, 27): 5000, (1, 63): 15, (2, 0): 9000}; assert c.given() == (0, {}); c.results(100); ms, share = c.given()
    assert c.ms - ms < 500 and set(share) == {(0, 9), (1, 27), (2, 0)} and all(abs(share[c_, z] - min(c.full[c_, z] / ALL[c_], 1)) < .001 for c_, z in share)
    c.full = {(1, 28): 30}; c.results(60); newer, share = c.given(); assert newer > ms and set(share) == {(1, 28)} and .001 <= share[1, 28] < .002
    c.full = {}; c.results(60); assert c.given()[1] == {} and c.ms - c.given()[0] < 500                      # nothing is full: that is said, too

@pytest.mark.parametrize('what', ('half press', 'light', 'alert', 'menu', 'reading', 'zones', 'brighter', 'darker'))
def test_a_short_gap_leaves_the_last_count_to_grow_old(what):
    """The reader takes a count until it is 2 s old: stripes and the camera's own alert don't change places at each half press or turn of a dial."""
    c = Camera(); c.full = {(1, 27): 900}; c.results(100); was = c.given()
    if what == 'half press': c.mode(0x42); c.size(8, 8)
    if what == 'alert': c.byte('ALERT', 0)
    if what == 'menu': c.byte('MENU_OPEN', 1)
    if what == 'reading': c.reading(555, held=255)
    if what == 'zones': c.size(100, 370)
    if what == 'brighter': c.reading(660)
    if what == 'darker': c.live(600, 1200)
    for k in range(200):
        if what == 'light': c.live(600, 600 + k % 2 * 40)
        c.result(); c.n % 4 or c.run('on_reading', READING); now = c.given(); assert now[1] == was[1] and (now[0] == was[0] or k < 20 and now[0] > was[0])
    assert c.ms - now[0] > 2000

@pytest.mark.parametrize('what', ('range', 'sensitivity', 'fault', 'no effect'))
def test_what_stays_so_is_said_at_once(what):
    c = Camera(); c.full = {(1, 27): 900}; c.results(100); assert c.given()[0]
    if what == 'range': c.auto(1)
    if what == 'sensitivity': c.photo(500)
    if what == 'fault': c.put(SYM['turns'] + 4 * TURNS.index('fault'), 1)
    if what == 'no effect': c.put(SYM['turns'] + 4 * TURNS.index('tries'), 3)
    c.run('on_reading', READING); assert c.given()[0] == 0
    if what in ('range', 'sensitivity'): c.auto(0); c.photo(600); c.results(60); assert c.ms - c.given()[0] < 500

@pytest.mark.parametrize('range_', (1, 2, 3))
def test_live_view_is_brighter(range_):
    """When it was last, behind the shares, for as long as something is full in live view; then the last count grows old. Nothing full in the brighter one: nothing full in the raw file, and that is a count."""
    last = lambda: c.word(SYM['STATE'] + 392)
    c = Camera(range_=range_, darker=-5); c.full = {(1, 27): 900}; c.results(200); assert last() == 0 and c.ms - c.given()[0] < 500                         # so much the two may differ
    was = c.given()[0]; c.reading(600 - (0, 100, 200)[range_ - 1] + 6); c.results(20); assert c.given()[0] - was < 600; was = c.given()[0]
    for _ in range(12): c.results(20); assert c.ms - last() < 500 and c.given()[0] == was
    c.full = {}; c.results(40); at = last(); c.results(100); assert last() == at and c.given()[1] == {} and c.ms - c.given()[0] < 500
    c.full = {(1, 27): 900}; c.results(60); assert c.ms - last() < 500; c.auto(1); c.results(8); assert last() == 0 == c.given()[0]
def test_a_count_is_never_read_half_written():
    """At each write to the shares the number is odd, and even before and after."""
    c = Camera(); c.full = {(1, 27): 900}; seen = []
    def write(uc, kind, at, n, *_):
        number = c.word(SYM['STATE'])
        if at >= SYM['STATE'] + 4: assert number & 1 or at == SYM['STATE'] + 4; seen.append(at)
    c.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, write, begin=SYM['STATE'], end=SYM['STATE'] + 391); c.results(60); assert len(set(seen)) == 193

def test_cost():
    c = Camera(); c.full = {(k % 3, z): 5000 for k, z in enumerate(range(0, 64, 2))}; most = {}
    for k in range(120):
        c.result(); name = 'test' if k < 60 else 'result'; most[name] = max(most.get(name, 0), c.count)
        if c.n % 4 == 0: c.run('on_reading', READING); most['reading'] = max(most.get('reading', 0), c.count)
    c.byte('ALERT', 0); c.results(20); c.result(); most['alert off, result'] = c.count; c.run('on_reading', READING); most['alert off, reading'] = c.count
    print(most); assert most['test'] < 30000 and most['result'] < 6000 and most['reading'] < 16000 and most['alert off, result'] < 100

def test_dr_auto_is_the_one_in_the_settings():
    """Each value of the setting, in both copies, while live view runs; and what makes no sense is not taken for an exposure we know."""
    c = Camera(); c.full = {(1, 27): 900}
    for which in 0, 1, 0:
        c.auto(0, which); c.results(60); assert c.given()[0]; c.auto(1, which); c.results(8); assert c.given()[0] == 0 and c.said() == 'RAW ?3'
    for v in 4, 255: c.auto(0); c.results(60); assert c.given()[0]; c.uc.mem_write(V['SETTINGS'] + V['RANGE_CHOSEN'], bytes([v])); c.results(8); assert c.given()[0] == 0
    c.auto(0); c.results(60); assert c.given()[0]; c.put(V['SETTINGS_WHICH'], 2); c.results(8); assert c.given()[0] == 0
    c.auto(0); c.results(60); assert c.given()[0]; c.byte('RANGE_OTHER', 1); c.results(8); assert c.given()[0] == 0
