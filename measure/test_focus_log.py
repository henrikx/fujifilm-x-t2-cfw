"""The notes of the measuring build on why the focus left the subject (focus_log.c). Needs ultratrack/follow/build.sh."""
import os, struct, sys
import pytest
import follow_arm, point_choice as pc
from test_focus_side import MAY, records, scene

import typed

CLOCK = 0xd19570

class Noted(follow_arm.Choice):
    def __init__(s):
        super().__init__('measure')
        s.now = 1000
        s.e.stubs[CLOCK] = lambda _: s.now, ''
        s.e.stub(CLOCK)

    def step(s, time, *a, **kw):
        s.now = time
        return super().step(time, *a, **kw)

    def text(s, back):
        at = s.e.call(s.sym['focus_text'], back)
        return at and bytes(s.e.uc.mem_read(at, 50)).decode('utf-16le').split('\0')[0]

    def request(s, code):
        """The original's answer to "may it use phase detection?" """
        if MAY not in s.e.stubs:
            s.e.stubs[MAY] = lambda _: s.answer, ''
            s.e.stub(MAY)
        s.answer = code
        assert s.e.call(s.sym['on_request']) == code



def test_changes_between_phase_and_contrast():
    c = Noted()
    assert c.text(0) == 0
    records(c)
    for code in 0, 10, 11, 0:
        c.request(code)
    assert c.text(0) == 0
    c.now = 2234
    c.request(4), c.request(4)
    c.now = 3999
    c.request(0)
    assert c.text(1)[:13] == 'C 4  1234 320' and c.text(0)[:13] == 'P 0  2999 320' and c.text(2) == 0
    c.press(5000)
    c.now = 5100
    c.request(1)
    assert c.text(0) == 'C 1   100   0     0 100' and c.text(1) == 0 and len(c.text(0)) == 23

def test_nothing_measured_and_another_distance():
    c = Noted()
    records(c, n=20)
    for k in range(20, 40):
        c.step(1000 + 33 * k, scene((6, 3), 1000), (6, 3), lens=2000)
    said = c.text(0)
    assert said[:2] == 'D ' and said[-3:] == '-24' and 100 < int(said[3:9]) - 660 < 300 and said[13:19] == '  2000', said
    for k in range(40, 120):
        c.step(1000 + 33 * k, {p: (2, 0) for p in pc.POINTS}, (6, 3))
    assert c.text(0)[:3] == 'C99' and c.text(1) == said

def test_only_the_last_eight():
    c = Noted()
    records(c)
    for k in range(20):
        c.now = 2000 + k
        c.request(k % 2)
    assert [int(c.text(k)[3:9]) for k in range(8)] == list(range(1019, 1011, -1)) and c.text(8) == 0 == c.text(1 << 31)

def test_a_short_search_and_what_comes_after_it():
    from test_short_search import DEPTH, SUBJECT, Both
    s = Both('near-measure')
    s.arm.e.stubs[CLOCK] = lambda _: s.t, ''
    s.arm.e.stub(CLOCK)
    text = lambda back: Noted.text(s.arm, back)
    s(33, n=5)
    s.search(), s.scan(SUBJECT + 5 * DEPTH), s(33, n=5)
    assert [text(k)[:3] for k in (2, 1, 0)] == ['S 1', 'E 1', 'R 0'] and text(1)[-3:] == '  5' and text(3) == 0, [text(k) for k in range(3)]
    s(33, n=100)
    s.search(), s.scan('none')
    s.arm.e.write(0x1be11a1, 'B', 4)                            # too dark now
    for _ in range(3):
        s.plan(), s.scan('none')
    s(33, n=5)
    assert [text(k)[:3] for k in range(3, -1, -1)] == ['S 1', 'E 0', 'R 4', 'R 0'] and text(4)[:3] == 'R 0', [text(k) for k in range(5)]
    assert struct.unpack('<3I', s.arm.e.uc.mem_read(s.arm.sym['size_seen'], 12))[2] == 1                   # of the two one with a peak

# --- the single points of a contrast scan ---
from unicorn import UC_HOOK_CODE

class Scanned:
    """The press of test_short_search.py in the measuring build, with 25 candidates in each record by contrast."""
    def __init__(s, depth=None):
        from test_short_search import DEPTH, Both
        s.depth = depth or DEPTH
        s.both, s.candidates, s.pick, s.kinds = Both('near-measure', depth=s.depth), [None] * 25, 255, {}
        s.both.arm.e.stubs[CLOCK] = lambda _: s.both.t, ''
        s.both.arm.e.stub(CLOCK)
        at = s.both.arm.sym['on_track'] & ~1
        s.both.arm.e.uc.hook_add(UC_HOOK_CODE, s._fill, begin=at, end=at)
        s.both.arm.e.uc.ctl_flush_tb()

    def _fill(s, uc, *_):
        r, e = s.both.arm.record(), s.both.arm.e
        if e.read(r + 4, 'B') <= 6:
            return
        e.write(r + 0xe, 'B', s.pick)
        for k, v in enumerate(s.candidates):
            e.write(r + 0xdc + 20 * k, 'B', 0 if v is None else s.kinds.get(k, 4))
            e.write(r + 0xdc + 20 * k + 2, 'h', 7 if v is None else v)

    def fuji(s, peak, f=(1, 3), **kw):
        """A scan of the original's alone. Its tracker goes by the candidates, which the reference doesn't have: only the C code."""
        s.both.t += 150
        s.both.arm.mode = 12
        from test_short_search import NOTHING
        return s.both.arm.step(s.both.t, NOTHING, f, peak=peak, lens=1000, **kw)

    def rows(s):
        out = []
        while at := s.both.arm.e.call(s.both.arm.sym['scan_text'], len(out)):
            out.append(bytes(s.both.arm.e.uc.mem_read(at, 50)).decode('utf-16le').split('\0')[0])
        return out

    def read(s):
        return typed.read('\n'.join(s.rows()))

