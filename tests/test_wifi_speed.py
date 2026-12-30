"""The least wait before a lost packet is sent again (mods/wifispeed/, docs/wifi-speed.md): the firmware's own TCP code in Unicorn, its settings, its clock and timers, the measuring of the way to and fro, the wait
and the end of a connection. Ours: the locks, and the sending itself; that a packet should go again is noted, and the timer is started as the firmware does behind it (0x2ba9da4). Only the last test needs a build."""
import os, struct, sys
import pytest
pytest.importorskip('unicorn')
import unicorn
from unicorn.arm_const import *
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'mods')]
import hooks
FACTS = hooks.load(os.path.join(ROOT, 'mods', 'wifispeed', 'xt2-441.json'))
CHANGES = hooks.changes(FACTS, {}, None)
STACK, END, SOCKET, TCP, PACKET, ACK = 0x2e00000, 0x2f00000, 0x2d00000, 0x2d01000, 0x2d02000, 0x2d03000
PICTURES, LIVE_VIEW, EVENTS = 0x2b5ff88, 0x2b6c050, 0x2b6df04                     # set up a socket
ROUND, UNIT = 60, 100                                                           # one round of the timer task: ms, and what the network code's own clock goes on. The first from the emulated camera
LEAST, LIMIT, WAIT, TIMER, FLAGS, TRIES = 0x144, 0x310, 0x14c, 0x100, 0x33a, 0x30c     # in the connection
SENDS = 0x200                                                                   # in FLAGS: something is on its way
SIZE = 1460

class Tcp:
    def __init__(s, new, setup=PICTURES):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7); uc.mem_map(0x20000, 0x2fe0000); uc.mem_map(0x38100000, 0x400000)
        for at, name in (0xb51000, 'seg_230000.bin'), (0x13d4000, 'seg_440000.bin'), (0x24b7000, 'seg_820000.bin'):
            with open(os.path.join(ROOT, 'work', name), 'rb') as f: uc.mem_write(at, f.read())
        for at, (old, word) in CHANGES.items() if new else ():
            assert s.word(at) == old; uc.mem_write(at, struct.pack('<I', word))
        s.again, s.over, s.rounds = [], None, 0
        for at in 0x2bad22c, 0x2bad23c, 0x2b998b4, 0x2b99798, 0x2b9e4c4, 0x2bad1fc, 0x2b99700, 0x2b9e0d8, 0x2b8d18c, 0x2b8d400, 0x2b9d828, 0x2b9afc8: s.stub(at, lambda: 0)
        s.stub(0x2b9df5c, lambda: TCP); s.stub(0x2ba15e8, s.event)
        s.run(0x2b932ac)                                      # the settings that it starts with
        uc.mem_write(TCP + 0x44, b'\x06'); s.run(0x2ba2904, TCP)                # a new connection
        s.put(SOCKET, 5); s.put(SOCKET + 4, 5); s.run(setup, SOCKET); s.run(0x2ba0fd0, TCP); s.set(TIMER - 8, 0)
        s.before = bytes(uc.mem_read(TCP, 0x400)); s.round(3)
    def word(s, at): return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def put(s, at, v): s.uc.mem_write(at, struct.pack('<I', v))
    def get(s, field): return s.word(TCP + field)
    def set(s, field, v): s.put(TCP + field, v)
    def half(s, field, *v):
        if v: s.uc.mem_write(TCP + field, struct.pack('<H', *v))
        return struct.unpack('<H', s.uc.mem_read(TCP + field, 2))[0]
    def stub(s, at, does):
        s.put(at, 0xe12fff1e); s.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, *_: uc.reg_write(UC_ARM_REG_R0, does()), begin=at, end=at)
    def run(s, at, *args):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): s.uc.reg_write(r, v)
        s.uc.reg_write(UC_ARM_REG_SP, STACK); s.uc.reg_write(UC_ARM_REG_LR, END)
        try: s.uc.emu_start(at, END, count=1_000_000)
        except unicorn.UcError as e: raise RuntimeError(f'{e} at {s.uc.reg_read(UC_ARM_REG_PC):#x}') from None
        assert s.uc.reg_read(UC_ARM_REG_PC) == END and s.uc.reg_read(UC_ARM_REG_SP) == STACK
    def event(s):
        what = s.uc.reg_read(UC_ARM_REG_R2)
        if what == 9: s.again.append(s.rounds)
        else: assert what == 0xb and s.get(0x304) == 0x104; s.over = s.rounds   # timed out
        return 0
    def round(s, n=1):
        """What the timer task does each time (0x2baef34)."""
        for _ in range(n): s.rounds += 1; s.run(0x2ba0724); s.run(0x2ba03a8)
    def clock(s): return s.word(0x2488e8c)
    def send(s, packets=1):
        """Packets on their way, the first one the oldest; the timer runs."""
        una = s.get(0x160)
        for k in range(packets):
            at = PACKET + 0x80 * k; s.uc.mem_write(at, bytes(0x80)); s.put(at, at + 0x80 if k < packets - 1 else 0); s.put(at + 0xc, SIZE); s.put(at + 0x28, s.clock())
        s.set(0x84, PACKET); s.set(0x58, packets * SIZE)
        for f in 0x164, 0x168: s.set(f, una + packets * SIZE)
        s.set(0x170, una)
        s.half(FLAGS, SENDS); s.half(0x330, SIZE); s.uc.mem_write(TCP + 0x346, b'\x06'); s.run(0x2ba002c, s.get(TIMER), s.get(WAIT)); s.start = s.rounds
    def ack(s, upto=0):
        """An acknowledgement comes: 0 is one more of the same."""
        s.uc.mem_write(ACK, bytes(0x200)); info, head = ACK + 0x80, ACK + 0x100
        s.put(ACK + 0x18, info); s.put(info + 0x40, head); s.put(info + 0x30, s.get(0x18c)); s.put(head + 4, s.get(0x19c)); s.put(head + 8, s.get(0x160) + upto); s.uc.mem_write(head + 12, b'\x50\x10')
        s.run(0x2ba49b0, TCP, ACK)
    def known(s, rounds, n=12):
        """n packets that were answered after so many rounds each."""
        for _ in range(n): s.send(); s.round(rounds); s.ack(SIZE)
        assert not s.again; return s
    def silent(s):
        """Nothing comes back any more: after how many rounds it was sent again each time, and when the connection ends."""
        s.send(); n = 0
        while s.over is None:
            s.round(); assert s.rounds - s.start < 20000
            if len(s.again) > n: n += 1; s.run(0x2ba002c, s.get(TIMER), s.get(WAIT)); s.half(FLAGS, s.half(FLAGS) & 0xbeff)
        return [b - a for a, b in zip([s.start, *s.again], [*s.again, s.over])]
    def lost(s):
        """One packet is lost, and nothing else is on its way."""
        s.send()
        while not s.again: s.round()
        return s.again[0] - s.start

