"""The measuring build writes its pages to the card (card_log.c), in Unicorn: the camera's files are made up here, try_card_log.py has the real ones. Needs ultratrack/follow/build.sh."""
import struct
import pytest
import typed
from test_measure import Camera as Measuring, WORLD, MENU
from session import frame_times
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A

OPEN, NEW, WRITE, CLOSE, DROP, SLEEP, PICTURES, FILES = 0xced3e0, 0xffe0000, 0xced504, 0xced554, 0xced664, 0xceed9c, 0x9ae7c0, 0x11892a4
R = A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3
ROWS = 0x748, 0x749, 0x74a, 0xc61

class Camera(Measuring):
    """Each answer of the files' task comes `late` sleeps after the question. fails: {OPEN or WRITE or CLOSE: error}; short: the card is full, only so many bytes fit."""
    def __init__(s, late=1, fails={}, short=None, at_once=False, there=True):
        super().__init__(lambda k: 1, card=True)
        s.asked, s.slept, s.files, s.late, s.fails, s.short, s.at_once, s.waits = [], 0, {}, late, fails, short, at_once, None
        s.uc.mem_map(NEW, 0x1000); s.uc.mem_write(NEW + 0x10c, struct.pack('<I', NEW)); s.write(FILES, 'I', NEW + 0x80)
        if there: s.files['A:\\XT2LOG.TXT'] = b''
        for at in OPEN, NEW, WRITE, CLOSE, DROP, SLEEP:
            s.uc.mem_write(at, struct.pack('<I', 0xe12fff1c))                           # bx ip
            s.uc.hook_add(UC_HOOK_CODE, s._file, begin=at, end=at)
        s.uc.mem_map(PICTURES & ~0xfff, 0x1000)
        s.uc.ctl_flush_tb()
        s.saving(0)
        s.live_frame(WORLD.frame(0))
        s.press((6, 3))
        for t in frame_times(200, 30):
            s.live_frame(WORLD.frame(t))
    def saving(s, n):
        s.uc.mem_write(PICTURES, struct.pack('<2I', 3, 3 + n))
    def _file(s, uc, at, size, _):
        r = [uc.reg_read(k) for k in R]
        go = uc.reg_read(A.UC_ARM_REG_LR)
        if at == SLEEP:
            assert r[0] == 10
            s.slept += 1; s.us += 10_000
            if s.waits and s.slept >= s.waits[0]:
                go, answer = s.waits[1], s.waits[2]; s.waits = None
                for k, v in zip(R, answer): uc.reg_write(k, v)
        else:
            assert s.waits is None
            then, error = r[0], s.fails.get(at, 0)
            if at in (OPEN, NEW):
                s.name = bytes(uc.mem_read(r[1], 32)).split(b'\0')[0].decode(); assert r[2] == (2 if at == OPEN else 1)
                error = error or (6 if at == OPEN and s.name not in s.files else 0)
                assert at == OPEN or s.name not in s.files              # it would be emptied
                answer = error, 0 if error else 7
            elif at == WRITE:
                n = r[2] if s.short is None else min(r[2], s.short)
                s.written = bytes(uc.mem_read(r[3], n)); assert r[1] == 7
                answer = error, 0 if error else n
            else:
                assert r[1] == 7
                if at == CLOSE and not error: s.files[s.name] = s.files.get(s.name, b'') + s.written
                answer = error, 0
            s.asked.append(at)
            if s.at_once:
                go = then
                for k, v in zip(R, answer): uc.reg_write(k, v)
            else:
                s.waits = s.slept + s.late, then, answer
        uc.reg_write(A.UC_ARM_REG_IP, go)
    def opened(s):
        assert s.text(0x748, MENU) == 0
        return [s.text(m) for m in ROWS]
    def log(s): return s.files.get('A:\\XT2LOG.TXT', b'').decode('ascii')

def test_the_file_has_what_the_pages_show():
    c = Camera()
    first = c.opened()
    assert first[0].endswith(' FILE 1') and c.asked == [OPEN, WRITE, CLOSE]
    text = c.log()
    assert text.endswith('\r\n\r\n') and '\n' not in text.replace('\r\n', '')
    head, *lines = text.split('\r\n')[:-2]
    assert head.startswith('XT2 LOG 1 MS ') and ' BUILD ' in head
    pages = [first[:1] + first[1:]] + [c.opened() for _ in range(5)]
    pages[0][0] = pages[0][0].removesuffix(' FILE 1')
    assert lines == [x for k, p in enumerate(pages) for x in (f'PAGE {k + 1}', *p)]
    assert c.asked == [OPEN, WRITE, CLOSE]                      # not at every left, right
    assert c.opened()[0].endswith(' FILE 1')                    # the first page again

