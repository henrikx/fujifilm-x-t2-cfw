"""The start from the memory card (card/): our code in Unicorn, and what is in the two files. The whole start: card/try_card.py."""
import os, random, re, struct, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'card'))
import make as card
unicorn = pytest.importorskip('unicorn')
from unicorn.arm_const import (UC_ARM_REG_CP_REG, UC_ARM_REG_CPSR, UC_ARM_REG_FP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_SP)
if not os.path.exists(os.path.join(card.OUT, 'ffboot.bin')):
    pytest.skip('run card/build.sh first', allow_module_level=True)

ROM = card.flash()                    # LONG_FILE=1: the files of work/card-long/, 262,144 bytes
SYM = card.symbols()
FILES = {n: open(os.path.join(card.OUT, n), 'rb').read() for n in ('ffboot.bin', 'ffsys.bin')}
MAIN = card.unpack(ROM, card.MAIN)
TEXTS, LANGUAGES, TEXTS_LEN = 0x630000, 0x18d0000, 0x40000                  # address; flash, 35 languages one after another
ENGLISH, NORWEGIAN = 1, 18
END, STACK = 0x3000000, 0x3100000
FLASH, CONTROLLER = (0xf0000000, 0xf4000000), 0xfff14000                 # the window and the registers of its controller
OLD, NEW = ('AF MODE\0'.encode('utf-16le'), 'AF TEST\0'.encode('utf-16le'))

class Machine:
    def __init__(s, image=FILES['ffboot.bin'], main=MAIN):
        s.uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); s.uc.ctl_set_cpu_model(unicorn.arm_const.UC_CPU_ARM_CORTEX_A7)
        s.uc.mem_map(0, 0x3200000); s.uc.mem_write(0, image); s.uc.mem_write(card.MAIN_AT, main)
        s.writes = []
        s.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda uc, kind, at, size, value, _: s.writes.append((at, size, value & 0xffffffff)))
        s.uc.reg_write(UC_ARM_REG_SP, STACK)
    def run(s, at, stops=(END,), count=20_000_000):
        """Runs to the first of `stops`; where it is."""
        def look(uc, pc, size, _):
            if pc in stops: uc.emu_stop()
        hooks = [s.uc.hook_add(unicorn.UC_HOOK_CODE, look, begin=x, end=x) for x in stops]
        s.uc.emu_start(at, 0xfffffffc, count=count)
        for h in hooks: s.uc.hook_del(h)
        return s.uc.reg_read(UC_ARM_REG_PC)
    def loaded(s, status=0):
        s.uc.reg_write(UC_ARM_REG_R0, status)
        return s.run(card.CALL, (card.CALL + 4, SYM['stop']))
    def language(s, number=None, result=0, texts=None):
        """The end of the firmware's own loading function, at the hooked instruction."""
        s.uc.mem_write(TEXTS, texts or ROM[LANGUAGES + number * TEXTS_LEN:][:TEXTS_LEN])
        s.uc.mem_write(STACK - 16, struct.pack('<4I', 4, 5, 11, END)); s.uc.reg_write(UC_ARM_REG_SP, STACK - 16)
        s.uc.reg_write(UC_ARM_REG_R0, result)
        assert s.run(SYM['HOOK']) == END
        return bytes(s.uc.mem_read(TEXTS, TEXTS_LEN))

def test_files():
    boot, sys_ = FILES['ffboot.bin'], FILES['ffsys.bin']
    assert (boot, sys_) == card.build()
    assert sys_ == ROM[0x210:0xa10] and card.sha(sys_) == card.FFSYS_SHA
    stock = ROM[0x20000:0x30000]
    assert [i for i in range(0, 0x10000, 4) if boot[i:i + 4] != stock[i:i + 4]] == [0x20, 0xf0, 0xf4, 0xf8, 0xfc, 0x100, 0x69c]
    assert not any(boot[0x10000:0x24000]) and not any(boot[SYM['whole'] + 4:-4]) and len(boot) == card.SIZE == (0x40000 if card.LONG else 0x31000) == SYM['IMAGE_SUM'] + 4

def stop_file():
    return open(os.path.join(card.OUT, 'first', 'ffboot.bin'), 'rb').read()

