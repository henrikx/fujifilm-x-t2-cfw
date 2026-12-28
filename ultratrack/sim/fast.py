"""The slow parts of the simulator again, with the same results to the last bit (ultratrack/tests/test_fast.py). Off until enable() is called.

    import fast; fast.enable()          # after that the usual modules run the fast versions

Unicorn: with a limit on the number of instructions it calls a hook before every single instruction. Without it the same code
runs about six times as fast; a watchdog on the clock stops a call that never ends. Pictures: sums from level to level, only
the part of a texture that is needed, and rows in blocks that fit the processor's cache.
Counting: the three places that count instructions block by block are called from C (count.c, built by count.sh).
A function is only replaced while its source is the one the fast version was checked against (KNOWN); a changed one runs as it is.
"""
import ctypes, hashlib, inspect, os, sys, threading
import numpy as np
from unicorn import Uc, UcError, UC_HOOK_BLOCK
from unicorn import arm_const as A

STUCK = 120.            # seconds of one call into the firmware, then it is an error; the slowest one takes well under a second
ROWS = 24               # rows in a block
KNOWN = {               # 'module.name': sha256 of the replaced source
    'tracker.Emulator.call': 'a2bbedc871ce3d2d9aa1a8401775bcbcef9616dcc8f33afb5b14f78d409cc7df',
    'chase.scale_image': '2364f99e576912acc1bd1c0d20f56500f1ca0c22bc58d84ddcfb585a12f5c2a2',
    'chase.Chase._pyramid': '6f3d66964b2cc7eaf04421b27b5d310901845a1b13202ea9a33af7d083d1f051',
    'chase.pack422': 'f3910dfcb18ecac1d3c9a8af5f2b67127b2066d5c9ce310423e3cc2638e278d6',
    'pan.sample': 'bfe114efed6bd32db975a6d25ed159c1bf55ef2aadda6b44d89e5f9010df6f03',
    'birds.tiled': '7237ea37e62098cef7927cfbb668bc03073e63362a6fdd8ebc143ed4ce0971d1',
    'worlds.World.turned_picture': 'c306b233f0181bc7886d0d35f9e69a89346b50f43923a7988520dac6d4ea7a73',
}

# --- the firmware's code ---------------------------------------------------------------------------

class Watchdog:
    """One sleeping thread that stops a call which takes longer than `limit` (at most twice that) seconds."""
    def __init__(s, limit=STUCK):
        s.limit, s.uc, s.number, s.stopped, s.pid = limit, None, 0, False, os.getpid()
        threading.Thread(target=s._watch, daemon=True).start()

    def _watch(s):
        seen, wake = None, threading.Event()
        while True:
            wake.wait(s.limit)
            uc, number = s.uc, s.number
            if uc is not None and seen == number:
                s.stopped = True
                uc.emu_stop()
            seen = number

    def start(s, uc):
        s.number, s.stopped, s.uc = s.number + 1, False, uc

    def end(s):
        s.uc = None
        return s.stopped

_dog = None

def call(s, addr, *args, limit=None):
    """tracker.Emulator.call without counting instructions."""
    import tracker
    global _dog
    if _dog is None or _dog.pid != os.getpid():     # a thread does not survive a fork
        _dog = Watchdog(STUCK)
    uc = s.uc
    for reg, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
        uc.reg_write(reg, v & 0xffffffff)
    uc.reg_write(A.UC_ARM_REG_SP, tracker.STACK + tracker.STACK_LEN - 0x100)
    uc.reg_write(A.UC_ARM_REG_LR, tracker.END)
    s.fault, err = None, None
    _dog.start(uc)
    try:
        uc.emu_start(addr, tracker.END)
    except UcError as e:
        err = str(e)
    finally:
        stuck = _dog.end()
        for c in uc.__dict__.get('_counters', ()):
            c.hand_over()
    pc, lr = uc.reg_read(A.UC_ARM_REG_PC), uc.reg_read(A.UC_ARM_REG_LR)
    if err or s.fault or pc != tracker.END:
        why = err or (f'no end within {_dog.limit:g} s' if stuck else 'stopped early')
        raise tracker.EmuError(f'{why}; {s.fault or ""} PC={pc:#x} LR={lr:#x}')
    return uc.reg_read(A.UC_ARM_REG_R0)

