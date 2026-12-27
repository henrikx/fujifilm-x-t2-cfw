"""The follower as the camera runs it over time: 60 live-view frames per second, dropped frames, burst gaps,
the restart after a loss, and the focus window that follows the result.

Camera runs two original tasks: the follower ("chase" task, ultratrack/sim/chase.py) and the part of the frame task (0x3e)
that starts, feeds and restarts it (state table 0x1aa7684). Python plays the OS and the AF task, which only
reports the focus point in use (message 0x1657). The scenes are synthetic (ultratrack/sim/pan.py textures).

"""
import struct
import numpy as np
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A
import chase, pan
from chase import Frame, W, H

# --- frame timing ----------------------------------------------------------------------------------

def frame_times(length, rate=60, burst_at=None, gap=0, shots=8, drop=0.0, seed=0):
    """Times (ms) of the frames the follower gets. From burst_at on, live view is dark for `gap` ms at every shot
    (`shots` per second) and starts again at the end of the gap. drop: chance that a frame is missing."""
    step, out = 1000 / rate, []
    if burst_at is None or not gap:
        out = list(np.arange(0, length - 1e-6, step))
    else:
        every = 1000 / shots
        if gap >= every:
            raise ValueError('the gap leaves no live view between two shots')
        out = list(np.arange(0, min(burst_at, length) - 1e-6, step))
        for shot in np.arange(burst_at, length, every):
            out += list(np.arange(shot + gap, min(shot + every, length) - 1e-6, step))
    if drop:
        lost = np.random.default_rng(seed).random(len(out)) < drop
        out = [t for t, l in zip(out, lost) if not l or t == 0]
    return [float(t) for t in out]

# --- focus points: 13 x 7 grid, 5 x 5 window (0x17be594, 0x17be840) --------------------------------

COLS, ROWS, SIDE = 13, 7, 5
PITCH = 44.8                                    # pixels of the 640x480 image between points

def point_xy(p):
    """Centre of point (column, row) in 640x480 pixels."""
    return (70 * p[0] + 80) * 0.64, (70 * p[1] + 165) * 0.64

def nearest_point(x, y):
    # as 0x17be594 counts: a point's cell ends at centre + half a pitch
    near = lambda v, first, n: int(np.clip(np.floor((v - first) / PITCH + 0.5), 0, n - 1))
    return near(x, 51.2, COLS), near(y, 105.6, ROWS)

def window(p):
    """Centre of the 5x5 window around point p: kept two points from the edge."""
    h = SIDE // 2
    return min(max(p[0], h), COLS - 1 - h), min(max(p[1], h), ROWS - 1 - h)

def in_window(center, p):
    """Is point p among the points measured when the follower is at point `center`?"""
    c = window(center)
    return abs(c[0] - p[0]) <= SIDE // 2 and abs(c[1] - p[1]) <= SIDE // 2

# --- frame task ------------------------------------------------------------------------------------

EVENTS, FRAME_STATE, EVENT = 0x1aa7684, 0x1cfb321, 0x1cfb322
RAISE = 0x18841c8                               # event through the state table
START, RESULT, POINT, NEW_START = 0x18853fc, 0x188430c, 0x1885374, 0x18853b4
ENABLE, DISABLE = 0x1885258, 0x18852b4          # messages 0x1655 and 0x1656
INBOX, INBOX_COPY_PTR = 0xcc, 0x1875248         # 0x1875228 copies the message from (copy - 0xcc)
FOLLOW, POINT_NEW = 0x1cfb398, 0x1cfb399        # follower enabled; 0 = start at a new point
AREA_MODE, ASPECT = 0x1cfb272, 0x1cfb20c
WORKBUF, LAST_POINT = 0x1cfb32c, 0x1cfb3b4
LEVELS = 0x1d00bf4                              # addresses of the 320, 160, 80 and 40 wide images
CHASE_TASK, FRAME_TASK = 0x50, 0x3e
SEARCH_START = 0x189d91c                        # in 0x189d77c, after it cleared the shift following a loss
SHIFT = chase.STATE + 0xd0                      # shift of the search start (x, y), working pixels