def test_stop_file():
    """The file that only stops: the reset and exception vectors as in the loader, all leading to three instructions at 0xf0; every other word is a loop of its own.
    None of the camera's code for flash, for devices or for loading the firmware is in it."""
    stop, here = stop_file(), struct.pack('<I', 0xeafffffe)
    assert stop == card.stop_image() and len(stop) == len(FILES['ffboot.bin'])
    assert open(os.path.join(card.OUT, 'first', 'ffsys.bin'), 'rb').read() == FILES['ffsys.bin']
    assert stop[:0x20] == FILES['ffboot.bin'][:0x20] and stop[0x20:0x40] == struct.pack('<I', 0xf0) * 8
    assert stop[0xf0:0xfc] == struct.pack('<3I', 0xf10c01c0, 0xe320f003, 0xeafffffd)                    # cpsid aif; wfi; b back to the wfi
    assert stop[0x40:0xf0] + stop[0xfc:-4] == here * ((len(stop) - 0x40 - 12 - 4) // 4)
    assert struct.unpack('<I', stop[-4:])[0] == card.total(stop[:-4])

@pytest.mark.parametrize('core', [0, 1])
@pytest.mark.parametrize('entry', [0, 4, 0x10, 0x18, 0x1c, 0x4c, 0x180, 0x24000])
def test_stop_file_stops(entry, core):
    """From the reset vector, from an exception, or from anywhere else: nothing read but the vector, nothing written, never out of the loop."""
    m, seen, reads = Machine(stop_file()), set(), []
    if core: second_core(m, 0)
    m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, pc, size, _: seen.add(pc)); m.uc.hook_add(unicorn.UC_HOOK_MEM_READ, lambda uc, kind, at, *_: reads.append(at))
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    for _ in range(3): m.uc.emu_start(entry if not seen else 0xf4, 0xfffffffc, count=1000)               # Unicorn leaves at a wfi; the processor goes on
    assert m.writes == [] and seen <= {entry, 0xf0, 0xf4, 0xf8} and reads in ([], [entry + 0x20])
    if entry < 0x20: assert m.uc.reg_read(UC_ARM_REG_CPSR) & 0x1c0 == 0x1c0

def test_all_instructions_that_can_change_something():
    """Stores and coprocessor writes in the listing: our own mark, one word of code, the text; two cache lines written back. No calls."""
    text = open(os.path.join(card.OUT, 'starter.asm')).read()
    code = [m.group(1).split('@')[0].split() for m in re.finditer(r'^ +[0-9a-f]+:\t[0-9a-f]{8} \t(.*)$', text, re.M)]
    names = [c[0] for c in code]
    assert [' '.join(c) for c in code if c[0].startswith(('st', 'push', 'mcr', 'swp', 'vst'))] == \
        ['str r4, [ip]', 'mcr 15, 0, ip, cr7, cr10, {1}', 'str r3, [r1]', 'mcr 15, 0, r1, cr7, cr10, {1}', 'str r3, [r1], #4']
    assert not [n for n in names if n in ('bl', 'blx', 'svc', 'smc', 'hvc')]

def test_good_image_goes_to_the_loader():
    m = Machine()
    assert m.run(0, (0x180, SYM['stop'], 0x4c)) == 0x180 and m.uc.reg_read(UC_ARM_REG_LR) == 0x104 and [w[:2] for w in m.writes] == [(SYM['started'], 4)]

def test_started_again_from_memory_is_not_checked():
    """The loader has changed its own data by then (0xe974 for one)."""
    m = Machine(); m.run(0, (0x180,)); m.uc.mem_write(0xe974, bytes(4)); m.writes.clear()
    assert m.run(0, (0x180, SYM['stop'], 0x4c)) == 0x180 and m.writes == []

