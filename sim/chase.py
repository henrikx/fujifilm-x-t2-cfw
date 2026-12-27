"""Run the X-T2 4.41 subject follower ("chase" task 0x50, ARM code, unmodified) in Unicorn.

The task's own message dispatcher (0x18931c8, table 0x1aa8540) drives the handlers. Python only plays the
OS (message queue, locks, DMA, cache) and the AF side that sends the start/frame message with the images.
Frames can come from anywhere (see Frame and run()); this module knows nothing about how they are made.
Assumed inputs are marked "assumed" below.
"""
import struct, dataclasses
import numpy as np
from unicorn import UC_HOOK_CODE, UC_HOOK_BLOCK
from unicorn import arm_const as A
import tracker

# memory outside the firmware's segments: work buffer and images
WORK, WORK_LEN = 0x30000000, 0x300000
IMAGES, IMAGE_LEN = 0x31000000, 0x100000    # one slot per pyramid level
CALLBACK = 0x60000100                       # result callback, in tracker's END page

INIT, DISPATCH, TABLE = 0x1893254, 0x18931c8, 0x1aa8540
MSGBUF = 0x1c6dba0          # where the OS puts a received message's payload
SEND = 0xcef910
SEARCHES = (0x18953e0, 0x1895f10, 0x18985c4, 0x189951c)
STATE, RECTS, PARAMS_PTR = 0x1c759dc, 0x1c75c74, 0x1c759d8
OUT_STATUS = 0x1aaf30a
LOST_COUNT = 0x1c75be8      # consecutive frames without a match
TASK_STATE = 0x1aaf2fc      # selects the dispatcher's handler table
SIZE_STEP = 0x1c75cec
NO_SCORE = 10_000_000

# address: (return value, reason). A stub only sets r0 and returns.
STUBS = {
    0x58f84: (0, 'cache maintenance'), 0x58f94: (0, 'cache maintenance'),
    0xcefe20: (0, 'RTOS time stamp (only read by the start-kind-1 path)'),
    0xcefe34: (0, 'RTOS elapsed time (only read by the start-kind-1 path)'),
    0xcef298: (0, 'RTOS semaphore'), 0xcef4ac: (0, 'RTOS mutex lock'), 0xcef4f8: (0, 'RTOS mutex unlock'),
    0x171e6dc: (0x86, 'DMA copy: reporting failure makes the caller use its own memcpy'),
    0xd146f0: (0, 'log dump to storage'),
    0xcf48f8: tracker.STUBS[0xcf48f8], 0xc2ac58: tracker.STUBS[0xc2ac58],
}
# not stubs: 0xcef910 (message send) is captured into a queue, CALLBACK records the result code
W, H = 640, 480             # live image the pyramid is made from (0x1883a08 passes these)
BAND = 27                   # rows above and below the 640x426 picture of a 3:2 image (0x1893670: 0x1b, 0x1aa)
BANDS = {'4:3': 0, '3:2': BAND, '16:9': 60}     # the same function: 0x3c, 0x168 at 16:9
SHAPES = {'4:3': (3, 4), '3:2': (2, 3), '16:9': (9, 16)}        # height, width

@dataclasses.dataclass
class Frame:
    """One input frame, the whole interface to a frame source.
    image: 480x640 luma (uint8, chroma taken as neutral), 480x640x3 (Y, Cb, Cr), or 614400 bytes of 4:2:2
    (Y0 Y1 C0 C1). time: milliseconds. x, y: true subject centre in 640x480 pixels; size: its width in pixels;
    visible: False when the subject is out of view or hidden. The follower only gets image and time."""
    image: object
    time: int = 0
    x: float = 0.0
    y: float = 0.0
    size: float = 0.0
    visible: bool = True

@dataclasses.dataclass
class Result:
    x: int; y: int          # centre of the matched area, 640x480 pixels (held while lost)
    score: int              # state +0x20, NO_SCORE = nothing accepted
    status: int             # output byte 0x1aaf30a: 0 found, 1 given up, 2 holding the last position
    lost: bool              # no match on this frame
    lost_count: int         # 0x1c75be8
    search: tuple           # per search call: (function, registers r0..r3, first stack words)
    instructions: int       # guest instructions for this frame, counted per block (only with count=True)

def to_ycc(image):
    """Any of Frame.image's formats -> 480x640x3."""
    if isinstance(image, (bytes, bytearray, memoryview)):
        b = np.frombuffer(image, np.uint8).reshape(H, W * 2)
        y = np.stack([b[:, 0::4], b[:, 1::4]], 2).reshape(H, W)
        return np.stack([y, np.repeat(b[:, 2::4], 2, 1), np.repeat(b[:, 3::4], 2, 1)], 2)
    a = np.asarray(image, np.uint8)
    if a.ndim == 2:
        return np.stack([a, np.full_like(a, 128), np.full_like(a, 128)], 2)
    assert a.shape == (H, W, 3), a.shape
    return a

