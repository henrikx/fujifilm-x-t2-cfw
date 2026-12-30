"""A picture asked for over Wi-Fi while another one was not read to its end (mods/wifi/, docs/wifi-freeze.md): the logic on the PC, and the firmware's own code from the packet to the answer, with and without the
mod (tests/wifi_camera.py). Needs LONG_FILE=1 MODS="iso highlight zebra log startwarn wifi" all/build.sh; ALL_BUILT names another build with this mod."""
import os, shutil, struct, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-log-warn-wifi-long')
sys.path[:0] = [os.path.join(ROOT, 'mods'), os.path.dirname(__file__)]
import hooks
MOD = os.path.join(ROOT, 'mods', 'wifi')

def test_logic():
    args = 'cc -std=c11 -Wall -Wextra -Werror wifi.c test.c -o /tmp/wifi && /tmp/wifi'
    run = ['bash', '-c', f'cd {MOD} && {args}'] if shutil.which('cc') else ['podman', 'run', '--rm', '--network', 'none', '--security-opt', 'label=disable', '-v', f'{MOD}:/src:ro', '-w', '/src', 'localhost/fuji-emulator', 'bash', '-c', args]
    r = subprocess.run(run, capture_output=True, text=True)
    assert r.returncode == 0 and ' 0 failed' in r.stdout, r.stdout + r.stderr

def test_the_logic_knows_no_camera():
    for name in 'wifi.h', 'wifi.c':
        text = open(os.path.join(MOD, name)).read()
        assert '0x' not in text and 'fuji' not in text.lower() and 'x-t' not in text.lower()

pytest.importorskip('unicorn')
from wifi_camera import *
if not os.path.exists(os.path.join(BUILT, 'mod-wifi.bin')):
    pytest.skip('run LONG_FILE=1 MODS="iso highlight zebra log startwarn wifi" all/build.sh first', allow_module_level=True)
FACTS = hooks.load(os.path.join(MOD, 'xt2-441.json'))
with open(os.path.join(BUILT, 'mod-wifi.sym')) as f: SYM = {n: int(a, 16) for a, _, n in map(str.split, f)}
with open(os.path.join(BUILT, 'mod-wifi.bin'), 'rb') as f: CODE = f.read()
CHANGES = hooks.changes(FACTS, SYM, None)
SIZE, FIRST = 0x28000, 0x10000                          # of a picture, of the first piece
STEPS = 40                                              # more than any case has

def stock(**how): return Camera(**how)
def fixed(**how): return Camera(CHANGES, [(SYM['CODE'], CODE)], **how)
def quiet(c):
    """The firmware reported no impossible state, nothing is left to do, and nothing remembered."""
    assert not c.reports and not any(c.queues.values()) and not any(c.uc.mem_read(SYM['STATE'], 16)); return c
def works(c):
    """Pictures can be looked at and read as always."""
    r = c.info(77); assert r[0] == OK and 'DSCF0077'.encode('utf-16le') in r[1]
    assert c.piece(78, 0, FIRST) == (OK, picture(78)[:FIRST]); assert c.piece(78, FIRST, SIZE) == (OK, picture(78)[FIRST:]); assert quiet(c).states() == (3, 2, 1)
def is_info(r, handle): return bool(r) and r[0] == OK and ('DSCF%04d' % handle).encode('utf-16le') in r[1]
def is_thumb(r, handle): return r == (OK, picture(handle)[THUMBNAIL[0]:sum(THUMBNAIL)])
def opened(make, **how):
    """Two pictures looked at, and the first one read only in part."""
    c = make(**how); c.set_whole(True); assert is_info(c.info(1), 1) and is_info(c.info(2), 2)
    assert c.piece(1, 0, FIRST) == (OK, picture(1)[:FIRST]) and c.states() == (4, 7, 10); return c
both = pytest.mark.parametrize('first', (SCREENS, PTP))                         # which task gets its messages first