def test_the_points_of_a_short_search():
    from test_short_search import DEPTH, SUBJECT
    s = Scanned()
    assert s.rows() == [] and s.both.arm.e.call(s.both.arm.sym['scan_pages']) == 0
    s.both(33, n=5)
    s.both.search()
    peak = SUBJECT + 5 * DEPTH
    s.candidates = [None if k % 7 == 3 else peak + (k - 9) * DEPTH // 3 for k in range(25)]
    s.pick, s.kinds = 9, {4: 1, 5: 1, 11: 1, 12: 1, 13: 1, 23: 1}
    s.both.scan(peak)
    s.both(33, n=5)
    rows = s.rows()
    assert len(rows) == 8 and all(len(r) == 23 for r in rows) and [r[:3] for r in rows] == [f'A{k} ' for k in range(1, 9)], rows
    a = s.read()['A']
    for v, c in zip(a['points'], s.candidates):
        assert v is None if c is None else abs(v - (c - peak) / DEPTH) <= .0501
    assert a['long'] | a['long_2'] << 13 == sum(1 << k for k, c in enumerate(s.candidates) if c is not None and k not in s.kinds)
    assert (a['flags'], a['pick'], a['peak'], a['goal'], a['depth'], a['count'], a['end']) == (3, 9, peak, SUBJECT, DEPTH, 1, 50)
    assert (a['start'] < 0) and 0 < a['time'] < 999
    assert a['own'] == (3 - (a['center'] // 13 - 2)) * 5 + 1 - (a['center'] % 13 - 2)              # the square is in column 1, row 3
    assert s.both.arm.e.call(s.both.arm.sym['scan_pages']) == 2
    assert '[' in typed.show('A', a) and '*' in typed.show('A', a)

def test_the_scan_of_fuji_and_the_last_three():
    """Of the first press there is no distance yet; a scan of one unit that only keeps the lens is not shown."""
    s = Scanned()
    b = s.both
    s.candidates = [1000 + 10 * k for k in range(25)]
    for n in range(5):
        b.new_press()
        s.pick = n
        s.fuji(1100 + n)
    a = s.read()
    assert list(a) == ['A', 'B', 'C'] and [v['peak'] for v in a.values()] == [1104, 1103, 1102] and [v['pick'] for v in a.values()] == [4, 3, 2]
    assert all(abs(1000 + 10 * v['own'] - v['peak'] - v['output'] / 10 * v['depth']) <= v['depth'] / 19 for v in a.values())      # its own tracker goes by the follower's point
    assert [v['count'] for v in a.values()] == [5, 4, 3] and all(v['flags'] < 2 and v['goal'] is None for v in a.values())
    assert b.arm.e.call(b.arm.sym['scan_pages']) == 6

def test_a_scan_that_only_keeps_the_lens_is_none():
    s = Scanned()
    s.both(33, n=5)
    s.both.search(), s.both.scan('none')
    s.both.arm.e.write(0x1be11a1, 'B', 4)
    for _ in range(3):
        s.both.plan(), s.both.scan('none')
    a = s.read()
    assert list(a) == ['A'] and a['A']['flags'] == 2 and a['A']['points'] == [None] * 25

def test_a_request_that_does_not_scan_is_none():
    """The picture is as sharp as after the scan before: the original calls its tracker without a scan, and there is no address of one (0x1c27840 is 0). Reading there stopped
    a camera once."""
    from test_short_search import SCAN
    s = Scanned()
    s.candidates = [1000 + 10 * k for k in range(25)]
    s.fuji(1100)
    before = s.rows()
    s.both.arm.e.write(SCAN, 'I', 0)
    s.fuji(1100), s.fuji(1100)
    assert s.rows() == before and len(before) == 8

@pytest.mark.parametrize('far', [32000, -32000])
def test_places_out_of_all_measure(far):
    s = Scanned()
    s.candidates, s.pick = [far] * 25, 255
    s.fuji(-far, lost=True)
    rows, a = s.rows(), s.read()['A']
    assert all(len(r) == 23 for r in rows) and a['points'] == [99.9 if far > 0 else -99.9] * 25 and (a['pick'], a['own'], a['peak']) == (None, None, -far)

def test_typed_rows():
    rows = 'a1    0   -  12-999-125\nA2 1 2 3 4 5\nA3 1 2 3 4 5\nA4 1 2 3 4 5\nA6 1 12 - 5 -30 40\nA5 -1 -2 -3 -4 -5\nA8 31 42 7 8191 4095\nA7   -1234      -    40'
    a = typed.read(rows)['A']
    assert a['points'][:5] == [0, None, 1.2, -99.9, -12.5] and a['goal'] is None and a['peak'] == -1234 and a['own'] == 5 and a['time'] == 31 and a['end'] == 40
    for bad in rows.replace('A5', 'A4'), rows.replace('A5 -1', 'A5'), rows.replace('A5', 'D5'), rows.replace('A3 1', 'A3 l'):
        with pytest.raises(ValueError):
            typed.read(bad)
