"""Simulated subjects, as seen by the AF area once per frame. Every number here is an ASSUMPTION, not a
measurement of a camera or lens. Positions are focus-position units; tracker.DEPTH (40) is one depth of field."""
import dataclasses, random

FRAME_MS = 125          # time between AF measurements (8 frames/s)
NOISE = 8               # measurement noise, standard deviation (0.2 depth of field)
START_MS = 1000
BASE = 2000             # subject position at the start
SPEED = 320             # units/s, one depth of field per frame
ACCEL = 160             # units/s^2
OBSTACLE_STEP = 800     # how far in front of the subject the obstacle is
SWITCH_STEP = -700      # where the new subject is relative to the old one
EVENT_S = 3.0           # obstacle appears / subject changes
OBSTACLE_S = 0.5        # how long the obstacle stays in front
LENGTH_S = 8.0

Frame = dataclasses.make_dataclass('Frame', ['time', 'truth', 'truth_next', 'measured', 'quality', 'obstacle'],
                                   frozen=True)

@dataclasses.dataclass
class Scenario:
    name: str
    frames: list
    start: int = None   # first frame of the obstacle / the new subject
    end: int = None     # first frame after it (obstacle), or = start (switch): re-acquire is timed from here

def _stop_and_go(t):    # 2 s moving, 2 s still, repeated
    moving = 2.0 * (t // 4) + min(t % 4, 2.0)
    return BASE + SPEED * moving

PATHS = {
    'static': lambda t: BASE,
    'constant': lambda t: BASE + SPEED * t,
    'accelerating': lambda t: BASE + 0.5 * ACCEL * t * t,
    'stop_and_go': _stop_and_go,
    'obstacle': lambda t: BASE + SPEED / 4 * t,
    'switch': lambda t: BASE,
}
NAMES = tuple(PATHS)

def build(name, seed=1, obstacle_s=OBSTACLE_S):
    rng = random.Random(f'{name}:{seed}')
    path = PATHS[name]
    start = end = None
    if name in ('obstacle', 'switch'):
        start = end = round(EVENT_S * 1000 / FRAME_MS)
        if name == 'obstacle':
            end = start + round(obstacle_s * 1000 / FRAME_MS)
    def truth(i):
        p = path(i * FRAME_MS / 1000)
        if name == 'switch' and i >= start:
            p += SWITCH_STEP
        return round(p)
    frames = []
    for i in range(round(LENGTH_S * 1000 / FRAME_MS)):
        obstacle = truth(i) + OBSTACLE_STEP if name == 'obstacle' and start <= i < end else None
        seen = truth(i) if obstacle is None else obstacle
        # truth_next: where the subject is one frame later, which is what the output aims at (in mode 2 the code
        # itself predicts 128 ms ahead, whatever the frame interval, so this only holds for FRAME_MS near 128)
        frames.append(Frame(START_MS + i * FRAME_MS, truth(i), truth(i + 1),
                            seen + round(rng.gauss(0, NOISE)), 0, obstacle))
    return Scenario(name, frames, start, end)