def swipe(c): return lambda: is_info(c.info(60), 60) and is_thumb(c.thumb(60), 60) and c.piece(1, FIRST, SIZE) == (REFUSED, b'')
def props(c):
    def go():
        c.set_whole(False); c.set_whole(True); assert c.piece(1, FIRST, FIRST) == (OK, picture(1)[FIRST:2 * FIRST])
        c.set_whole(True); return is_info(c.info(1), 1) and c.piece(1, 2 * FIRST, FIRST) == (OK, picture(1)[2 * FIRST:])
    return go
def small(c):
    """As props, but only the start of the picture is loaded for the second ObjectInfo: what lies behind it isn't there any more."""
    def go(): c.set_whole(False); return is_info(c.info(1), 1) and c.piece(1, FIRST, FIRST) == (0x201d, b'')         # invalid parameter: the picture is only that long now
    return go
def abort(c): return lambda: c.piece(2, 0, FIRST) == (OK, picture(2)[:FIRST]) and is_info(c.info(1), 1) and c.piece(2, FIRST, SIZE) == (REFUSED, b'') and c.piece(2, 0, SIZE) == (OK, picture(2))
def thumb_unfinished(c): return lambda: (c.set_whole(True), is_thumb(c.thumb(2), 2) and c.piece(1, FIRST, SIZE) == (REFUSED, b''))[1]
CASES = swipe, props, small, abort, thumb_unfinished

@both
@pytest.mark.parametrize('case', CASES)
def test_answered(case, first):
    c = opened(fixed, first=first); assert case(c)(); works(quiet(c))

@both
@pytest.mark.parametrize('ask', (lambda c: c.info(60), lambda c: c.thumb(60), lambda c: c.piece(60, 0, FIRST), lambda c: (c.set_whole(True), c.info(1))[1]))
def test_the_fault(ask, first):
    """Without the mod: the firmware reports a state that can't be (PLAY:PLAYCONT) and drops the request. It stays as it is: busy, without an answer to this request or to any other that needs a picture."""
    c = opened(stock, first=first); assert ask(c) is None and c.reports == 1 and c.states() == (4, 7, 10)
    assert c.log[-1] == 'REPORT' and c.info(61) is None and c.reports == 2

@both
@pytest.mark.parametrize('whole', (0, 1))
def test_as_always(first, whole):
    """Everything that works without the mod is the same with it: the same answers from the same messages in the same order."""
    def day(c):
        out = []
        for h in range(1, 101 if not whole else min(FILES)): out += [c.info(h), c.thumb(h)]
        for h in 5, 6:
            c.info(h); r = [c.piece(h, at, 0x9000) for at in range(0, SIZE, 0x9000)]; assert not whole or b''.join(d for _, d in r) == picture(h); out += r
        c.piece(7, 0, FIRST); out += [c.poll(), c.info(8)]              # given up as Fujifilm has it: a property is read first
        out += [c.piece(9, 0, FIRST), c.piece(9, FIRST, 0x100), c.piece(9, 0x100, 0x100), c.piece(9, FIRST, SIZE), c.piece(9, 0x100, 0x100)]
        assert all(out) and not c.reports; return out, c.log, c.loads, c.states()
    assert day(stock(first=first, whole=whole)) == day(fixed(first=first, whole=whole))

@both
def test_the_next_request_before_the_end_was_worked_on(first):
    """Read to its end, but the next request is there before the message that says so: the same fault without the mod, if it can come so fast."""
    def go(make):
        c = make(first=first); c.set_whole(True); c.info(1); c.piece(1, 0, FIRST); n = c.piece(1, FIRST, SIZE, wait=False)
        while c.answer(n) is None: assert c.step()
        c.queues[PTP].appendleft(('packet', 0, struct.pack('<IHHII', 16, 1, INFO, n + 1, 60))); c.number += 1; c.settle(); return c, c.answer(n + 1)
    c, r = go(stock); assert r is None and c.reports
    c, r = go(fixed); assert is_info(r, 60); works(quiet(c))

def test_never_the_bytes_of_another_picture():
    def go(make): c = make(); c.set_whole(True); assert c.piece(1, 0, SIZE)[1] == picture(1); c.piece(2, 0, FIRST); return c
    c = go(stock); assert c.piece(1, FIRST, 0x100) == (OK, picture(2)[FIRST:FIRST + 0x100])                # the firmware doesn't look
    c = go(fixed); assert c.piece(1, FIRST, 0x100) == (REFUSED, b''); assert c.piece(2, FIRST, SIZE) == (OK, picture(2)[FIRST:]); works(quiet(c))

