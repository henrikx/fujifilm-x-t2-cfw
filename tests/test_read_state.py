"""log/read_state.py: what it says about XT2STATE.TXT (docs/card-log.md). The sample is from all/try_log_raw.py, the whole emulated camera: with stripes, live view brighter than the photo, a photo then."""
import os, subprocess, sys
import pytest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'log'))
import read_state
with open(os.path.join(ROOT, 'tests', 'card_log_sample.txt'), 'rb') as f: DATA = f.read()

def changed(k, *pairs):
    """Record k with something else in it, and its sum right again."""
    t = read_state.parts(DATA)[k]
    for a, b in pairs: assert a in t; t = t.replace(a, b)
    body = t[:t.rindex(b'END ')]
    return read_state.record(body + b'END %d\r\n' % read_state.total(body))

def test_the_sample():
    good, bad = read_state.read(DATA); assert not bad and [x['number'] for x in good] == [1, 2, 3]
    a, b, c = good
    assert a['set']['RAW'] == 1 and a['share']['G'][18] == 13106 and len(a['rest']) == 32 and a['event'][0]['kind'] == 'ASKED' and a['rest'][-1]['darker'] == 80
    assert 'stripes' in read_state.why(a) and '3 of 64 zones' in read_state.why(a)
    assert 'NO STRIPES' in read_state.why(b) and 'brighter than the photo' in read_state.why(b)
    assert c['event'][0]['file'] == 1 and 'NO STRIPES' in read_state.why(c)
    text = read_state.show(c); assert text.splitlines()[0].startswith('Record 3') and 'DSCF0001' in text and len(text.splitlines()) < 16 and max(map(len, text.splitlines())) < 200

@pytest.mark.parametrize('pairs, says', [
    ([(b'RAW=1', b'RAW=0')], 'only a JPEG'), ([(b' 38 4 29\r\nMORE', b' 38 4 13\r\nMORE')], 'ALERT is OFF'), ([(b'LOOK -120 0 ', b'LOOK -120 3 ')], 'dynamic range'),
    ([(b'LOOK -120 0 80 152 ', b'LOOK -120 0 80 - ')], 'nothing has been counted')])
def test_other_reasons(pairs, says):
    x = changed(0, *pairs); assert says in read_state.why(x), read_state.why(x)

def test_faint_stripes_are_no_missing_stripes():
    for reason, says in (b'4', 'aperture'), (b'1', 'brighter than the photo'), (b'0', 'a button was held'):
        x = read_state.why(changed(0, (b'LOOK -120 0 ', b'LOOK -120 ' + reason + b' '), (b' 38 4 29\r\nMORE', b' 38 4 31\r\nMORE'))); assert x.startswith('faint stripes') and says in x, x

OLD = [(b' 38 4 29\r\nMORE', b' 38 4 25\r\nMORE')]                # neither rule had a place at that look
def test_the_counts_were_not_good_when_the_shares_were_old():
    """The stripes go by the shares, not by the last count."""
    assert 'though the counts were good' in read_state.why(changed(0, *OLD))
    for given, says in (b'GIVEN=4200', '4.2 s old'), (b'GIVEN=-', 'there were none'):
        x = read_state.why(changed(0, *OLD, (b'GIVEN=200', given))); assert x.startswith('NO STRIPES') and 'shares' in x and says in x and 'good' not in x, x

def test_the_alert_that_the_counts_go_by():
    assert 'did not count' in read_state.why(changed(0, (b'ZEBRA BY=2', b'ZEBRA ON=0 BY=2')))

ODD = b'FAULT MS=-5200 MODE=36 WIDE=372 HIGH=102 LIMIT=4095 R=32 G=30 B=0 CALM=9 GAP=18\r\n'
def test_faults_and_odd_results():
    """In plain words; and a file from before they were in it, tests/card_log_sample.txt, is read as ever."""
    assert 'odd' not in read_state.show(read_state.record(read_state.parts(DATA)[0]))
    none = changed(0, (b'ZEBRA BY=2', b'FAILED FAULTS=0 ODD=0 AWAY=0 FAILS=0\r\nZEBRA BY=2')); assert 'no result of the unit was odd' in read_state.show(none)
    x = changed(0, (b'ZEBRA BY=2', b'FAILED FAULTS=2 ODD=5 AWAY=1 FAILS=2\r\n' + ODD.replace(b'FAULT', b'FIRST').replace(b'-5200', b'-9000') + ODD + ODD.replace(b'FAULT', b'ODD').replace(b'-5200', b'-40') + b'ZEBRA BY=2'))
    t = read_state.show(x); assert '5 odd results' in t and '2 faults' in t and 'stay away' in t and 'the first fault 9.0 s' in t and 'the last fault 5.2 s' in t and 'the last odd result 0.0 s' in t
    assert '32 of 64 zones in red, 30 of 64 zones in green at limit 4095; sensor mode 36, zones 372 x 102; all was well for 9 results before it; 18 ms' in t and 'in blue' not in t

def test_an_old_fault_stays():
    x = changed(0, (b' FAULT=0', b' FAULT=1'), (b'LOOK -120 0 ', b'LOOK -120 5 ')); t = read_state.show(x); assert 'NO STRIPES: something was not as it has to be' in t and 'until the camera is started anew' in t

def test_the_same_record_twice():
    """Closing failed, and it was written again."""
    p = read_state.parts(DATA); good, bad = read_state.read(p[0] + p[1] + p[1] + p[2]); assert not bad and [x['number'] for x in good] == [1, 2, 3]

def test_what_is_wrong_is_said():
    good, bad = read_state.read(DATA[:-30]); assert len(good) == 2 and 'breaks off' in bad[0]
    good, bad = read_state.read(DATA.replace(b'OURS=2894', b'OURS=2895')); assert len(good) == 2 and 'sum' in bad[0]
    good, bad = read_state.read(b'\0' * 99 + DATA); assert len(good) == 3 and bad
    assert read_state.read(b'')[1]

def test_from_the_shell(tmp_path):
    r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'log', 'read_state.py'), os.path.join(ROOT, 'tests', 'card_log_sample.txt')], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count('Record') == 3 and not r.stderr

def test_a_number_that_is_missing_among_the_failures_does_not_stop_the_reader():
    """The smallest number is written as '-', and a damaged file may lack one."""
    o = dict(MS=None, LIMIT=None, MODE=None, WIDE=None, HIGH=None, CALM=None, GAP=None, R=None, G=1, B=0)
    f = dict(ODD=1, FAULTS=1, FAILS=1, AWAY=0); base = dict(count=dict(FAULT=1), first=o, odd=o)
    assert any('green' in line for line in read_state.failed(dict(base, failed=f)))
    for k in f: assert read_state.failed(dict(base, failed={a: b for a, b in f.items() if a != k}))
    for k in o: assert read_state.failed(dict(base, failed=f, first={a: b for a, b in o.items() if a != k}))