def add_bands(image, level=0, band=BAND):
    """640x480 image with the `band` rows above and below the picture set to a neutral grey of this luma.
    ASSUMED: what the camera has in those rows is not known; black is a guess."""
    img = to_ycc(image).copy()
    if band:
        img[:band] = img[H - band:] = (level, 128, 128)
    return img

def scale_image(img, w, method='box'):
    """640x480x3 -> w x (w*3/4). ASSUMED: the camera's resize hardware is not emulated."""
    f = W // w
    if method == 'point':
        return img[::f, ::f]
    s = img.reshape(H // f, f, w, f, 3).astype(np.uint32).sum(axis=(1, 3))
    return ((s + f * f // 2) // (f * f)).astype(np.uint8)

def pack422(img):
    """Y0 Y1 C0 C1 per pixel pair (pixel format from the code; Cb before Cr is assumed)."""
    h, w, _ = img.shape
    out = np.empty((h, w * 2), np.uint8)
    out[:, 0::4] = img[:, 0::2, 0]
    out[:, 1::4] = img[:, 1::2, 0]
    c = (img[:, 0::2, 1:].astype(np.uint16) + img[:, 1::2, 1:] + 1) // 2
    out[:, 2::4] = c[:, :, 0]
    out[:, 3::4] = c[:, :, 1]
    return out.tobytes()

LENGTHS = {}
def instructions(uc, addr, size):
    """In a block. Thumb instructions (only our own code has them) are 2 or 4 bytes long."""
    if not uc.reg_read(A.UC_ARM_REG_CPSR) & 32:
        return size // 4
    code = bytes(uc.mem_read(addr, size))
    if code not in LENGTHS:
        n = k = 0
        while k < size:
            n, k = n + 1, k + (4 if code[k + 1] >= 0xe8 else 2)
        LENGTHS[code] = n
    return LENGTHS[code]

class Chase(tracker.Emulator):
    def __init__(s, cfg_overrides=None, start_kind=2, size_step=None, start=(320, 240), patches=None,
                 resize='box', count=False, picture='4:3', band=0):
        """start_kind: 0, 2 or 3 (0x1c6dc41). size_step 1..4 (working width 80, 160, 320, 640); None = the
        code's choice (id 0x16500/0x16501, factory 3). Kind 0 always uses step 1. start: (x, y) in 640x480
        pixels (kinds 2 and 3). cfg_overrides: {id: byte}. patches: {address: bytes}. picture: '4:3' = the whole
        640x480 image, '3:2' and '16:9' = 640x426 and 640x360 with rows of luma `band` above and below."""
        if picture not in BANDS:
            raise ValueError(f'picture must be one of {", ".join(BANDS)}')
        if start_kind not in (0, 2, 3):
            raise ValueError('start_kind must be 0, 2 or 3')
        cfg = dict(cfg_overrides or {})
        if size_step is not None:
            if start_kind == 0:
                if size_step != 1:
                    raise ValueError('start kind 0 always uses size step 1')
            else:
                cfg[0x16500 + start_kind - 2] = size_step
        super().__init__(cfg)
        uc = s.uc
        uc.mem_map(WORK, WORK_LEN)
        uc.mem_map(IMAGES, IMAGE_LEN * 5)
        for a, b in (patches or {}).items():
            uc.mem_write(a, bytes(b))
        s.kind, s.start, s.resize = start_kind, start, resize
        s.picture, s.band = picture, band
        s.queue, s.codes, s.searches, s.insns, s.frame = [], [], [], 0, 0
        for a in STUBS:
            uc.hook_add(UC_HOOK_CODE, s._ostub, begin=a, end=a)
        for a in SEARCHES:
            uc.hook_add(UC_HOOK_CODE, s._search, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, s._send, begin=SEND, end=SEND)
        uc.hook_add(UC_HOOK_CODE, s._callback, begin=CALLBACK, end=CALLBACK)
        if count:
            uc.hook_add(UC_HOOK_BLOCK, s._count)
        s.call(INIT)

    @property
    def following(s):
        """True once the start message was accepted (task state 2); it can refuse a start."""
        return s.read(TASK_STATE, 'B') == 2

    def _return(s, value):
        s.uc.reg_write(A.UC_ARM_REG_R0, value)
        s.uc.reg_write(A.UC_ARM_REG_PC, s.uc.reg_read(A.UC_ARM_REG_LR))

    def _ostub(s, uc, addr, size, _):
        s._return(STUBS[addr][0])

    def _count(s, uc, addr, size, _):
        s.insns += instructions(uc, addr, size)       # a block left early is counted whole

    def _search(s, uc, addr, size, _):
        regs = tuple(uc.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2,
                                              A.UC_ARM_REG_R3))
        sp = uc.reg_read(A.UC_ARM_REG_SP)
        s.searches.append((addr, regs, struct.unpack('<8I', uc.mem_read(sp, 32))))

    def _send(s, uc, addr, size, _):
        m = uc.reg_read(A.UC_ARM_REG_R1)
        msg, n, ptr = s.read(m, 'H'), s.read(m + 4, 'I'), s.read(m + 8, 'I')
        s.queue.append((msg, bytes(uc.mem_read(ptr, n)) if n and ptr else b''))
        s._return(0)

    def _callback(s, uc, addr, size, _):
        s.codes.append(uc.reg_read(A.UC_ARM_REG_R1))
        s._return(0)

    def _post(s, msg, payload):
        """Deliver one message and then everything the task sends itself."""
        s.queue.append((msg, payload))
        for _ in range(50):
            if not s.queue:
                return
            msg, payload = s.queue.pop(0)
            s.uc.mem_write(MSGBUF, payload)
            s.call(DISPATCH, TABLE, msg)
        raise tracker.EmuError('message loop does not settle')

    def call(s, addr, *args, limit=1_000_000_000):
        return super().call(addr, *args, limit=limit)

    def _pyramid(s, image):
        """Write the image at 640, 320, 160, 80 and 40 wide; returns the five addresses."""
        img = add_bands(image, s.band, BANDS[s.picture])
        bufs = []
        for k, w in enumerate((640, 320, 160, 80, 40)):
            bufs.append(IMAGES + IMAGE_LEN * k)
            s.uc.mem_write(bufs[-1], pack422(scale_image(img, w, s.resize)))
        return bufs

    def _message(s, image, time):
        """Payload of message 0x174a as 0x189fd2c builds it (offset = address - 0x1c6dc00)."""
        p = bytearray(0x60)
        def put(off, fmt, *v):
            struct.pack_into('<' + fmt, p, off, *v)
        # pyramid: size step n is read from offset (0x24 - n)*4: 0x2c (80x60) .. 0x20 (640x480); 0x30 is 40x30
        put(0x20, 'IIIII', *s._pyramid(image))
        put(0, 'B', s.frame == 0)       # 1 = start following, 0 = next frame (selects the handler, 0x189311c)
        put(4, 'II', WORK, WORK_LEN)
        put(0xc, 'II', H, W)
        put(0x14, 'HH', *SHAPES[s.picture])    # height:width of the picture
        put(0x18, 'II', 10000, 10000)   # assumed: crop ratios, only copied to the output
        put(0x34, 'II', 3, 3)           # AF point, only used by kind 0 (3,3 = centre)
        # assumed: 0x3c = 0, 0x3d = 0 (0x53xx parameter set, not kind 1), 0x3f = 0, 0x42 = 0 (step from the id)
        put(0x3c, 'BBBBBBB', 0, 0, 1, 0, 2, s.kind, 0)
        put(0x44, 'I', time)
        put(0x48, 'II', *s.start)
        put(0x50, 'I', CALLBACK)
        return bytes(p)

    @property
    def params(s):
        return s.read(PARAMS_PTR, 'I')

    @property
    def working_size(s):
        return s.read(STATE, 'I'), s.read(STATE + 4, 'I')

    @property
    def radius(s):
        """Search radius in working-image pixels."""
        return s.read(s.params + 1, 'B')

    def rect(s):
        """Matched area (left, top, right, bottom) in 640x480 pixels."""
        return tuple(s.read(RECTS + 4 * i, 'i') for i in range(4))

    def step(s, frame, time=0):
        """frame: a Frame or a bare image. The first call starts the follower at `start`."""
        if isinstance(frame, Frame):
            frame, time = frame.image, frame.time
        s.codes, s.insns, s.searches = [], 0, []
        s._post(0x174a, s._message(frame, time))
        s.frame += 1
        return s._result()

    def _result(s):
        l, t, r, b = s.rect()
        lost = s.read(LOST_COUNT, 'i')
        return Result((l + r + 1) // 2, (t + b + 1) // 2, s.read(STATE + 0x20, 'i'), s.read(OUT_STATUS, 'B'),
                      lost != 0, lost, tuple(s.searches), s.insns)

def run(follower, frames):
    """Feed any iterable of Frame to a Chase; yields (frame, result)."""
    for f in frames:
        yield f, follower.step(f)