def test_behind_the_end():
    """A piece behind all that is loaded: silence without the mod."""
    def go(make): c = make(whole=False); c.info(1); c.put('I', OBJECTS + 0x24, SIZE); return c, c.piece(1, FIRST, 0x100)
    c, r = go(stock); assert r is None
    c, r = go(fixed); assert r == (REFUSED, b''); works(quiet(c))

@both
@pytest.mark.parametrize('command', (STOP, ABORT, DISCONNECT))
def test_the_camera_ends_it_meanwhile(command, first):
    """The end of the viewer, an abort or a disconnect after each step of the change from one picture to the next: ends as the same command does without the mod, and nothing is remembered."""
    def alone(before):
        c = stock(first=first); c.set_whole(True); before(c); c.command(command); c.settle(); return c.states()
    held, idle = alone(lambda c: c.piece(1, 0, FIRST)), alone(lambda c: None)
    for k in range(STEPS):
        c = opened(fixed, first=first); n = c.info(60, wait=False)
        done = not all([c.step() for _ in range(k)])
        c.command(command); c.settle(); assert not c.reports and not any(c.uc.mem_read(SYM['STATE'], 16)), k
        assert c.states() in (held, idle), (k, c.states())
        if done: break
    else: raise AssertionError('not at its end')
    assert k > 8

@both
def test_two_at_once(first):
    """PTP has one request at a time. If a phone breaks that, after each step of a load: the fault without the mod; with it the second one is answered, maybe with an error, and all goes on."""
    faults = codes = 0
    for make in stock, fixed:
        for second in INFO, PIECE:
            for k in range(1, STEPS):
                c = make(first=first); c.set_whole(True); c.info(60, wait=False); done = not all([c.step() for _ in range(k)])
                n = c.ask(second, 61, 0, FIRST, wait=False) if second == PIECE else c.info(61, wait=False); c.settle()
                if make is stock: faults += c.reports > 0
                else: assert c.answer(n) and not c.reports, (k, second); codes += c.answer(n)[0] != OK; c.poll(); works(quiet(c))
                if done: break
    assert faults > 8 and codes

def test_before_the_viewer_is_open():
    """The camera is still opening the viewer for the second time when the request comes."""
    def go(make): c = make(first=PTP); c.command(STOP); c.settle(); c.command(START); return c, c.info(5)
    c, r = go(stock); assert r is None and c.reports
    c, r = go(fixed); assert is_info(r, 5); works(quiet(c))

# ---- files above 16 MB, and those of type 8 (films, probably): the firmware reads them in windows of 12 MB, and the piece behind a window is of kind 3
MB = 1 << 20
big = pytest.mark.parametrize('handle', (90, 91, 92))
def read(c, handle, size, at=0, end=None):
    """The file from `at`, as a phone does: it goes on where the last answer ended."""
    out = []
    while at < (end or len(picture(handle))):
        r = c.piece(handle, at, size); assert r and r[0] == OK and r[1] == picture(handle)[at:at + len(r[1])] and r[1], (hex(at), r and hex(r[0])); at += len(r[1]); out.append((at, len(r[1])))
    return out

@both
@big
@pytest.mark.parametrize('size', (MB, 4 * MB, 5 * MB, 32 * MB))
def test_a_big_file(handle, size, first):
    """Read to its end: every byte is right, and with the mod all is as without it."""
    def go(make): c = make(first=first); c.set_whole(True); out = read(c, handle, size); assert not c.reports and c.states() == (3, 2, 1); return c, out
    a, b = go(stock), go(fixed); assert a[1] == b[1] and (a[0].log, a[0].loads) == (b[0].log, b[0].loads); assert is_info(b[0].info(60), 60); works(quiet(b[0]))

