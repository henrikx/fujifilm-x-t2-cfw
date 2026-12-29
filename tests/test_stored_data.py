"""How the X-T2 keeps its settings records in flash: the firmware's own functions in Unicorn with a flash made of a dict (docs/stored-data.md).
The whole firmware with a real power-off: store/try_store.py."""
import copy, os, struct, sys
import pytest
ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path[:0] = [os.path.join(ROOT, 'store'), os.path.join(ROOT, 'menu'), os.path.join(ROOT, 'afmode')]
import records
unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP
import patches as menu
if not os.path.exists(os.path.join(ROOT, 'work', 'seg_230000.bin')):
    pytest.skip('needs the unpacked firmware in work/', allow_module_level=True)

END, STACK, RECORD, OUT = 0x10000000, 0x100f0000, 0x10010000, 0x10020000
READ, PROGRAM, ERASE = 0xce3cb8, 0xce3da4, 0xce3f28             # the three ways to the flash behind the firmware blocks: (block, offset, size, memory), (block, blocks)
INIT, OPEN, SAVE, NEWEST = 0xce6ab4, 0xce6b34, 0xce6ffc, 0xce6cd8
SETTINGS = 2, 0x1000, 0x20, 0, 0xce8b60, 0xfae2d0, 0xce8f98, 0xfae2d0, OUT      # as 0xce9424 opens it

class PowerOut(Exception): pass

class Camera:
    """Memory of a camera just switched on, over a flash that stays. power: commands to the flash before the power goes; the last is done by half."""
    def __init__(s, flash, power=None):
        s.flash, s.power, s.done, s.out = flash, power, [], False
        uc = s.uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
        uc.mem_map(0, 0x3000000); uc.mem_map(END, 0x100000)
        for base, data in SEGMENTS.items(): uc.mem_write(base, data)
        for a in (0xcef4ac, 0xcef4f8, READ, PROGRAM, ERASE): uc.mem_write(a, struct.pack('<II', 0xe3a00000, 0xe12fff1e))      # mov r0, #0; bx lr
        for a in (READ, PROGRAM, ERASE): uc.hook_add(unicorn.UC_HOOK_CODE, s._flash, begin=a, end=a)
        uc.mem_write(0xfadc58, b'\1')                           # the flash is ready
        assert s.call(INIT) == 0 and s.call(OPEN, *SETTINGS) == 0
        s.handle = s.word(OUT); s.read()                         # as at every start: this finds the half to go on in

    def word(s, a): return struct.unpack('<I', s.uc.mem_read(a, 4))[0]

    def call(s, address, *args):
        uc = s.uc
        for i, v in enumerate(args[:4]): uc.reg_write(UC_ARM_REG_R0 + i, v)
        uc.mem_write(STACK, struct.pack(f'<{len(args[4:])}I', *args[4:])); uc.reg_write(UC_ARM_REG_SP, STACK); uc.reg_write(UC_ARM_REG_LR, END)
        uc.emu_start(address, END, count=30_000_000)
        if s.out: raise PowerOut
        assert uc.reg_read(UC_ARM_REG_PC) == END
        return uc.reg_read(UC_ARM_REG_R0)

    def _flash(s, uc, address, size, _):
        a, b, n, memory = (uc.reg_read(UC_ARM_REG_R0 + i) for i in range(4))
        if address == READ:
            return uc.mem_write(memory, records.read(s.flash, a * 0x10000 + b, n))
        last = s.power is not None and len(s.done) == s.power - 1
        if address == ERASE:
            s.done.append(('erase', a, b))
            for k in range(a * 16, (a * 16 + b * 16) - (b * 8 if last else 0)): s.flash.pop(k, None)
        else:
            s.done.append(('program', a * 0x10000 + b, n)); data = bytes(uc.mem_read(memory, n)); old = records.read(s.flash, a * 0x10000 + b, n)
            assert all(new & o == new for new, o in zip(data, old)), 'would need an erase first'
            records.write(s.flash, a * 0x10000 + b, data[:n // 2] if last else data)
        if last: s.out = True; uc.emu_stop()

    def save(s, value):
        s.uc.mem_write(RECORD, page(value)); s.done = []
        assert s.call(SAVE, s.handle, 0, RECORD) == 0

    def read(s):
        if s.call(NEWEST, s.handle, 0, OUT + 8): return None
        return bytes(s.uc.mem_read(s.word(OUT + 8), 0x1000))

SEGMENTS = menu.segments()
def page(value): return b'\0\0\xff\xff' + struct.pack('<I', value) + bytes(0x1000 - 8)
def value(record): return record and struct.unpack_from('<I', record, 4)[0]

def saves(n, flash=None):
    flash = {} if flash is None else flash; c = Camera(flash)
    for k in range(n): c.save(k + 1)
    return flash, c

def test_check_values_are_the_firmware_s():
    flash, _ = saves(1); a, record, number = records.newest(flash, 'settings')
    assert records.good(record) and a == 0x3de0000
    assert not records.good(record[:9] + b'\1' + record[10:])

def test_a_store_goes_round_its_two_halves_and_never_erases_the_newest_record():
    flash, places, erased = {}, [], []; c = Camera(flash)
    for k in range(70):
        before = records.newest(flash, 'settings')
        c.save(k + 1)
        for what, block, *_ in c.done:
            if what == 'erase': erased.append(block); assert before is None or not block * 0x10000 <= before[0] < (block + 2) * 0x10000
        a, record, _ = records.newest(flash, 'settings'); places.append(a)
        assert value(record) == k + 1 == value(Camera(flash).read())
    assert places[:32] == [h * 0x10000 + i * 0x1000 for h in (0x3de, 0x3e0) for i in range(16)] and places[32] == 0x3de0000
    assert set(erased) == {0x3de, 0x3e0}

@pytest.mark.parametrize('n', (1, 5, 16, 32, 33))
def test_power_lost_while_saving_leaves_the_last_record(n):
    """n saves done, then the power goes at each command of the next one, which is done by half. The next start must have the old or the new record."""
    flash, c = saves(n); c.save(1000); commands = len(c.done)
    for at in range(1, commands + 1):
        flash, _ = saves(n); c = Camera(flash, power=at)
        with pytest.raises(PowerOut): c.save(1000)
        assert value(Camera(copy.deepcopy(flash)).read()) == n
        again = Camera(flash); again.save(2000)
        assert value(Camera(flash).read()) == 2000

def test_one_wrong_bit_is_repaired_two_lead_to_the_record_before():
    flash, _ = saves(3); a, record, _ = records.newest(flash, 'settings')
    records.write(flash, a + 0x500, [1]); assert Camera(flash).read()[:0xf7c] == record[:0xf7c]
    records.write(flash, a + 0x500, [3]); assert value(Camera(flash).read()) == 2
    for k in range(3): records.write(flash, 0x3de0500 + k * 0x1000, [3])
    assert Camera(flash).read() is None                         # then 0xce9424 takes the defaults

def test_our_bytes_do_not_overlap_and_lie_in_the_checked_part():
    import af_mode
    places = [o for g in records.OURS.values() for o in g]
    assert len(set(places)) == len(places) == 13 and af_mode.NEW == 0x6e0 and menu.CHOICE == 0xd00
    assert all(0x6c2 < o < 0xe44 and records.MAIN + o < records.PARITY for o in places)
