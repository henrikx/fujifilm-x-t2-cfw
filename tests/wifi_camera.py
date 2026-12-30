"""The firmware's own code behind the pictures over Wi-Fi, in Unicorn: PTP (task 0x65), the screens and machines that load a picture (task 0x1d), and the messages between them. For tests/test_wifi.py.

Real: all of PTP from a packet to the answer, the machines 0, 0x59 and 0x5b with all their functions, the messages in their order. Ours: the operating system (messages, copying), the card (a file is what
picture() says), decoding and drawing, the reading of the Exif, the socket. Files above 16 MB, and all of type 8, are read in windows of 12 MB by
machine 0x5d (real too), into two buffers in turn. Each task takes one message at a time; which one is next when both have one, the test says (`first`)."""
import array, gc, os, struct, collections, functools
import unicorn
from unicorn.arm_const import *
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEGMENTS = {0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
STACK, END, RETURN, SCRATCH = 0x2e00000, 0x2f00000, 0xe12fff1e, 0x2d00000
SCREENS, PTP = 0x1d, 0x65                                      # tasks
LOOPS = {SCREENS: (0x2a5ceb8, 0x2430c98), PTP: (0x2b62f68, 0x2430750)}   # in their endless loop: the call that works on a message, and where that lies
OUTER, PARENT, VIEWER, NETWORK = 0x24318c4, 0x2431976, 0x243197a, 0x246ad54       # states of machines 0, 0x59, 0x5b, and of PTP
BUFFER, OBJECTS = 0xaaac040, 0x39240000                        # the loaded picture; the list of pictures, 0x3c bytes each
PIECE, INFO, THUMB, GET, SET = 0x101b, 0x1008, 0x100a, 0x1015, 0x1016
OK, REFUSED = 0x2001, 0x200f
START, STOP, ABORT, DISCONNECT, NEW, RELEASED = 0x806, 0x807, 0x808, 0x803, 0x97e5, 0x97e7
THUMBNAIL = 0x100, 0x200                                      # of every picture: where in the file, how long
WINDOW, SECOND_BUFFER, WINDOW_DONE = 0xc00000, 0xd19a040, 0x12c9
FILES = {90: (0x1200000, 0), 91: (0xe00000, 8), 92: (0x1f00000, 0), 93: (17 << 20, 0), 94: (25 << 20, 0), 95: (30 << 20, 0), 96: (50 << 20, 0)}     # the pictures that are not of the usual kind: how long, type
READ_DONE, DECODED, DRAWN = 0x134f, 0x1350, 0x12ce             # the first two are only ours: of the kind that machine 0 hands on

def length(handle): return FILES.get(handle, (0x28000, 0))[0]
@functools.lru_cache(4)                                        # up to 50 MB each
def picture(handle):
    """The file of one picture: every word says which and where."""
    return array.array('I', range(handle << 24, (handle << 24) + length(handle) // 4)).tobytes()

class Camera:
    made = 0
    def __init__(s, patches={}, code=(), whole=True, first=SCREENS):
        Camera.made += 1; Camera.made % 8 or gc.collect()       # each has up to 100 MB and refers to itself, so Python alone lets go of it much too late
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
        for at, size in (0x20000, 0x2fe0000), (0xaaac000, 0x1100000), (0xd19a000, 0xc01000), (0x38e00000, 0x1200000): uc.mem_map(at, size)        # not the lowest: a pointer that is 0 stops the test
        for at, name in SEGMENTS.items():
            with open(os.path.join(ROOT, 'work', name), 'rb') as f: uc.mem_write(at, f.read())
        for at, data in code: uc.mem_write(at, data)
        for at, (old, new) in patches.items():
            assert s.word(at) == old; uc.mem_write(at, struct.pack('<I', new))
        s.queues, s.task, s.first, s.reports, s.sent, s.log, s.card, s.number, s.scratch, s.calls = {SCREENS: collections.deque(), PTP: collections.deque()}, PTP, first, 0, b'', [], collections.deque(), 0, SCRATCH, collections.Counter()
        s.answers, s.loads, s.card_works, s.reading, s.broken, s.parsed, s.outside = {}, [], True, False, set(), [], []
        s.stubs()
        for a, b in (0xaaac000, 0xbbabfff), (0xd19a000, 0xdd9afff): uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda uc, t, at, size, v, d: s.written(at, size), begin=a, end=b)
        s.put('H', OUTER, 3); s.put('H', PARENT, 2); s.put('H', VIEWER, 0); s.put('H', NETWORK, 7); s.put('H', 0x24318c4 + 2 * 0x2e, 0)
        s.put('I', 0x24307d0, s.run(0x2b7fb0c)); s.run(0x2b76a24, 0x2c2ea14); s.run(0x2b79ec4, 7); s.run(0x2b7b870); s.run(0x2b7b440)
        s.put('I', 0x242c50c, 1); s.put('B', 0x242e30c, 0x41); s.put('H', 0x242c510, OK)
        s.put('B', 0x2430844, 5); s.set_whole(whole)
        for h in range(1, 121): uc.mem_write(OBJECTS + 0x3c * (h - 1), struct.pack('<28sIII', b'\\DCIM\\100_FUJI\\DSCF%04d.JPG' % h, 0x3801, 0, length(h)))
        s.post(SCREENS, START, struct.pack('<II', 0, 0)); s.settle()
        assert s.states() == (3, 2, 1), s.states()

    # ---- memory and registers
    def word(s, at): return struct.unpack('<I', s.uc.mem_read(at, 4))[0]
    def half(s, at): return struct.unpack('<H', s.uc.mem_read(at, 2))[0]
    def put(s, kind, at, v): s.uc.mem_write(at, struct.pack('<' + kind, v))
    def text(s, at): return bytes(s.uc.mem_read(at, 64)).split(b'\0')[0]
    def arg(s, k): return s.uc.reg_read((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)[k]) if k < 4 else s.word(s.uc.reg_read(UC_ARM_REG_SP) + 4 * (k - 4))
    def states(s): return s.half(OUTER), s.half(PARENT), s.half(VIEWER)
    def set_whole(s, whole): s.put('H', 0x242dca8, int(whole)); s.run(0x2b7a9bc, 0xffffffff, 0xffffffff)               # D227, as 0x2b7c26c does it: pictures in their true size; else only the start is read for ObjectInfo
    def run(s, at, *args, until=END):
        if s.scratch > SCRATCH + 0x80000: s.scratch = SCRATCH
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): s.uc.reg_write(r, v)
        s.uc.reg_write(UC_ARM_REG_SP, STACK); s.uc.reg_write(UC_ARM_REG_LR, END); s.uc.reg_write(UC_ARM_REG_R4, 0x44444444)
        try: s.uc.emu_start(at, until, count=5_000_000)
        except unicorn.UcError as e: raise RuntimeError(f'{e} at {s.uc.reg_read(UC_ARM_REG_PC):#x}, from {s.uc.reg_read(UC_ARM_REG_LR):#x}') from None
        assert not s.outside, s.outside
        assert s.uc.reg_read(UC_ARM_REG_PC) == until and s.uc.reg_read(UC_ARM_REG_SP) == STACK and s.uc.reg_read(UC_ARM_REG_R4) == 0x44444444
        return s.uc.reg_read(UC_ARM_REG_R0)
    def store(s, data):
        at = s.scratch; s.scratch += len(data) + 15 & ~15; s.uc.mem_write(at, data); return at

    # ---- what is not the firmware's own code here
    def stub(s, at, does):
        s.uc.mem_write(at, struct.pack('<I', RETURN))
        def hook(uc, a, n, d):
            s.calls[at] += 1; r = does(); uc.reg_write(UC_ARM_REG_R0, (r or 0) & 0xffffffff)
            for x in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12): uc.reg_write(x, 0xdeadbeef)       # what a call may change
        s.uc.hook_add(unicorn.UC_HOOK_CODE, hook, begin=at, end=at)
    def written(s, at, size):
        """The firmware or the mod itself writes where pictures lie: only into the two buffers and that of the thumbnail, and PTP's header of 12 bytes in front of a piece."""
        if not any(a - 12 <= at and at + size <= a + n for a, n in ((BUFFER, 0x1000000), (SECOND_BUFFER, WINDOW), (0xbb37020, THUMBNAIL[1]))): s.outside.append(hex(at))
    def stubs(s):
        a, read, write = s.arg, s.uc.mem_read, s.uc.mem_write
        def post():
            m = a(1); kind, sender, to, size, data = struct.unpack('<HBBII', read(m, 12)); assert to == a(0)
            s.post(to, kind, bytes(read(data, size)) if size else b'', sender)
        def copy_text(limit=None): t = s.text(a(1))[:limit]; write(a(0), t + b'\0')
        def thumbnail(): write(0xbb37020, bytes(read(BUFFER + THUMBNAIL[0], THUMBNAIL[1]))); s.put('I', 0x247f2ec, 1); s.uc.mem_write(0x247f300, struct.pack('<4I', 0xbb37020, THUMBNAIL[1], 160, 120)); return 1
        def copy():
            if a(2): 0x9000000 <= a(0) < 0x38000000 and s.written(a(0), a(2)); write(a(0), bytes(read(a(1), a(2))))
        def parsed():                                           # whose start it is; Fujifilm's own code also looks 12 MB in front of the second window (test_information_on_a_big_file)
            try: s.parsed.append(s.word(a(0)) >> 24)
            except unicorn.UcError: s.parsed.append(a(0))
        def report(): s.reports += 1; s.log.append('REPORT')
        def fill(): a(2) and write(a(0), bytes([a(1) & 255]) * a(2))
        for at, does in {0xcef910: post, 0xceed8c: lambda: s.task, 0xbf9cb8: report,
                         0xcf2bbc: copy, 0xcf2da0: fill, 0xcf2d78: fill, 0xcf2448: copy_text, 0xcf24f4: copy_text, 0xcf2484: lambda: copy_text(a(2)),
                         0xcf2528: lambda: write(a(0), s.text(a(0)) + s.text(a(1))[:a(2)] + b'\0'), 0xcf25b8: lambda: s.text(a(0)) != s.text(a(1)),
                         0xcecce4: lambda: s.card.append(('open', a(0), s.text(0x247f318))), 0x2a813c0: s.read_file, 0x2a53988: s.read_window,
                         0x2a5785c: lambda: 4 if s.half(0x2430c98) == READ_DONE else 0, 0x2a5337c: lambda: 4 if s.half(0x2430c98) == DECODED else 0,
                         0x2a9c9d4: lambda: s.card.append(('message', DECODED, b'')), 0x2a9d35c: lambda: s.card.append(('message', DRAWN, bytes(8))), 0x2a9d5e4: lambda: s.card.append(('message', DRAWN, bytes(8))),
                         0x2a9c528: lambda: 1, 0x2a9e0c8: lambda: 1, 0x2a9e158: lambda: 1, 0x2a9c754: lambda: s.half(0x247f348) & 1 and thumbnail(), 0x2a9d60c: thumbnail, 0x2a9c798: lambda: 0,
                         0xc2f004: lambda: parsed() or write(a(1), struct.pack('<12xII', *THUMBNAIL) + bytes(0x700))}.items(): s.stub(at, does)
        for at in (0x2a6c4e4, 0x2a5fad0, 0x2a81644, 0x2a63e90, 0x2a9c67c, 0x2a9e0a8, 0x2a9e10c, 0x2a9d334, 0xc7360c, 0x2a5fdf8, 0x2a60238, 0x2a8e6ac, 0x2b5afa4, 0x2b5afdc, 0x2b5eb5c, 0xcf8da8,
                   0x2a6a8e8, 0x2b7877c, 0xced070, 0x2b78918, 0x2b6504c, 0x2b7858c): s.stub(at, lambda: 0)
        write(0x2b78220, struct.pack('<5I', 0xe1a0c001, 0xe3a0062d, 0xe3a01002, 0xe3a02000, 0xe12fff1c))         # any property: the function in r1 gets two bytes at SCRATCH
    def read_file(s):
        """The start of the file or all of it goes into the buffer."""
        handle = int(s.text(0x247f318)[-8:-4]); whole = not s.word(s.uc.reg_read(UC_ARM_REG_R0) + 0x38) >> 16 & 255
        data = picture(handle) if whole else picture(handle)[:0x4000]; assert len(data) <= 0x1000000
        s.uc.mem_write(BUFFER, b'\xee' * 0x40000); s.uc.mem_write(BUFFER, data)
        s.put('I', 0x2480a44, len(data)); s.loads.append(handle)
        s.card.append(('message', READ_DONE, b''))
    def read_window(s):
        """In place of machine 6, which reads a part of a file: 0 while it is at it, 4 when done. What it is told: 0x246564c 1 to begin, 2 to stop; it then still waits for the card (0x2a31f38)."""
        told = s.word(0x246564c); s.put('I', 0x246564c, 0)
        if told == 1:
            handle = int(s.text(s.word(0x2465668))[-8:-4]); at, size = s.word(0x2465660), s.word(0x2465644); assert not s.reading and size <= WINDOW
            s.uc.mem_write(s.word(0x2465658), picture(handle)[at:at + size]); s.loads.append((handle, at)); s.reading = True
            s.card.append(('message', WINDOW_DONE, struct.pack('<4I', 1, 0, 0, 0))); return 0
        if s.half(0x2430c98) == WINDOW_DONE: s.reading = False; return 4
        return 4 if told == 2 and not s.reading else 0

    # ---- the tasks (the one of the sockets, 0x66, isn't there)
    def post(s, to, kind, data=b'', sender=None):
        if to != 0x66: s.queues[to].append((kind, sender or s.task, data))
    def step(s):
        """One message of one task, or the card's next piece of work. False when there is nothing to do."""
        order = [s.first, SCREENS + PTP - s.first]
        for task in order:
            if s.queues[task]: break
        else:
            if not (s.card and s.card_works): return False
            what, *more = s.card.popleft(); s.task = 0x33
            if what == 'open':
                handle = int(more[1][-8:-4]); size, kind = FILES.get(handle, (0x28000, 0)); s.put('I', 0x2480998, size); s.put('I', 0x2480994, kind); s.uc.mem_write(0x2480918, more[1] + b'\0')
                s.run(more[0], int(handle in s.broken))                # the firmware's own function for the answer of the card
            else: s.post(SCREENS, *more)
            return True
        kind, sender, data = s.queues[task].popleft(); s.task = task
        if kind == 'packet': at = s.store(data); s.run(0x2b7b480, 1, at, len(data), 0); return True
        if kind == 'sent': s.run(0x2b7b598); return True
        s.log.append((task, kind))
        if task == PTP and kind == 0x17e7:                      # to the socket; what is sent is gone at once, and PTP hears of it
            _, at, size = struct.unpack('<3I', data[:12]); s.sent += bytes(s.uc.mem_read(at, size)); s.queues[PTP].append(('sent', 0, b'')); return True
        at, message = LOOPS[task]
        s.uc.mem_write(message, struct.pack('<HBBII', kind, sender, task, len(data), s.store(data) if data else 0))
        s.run(at, until=at + 4); return True
    def settle(s, limit=400):
        for _ in range(limit):
            if not s.step(): return s
        raise AssertionError('it goes on without an end')

    def settle_until_reading(s):
        while not s.reading: assert s.step()

    # ---- the phone
    def ask(s, op, *args, wait=True):
        s.number += 1; s.queues[PTP].append(('packet', 0, struct.pack(f'<IHHI{len(args)}I', 12 + 4 * len(args), 1, op, s.number, *args)))
        if wait: s.settle()
        return s.answer(s.number) if wait else s.number
    def answer(s, number):
        """(code, data) of one request, None if it was not answered."""
        while len(s.sent) >= 12:
            size, kind, code, n = struct.unpack('<IHHI', s.sent[:12])
            if len(s.sent) < size: break
            s.answers.setdefault(n, [None, b''])
            if kind == 2: s.answers[n][1] = s.sent[12:size]
            else: s.answers[n][0] = code; assert kind == 3
            s.sent = s.sent[size:]
        a = s.answers.get(number); return tuple(a) if a and a[0] else None
    def thumb(s, handle, **more): return s.ask(THUMB, handle, **more)
    def poll(s): return s.ask(GET, 0xd212)
    def command(s, kind, how=0): s.post(SCREENS, kind, struct.pack('<II', how, 0))    # of the camera itself: the end, an abort, off
    def piece(s, handle, at, size, **more): return s.ask(PIECE, handle, at, size, **more)
    def info(s, handle, **more): return s.ask(INFO, handle, **more)