@both
@big
@pytest.mark.parametrize('ask', (lambda c: is_info(c.info(60), 60), lambda c: is_thumb(c.thumb(60), 60), lambda c: c.piece(60, 0, FIRST) == (OK, picture(60)[:FIRST])))
def test_from_a_big_file_to_the_next(handle, ask, first):
    """After 1, 2, 3 and 4 pieces of 4 MB, so in the first window and in the second: the same fault without the mod."""
    for pieces in 1, 2, 3, 4:
        if pieces * 4 * MB >= len(picture(handle)): break
        for make in stock, fixed:
            c = make(first=first); c.set_whole(True); read(c, handle, 4 * MB, end=pieces * 4 * MB); assert c.states() == (4, 7, 11)
            assert ask(c) == (make is fixed), pieces; assert bool(c.reports) == (make is stock)
        assert c.piece(handle, pieces * 4 * MB, MB) == (REFUSED, b'')           # that file must be started again, and can be
        quiet(c); read(c, handle, 4 * MB); works(c)

@both
@big
def test_while_a_window_is_read(handle, first):
    """The first piece is answered, and the card still works on the second window when the next picture is asked for. It is answered when the card is done, whatever came first."""
    for make in stock, fixed:
        for k in range(1, STEPS):
            c = make(first=first); c.set_whole(True); n = c.piece(handle, 0, MB, wait=False)
            while c.answer(n) is None: assert c.step()
            c.settle_until_reading(); c.card_works = False; c.settle(); n = c.info(60, wait=False); done = not all([c.step() for _ in range(k)]); c.card_works = True; c.settle()
            if make is stock: assert c.answer(n) is None and c.reports
            else: assert is_info(c.answer(n), 60), k; works(quiet(c))
            if done: break

@both
@big
def test_information_on_a_big_file(handle, first):
    """With all of it loaded for its ObjectInfo, the firmware goes through all windows by itself, and for each it reads the information again, 12 MB in front of the memory. With the mod it stops at the second one, and
    the camera is free. The next request comes meanwhile."""
    a, b = stock(first=first), fixed(first=first)
    for c in a, b: c.set_whole(True); assert is_info(c.info(handle), handle) and not c.reports and c.states() == (3, 2, 1)
    windows = range(0, len(picture(handle)), WINDOW); assert a.loads == [(handle, at) for at in windows] and b.loads == a.loads[:3]
    assert a.parsed[0] == b.parsed[0] == handle and len(a.parsed) == len(windows) and len(b.parsed) == 1; works(b); assert b.piece(handle, 0, MB)[1] == picture(handle)[:MB]; faults = 0
    for make in stock, fixed:
        for k in range(200):
            c = make(first=first); c.set_whole(True); n = c.info(handle, wait=False)
            while c.answer(n) is None: assert c.step()
            done = not all([c.step() for _ in range(k)]); n = c.info(60, wait=False); c.settle()
            if make is stock: faults += c.reports > 0
            else: assert is_info(c.answer(n), 60), k; works(quiet(c))
            if done: break
    assert faults

NEXT = {'info': (lambda c, **how: c.info(60, **how), lambda c, r: is_info(r, 60) and c.parsed[-1] == 60),          # what it is made from, not only its name
        'thumb': (lambda c, **how: c.thumb(60, **how), lambda c, r: is_thumb(r, 60)), 'piece': (lambda c, **how: c.piece(60, 0, FIRST, **how), lambda c, r: r == (OK, picture(60)[:FIRST]))}
def next_at_every_step(before, name, first, make=fixed):
    """The next request after each step of what goes on behind `before`, with the card at work, and with the card slow. Gives the steps where it was not answered as it should be."""
    ask, right = NEXT[name]; wrong = []
    for slow in False, True:
        for k in range(200):
            c = make(first=first); c.set_whole(True); before(c); c.card_works = not slow; done = not all([c.step() for _ in range(k)]); n = ask(c, wait=False)
            try:
                c.settle(); early = c.answer(n); assert early is None or right(c, early); c.card_works = True; c.settle(); assert not c.reports and right(c, c.answer(n)); make is stock or works(quiet(c))
            except (AssertionError, RuntimeError) as e: wrong.append((slow, k, str(e)[:80]))
            if done: break
    return wrong
def until(c, n):
    while c.answer(n) is None: assert c.step()
next_one = pytest.mark.parametrize('name', NEXT)

