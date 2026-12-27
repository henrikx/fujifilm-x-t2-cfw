"""Room for our code and data (docs/room.md): nothing in the firmware points there, the test function in ffboot.bin, and what the emulator runs left behind."""
import os, sys
import numpy as np
import pytest
ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path[:0] = [os.path.join(ROOT, 'room'), os.path.join(ROOT, 'card')]
import make
import places
if not os.path.exists(make.UPDATE) or not os.path.exists(os.path.join(ROOT, 'work', 'seg_440000.bin')):
    pytest.skip('needs the firmware', allow_module_level=True)
OUT, BUILT = os.path.join(ROOT, 'work', 'emu-out'), os.path.join(ROOT, 'work', 'room')

@pytest.fixture(scope='module')
def firmware():
    return places.parts()

def need(path):
    if not os.path.exists(path):
        pytest.skip('run the scripts of docs/room.md first: ' + path)
    return path

@pytest.mark.parametrize('place', places.WATCH)
def test_no_code_uses_an_address_in_the_place(firmware, place):
    found = [r for r in places.refs(*place, firmware) if r[2] != 'word' and r[1] < places.CODE[r[0]]]
    assert found
    assert not [r for r in found if r[2] == 'jump']
    assert not [r for r in found if r[2] in ('pair', 'mov') and places.use(firmware, *r[:2], r[3]) == 'memory']
    assert {r[1] for r in found if r[2] == 'literal'} <= {0xdefcf0, 0xdf2348}                 # the exponential and the logarithm: numbers

def test_the_search_finds_what_is_known(firmware):
    texts = places.refs(0x5bacc, 0x5bad0, firmware)                                         # the pointer to the page table
    assert any(r[0] == 'kernel' and r[2] == 'pair' and places.use(firmware, *r[:2], r[3]) == 'memory' for r in texts)
    assert ('kernel', 0x58864, 'literal', 0x108000) in places.refs(0x108000, 0x108004, firmware)
    assert ('main', 0xce5158, 'jump', 0xce3c7c) in places.refs(0xce3c7c, 0xce3c80, firmware)
    assert any(r[2] == 'mov' and r[3] == 0x40000000 for r in places.refs(0x40000000, 0x40000001, firmware))

def test_every_language_is_loaded_to_the_same_place(firmware):
    base, main = firmware['main']
    table = np.frombuffer(main, '<u4', 35 * 3, 0xf7ee2c - base).reshape(35, 3)
    assert set(table[:, 1]) == {4} and set(table[:, 2]) == {0x630000}                       # 4 times 64 KB
    assert len(set(table[:, 0])) == 35

def test_rights():
    words = np.zeros(0x200000 // 4, np.uint32)
    words[places.TABLE // 4] = 0x108000
    l1 = words[0x108000 // 4:][:4096]
    l1[0], l1[1], l1[2] = 0x88001, 0x114c06, 0x20cc12
    l1[16] = 0x05054c06                                                                     # 16 MB section
    l2 = words[0x88000 // 4:][:256]
    l2[4:16] = [0x536 | k << 12 for k in range(4, 16)]
    l2[16:32] = 0x14435
    l2[32] = 0x20737
    r = places.rights(words)
    assert r[0] == [0, 0x4000, 'nobody', 0]
    assert r[1] == [0x4000, 0x20000, 'rwx cached', 0]
    assert r[2] == [0x20000, 0x21000, 'r-- cached', 0]
    assert [0x100000, 0x200000, 'rwx cached', 0] in r
    assert [0x1000000, 0x1100000, 'rwx cached', 0x4000000] in r

def test_the_test_file():
    import image
    sym = image.symbols() if os.path.exists(need(os.path.join(BUILT, 'ffboot-test.bin'))) else {}
    with open(os.path.join(BUILT, 'ffboot-test.bin'), 'rb') as f, open(os.path.join(make.OUT, 'ffboot.bin'), 'rb') as g:
        new, old = f.read(), g.read()
    assert len(new) == len(old) == make.SIZE
    changed = np.flatnonzero(np.frombuffer(new, np.uint8) != np.frombuffer(old, np.uint8))
    assert all(make.CALL <= i < make.CALL + 4 or sym['CODE'] <= i < sym['CODE_END'] or i >= len(old) - 4 for i in changed.tolist())
    assert int.from_bytes(new[-4:], 'little') == make.total(new[:-4])
    assert sym['pressed'] + 4 * sym['ADDS'] < sym['CODE_END']
    with pytest.raises(ValueError):
        image.image(new, b'\1' * 4, sym)                                                    # the place is taken
    with pytest.raises(ValueError):
        image.image(old, bytes(sym['CODE_END'] - sym['CODE'] + 4), sym)

@pytest.mark.parametrize('run', ['b', 'd', 'f', 'w', 't'])
def test_untouched_in_the_emulator(run):
    """The pattern written before the first instruction, after a walk through the modes (room/survey.py). t: our file lies up to 0x31000."""
    same = np.unpackbits(np.fromfile(need(os.path.join(OUT, f'room-{run}.bits')), np.uint8)).astype(bool)
    for start, end in places.WATCH:
        assert same[max(start, 0x31000 if run == 't' else 0) // 16:end // 16].all()
    assert not same[0x10d9f74 // 16:0x10da300 // 16].all()                                  # a stack: the check can fail

def test_who_may_run_and_write_there():
    words = np.fromfile(need(os.path.join(OUT, 'room-b.ram')), '<u4')
    table = places.rights(words)
    for start, end in places.WATCH:
        assert [r[2:] for r in table if r[0] <= start and end <= r[1]] == [['rwx cached', 0]]
    of = lambda a: next(r[2] for r in table if r[0] <= a < r[1])
    assert of(0x13d4100) == 'r-x cached' and of(0xf59b48) == of(0x19c4000) == 'r-- cached' and of(0xfa7b76) == 'rw- cached'
