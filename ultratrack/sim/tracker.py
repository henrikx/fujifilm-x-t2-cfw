"""Run the X-T2 4.41 AF-C tracker (ARM code, unmodified) in Unicorn.

Only the inputs are made up here: the caller fills one history record per frame the way the camera's
fill functions (0x177081c) do, then calls 0x18ae184 -> 0x18b8918 and reads the result.
"""
import os, struct, dataclasses
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn import arm_const as A

W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'work')
# name, load address (0x40000 is in the second header word of seg_060000: boot helpers, memcpy, 64-bit divide)
SEGS = [('seg_060000.bin', 0x40000), ('seg_230000.bin', 0xb51000), ('seg_440000.bin', 0x13d4000),
        ('seg_820000.bin', 0x24b7000)]
# Factory tuning bytes in work/full_inv.bin. The camera's table in RAM is 2 MB; ids from 0x40000 up are not in
# the update (they are read as 0 here, an assumption).
BLOB_OFF, BLOB_LEN, BLOB_RAM = 0xc0000 + 0x25c, 0x40000, 0x200000
STACK, STACK_LEN = 0x40000000, 0x100000
BLOB, END = 0x50000000, 0x60000000                 # config copy; return address that stops emulation
CFG_PTR = 0x1025344
INDEX, HISTORY, RECSIZE = 0x1b569aa, 0x1b569b4, 0x159c
CONFIG = 0x1b569ac
TRACKER, ADVANCE, CFG_GET, ASSERT = 0x18ae184, 0x18b505c, 0xce35e4, 0x18b3fa4

DISTANCE = 500      # assumed subject distance (lens table units, taken to be cm)

# address: (return value, reason). A stub only sets r0 and returns.
STUBS = {
    0xcf48f8: (0, 'RTOS event/trace call with a hardware argument'),
    0xc2ac58: (0, 'logging'),
    0xd21ce0: (DISTANCE, 'focus position -> distance, needs the lens table that the lens hands to the camera'),
}

class EmuError(RuntimeError):
    pass

def factory_blob():
    with open(os.path.join(W, 'full_inv.bin'), 'rb') as f:
        f.seek(BLOB_OFF)
        return f.read(BLOB_LEN)

class Emulator:
    def __init__(s, cfg_overrides=None):
        s.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A15)    # the code uses sdiv/udiv
        regions = []
        for name, base in SEGS:
            d = open(os.path.join(W, name), 'rb').read()
            regions.append((base, len(d), d))
        # BSS: everything between the main, rec and ui segments, and RAM after ui
        ends = {b: (b + n + 0xfff) & ~0xfff for b, n, _ in regions}
        maps = [(0x40000, ends[0x40000] - 0x40000), (0xb51000, 0x24b7000 - 0xb51000),
                (0x24b7000, ends[0x24b7000] - 0x24b7000), (STACK, STACK_LEN), (BLOB, BLOB_RAM), (END, 0x1000)]
        for base, n in maps:
            uc.mem_map(base, n)
        for base, n, d in regions:
            uc.mem_write(base, d)
        blob = bytearray(factory_blob())
        for i, v in (cfg_overrides or {}).items():
            blob[i] = v
        uc.mem_write(BLOB, bytes(blob))
        uc.mem_write(CFG_PTR, struct.pack('<I', BLOB))
        # VFP/NEON on
        uc.reg_write(A.UC_ARM_REG_C1_C0_2, uc.reg_read(A.UC_ARM_REG_C1_C0_2) | (0xf << 20))
        uc.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        s.fault, s.stubs = None, dict(STUBS)        # an instance may replace a value, also by a function of r0
        uc.hook_add(UC_HOOK_MEM_INVALID, s._invalid)
        uc.hook_add(UC_HOOK_CODE, s._assert, begin=ASSERT, end=ASSERT)
        for a in STUBS:
            s.stub(a)

    def stub(s, at):
        """The function at `at` only gives what `stubs` says. It becomes a real return: with a hook that sets the pc Unicorn at times went on in the function."""
        s.uc.mem_write(at, struct.pack('<I', 0xe12fff1e))       # bx lr
        s.uc.hook_add(UC_HOOK_CODE, s._stub, begin=at, end=at)

    def _stub(s, uc, addr, size, _):
        value = s.stubs[addr][0]
        if callable(value):
            value = value(uc.reg_read(A.UC_ARM_REG_R0))
        uc.reg_write(A.UC_ARM_REG_R0, value & 0xffffffff)

    def _assert(s, uc, addr, size, _):
        msg = bytes(uc.mem_read(uc.reg_read(A.UC_ARM_REG_R0), 32)).split(b'\0')[0].decode('latin1')
        s.fault = f'tracker assert {msg!r} from LR={uc.reg_read(A.UC_ARM_REG_LR):#x}'
        uc.emu_stop()

    def _invalid(s, uc, access, addr, size, value, _):
        s.fault = f'unmapped access {access} at {addr:#x} size {size}'
        return False

    def call(s, addr, *args, limit=20_000_000):
        uc = s.uc
        for reg, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
            uc.reg_write(reg, v & 0xffffffff)
        uc.reg_write(A.UC_ARM_REG_SP, STACK + STACK_LEN - 0x100)
        uc.reg_write(A.UC_ARM_REG_LR, END)
        s.fault, err = None, None
        try:
            uc.emu_start(addr, END, count=limit)
        except UcError as e:
            err = str(e)
        pc, lr = uc.reg_read(A.UC_ARM_REG_PC), uc.reg_read(A.UC_ARM_REG_LR)
        if err or s.fault or pc != END:
            raise EmuError(f'{err or "stopped early"}; {s.fault or ""} PC={pc:#x} LR={lr:#x}')
        return uc.reg_read(A.UC_ARM_REG_R0)

    def read(s, a, fmt):
        return struct.unpack('<' + fmt, s.uc.mem_read(a, struct.calcsize('<' + fmt)))[0]

    def write(s, a, fmt, v):
        s.uc.mem_write(a, struct.pack('<' + fmt, v))

    def cfg(s, i):
        return s.call(CFG_GET, i) & 0xff

