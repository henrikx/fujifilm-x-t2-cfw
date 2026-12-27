"""The test build that measures (measure.c) in Unicorn. Needs ultratrack/follow/build.sh; the checks of the code and the changes also all/build.sh measure."""
import os, struct
import pytest
import chase, follow_arm, session, tracker
from session import World, frame_times, point_xy
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn import arm_const as A

COUNTER, TICKS, LIST, RAISE_BLX = 0xfff1a1f0, 0x1182aec, 0x11802c0, 0x188422c
MENU = 0xeadd44                                                                 # what is on screen when such a list is left
START = point_xy((6, 3))
WORLD = World(3, 'hard', lambda t: (.2 * t, 0), lambda t: START)

class Camera(follow_arm.Camera):
    """The kernel's timer and ticks; each frame takes the follower `takes(k)` ms."""
    def __init__(s, takes, choice=1, card=False, **kw):
        super().__init__(kind='measure', choice=choice, **kw)
        if not card:                                # writing to it: test_card_log.py
            s.uc.mem_write(s.sym['to_card'] & ~1, struct.pack('<2H', 0x2000, 0x4770))   # return 0
            s.uc.ctl_flush_tb()
        s.uc.mem_map(COUNTER & ~0xfff, 0x1000)
        s.us, s.takes, s.k = 1_234_567, takes, 0
        s.uc.hook_add(UC_HOOK_MEM_READ, s._clock, begin=COUNTER, end=COUNTER + 3)
        s.uc.hook_add(UC_HOOK_MEM_READ, s._clock, begin=TICKS, end=TICKS + 3)
        s.uc.hook_add(UC_HOOK_CODE, s._work, begin=0x189d91c, end=0x189d91c)
    def _clock(s, *_):
        s.write(COUNTER, 'I', 479_999 - int(s.us * 48) % 480_000)
        s.write(TICKS, 'I', int(s.us // 2500))
    def _work(s, *_):
        s.us += round(1000 * s.takes(s.k)); s.k += 1
    def text(s, message, menu=0xea72c4):
        s.write(LIST, 'I', menu)
        at = s.call(s.sym['measured_text'], message)
        return at and bytes(s.uc.mem_read(at, 60)).decode('utf-16-le').split('\0')[0]

def texts(c):
    return [c.text(m) for m in (0x748, 0x749, 0x74a)]

@pytest.mark.parametrize('ms', [.4, 9.96, 10.04, 17.3, 29.9, 123.4])
def test_time_of_a_frame(ms):
    c = Camera(lambda k: ms)
    for t in frame_times(500, 30):
        c.live_frame(WORLD.frame(t))
        c.us += 7_777
    assert texts(c) == [f'AV {ms:.1f} MAX {ms:.1f}', 'PRESS 0.0 MISS 0', f'WT {c.k} DROP 0 OURS']

def test_average_most_and_a_new_press():
    c = Camera(lambda k: 1 + k)
    for t in frame_times(330, 30):
        c.live_frame(WORLD.frame(t))
    n = c.k
    assert n > 5 and texts(c) == [f'AV {(n + 1) / 2:.1f} MAX {n}.0', 'PRESS 0.0 MISS 0', f'WT {n} DROP 0 OURS']
    c.takes = lambda k: 2
    c.press((6, 3))
    assert texts(c)[2] == f'WT {n} DROP 0 OURS'                  # a press that got no frame yet
    for t in frame_times(200, 30):
        c.live_frame(WORLD.frame(330 + t))
    assert texts(c) == ['AV 2.0 MAX 2.0', 'PRESS 0.0 MISS 0', f'WT {c.k - n} DROP 0 OURS']

def test_dropped_frames():
    c = Camera(lambda k: 1)
    for t in frame_times(200, 30):
        c.live_frame(WORLD.frame(t))
    for state, times in (4, 3), (0, 2):                     # busy; the follower is not on
        c.write(session.FRAME_STATE, 'B', state)
        for _ in range(times):
            c.call(session.RAISE, session.EVENTS, 1)
    assert c.text(0x74a).endswith('DROP 3 OURS')

def test_a_press_and_the_pictures_missed_in_it():
    c = Camera(lambda k: 1)
    def works(*_):
        c.us += 8500
    c.uc.hook_add(UC_HOOK_CODE, works, begin=0x18936b8, end=0x18936b8)      # the start message's handler
    for t in frame_times(200, 30):
        c.live_frame(WORLD.frame(t))
    assert c.text(0x749) == 'PRESS 8.5 MISS 0' and c.text(0x748) == 'AV 1.0 MAX 1.0'
    was = c.read(session.FRAME_STATE, 'B')
    c.write(session.FRAME_STATE, 'B', 2)                    # a start is on its way
    for _ in range(3):
        c.call(session.RAISE, session.EVENTS, 1)
    c.write(session.FRAME_STATE, 'B', was)
    assert c.text(0x749) == 'PRESS 8.5 MISS 3' and 'DROP 0' in c.text(0x74a)
    c.press((6, 3))
    assert c.text(0x749).endswith('MISS 0')

def test_the_choice_of_the_points_is_counted():
    """Records at half press, those with every reading refused, and those kept from a contrast scan: the numbers of the fourth row."""
    import point_choice as pc
    c, n, held = follow_arm.Choice('measure'), 40, 0
    plain = follow_arm.Choice('neon')
    m = lambda i: c.e.read(c.sym['m'] + 4 * i, 'I')
    near = {(x, y) for x in (5, 6, 7) for y in (2, 3, 4)}
    for k in range(120):
        lost = k >= n
        given = {p: (2, 0) if lost and p in near else (0, 2000 if p in near else 1400) for p in pc.POINTS}
        a, b = (x.step(1000 + 80 * k, given, (6, 3), lost=lost) for x in (c, plain))
        assert a == b and c.uses_phase == plain.uses_phase
    at = follow_arm.MEASURE.index
    assert m(at('records')) == 120 and m(at('last')) - m(at('first')) == 119 * 80
    assert m(at('refused')) == 80 and 10 < m(at('held')) < 80

def opened(c, menu=0xea72c4):
    """The list is opened again. When it was left the menu around it was drawn, with these rows in it for a moment (try_measure.py)."""
    assert c.text(0x748, MENU) == 0
    return [c.text(m, menu) for m in (0x748, 0x749, 0x74a, 0xc61)]

def test_each_opening_shows_the_next_page():
    c = Camera(lambda k: 1)
    for t in frame_times(200, 30):
        c.live_frame(WORLD.frame(t))
    first, second, third, size, focus, more, again = (opened(c) for _ in range(7))
    assert size == ['NEARER 0', 'FOUND 0', 'SIZE 0', 'SEARCHED 0']
    assert focus == more == ['-'] * 4                          # no change of the focus yet: test_the_changes_of_the_focus
    assert first[0].startswith('AV ') and first[1].startswith('PRESS ') and first[2].startswith('WT ') and first[3][:3] in ('OK ', 'UT ')
    assert [r.split()[0] for r in second] == ['BEFORE', 'SCENE', 'SPOT', 'LOOKS'] and [r.split()[0] for r in third] == ['REST', 'MHZ', 'WAIT', 'PIC']
    assert again[0] == first[0] and c.text(0x746) == 0 and c.text(0x748) == first[0]           # it stays while the cursor moves
    opened(c); c.press((6, 3))
    assert opened(c)[0].startswith('AV ')                       # a new press begins with the first one
    assert all(len(r) <= 24 for r in first + second + third)

def test_the_size_and_its_searches():
    c = Camera(lambda k: 1)
    c.uc.mem_write(c.sym['size_seen'], struct.pack('<3I', 3, 87, 12))
    c.write(c.sym['shared'] + 4 * searched_word(), 'I', 14)
    for _ in range(3):
        opened(c)
    assert opened(c) == ['NEARER 3', 'FOUND 12', 'SIZE 87', 'SEARCHED 14']

def searched_word():
    """Of struct shared: behind the readings."""
    return follow_arm.SHARED.index('told') + follow_arm.TOLD + 1 + 3 * follow_arm.READS + 1

def test_the_changes_of_the_focus():
    """focus_log.c: the last eight, the newest first, on two pages after the times."""
    c = Camera(lambda k: 1)
    for k in range(6):
        c.call(c.sym['focus_logged'], ord('CP'[k % 2]), 10 + k)
    for _ in range(4):
        opened(c)
    rows = opened(c) + opened(c)
    assert [r[:4] for r in rows] == ['P15 ', 'C14 ', 'P13 ', 'C12 ', 'P11 ', 'C10 ', '-', '-'] or [r.split()[0] for r in rows[:6]] == ['P', 'C'] * 3, rows
    assert all(len(r) <= 24 for r in rows) and opened(c)[0].startswith('AV ')

def test_the_points_of_a_scan_come_last():
    """focus_log.c: two pages for each of the last three scans by contrast; none while there was no scan."""
    c = Camera(lambda k: 1)
    room = tracker.STACK + 0x1000
    c.uc.mem_write(room, bytes(700))
    for n in range(4):
        c.call(c.sym['scan_logged'], room, room + 600)
        pages = [opened(c) for _ in range(6 + 2 * min(n + 1, 3))]
        assert [[r[:2] for r in p] for p in pages[6:]] == [[f'{"ABC"[k]}{i + 4 * j}' for i in range(1, 5)] for k in range(min(n + 1, 3)) for j in range(2)]
        assert all(len(r) == 23 for p in pages[6:] for r in p) and opened(c)[0].startswith('AV ')
        c.press((6, 3))

def test_the_other_entry_is_fujis():
    """There is no room for both trackings beside the measuring: the first row of the choice is the original's here."""
    c = Camera(lambda k: 1, choice=0)
    for t in frame_times(200, 30):
        c.live_frame(WORLD.frame(t))
    assert c.text(0x74a).endswith('FUJI') and 'at_most' not in c.sym

def ultra(takes):
    """UltraTrack with a clock that parts of it take time from: takes: {function: us}. Two entries where a function is asked for twice a frame are added up."""
    c = Camera(lambda k: 0)
    for name, us in takes.items():
        def work(*_, us=us):
            c.us += us
        c.uc.hook_add(UC_HOOK_CODE, work, begin=c.sym[name] & ~1, end=c.sym[name] & ~1)
    return c

def test_the_parts_of_a_frame():
    c = ultra(dict(move_scene=2200, take_brightness=700))
    calls = []
    c.uc.hook_add(UC_HOOK_CODE, lambda *_: calls.append(1), begin=c.sym['take_brightness'] & ~1, end=c.sym['take_brightness'] & ~1)
    c.takes = lambda k: 1.5 + (k == 6)
    for t in frame_times(500, 30):
        c.live_frame(WORLD.frame(t))
    assert c.k > 8 and len(calls) == c.k + 1
    opened(c)
    second, third = opened(c), opened(c)
    assert second == [f'BEFORE {1.5 + 1 / c.k:.1f} MAX 2.5', 'SCENE 2.2 MAX 2.2', 'SPOT 0.0 MAX 0.0', 'LOOKS 0.0 MAX 0.0']
    assert third[0].startswith('REST 0.7 OTHERS ')
    assert c.text(0x748, 0xea7884) == third[0]

@pytest.mark.parametrize('mhz, wait, lost', [(600, 150, 0), (850, 90, .1)])
def test_the_probes_of_processor_and_memory(mhz, wait, lost):
    """Each instruction takes a cycle, each word of our working memory or the picture that is read there `wait` ns; other tasks take a part of the time."""
    c = Camera(lambda k: 1)
    for name in 'loop_probe', 'memory_probe':
        at = c.sym[name] & ~1
        end = min(v & ~1 for v in c.sym.values() if (v & ~1) > at)
        def step(*_):
            c.ran += 1; c.us += 1 / mhz
            if lost and c.ran % 200000 == 0:
                c.us += 200000 / mhz * lost
        c.uc.hook_add(UC_HOOK_CODE, step, begin=at, end=end - 1)
    c.ran, low, high = 0, c.sym['scratch'], c.sym['scratch'] + 128 * 1024
    def read(*_):
        c.us += wait / 1000
    c.uc.hook_add(UC_HOOK_MEM_READ, read, begin=low, end=high)
    for t in frame_times(900, 30):
        c.live_frame(WORLD.frame(t))
    opened(c); opened(c)
    rest, clock, memory, last = opened(c)
    others = float(rest.split()[3])
    assert abs(others - 100 * lost / (1 + lost)) <= (2 if lost else 0)
    word = clock.split()
    assert word[0] == 'MHZ' and abs(int(word[1]) / mhz - 1) < .03 and word[2] == 'L1'
    a, b = int(memory.split()[1]), int(memory.split()[3])
    assert memory.split()[0::2] == ['WAIT', 'AHEAD', 'NS'] and wait <= a <= wait + 30 and wait <= b <= wait + 30
    assert last.split()[0::2] == ['PIC', 'WRITE', 'NS']

def test_only_these_rows_of_these_lists():
    c = Camera(lambda k: 1)
    assert c.text(0xbc6) == 0 and c.text(0x748, menu=0xee5a10) == 0 and c.text(0x748, menu=0xea7884)

def test_a_press_while_the_missed_pictures_are_read():
    """The count is read once: a press in between would leave 4294967295."""
    c = Camera(lambda k: 1)
    at, reads = c.sym['m'] + 4 * follow_arm.MEASURE.index('missed'), []
    c.write(at, 'I', 5)
    def read(*_):
        c.write(at, 'I', 5 if not reads else 0); reads.append(1)
    c.uc.hook_add(UC_HOOK_MEM_READ, read, begin=at, end=at + 3)
    assert c.text(0x749).endswith('MISS 4') and len(reads) == 1

def test_the_same_places_as_the_build_for_use():
    c, d = Camera(lambda k: 3), follow_arm.Camera(kind='neon', choice=1)
    for t in frame_times(500, 30):
        a, b = (k.live_frame(WORLD.frame(t)) for k in (c, d))
        assert (a.x, a.y, a.score) == (b.x, b.y, b.score)

def test_fourth_row_finds_what_is_wrong():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'all'))
    import files
    folder = os.path.join(files.ROOT, 'work', 'all-measure')
    if not os.path.exists(os.path.join(folder, 'ffboot.bin')):
        pytest.skip('run all/build.sh measure first')
    before, files.BUILT = files.BUILT, folder
    try:
        image, changes, sym = files.read('ffboot.bin'), [c for part in files.changes() for c in part.items()], files.symbols('follower')
    finally:
        files.BUILT = before
    c = Camera(lambda k: 1)
    c.uc.mem_write(0x21100, image[0x21100:]); started = files.card.symbols(); c.write(started['started'], 'I', started['STARTED']); c.uc.ctl_flush_tb()
    assert all(sym[k] == c.sym[k] for k in ('measured_text', 'm', 'square_side')), 'work/all-measure is of another version than ultratrack/follow/: run all/build.sh measure'
    for at, (_, new) in changes:
        try:
            c.write(at, 'I', new)
        except Exception:                                   # the menus are not in this memory
            c.uc.mem_map(at & ~0xfff, 0x1000); c.write(at, 'I', new)
    c.uc.ctl_flush_tb()
    n = len(changes)
    assert c.text(0xc61) == f'UT {n}/{n} NOT RUN'
    for t in frame_times(200, 30):
        c.live_frame(WORLD.frame(t))
    assert c.text(0xc61) == 'OK 0/S R0 H0'
    c.write(sym['square_side'], 'H', 48)                    # UltraTrack writes the size of its square among the code
    assert c.text(0xc61) == 'OK 0/S R0 H0'
    at = lambda name: sym['m'] + 4 * follow_arm.MEASURE.index(name)
    for name, v in ('records', 26), ('first', 5000), ('last', 7000), ('refused', 512), ('held', 12345):
        c.write(at(name), 'I', v)
    assert c.text(0xc61) == 'OK 13/S R512 H9999'
    for mark in 'MARK_1', 'MARK_2', 'MARK_3', 'MARK_4':
        was = c.read(sym[mark], 'I'); c.write(sym[mark], 'I', 1)
        assert c.text(0xc61) == f'UT {n}/{n} MEM BAD'
        c.write(sym[mark], 'I', was)
    for at_ in 0x23700, 0x30800:                            # behind the table of changes, behind our code
        assert c.read(at_, 'I') == 0; c.write(at_, 'I', 1)
        assert c.text(0xc61) == f'UT {n}/{n} CODE BAD'
        c.write(at_, 'I', 0)
    c.write(changes[-1][0], 'I', 0); c.write(sym['UNDONE'], 'I', 1)
    assert c.text(0xc61) == f'UT {n - 1}/{n} UNDONE'