FRAME_STUBS = {
    0xceed8c: (FRAME_TASK, 'own task id'),
    0x1890120: (0, 'index of the finished pyramid'),
    0x1890204: (0, 'image buffer book-keeping'), 0x1890254: (0, 'image buffer book-keeping'),
    0x188d6c4: (0, 'image buffer book-keeping'), 0x188d9a4: (0, 'index of the 640 wide image'),
    0x188c3ac: (chase.IMAGES, 'address of the 640 wide image'),
    0x18902c8: (0xffff, 'no buffer held for the face path'), 0x18a058c: (0, 'face path'),
    0x1879ec8: (0, 'live-view stop, not reached'), 0x1875b8c: (0, 'live-view stop, not reached'),
    0xd181c0: (0, 'lock'), 0xd18208: (0, 'unlock'),
}
CLOCK, SETTINGS_MODE, SETTINGS_CROP = 0xd19570, 0xd25f1c, 0xd24f6c

def last_found_point(camera, time):
    """The point the AF task reports: the one at the follower's last found position. INFERRED: 0x17b0734 sends the
    chosen point of the window, and the follower's point has the highest weight in that choice."""
    return camera.focus_point

class Camera(chase.Chase):
    def __init__(s, point=(6, 3), restart_point=last_found_point, prototype=None, picture='3:2', **kw):
        """point: focus point chosen by the user. restart_point(camera, time) -> the point the AF task reports
        after each frame (used for a restart), or None when it reports nothing. prototype: ultratrack/sim/variants.py."""
        s.now, s.starts, s.result_codes, s.focus_point = 0, [], [], point
        s.subject_size = 0                              # percent, as the AF task reports it with the point; 0: not known
        s.chosen_start = True
        s.restart_point, s.prototype = restart_point, prototype
        super().__init__(picture=picture, **kw)
        for a in FRAME_STUBS:
            s.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, *_: s._return(FRAME_STUBS[addr][0]), begin=a, end=a)
        s.uc.hook_add(UC_HOOK_CODE, lambda *_: s._return(int(s.now)), begin=CLOCK, end=CLOCK)
        s.uc.hook_add(UC_HOOK_CODE, lambda *_: s._return(5), begin=SETTINGS_MODE, end=SETTINGS_MODE)
        s.uc.hook_add(UC_HOOK_CODE, lambda *_: s._return(0), begin=SETTINGS_CROP, end=SETTINGS_CROP)
        s.uc.hook_add(UC_HOOK_CODE, s._shift, begin=SEARCH_START, end=SEARCH_START)
        s.shift = None                                  # set by a prototype: replaces the original's shift
        s.inbox = s.read(INBOX_COPY_PTR, 'I')
        s.uc.mem_write(ASPECT, struct.pack('<HH', *chase.SHAPES[picture]))
        s.write(AREA_MODE, 'B', 5)
        s.uc.mem_write(WORKBUF, struct.pack('<II', chase.WORK, chase.WORK_LEN))
        s.uc.mem_write(FOLLOW, bytes((1, 0)))           # enabled (0x1885258), first start at the user's point
        s.uc.mem_write(LAST_POINT, struct.pack('<IIII', *point, 0, 0))

    def _shift(s, uc, addr, size, _):
        if s.shift is not None:
            uc.mem_write(SHIFT, struct.pack('<ii', *s.shift))

    # messages between the tasks
    def _send(s, uc, addr, size, _):
        m = uc.reg_read(A.UC_ARM_REG_R1)
        msg, n, ptr = s.read(m, 'H'), s.read(m + 4, 'I'), s.read(m + 8, 'I')
        s.queue.append((uc.reg_read(A.UC_ARM_REG_R0), msg, bytes(uc.mem_read(ptr, n)) if n and ptr else b''))
        s._return(0)

    def _settle(s):
        for _ in range(60):
            if not s.queue:
                return
            task, msg, payload = s.queue.pop(0)
            if task == CHASE_TASK:
                s._to_follower(msg, payload)
            elif task == FRAME_TASK and msg == 0x161a:
                s.result_codes.append(payload[1])
                s._to_frame_task(RESULT, msg, payload)
            else:
                raise chase.tracker.EmuError(f'message {msg:#x} to task {task:#x} is not modelled')
        raise chase.tracker.EmuError('message loop does not settle')

    def _to_follower(s, msg, payload):
        def deliver():
            own = [(CHASE_TASK, msg, payload)]              # one frame is several messages to itself
            while own:
                _, m, data = own.pop(0)
                s.uc.mem_write(chase.MSGBUF, data)
                s.call(chase.DISPATCH, chase.TABLE, m)
                own += [q for q in s.queue if q[0] == CHASE_TASK]
                s.queue = [q for q in s.queue if q[0] != CHASE_TASK]
        following = msg == 0x174a and s.following
        if following and payload[0] == 0 and s.prototype:
            s.prototype.search(s, deliver)
            return
        if msg == 0x174a and payload[0] == 1 and not following:
            s.starts.append((s.now, struct.unpack_from('<II', payload, 0x48)))
            if s.prototype:
                s.prototype.started(s, s.chosen_start)
            s.chosen_start = False
        deliver()

    def _to_frame_task(s, handler, msg, payload):
        data = struct.pack('<H', msg) + bytes(10) + payload
        for buf in (s.inbox - INBOX, s.inbox):
            s.uc.mem_write(buf, data)
        s.call(handler)
        s._settle()

    # what happens in the camera
    def live_frame(s, frame):
        """One finished live-view frame: start if idle, then event 1, as 0x187e780 does."""
        s.now, s.codes, s.searches, s.insns = frame.time, [], [], 0
        bufs = s._pyramid(frame.image)
        s.uc.mem_write(LEVELS, struct.pack('<IIII', *bufs[1:]))
        if s.prototype:
            s.prototype.new_frame(s, frame.image)
        s.call(START)
        s.write(EVENT, 'B', 1)
        s.call(RAISE, EVENTS, 1)
        s._settle()
        s.frame += 1
        r = s._result()
        if s.following and not r.lost:
            s.focus_point = nearest_point(r.x, r.y)
        p = s.restart_point(s, s.now)
        if p is not None:
            s._to_frame_task(POINT, 0x1657, struct.pack('<IIII', *p, s.subject_size, s.now))
        return r

    def new_start(s, point):
        """The AF task asks for a new start (message 0x1658 from 0x17b05e4, after a scan moved the focus)."""
        s.focus_point, s.chosen_start = point, True
        s._to_frame_task(NEW_START, 0x1658, struct.pack('<IIII', *point, 0, s.now))

    def press(s, point):
        """A new press: 0x1656 when the last one ended, then 0x1655 with the user's point (0x17b04cc, which refuses while
        the follower is enabled). So the frame task can tell it from new_start(), which comes while it is enabled."""
        s._to_frame_task(DISABLE, 0x1656, bytes(4))
        s.focus_point, s.chosen_start = point, True
        s._to_frame_task(ENABLE, 0x1655, struct.pack('<IIIIII', 0, 0, *point, 0, s.now))

    # the original rounding, for checking nearest_point() and window()
    def original_point(s, x, y):
        a = chase.tracker.STACK
        s.uc.mem_write(a, struct.pack('<IIHH', H, W, x, y))
        s.call(0x17be594, 0, a, a + 8, a + 16)
        return s.read(a + 16, 'I'), s.read(a + 20, 'I')

    def original_window(s, p):
        a = chase.tracker.STACK
        s.uc.mem_write(a, struct.pack('<II', *p))
        s.call(0x17be840, 0, a)
        return s.read(a, 'I'), s.read(a + 4, 'I')