@both
@big
@next_one
def test_the_next_one_while_all_windows_are_gone_through(handle, name, first):
    """The firmware has said already that the window isn't needed, so a second word does nothing, and the next window would answer the new request."""
    wrong = next_at_every_step(lambda c: until(c, c.info(handle, wait=False)), name, first); assert not wrong, wrong

@both
@big
@next_one
@pytest.mark.parametrize('refused', (lambda c, h: c.piece(5, FIRST, 0x100, wait=False), lambda c, h: c.piece(h, len(picture(h)) - 0x100 if len(picture(h)) > 2 * WINDOW else 0, 0x100, wait=False)), ids=('another', 'too far'))
def test_the_next_one_after_a_refused_piece(handle, refused, name, first):
    def before(c): until(c, c.piece(handle, 0, MB, wait=False)); c.settle_until_reading(); until(c, refused(c, handle))
    wrong = next_at_every_step(before, name, first); assert not wrong, wrong

@both
@next_one
def test_the_next_one_after_a_property(name, first):
    """Given up by the phone itself, and the card still reads: nothing is given up twice."""
    def before(c): until(c, c.piece(92, 0, MB, wait=False)); c.settle_until_reading(); until(c, c.ask(GET, 0xd212, wait=False))
    wrong = next_at_every_step(before, name, first); assert not wrong, wrong

@both
def test_a_refused_piece_takes_nothing_away(first):
    """A piece of a picture that is gone, while another one is read: what lies in memory of that one can still be read, also by a phone that goes on as if nothing had happened."""
    for make in stock, fixed:
        c = make(first=first); c.set_whole(True); assert c.piece(2, 0, FIRST)[0] == OK; make is fixed and c.piece(1, FIRST, 0x100) == (REFUSED, b''); assert c.piece(2, FIRST, SIZE) == (OK, picture(2)[FIRST:])
    works(quiet(c))

@both
@big
def test_two_at_once_with_a_big_file(handle, first):
    """A second request after each step of a piece, the first one and the one behind the first window."""
    for at in 0, WINDOW:
        for k in range(1, STEPS):
            c = fixed(first=first); c.set_whole(True); at and read(c, handle, 4 * MB, end=at)
            c.piece(handle, at, MB, wait=False); done = not all([c.step() for _ in range(k)]); n = c.info(60, wait=False); c.settle()
            assert c.answer(n) and not c.reports, (at, k); c.poll(); works(quiet(c))
            if done: break

@both
@pytest.mark.parametrize('command, how', ((STOP, 1), (ABORT, 0), (DISCONNECT, 0)))
def test_the_camera_ends_a_big_file(command, how, first):
    """As with a small one. (STOP with 0 is not possible here: in state 11 the firmware itself calls that a state that can't be, 0x2a507b8, see the next test.)"""
    def go(make, k):
        c = make(first=first); c.set_whole(True); read(c, 90, 4 * MB, end=4 * MB)
        if k is None: c.command(command, how); c.settle(); assert not c.reports; return c.states()
        c.info(60, wait=False); done = not all([c.step() for _ in range(k)]); c.command(command, how); c.settle(); assert not c.reports and not any(c.uc.mem_read(SYM['STATE'], 16)), k
        return c.states(), done
    c = stock(first=first); c.command(command, how); c.settle(); ends = go(stock, None), c.states()
    for k in range(STEPS):
        states, done = go(fixed, k); assert states in ends, (k, states, ends)
        if done: break
    assert k > 8

def test_the_firmware_does_not_know_an_end_in_a_big_file():
    for make in stock, fixed:
        c = make(); c.set_whole(True); read(c, 90, 4 * MB, end=4 * MB); c.command(STOP)
        with pytest.raises(RuntimeError): c.settle()                            # goes on into parts that aren't there in the test
        assert c.reports == 1