# --- counting instructions -------------------------------------------------------------------------

class Counted(ctypes.Structure):
    _fields_ = [('n', ctypes.c_uint64), ('lowest', ctypes.c_uint32), ('lost', ctypes.c_uint32), ('reg', ctypes.c_void_p), ('mem', ctypes.c_void_p), ('cpsr', ctypes.c_int32), ('sp', ctypes.c_int32)]

def _insns(o, n, lowest): o.insns += n
def _instructions(o, n, lowest): o.instructions += n; o.lowest = min(o.lowest, lowest)
def _added(o, n, lowest): o.added[-1] += n; o.lowest = min(o.lowest, lowest)
COUNTING = '5f007e60c2a9f091be9f2872ac2af137d030b7b3dfb5a2dd3539949fd03e2fc4'      # sha256 of chase.instructions, which all of them use
COUNTERS = {              # sha256 of the source of a callback: what it does with the numbers
    '85d38444dc9decb61566a8ba922cd3c8768612b87d1a9c1ff93cc089cb062bd9': _insns,             # chase.Chase._count
    'f3992bdf72c2c8fa1abb42df12fc15e8efd6184b753f5f3648abf2c6c8f2d5de': _instructions,      # ultra_arm.Ultra._count
    '8853e0a7952e82def2953ade648f1900b912d117d03a43748d8964e13473de2f': _added}             # follow_arm: Camera._added
_library = None

def library():
    """count.so, if it was built from the present count.c. False: count in Python."""
    global _library
    if _library is None:
        here = os.path.dirname(os.path.abspath(__file__)); built = os.path.join(here, '..', '..', 'work', 'fast')
        try:
            with open(os.path.join(here, 'count.c'), 'rb') as f, open(os.path.join(built, 'count.sha256')) as g:
                _library = hashlib.sha256(f.read()).hexdigest() == g.read().strip() and ctypes.CDLL(os.path.join(built, 'count.so'))
        except OSError:
            _library = False
    return _library

class Counter:
    """In place of a callback that counts: hands the sum to the callback's owner at the end of each call into the firmware."""
    def __init__(s, uc, owner, does, begin, end):
        from unicorn.unicorn_py3 import unicorn as u
        s.owner, s.does, s.lib, s.handle = owner, does, library(), ctypes.c_size_t()
        s.c = Counted(0, 0xffffffff, 0, ctypes.cast(u.uclib.uc_reg_read, ctypes.c_void_p).value, ctypes.cast(u.uclib.uc_mem_read, ctypes.c_void_p).value, A.UC_ARM_REG_CPSR, A.UC_ARM_REG_SP)
        error = u.uclib.uc_hook_add(uc._uch, ctypes.byref(s.handle), UC_HOOK_BLOCK, ctypes.cast(s.lib.on_block, ctypes.c_void_p), ctypes.c_void_p(ctypes.addressof(s.c)), ctypes.c_uint64(begin), ctypes.c_uint64(end))
        if error:
            raise UcError(error)
    def hand_over(s):
        n, lowest, lost, s.c.n, s.c.lowest = s.c.n, s.c.lowest, s.c.lost, 0, 0xffffffff
        if lost:
            raise RuntimeError('count.c could not read a block')
        if n:
            s.does(s.owner, n, lowest)

def hook_add(s, htype, callback, user_data=None, begin=1, end=0, *more):
    """Uc.hook_add, but a callback that only counts goes to C."""
    if htype == UC_HOOK_BLOCK and inspect.ismethod(callback) and user_data is None and not more:
        import chase
        code = lambda f: hashlib.sha256(inspect.getsource(f).encode()).hexdigest()
        does = COUNTERS.get(code(callback.__func__))
        if does and code(chase.instructions) == COUNTING and s is callback.__self__.uc and library():
            c = Counter(s, callback.__self__, does, begin, end)
            s.__dict__.setdefault('_counters', []).append(c)
            return c.handle.value
    return _hook_add(s, htype, callback, user_data, begin, end, *more)