def test_the_setting():
    """Only the least wait is another one, and only where pictures are sent; live view's 40 and the socket for events stay."""
    a, b = Tcp(False), Tcp(True); assert (a.get(LEAST), b.get(LEAST)) == (1000, 400) and a.get(LIMIT) == b.get(LIMIT) == 12
    differ = {k & ~3 for k in range(0x400) if a.before[k] != b.before[k]}; assert differ == {LEAST}, [hex(k) for k in differ]
    for setup, least in (LIVE_VIEW, 40), (EVENTS, 1000): a, b = Tcp(False, setup), Tcp(True, setup); assert a.get(LEAST) == b.get(LEAST) == least and a.before == b.before

@pytest.mark.parametrize('answered', (0, 1, 2))
def test_a_lost_packet(answered):
    """Sent again after 4 rounds in place of 10; when the way to and fro is long, as long as that needs."""
    a, b = Tcp(False).known(answered).lost(), Tcp(True).known(answered).lost()
    assert a == 10 and b == 4, (a, b)

def test_a_slow_way():
    """Where the measured time asks for more than the least wait, both wait the same."""
    a, b = (Tcp(new).known(12).lost() for new in (False, True)); assert a == b > 12, (a, b)

@pytest.mark.parametrize('answered', (0, 1, 3, 8))
def test_a_silent_phone(answered):
    """13 waits, then the end. In all it takes nearly as long as with Fujifilm's setting, since the later waits are far longer than either."""
    a, b = (Tcp(new).known(answered).silent() for new in (False, True)); print(answered, a, sum(a) * ROUND / 1000, b, sum(b) * ROUND / 1000)
    assert len(a) == len(b) == 13 and 0.94 * sum(a) < sum(b) <= sum(a) and all(x == y or x == 10 for x, y in zip(a, b)), (a, b)

def test_fast_retransmit_is_there():
    """The third acknowledgement of the same place, with packets behind the lost one, sends it again at once, with either. One is enough when the packet is older than the wait."""
    again = lambda t: t.half(FLAGS) & 0x500 == 0x500
    for new in False, True:
        t = Tcp(new).known(0); t.send(8)
        for third in False, False, True: t.ack(); assert again(t) == third
    for new, rounds, at_once in (False, 3, False), (False, 9, False), (True, 3, False):
        t = Tcp(new).known(0); t.send(8); t.round(rounds); t.ack(); assert again(t) == at_once

BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all-highlight-zebra-log-warn-wifi-long')
@pytest.mark.skipif(not os.path.exists(os.path.join(BUILT, 'mod-wifi.bin')), reason='needs a build with mods/wifi/')
def test_in_the_build():
    """One row in the table of changes, and none with WIFI_SPEED=0."""
    with open(os.path.join(BUILT, 'ffboot.bin'), 'rb') as f: data = f.read()
    (at, (old, new)), = CHANGES.items(); assert data.count(struct.pack('<3I', at, old, new)) == os.path.exists(os.path.join(BUILT, 'mod-wifispeed.json')) and new == 0xe3a02000 | 0xe19