@both
def test_given_up_and_then_read_on(first):
    """A property is read in the middle of a big file, so the firmware lets go of it, and the card is still at the next window. What lies in memory can be read on; behind it the firmware is silent for good."""
    def go(make):
        c = make(first=first); c.set_whole(True); n = c.piece(92, 0, 4 * MB, wait=False)
        while c.answer(n) is None: assert c.step()
        c.settle_until_reading(); c.card_works = False; assert c.poll(); assert read(c, 92, 4 * MB, 4 * MB, WINDOW); r = c.piece(92, WINDOW, MB); c.card_works = True; c.settle(); return c, r or c.answer(c.number)
    c, r = go(stock); assert r is None
    c, r = go(fixed); assert r == (REFUSED, b''); read(c, 92, 4 * MB); works(quiet(c))

def test_not_in_order():
    """Over a part of the next window: answered by the firmware, and still so. Two windows on, or back to one that is gone: the firmware gives whatever lies there, or nothing; now an error, and the file can be started again."""
    def go(make, *asked): c = make(); c.set_whole(True); read(c, 92, 4 * MB, end=4 * MB); return c, [c.piece(92, at, MB) for at in asked]
    for make in stock, fixed: c, (r,) = go(make, WINDOW + 5 * MB); assert r == (OK, picture(92)[WINDOW + 5 * MB:][:MB])
    for asked in (2 * WINDOW,), (WINDOW, 4 * MB):
        try: right = go(stock, *asked)[1][-1] == (OK, picture(92)[asked[-1]:][:MB])
        except (RuntimeError, AssertionError): right = False
        assert not right; c, r = go(fixed, *asked); assert r[-1] == (REFUSED, b''); read(c, 92, 4 * MB); works(quiet(c))

SAME = {'info': lambda c, h, **how: c.info(h, **how), 'thumb': lambda c, h, **how: c.thumb(h, **how)}
def right_or_refused(h, at, r): return r == (REFUSED, b'') or bool(r) and r[0] == OK and 0 < len(r[1]) <= MB and r[1] == picture(h)[at:at + len(r[1])]
def after_information(c, h):
    until(c, c.info(h, wait=False)); assert is_info(c.answer(c.number), h)

@both
@big
@pytest.mark.parametrize('what', SAME)
def test_the_same_big_file_looked_at_meanwhile(handle, what, first):
    """Two pieces, the information or the thumbnail of the same file, and then on with it. The camera reads all windows for that, and gives the file up at the second: by then the card reads the third one to where the first
    one was. So nothing of it lies in memory any more, and a later piece says so. Without the mod the request in between is the end."""
    c = stock(first=first); c.set_whole(True); read(c, handle, 4 * MB, end=4 * MB); assert SAME[what](c, handle) is None and c.reports
    c = fixed(first=first); c.set_whole(True); read(c, handle, 4 * MB, end=4 * MB); assert c.piece(handle, 4 * MB, MB) == (OK, picture(handle)[4 * MB:5 * MB])
    r = SAME[what](c, handle); assert is_info(r, handle) if what == 'info' else r == (0x2010, b'')                  # it has no thumbnail in memory: the same without the mod
    for at in 5 * MB, 6 * MB, WINDOW, len(picture(handle)) - MB: assert c.piece(handle, at, MB) == (REFUSED, b''), hex(at)
    read(c, handle, 4 * MB); works(quiet(c))

@both
@big
@pytest.mark.parametrize('slow', (False, True))
def test_a_later_piece_behind_information_on_a_big_file(handle, slow, first):
    """After each step: a piece in the first window, at its end, exactly behind it and one window on. The right bytes or an error, never silence, and never those of the third window."""
    wrong = []
    for at in MB, WINDOW - 4, WINDOW, 2 * WINDOW:
        if at >= len(picture(handle)): continue
        for k in range(200):
            c = fixed(first=first); c.set_whole(True); after_information(c, handle); done = not all([c.step() for _ in range(k)]); c.card_works = not slow
            n = c.piece(handle, at, MB, wait=False); c.settle(); c.card_works = True; c.settle(); r = c.answer(n)
            if not right_or_refused(handle, at, r): wrong.append((hex(at), k, r and hex(r[0])))
            else: assert not c.reports; read(c, handle, 4 * MB); works(quiet(c))
            if done: break
    assert not wrong, wrong