_hook_add = Uc.hook_add

# --- pictures for the follower ---------------------------------------------------------------------

def _halved(a):
    """Sums of 2x2 pixels, uint16: 256 pixels of 255 and the rounding still fit."""
    a = a[::2] + a[1::2]
    return a[:, ::2] + a[:, 1::2]

def _box(total, k):
    """Mean of 4**k pixels, rounded as chase.scale_image does."""
    return ((total + (1 << 2 * k >> 1)) >> 2 * k).astype(np.uint8)

def scale_image(img, w, method='box'):
    f = 640 // w
    if method == 'point':
        return img[::f, ::f]
    if f not in (1, 2, 4, 8, 16) or img.shape != (480, 640, 3) or img.dtype != np.uint8:
        return _original['chase.scale_image'](img, w, method)
    if f == 1:
        return img.copy()
    total = img[::2].astype(np.uint16)
    total += img[1::2]
    total = total[:, ::2] + total[:, 1::2]
    k = f.bit_length() - 1
    for _ in range(k - 1):
        total = _halved(total)
    return _box(total, k)

def pyramid(s, image):
    """chase.Chase._pyramid: each level from the sums of the one before."""
    import chase
    if s.resize != 'box':
        return _original['chase.Chase._pyramid'](s, image)
    img = chase.add_bands(image, s.band, chase.BANDS[s.picture])
    bufs, total = [], None
    for k in range(5):
        if k == 1:
            total = img[::2].astype(np.uint16)
            total += img[1::2]
            total = total[:, ::2] + total[:, 1::2]
        elif k:
            total = _halved(total)
        bufs.append(chase.IMAGES + chase.IMAGE_LEN * k)
        s.uc.mem_write(bufs[-1], pack422(_box(total, k) if k else img))
    return bufs

def pack422(img):
    h, w, _ = img.shape
    out = np.empty((h, w * 2), np.uint8)
    out[:, 0::4], out[:, 1::4] = img[:, 0::2, 0], img[:, 1::2, 0]
    for c in (1, 2):
        a = img[:, 0::2, c].astype(np.uint16)
        a += img[:, 1::2, c]
        a += 1
        a >>= 1
        out[:, 1 + c::4] = a
    return out.tobytes()

# --- scenes ----------------------------------------------------------------------------------------

def _run(i):
    """The slice for indices that go up by one each, else the indices."""
    return slice(int(i[0]), int(i[-1]) + 1) if len(i) and i[-1] - i[0] == len(i) - 1 and (np.diff(i) == 1).all() else i

def sample(tex, ys, xs):
    """pan.sample: the same sums in the same order, but only the needed part of the texture is copied."""
    if tex.ndim != 3 or not len(ys) or not len(xs):
        return _original['pan.sample'](tex, ys, xs)
    h, w = tex.shape[:2]
    ys, xs = np.clip(ys, 0, h - 1.001), np.clip(xs, 0, w - 1.001)
    yi, xi = ys.astype(int), xs.astype(int)
    fy, fx = (ys - yi)[:, None, None], (xs - xi)[None, :, None]
    gy, gx = 1 - fy, 1 - fx
    left, right = _run(xi), _run(xi + 1)
    x0, x1 = int(xi.min()), int(xi.max()) + 2           # rows are cut to this first
    if isinstance(left, slice):
        left, right = slice(0, len(xi)), slice(1, len(xi) + 1)
    else:
        left, right = xi - x0, xi + 1 - x0
    out = np.empty((len(yi), len(xi), tex.shape[2]), np.result_type(tex, fy))
    for a in range(0, len(yi), ROWS):
        b = slice(a, a + ROWS)
        top = tex[_run(yi[b]), x0:x1] * gy[b]
        low = tex[_run(yi[b] + 1), x0:x1] * fy[b]
        o = np.multiply(top[:, left], gx, out=out[b])
        o += low[:, left] * gx
        o += top[:, right] * fx
        o += low[:, right] * fx
    return out