def damaged():
    boot, r = FILES['ffboot.bin'], random.Random(1)
    places = list(range(SYM['loaded'], SYM['loaded'] + 0xd0, 5)) + [0x20 + 0x7c, 0x69c, 0x21100, 0x23fff, 0x30ffc, 0x30fff, len(boot) - 0x100, len(boot) - 4, len(boot) - 1] + [r.randrange(0x100, 0x10000) for _ in range(20)]
    for at in places:
        yield pytest.param(boot[:at] + bytes([boot[at] ^ 1 << r.randrange(8)]) + boot[at + 1:], id=f'flipped-{at:x}')
    for n in (0x200, 0x400, 0x5000, 0x10000, 0x24000, SYM['start'] + 0x20, SYM['loaded'], SYM['whole'], 0x24200, 0x25000, 0x30000, 0x30e00, *([0x31000, 0x31004, 0x38000] if card.LONG else []), len(boot) - 0x200, len(boot) - 4):              # cut short, with what may be in memory behind it
        yield pytest.param(boot[:n] + b'\xa5' * (len(boot) - n), id=f'cut-{n:x}')
        yield pytest.param(boot[:n] + bytes(len(boot) - n), id=f'cut-{n:x}-zero')

@pytest.mark.parametrize('image', list(damaged()))
def test_damaged_image_stops_before_the_loader(image):
    m = Machine(image)
    assert m.run(0, (0x180, SYM['stop'], 0x4c)) in (SYM['stop'], 0x4c) and m.writes == []
    
def test_flipped_bit_in_the_check_itself():
    """Nothing checks the check. A flip there may stop, start the loader or overwrite memory, but does not store to the flash window or its controller."""
    boot, bad = FILES['ffboot.bin'], []
    for at in [*range(0xf0, 0x104), *range(SYM['start'], SYM['stop'])]:
        for bit in range(8):
            for core in (0, 1):
                m = Machine(boot[:at] + bytes([boot[at] ^ 1 << bit]) + boot[at + 1:])
                if core: second_core(m)
                try: m.run(0, (0x180, SYM['stop'], 0x4c), count=400_000 if core == 0 else 2_000)
                except unicorn.UcError: pass
                if m.writes: bad.append((hex(at), bit, core, m.writes))
    assert not [b for b in bad if any(FLASH[0] <= a < FLASH[1] or CONTROLLER <= a < CONTROLLER + 0x1000 for a, *_ in b[3])], bad

def second_core(m, pc=SYM['start']):
    """From here on the machine says it is core 1."""
    m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, size, _: uc.mem_read(at, 4) == MPIDR and (uc.reg_write(UC_ARM_REG_R0, 0x80000001), uc.reg_write(UC_ARM_REG_PC, at + 4)),
                  begin=pc, end=SYM['stop'])
    return m
MPIDR = struct.pack('<I', 0xee100fb0)                                   # mrc p15, 0, r0, c0, c0, 5
RELEASED = 0xe974                                                       # loader: 1 in the file; core 0 makes it 0 at 0x550, then wakes core 1

def test_second_core_waits_until_the_first_one_releases_it():
    """If it came in before that, core 0 would wipe the start reason it had read, and the camera would reset its settings."""
    m = second_core(Machine(FILES['ffboot.bin'][:-4] + bytes(4)))       # it leaves the check to core 0
    assert struct.unpack('<I', m.uc.mem_read(RELEASED, 4)) == (1,)
    at = m.run(0, (0x180, SYM['stop'], 0x4c), count=100_000)
    assert SYM['start'] < at < SYM['stop'] and m.writes == []
    m.uc.mem_write(RELEASED, bytes(4))
    assert m.run(at, (0x180, SYM['stop'], 0x4c), count=100) == 0x180 and m.uc.reg_read(UC_ARM_REG_LR) == 0x104 and m.writes == []