# ---- more than a window in one piece: the answer is what lies there, 12 MB at most, and PTP asks for the next window by itself
BETWEEN = {'nothing': None, 'property': lambda c, h, **how: c.ask(GET, 0xd212, **how), **SAME}
@both
@pytest.mark.parametrize('handle', (93, 94, 95, 96) if os.environ.get('WIFI_ALL') else (93, 94))        # those of 30 and 50 MB take four minutes more
@pytest.mark.parametrize('size', (WINDOW + 1, 13 * MB, 16 * MB, 24 * MB, 0xffffffff, 0), ids=('12 MB + 1', '13 MB', '16 MB', '24 MB', 'all', 'one and the rest'))
@pytest.mark.parametrize('between', BETWEEN)
def test_more_than_a_window_at_once(handle, size, between, first):
    """The whole file, each piece from where the last answer ended and k steps after it, with a quick card and with one that is slow until all else is done. Where the firmware alone answers right, so does the mod, with the
    same bytes; elsewhere it answers right or refuses, and so it does after the information or the thumbnail of the file, when it is given up. `between`: asked behind the first piece."""
    def go(make, k, slow):
        c = make(first=first); c.set_whole(True); c.info(handle); out = []; at = 0; done = True
        while at < len(picture(handle)):
            n = c.piece(handle, at, size or (0xffffffff if at else MB), wait=False)
            try: slow and c.settle(); c.card_works = True; until(c, n)
            except (RuntimeError, AssertionError, unicorn.UcError): out.append(None); break
            r = c.answer(n); out.append(r[0] == OK and r[1] == picture(handle)[at:at + len(r[1])] and len(r[1]) or hex(r[0]))
            if r[0] != OK or type(out[-1]) is str: break
            c.card_works = not slow; done &= not all([c.step() for _ in range(k)])
            if at == 0 and BETWEEN[between]:
                try: n = BETWEEN[between](c, handle, wait=False); slow and c.settle(); c.card_works = True; until(c, n); c.card_works = not slow
                except (RuntimeError, AssertionError, unicorn.UcError): out.append(None); break
            at += len(r[1])
        c.card_works = True; return c, out, done
    for slow in False, True:
        for k in 0, 1, 2, 3, 4, 6, 9, STEPS:
            _, a, _ = go(stock, k, slow); c, b, done = go(fixed, k, slow)
            if between not in SAME and all(type(x) is int for x in a): assert a == b, (slow, k, a, b)
            else: assert all(type(x) is int for x in b[:-1]) and (type(b[-1]) is int or b[-1] == hex(REFUSED)), (slow, k, a, b)
            c.settle(); assert not c.reports, (slow, k); c.poll(); works(quiet(c))
            if done: break

# ---- the thumbnail of a picture whose information PTP remembers, while another one was loaded since
@both
@pytest.mark.parametrize('other', (6, 90, 91, 92))
@pytest.mark.parametrize('between', ('nothing', 'property', 'read on'))
def test_the_thumbnail_of_a_picture_that_is_gone(other, between, first):
    """Without the mod: that of the other one, and for a file in windows, which has none, PTP writes its header to an address that is none. With it the picture is loaded again, once."""
    def go(make):
        c = make(first=first); c.set_whole(True); assert is_info(c.info(5), 5) and c.piece(other, 0, FIRST)[0] == OK
        if between == 'property': c.poll()
        elif between == 'read on': assert c.piece(other, FIRST, FIRST)[0] == OK
        return c
    c = go(stock)
    try: wrong = not is_thumb(c.thumb(5), 5)
    except (RuntimeError, AssertionError): wrong = True
    assert wrong; c = go(fixed); assert is_thumb(c.thumb(5), 5); assert c.loads.count(5) == 2 and c.loads[-1] == 5
    assert c.piece(other, FIRST, 0x100) == (REFUSED, b''); works(quiet(c))

@both
def test_the_thumbnail_after_each_step(first):
    """Of the picture that is gone, after each step of what goes on behind the piece of the other one, with a quick and with a slow card."""
    for other in 6, 90, 91, 92:
        for slow in False, True:
            for k in range(200):
                c = fixed(first=first); c.set_whole(True); c.info(5); until(c, c.piece(other, 0, FIRST, wait=False)); c.card_works = not slow; done = not all([c.step() for _ in range(k)])
                n = c.thumb(5, wait=False); c.settle(); c.card_works = True; c.settle(); assert is_thumb(c.answer(n), 5) and not c.reports, (other, slow, k); works(quiet(c))
                if done: break