def test_a_card_without_the_file():
    c = Camera(there=False)
    assert c.opened()[0].endswith(' FILE 1') and c.asked == [OPEN, NEW, WRITE, CLOSE] and c.log().startswith('XT2 LOG 1 ')
    c = Camera(there=False, fails={NEW: 6})                     # not for ever
    assert c.opened()[0].endswith(' NO FILE') and c.asked == [OPEN, NEW]

def test_with_the_scans():
    c = Camera()
    c.uc.mem_map(0x3f00000, 0x1000)
    c.write(c.sym['shared'], 'I', 2001)
    for n in range(4):
        c.uc.mem_write(0x3f00000, b''.join(struct.pack('<Hh16x', 1, 100 * n + k) for k in range(25)))
        c.uc.mem_write(0x3f00400, struct.pack('<14i', 1, 100, 12, 7, 0, 300, 100 * n + 12, 90, 10, 0, 80, 0, 0, 0))
        c.call(c.sym['scan_logged'], 0x3f00000, 0x3f00400)
    c.opened()
    text = c.log()
    assert [x for x in text.split('\r\n') if x.startswith('PAGE')] == [f'PAGE {k}' for k in (1, 2, 3, 4, 5, 6, 'A1', 'A5', 'B1', 'B5', 'C1', 'C5')]
    assert len(text) < 2000
    (head, pages, scans), = typed.read_file(text)
    assert head['log'] == 1 and len(pages) == 6 and set(scans) == {'A', 'B', 'C'} and scans['A']['count'] == 4 and scans['A']['peak'] == 312
    assert 'number 4' in typed.show_file(text)

def test_again_only_after_a_press():
    c = Camera()
    c.opened(); c.opened(); assert len(c.asked) == 3
    c.press((6, 3)); c.opened()
    assert len(c.asked) == 6 and c.text(0x748).endswith(' FILE 2')
    assert [h['log'] for h, _, _ in typed.read_file(c.log())] == [1, 2]
    d = Camera(); d.uc.mem_write(d.sym['shared'], bytes(4)); d.opened()
    assert d.asked == [] and 'FILE' not in d.text(0x748)       # no press since the start of the camera

@pytest.mark.parametrize('at_once', [False, True])
@pytest.mark.parametrize('what,asked', [(dict(fails={OPEN: 5}), [OPEN]), (dict(fails={WRITE: 3}), [OPEN, WRITE, DROP]), (dict(short=100), [OPEN, WRITE, DROP]), (dict(fails={CLOSE: 3}), [OPEN, WRITE, CLOSE])])
def test_errors(what, asked, at_once):
    c = Camera(at_once=at_once, **what)
    rows = c.opened()
    assert rows[0].endswith(' NO FILE') and c.asked == asked and c.log() == '' and rows[3].startswith(('OK', 'UT'))
    c.fails, c.short = {}, None
    assert c.opened()[0].endswith(' FILE 1')                    # tries again at the next opening, without a press, and then it is the first page again, to show it
    assert c.opened()[0].startswith('BEFORE')
    assert c.log().startswith('XT2 LOG 1 ')

def test_waits_for_pictures_but_not_long():
    c = Camera(); c.saving(2)
    rows = c.opened()
    assert rows[0].endswith(' NO FILE') and c.asked == [] and c.slept <= 70
    assert c.opened()[0].startswith('BEFORE')                   # still none: all pages can be photographed
    c.saving(0); assert c.opened()[0].endswith(' FILE 1')
    assert c.log().startswith('XT2 LOG 1 ')

def test_a_card_that_does_not_answer():
    c = Camera(late=10 ** 9)
    assert c.opened()[0].endswith(' NO FILE') and c.slept <= 70 and c.asked == [OPEN]
    n = c.slept
    c.press((6, 3))
    assert c.opened()[0].endswith(' NO FILE') and c.slept == n and c.asked == [OPEN]        # the text is still the card's, nothing more is asked
    c.waits = (0, *c.waits[1:]); c.late = 1
    c.saving(0)

def test_the_longest_rows_fit():
    c = Camera()
    from test_measure import follow_arm
    at = c.sym['m']
    for name, v in dict(frames=2345, sum=2345 * 113700, most=117200).items():
        c.write(at + 4 * follow_arm.MEASURE.index(name), 'I', v)
    assert c.opened()[0] == 'AV 113.7 MAX 117.2 FILE 1' and c.text(0x749).startswith('PRESS')