# ---------------------------------------------------------------------------------------------------
# Frame input. Everything in this block is an assumption about what the camera would put in a record.
MODE = 2            # record +4: 2 assumed to be AF-C (0 and 7 ignore the tracker's output, 1/3 skip "speed")
AREA_MODE = 1       # record +9: single point
FOCAL = 55          # record +0x22 (mm), used for focus-position <-> distance conversion
APERTURE = 9        # record +0x20: aperture index in third stops from f/1 (9 = f/2.8); the code asserts <= 30
DEPTH = 40          # record +0x30: depth of field in focus-position units; most gates scale with it
NEAR_LIMIT, FAR_LIMIT = 20000, -20000   # record +0x32 / +0x34: clamp range of positions

@dataclasses.dataclass
class Result:
    position: int       # record +0x1572: output (predicted) focus position
    state: int          # +0x153a: 0 accepted, 1/2 held, 3 re-acquired
    ok: int             # +0x1571
    quality: int        # +0x1577: 0 good, 1 low, 2 no measurement
    used_position: int  # +0x1578: measurement taken from the selected area
    reason: int         # +0x1570

class Tracker:
    def __init__(s, cfg_overrides=None, sensitivity=2, speed=0, zone=0, mode=MODE):
        s.e = Emulator(cfg_overrides)
        s.mode, s.frame = mode, 0
        for i, v in enumerate((2, 0, 1, sensitivity, speed, zone, 0)):
            s.e.write(CONFIG + i, 'B', v)

    @property
    def hold_ms(s):
        return s.e.read(0x1b563ec, 'I')

    def record(s, back=0):
        i = (s.e.read(INDEX, 'H') - back) % 100
        return HISTORY + i * RECSIZE

    def step(s, time, position, quality=0, lens=None, confidence=10000):
        """time in ms; position: focus position measured in the AF area; quality 0 good, 1 low, 2 none;
        lens: current lens position (default: the previous output, or the measurement on frame 0)."""
        e = s.e
        prev_out = e.read(s.record() + 0x1572, 'h') if s.frame else position
        if s.frame:
            e.call(ADVANCE)         # real code: next ring slot, filled with 0xff
        else:
            e.uc.mem_write(s.record(), b'\xff' * RECSIZE)
        r = s.record()
        lens = prev_out if lens is None else lens
        def put(off, fmt, v):
            e.write(r + off, fmt, v)
        for off, v in ((4, s.mode), (5, 0), (6, 0), (7, 0), (8, 0), (9, AREA_MODE), (10, 1), (11, 0),
                       (12, min(s.frame, 255)), (13, 0), (14, 0), (0x28, 0), (0x36, 0),
                       (0x37, 0)):
            put(off, 'B', v)
        for off, v in ((0x10, 0), (0x12, 0), (0x1c, 0), (0x1e, 0), (0x20, APERTURE), (0x22, FOCAL), (0x2a, 0), (0x30, DEPTH),
                       (0x32, NEAR_LIMIT), (0x34, FAR_LIMIT), (0x3c, lens), (0x3e, DISTANCE), (0x40, 0), (0x48, 0),
                       (0x4a, APERTURE), (0xbc, 0), (0xbe, lens), (0xc0, 0)):
            put(off, 'h', v)
        for off, v in ((0x24, 0), (0x2c, FOCAL * 10), (0x38, time), (0x44, 0), (0xa8, 0), (0xac, time),
                       (0xb8, time), (0x1514, time)):
            put(off, 'I', v)
        put(0xb0, 'B', 0)
        e.uc.mem_write(r + 0x4c, bytes(0x5b))
        # candidate area 0 (+0xc4, 0x68 bytes, written by 0x18af0c4 in the camera); the other 48 are invalid
        for k in range(49):
            c = 0xc4 + k * 0x68
            e.uc.mem_write(r + c, bytes(0x68))
            put(c, 'B', quality if k == 0 else 2)
        put(0xc6, 'h', position)
        put(0xc8, 'h', DISTANCE)
        for off in range(0x40, 0x68, 4):
            put(0xc4 + off, 'i', confidence)
        e.call(TRACKER)
        s.frame += 1
        g = lambda off, fmt: e.read(r + off, fmt)
        return Result(g(0x1572, 'h'), g(0x153a, 'B'), g(0x1571, 'B'), g(0x1577, 'B'), g(0x1578, 'h'),
                      g(0x1570, 'B'))