@both
def test_the_thumbnail_of_a_picture_that_cannot_be_loaded_again(first):
    c = fixed(first=first); c.set_whole(True); c.info(5); c.piece(6, 0, FIRST); c.broken.add(5); r = c.thumb(5); assert r and r[0] != OK and not r[1]
    c.poll(); c.broken.clear(); assert is_thumb(c.thumb(5), 5); works(quiet(c))

@both
@big
def test_a_big_file_with_a_thumbnail_is_not_loaded_on_and_on(handle, first):
    """The firmware makes none for a file in windows. If it did, the information would say so, and each request would load the file once at most."""
    c = fixed(first=first); c.set_whole(True); c.uc.mem_write(0xbb37020, bytes(range(256)) * 2)
    c.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, *_: uc.mem_write(0x242e11c, struct.pack('<II', 0xbb37020, 0x200)), begin=0x2b79900, end=0x2b79900)         # behind the parts of the last loaded window
    small = OK, bytes(range(256)) * 2
    assert c.thumb(handle) == small and c.loads.count((handle, 0)) == 1; assert is_info(c.info(handle), handle); n = c.loads.count((handle, 0)); assert c.thumb(handle) == small and c.loads.count((handle, 0)) <= n + 1
    for k in range(STEPS):
        until(c, c.info(handle, wait=False)); done = not all([c.step() for _ in range(k)]); n = c.loads.count((handle, 0)); assert c.thumb(handle) == small and c.loads.count((handle, 0)) <= n + 1, k
        if done: break
    works(quiet(c))

@both
@pytest.mark.parametrize('whole', (0, 1))
def test_a_gallery_loads_nothing_twice(first, whole):
    """Thumbnails one after another, information and thumbnail of the same picture, first and repeated: the same loads, messages and answers as without the mod. (PTP forgets the information when it gives the thumbnail, so what is repeated is loaded again.)"""
    def go(make):
        c = make(first=first, whole=whole); out = [c.thumb(h) for h in range(1, 11)]
        for h in range(11, 21): out += [c.info(h), c.thumb(h), c.thumb(h), c.info(h)]
        out += [c.thumb(3), c.info(3), c.thumb(3)]; assert all(r and r[0] == OK for r in out) and not c.reports; return out, c.loads, c.log
    a, b = go(stock), go(fixed); assert a == b

@both
def test_after_a_load_that_failed(first):
    """The card gives an error, or the load was cancelled: the number is the new picture's, but in memory lies the old one."""
    def go(make):
        c = make(first=first); c.set_whole(True); assert c.piece(1, 0, SIZE)[1] == picture(1)
        c.broken.add(2); assert c.piece(2, 0, FIRST) == (REFUSED, b''); c.poll(); return c, c.piece(2, FIRST, 0x100)
    c, r = go(stock); assert r == (OK, picture(1)[FIRST:FIRST + 0x100])
    c, r = go(fixed); assert r == (REFUSED, b''); c.poll(); c.broken.clear(); assert c.piece(2, 0, SIZE) == (OK, picture(2)); works(quiet(c))

def test_little_work_for_all_other_messages():
    """The task of the screens has many other messages, also without Wi-Fi."""
    c = fixed(); c.put('H', 0x2430c98, 0x9772); count = []
    h = c.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, *_: count.append(at) if SYM['CODE'] <= at < SYM['CODE_END'] else None)
    c.task = SCREENS; c.run(0x2a5ceb8, until=0x2a5cebc); c.uc.hook_del(h); assert 0 < len(count) < 50

def test_its_place():
    """Two words of the firmware's code and two of its tables, 16 bytes of memory in our own part of the file."""
    assert sorted(CHANGES) == [0x2a52a18, 0x2a52a1c, 0x2c2ea00, 0x2c2ea34] and len(CODE) <= SYM['STATE'] - SYM['CODE'] and SYM['STATE_END'] - SYM['STATE'] == 16