def turned_picture(s, img, t):
    """worlds.World.turned_picture in blocks of rows."""
    W, H = 640, 480
    a = np.radians(s.roll(t)) * -1
    cos, sin = np.cos(a), np.sin(a)
    x, y = np.arange(W, dtype=np.float32) - W / 2, (np.arange(H, dtype=np.float32) - H / 2)[:, None]
    xc, xs_, yc, ys_ = x * cos, x * sin, y * cos, y * sin
    flat, out = img.reshape(-1, 3), np.empty((H, W, 3), img.dtype)
    for r in range(0, H, ROWS):
        b = slice(r, r + ROWS)
        xs, ys = np.clip(xc - ys_[b] + W / 2, 0, W - 1.001), np.clip(xs_ + yc[b] + H / 2, 0, H - 1.001)
        i, j = xs.astype(np.int32), ys.astype(np.int32)
        fx, fy = (xs - i)[..., None].astype(np.float32), (ys - j)[..., None].astype(np.float32)
        gx, k = 1 - fx, j * W + i
        top = flat.take(k, 0) * gx
        top += flat.take(k + 1, 0) * fx
        low = flat.take(k + W, 0) * gx
        low += flat.take(k + W + 1, 0) * fx
        top *= 1 - fy
        low *= fy
        np.add(top, low, out=out[b])
    return out

def tiled(tex, x, y):
    """birds.tiled in blocks of rows."""
    h, w = tex.shape[:2]
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - i)[None, :, None], (y - j)[:, None, None]
    gx, left, right = 1 - fx, i % w, (i + 1) % w
    out = np.empty((len(y), len(x), tex.shape[2]), np.result_type(tex, fx))
    for r in range(0, len(y), ROWS):
        b = slice(r, r + ROWS)
        top, low = tex.take(j[b] % h, 0), tex.take((j[b] + 1) % h, 0)
        o = np.multiply(top.take(left, 1), gx, out=out[b])
        o += top.take(right, 1) * fx
        o *= 1 - fy[b]
        u = low.take(left, 1) * gx
        u += low.take(right, 1) * fx
        u *= fy[b]
        o += u
    return out

# --- switching on ----------------------------------------------------------------------------------

REPLACED = {'tracker.Emulator.call': call, 'chase.scale_image': scale_image, 'chase.Chase._pyramid': pyramid, 'chase.pack422': pack422,
            'pan.sample': sample, 'birds.tiled': tiled, 'worlds.World.turned_picture': turned_picture}
NEEDS = {'chase.Chase._pyramid': ('chase.scale_image', 'chase.pack422', 'chase.Chase._pyramid')}     # these all have to be known
_original = {}

def _find(name):
    module, *path = name.split('.')
    owner = sys.modules[module] if module in sys.modules else __import__(module)
    for p in path[:-1]:
        owner = getattr(owner, p)
    return owner, path[-1]

def source_hash(name):
    f = _original.get(name)
    if f is None:
        owner, last = _find(name)
        f = getattr(owner, last)
    return hashlib.sha256(inspect.getsource(f).encode()).hexdigest()

def enable(names=None):
    """Replace what is known; returns the names. Modules that are not there (an old version without them) are left out."""
    out = []
    for name in names or REPLACED:
        try:
            owner, last = _find(name)
            same = all(source_hash(n) == KNOWN.get(n) for n in NEEDS.get(name, (name,)))
        except (ImportError, AttributeError):
            continue
        if same:
            _original.setdefault(name, getattr(owner, last))
            setattr(owner, last, REPLACED[name])
            out.append(name)
    if 'tracker.Emulator.call' in out:
        Uc.hook_add = hook_add                              # call() hands the numbers over
    return out

def disable():
    Uc.hook_add = _hook_add
    while _original:
        name, f = _original.popitem()
        owner, last = _find(name)
        setattr(owner, last, f)