def test_only_core_0_releases_and_always_does():
    """0xe974 has one writer in the loader, on the way of core 0 to the call that wakes core 1; every branch in front of it ends there."""
    code = struct.unpack('<%dI' % (0xdc00 // 4), FILES['ffboot.bin'][:0xdc00])
    assert [4 * i for i, w in enumerate(code) if w & 0xffff0fff == 0xe30e0974] == [0x544]            # movw rX, #0xe974
    assert [4 * i for i, w in enumerate(code) if w == RELEASED] == [0x39c]                          # read at 0x364 by the loader's own wait for core 1
    assert code[0x54c // 4:0x558 // 4] == (0xe3a04000, 0xe5834000, 0xf57ff04f)                      # mov r4, #0; str r4, [r3]; dsb sy
    assert all(0x4e8 <= x < 0x544 for x in code[0x4d0 // 4:0x4e8 // 4])
    ends = [4 * i + 8 + ((code[i] & 0xffffff) << 2) for i in range(0x4e8 // 4, 0x544 // 4) if code[i] >> 24 == 0xea]
    assert ends == [0x544] * 3

def test_interrupts_are_off_while_waiting():
    for m in (Machine(), second_core(Machine())):
        m.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
        m.run(0, (0x180, SYM['stop'], 0x4c), count=1000)
        assert m.uc.reg_read(UC_ARM_REG_CPSR) & 0xc0 == 0xc0

def test_loader_hook_writes_one_word():
    m = Machine()
    regs = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_FP, UC_ARM_REG_SP)
    for r in regs[:3]: m.uc.reg_write(r, 0x1234)
    before = [m.uc.reg_read(r) for r in regs]
    m.loaded()
    assert [w[:2] for w in m.writes] == [(SYM['HOOK'], 4)]
    assert m.uc.reg_read(UC_ARM_REG_R0) == m.uc.reg_read(UC_ARM_REG_R6) == 0 and [m.uc.reg_read(r) for r in regs] == before

@pytest.mark.parametrize('at', [0, 0x1000, 0xce515c - 0xb51000, len(MAIN) - 1])
def test_wrong_firmware_is_not_started(at):
    """Misread from flash, or another version: dark, before any of it runs."""
    m = Machine(main=MAIN[:at] + bytes([MAIN[at] ^ 1]) + MAIN[at + 1:])
    assert m.loaded() == SYM['stop'] and m.writes == []
    m.run(SYM['stop'], count=1000)
    assert m.uc.reg_read(UC_ARM_REG_CPSR) & 0x1c0 == 0x1c0 and SYM['stop'] < m.uc.reg_read(UC_ARM_REG_PC) <= SYM['stop'] + 8

def test_second_core_stays_in_the_loader_when_the_first_one_stops_there():
    """It is running by then. The end of its part of the loader waits until core 0 makes 0xe984 0, at 0x720, behind our check."""
    boot = FILES['ffboot.bin']
    m = second_core(Machine()); m.uc.mem_write(0xe984, struct.pack('<2I', 0x22b, 0x22b))
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xd3)
    at = m.run(0xa44, (0xa7c + 4, END), count=100_000)
    assert 0xa58 <= at <= 0xa84 and m.writes == [(0xe988, 4, 0)]
    code = struct.unpack('<%dI' % (0xdc00 // 4), boot[:0xdc00])
    assert [4 * i for i, w in enumerate(code) if w & 0xffff0fff == 0xe30e0984] == [0x458, 0x714, 0xa44, 0xcd8] and not {0xe980, 0xe984, 0xe988} & set(code)
    assert code[0xce0 // 4] >> 20 == 0xe59                                                   # the one at 0xcd8 only reads

def test_failed_load_is_left_alone_and_reported_on():
    m = Machine(); m.loaded(7)
    assert m.writes == [] and m.uc.reg_read(UC_ARM_REG_R6) == 7

def test_text():
    m = Machine(); m.loaded()
    for _ in range(2):                                          # loaded again: after a change of language, for example
        m.writes.clear()
        texts, stock = m.language(ENGLISH), ROM[LANGUAGES + TEXTS_LEN:][:TEXTS_LEN]
        at = SYM['TEXT'] - TEXTS
        assert stock[at:at + 16] == OLD and texts == stock[:at] + NEW + stock[at + 16:]
        assert [a for a, *_ in m.writes] == [SYM['TEXT'] + 4 * i for i in range(4)]
        assert [m.uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_FP, UC_ARM_REG_SP)] == [0, 4, 5, 11, STACK]

def test_other_languages_and_failed_loads_are_left_alone():
    m = Machine(); m.loaded(); m.writes.clear()
    for n in range(35):
        if n != ENGLISH: assert m.language(n) == ROM[LANGUAGES + n * TEXTS_LEN:][:TEXTS_LEN]
    assert m.language(ENGLISH, result=0xffffffe2) == ROM[LANGUAGES + TEXTS_LEN:][:TEXTS_LEN]
    assert m.uc.reg_read(UC_ARM_REG_R0) == 0xffffffe2 and m.writes == []