# --- moving scenes ---------------------------------------------------------------------------------

class World:
    """A scene with positions given as functions of time (ms), so it goes on moving when no frame is taken.
    camera(t): camera offset (x, y) in pixels; subject(t): subject centre in the image if the camera is at (0, 0).
    exposure: ms; the smear is what moves in that time. Frames are cached, so variants see the same images."""
    def __init__(s, seed, kind, camera, subject, exposure=4.0, noise=2.0, breathe=0.03, size=80):
        s.scene = pan.Scene(seed, kind, size)
        s.seed, s.camera, s.subject, s.exposure, s.noise, s.breathe = seed, camera, subject, exposure, noise, breathe
        s.cache = {}

    def where(s, t):
        c, p = s.camera(t), s.subject(t)
        return p[0] - c[0], p[1] - c[1]

    def frame(s, t):
        if t in s.cache:
            return s.cache[t]
        a, b = t - s.exposure / 2, t + s.exposure / 2
        smear = max(np.hypot(*np.subtract(f(a), f(b))) for f in (s.camera, s.where))
        n = 1 if smear < 0.5 else min(8, int(smear / 3) + 2)
        scale, img = 1 + s.breathe * np.sin(t / 132), 0
        for u in ([t] if n == 1 else np.linspace(a, b, n)):
            img = img + s.scene.render(s.camera(u), s.where(u), scale).astype(np.float32)
        img = img / n
        if s.noise:
            img = img + np.random.default_rng((s.seed, int(t * 1000))).normal(0, s.noise, img.shape)
        x, y = s.where(t)
        size = s.scene.size * scale
        seen = -size / 2 < x < W + size / 2 and -size / 2 < y < H + size / 2
        s.cache[t] = Frame(np.clip(img + 0.5, 0, 255).astype(np.uint8), int(round(t)), x, y,
                           size, seen)
        return s.cache[t]
