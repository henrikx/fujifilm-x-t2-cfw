"""Reference for the short contrast search at the side: class Wait of ultratrack/sim/guard.py with it. ultratrack/follow/wait.c is compared with this record by
record and plan by plan (ultratrack/tests/test_short_search.py). Positions in Plan are the lens's own; the goal and a peak are in the record's units."""
import dataclasses, fractions
import guard, point_choice as pc

NEW, ONE_WAY, NO_MORE = 0, 9, 3                 # kinds of a scan's plan: of the running one at a new request; from here one way; there is none
HALF_PRESS, BETWEEN = 8, 9                      # a request of continuous AF, not the first one of a press; one between the pictures of a quick burst
SEARCH, STAY = 'search', 'stay'

@dataclasses.dataclass(frozen=True)
class Plan:
    kind: int
    start: int
    end: int
    step: int                                   # signed, from picture to picture
    speed: int                                  # units per s
    step_10: int = 0                            # ten times the step, unsigned
    step_depths: int = 0                        # the step in 1/100 depth of field

class Search(guard.Wait):
    """One for each press. The follower asks (`ask`) when the subject seems to have come nearer; while the focus is held at the side and the lens is at the goal, the
    very next request is let go to contrast and its scan is made one of at most REACH depths of field from there nearer. Never farther: what is behind the subject is
    in the window too, and if the ask was wrong its peak can't be told from the subject's. A real peak is the goal from then on, otherwise the old one stays; the result is "not in
    focus" until the lens is there. The next request asks for phase detection first. If that isn't allowed, and as long as the hold goes on with its own limits (not
    lost for longer than HELD, sure within twice that, the lens there within HELD), a request by contrast is a scan from here to the goal: no search, and in focus
    when the lens is there, so that it neither runs off nor keeps the shutter from going.
    All of it is for requests of continuous AF only. Any other one in between, and the next one is as if there had been no search.
    An ask that isn't taken at once is dropped. `searched` counts the searches with a result, but only when the lens is back: the size is looked at anew then."""
    REACH, STEP = 10, 250                       # depths of field; 1/100 of it, at most, if the lens can go so slowly
    PAUSE = 3000                                # ms from one to the next
    STALE = 3000                                # ms without a record of the follower's: then no request is

    def __init__(s, asked=0):
        super().__init__()
        s.wish, s.scan, s.last = 0, None, -float('inf')     # units the lens is to go; what the running scan is; when the last search was decided
        s.count = s.asks = asked                # asks so far; those that are done with
        s.searched, s.away = 0, False           # searches that are over; there was one, and the lens is on its way from there
        s.told, s.held = False, False           # the last ask is for this press
        s.kind = HALF_PRESS                     # of the present request
        s.peak = None

    def ask(s, mine=True):
        s.count, s.told = s.count + 1, mine

    @property
    def fresh(s):
        return s.goal is not None and s.clock - s.record <= s.STALE

    def window(s, center, mode=pc.MODE):
        if not s.fresh or s.kind != HALF_PRESS:
            s.wish, s.scan = 0, None            # a picture, a burst, another way to focus
        return center if s.wish or not s.fresh else super().window(center, mode)

    def there(s, time, lens):
        away = abs(lens - s.goal)
        return away <= s.NEAR * s.depth or s.off is not None and time - s.still >= s.REST and away <= s.ASIDE * s.depth

    def holds(s, time, follower=None, mode=pc.MODE, ok=False, output=0, lens=0, phase=True):
        """A record by phase detection."""
        s.between = s.kind == BETWEEN
        held = super().holds(time, follower, mode, ok, output, lens, phase)
        s.scan = None
        s.done(time, follower, lens, s.mine, mode != pc.MODE)
        return held

    def by_contrast(s, time, follower, lens):
        """A record by contrast. Set before it: `peak` of the scan, if it has one with less on both sides."""
        scan, peak, s.scan, gone = s.scan, s.peak, None, s.gone(time, follower)
        if not scan or gone:
            s.rest, s.steer, s.says, s.pick, s.mine = float('inf'), None, False if scan else None, None, False
            return s.done(time, follower, lens, False)
        if scan == SEARCH and peak is not None and s.sure_of_it and not s.lost:
            s.goal, s.goal_size, s.own = peak, s.size, None          # the next reading of the follower's point begins its distance anew
        goal = s.goal
        if super().holds(time, follower, pc.MODE, False, goal, lens):
            s.scan = STAY
        s.steer, s.says = goal, bool(s.says)
        s.away |= scan == SEARCH
        s.done(time, follower, lens, True, still=scan == SEARCH)

    def done(s, time, follower, lens, ours, burst=False, still=False):
        side = ours and s.at_side(follower, s.sure_of_it)
        s.held = side and (s.held or s.there(time, lens))       # not before the lens has been there: the size would be taken out of focus
        if s.away and side and not still and (abs(lens - s.goal) <= s.depth or time - s.last > s.HELD):
            s.searched, s.away = s.searched + 1, False
        s.wish = 0
        if side and s.there(time, lens) and s.sure_of_it and not burst and s.count != s.asks and time - s.last >= s.PAUSE and s.told:
            s.wish, s.last = s.REACH * s.depth, time
        s.asks = s.count

    @property
    def phase_next(s):
        """After the last record: the next request asks for phase detection first, whatever the original would do after a scan."""
        return s.scan is not None

    def on_plan(s, before, plan, lens, place, slowest, limits):
        """before: kind of the plan this one follows in the same request; lens: where it is, place: where the last result sent it, in its own units; slowest: units per s; limits: of the lens's range."""
        if before != NEW:
            return dataclasses.replace(plan, kind=NO_MORE) if s.scan else plan
        wish, again, s.wish, s.scan = s.wish, s.scan, 0, None
        if not wish and not again or not s.fresh or s.kind != HALF_PRESS or plan.kind == NO_MORE:
            return plan
        slower = max(1, min(-(-plan.step_depths // s.STEP), plan.speed // slowest))         # a whole number, so that everything in the plan still goes together
        start, end = (min(max(v, limits[0]), limits[1]) for v in (lens, min(lens + wish, (1 << 15) - 1) if wish else place))
        if end == start:                        # NO_MORE would leave the AF task waiting for a lens that was never sent off
            end -= 1
        s.scan = SEARCH if wish else STAY
        step = abs(plan.step) // slower
        return Plan(ONE_WAY, start, end, step if end > start else -step, plan.speed // slower, plan.step_10 // slower, plan.step_depths // slower)

LOOK = 'look'

def falls(contrast, places, depth):
    """The best picture of a point has a worse one before it and after it, the last from another place: at the end of its way the lens stands still for some pictures. places: of the lens, by picture."""
    if not contrast:
        return False
    best = max(contrast)
    m = contrast.index(best)
    return m > 0 and contrast[-1] < best and abs(places[m] - places[len(contrast) - 1]) >= depth

def front(points, own, depth, columns, fall=None):
    """Rule `front` of ultratrack/sim/points/rules.py in whole numbers. points: (kind, place) of the 25, kind 0: none; own: the follower's; columns: half of a subject 32 cm wide, in points. The place or None.
    fall: falls() of each point. The one or two about the own one whose place it is must have it, else the scan's end would be a place. It only refuses: no other place is tried."""
    y, x = divmod(own, 5)
    about = [p for k, (kind, p) in enumerate(points) if kind and abs(k // 5 - y) <= 1 and abs(k % 5 - x) <= 1]
    beside = [p for k, (kind, p) in enumerate(points) if kind and abs(k % 5 - x) >= columns + .5]
    groups = [sorted(b for b in about if 2 * abs(a - b) <= 3 * depth) for a in about]
    twice = [g[len(g) // 2] + g[(len(g) - 1) // 2] for g in groups if len(g) > 1]
    if not twice:
        return None
    best = max(twice)
    if len(beside) >= 3 and 2 * sum(abs(best - 2 * p) < 4 * depth for p in beside) >= len(beside):
        return None
    if fall:
        away = lambda k: abs(2 * points[k][1] - best)
        near = [k for k, (kind, p) in enumerate(points) if kind and abs(k // 5 - y) <= 1 and abs(k % 5 - x) <= 1]
        if not all(fall[k] for k in near if away(k) == min(map(away, near))):
            return None
    return best >> 1

def sharper_side(contrast):
    """The own point's contrast in the pictures of the look, from farther to nearer: 1 nearer, -1 farther, 0 neither is a tenth better than the middle and the other one."""
    if len(contrast) < 3:
        return 0
    a, b, c = contrast[:3]
    best, other = max(a, c), max(min(a, c), b)
    return 0 if best <= other + other // 10 else 1 if c > a else -1

class BothSides(Search):
    """ultratrack/follow/ with BOTH_SIDES: the ask only says that the size has changed. The request's first plan is a look, from one and a half steps farther to as many nearer, so with a picture
    a step farther, one where the lens is and one a step nearer. Is the follower's own point sharper on one side, the same request goes on there, from where the lens was, REACH depths of
    field. The new distance is what front() makes of that scan's points, not the original's pick. Nothing clear, or no result: the old distance."""
    def __init__(s, asked=0):
        super().__init__(asked)
        s.start = s.reach = 0
        s.points, s.contrast = [(0, 0)] * 25, []            # what the scan has said; the own point's contrast in the pictures of the look
        s.contrasts, s.places = [()] * 25, []               # each point's in the pictures of the search, and where the lens was
        s.own_point = 12
        s.infinity, s.focal, s.unit = 500, 350, 43          # of the lens: its place for infinity; 1/10 mm; how far one of its units goes in the picture, 1/100 um
        s.ran = True                                        # the last request by contrast did scan; if not, the points are an earlier scan's

    def asked_at(s, follower, center):
        if s.wish:
            x, y = (min(max(f - c + 2, 0), 4) for f, c in zip(follower, center))
            s.own_point = 5 * y + x

    def by_contrast(s, time, follower, lens):
        """The peak of the original is not asked."""
        scan, away, over = s.scan, s.away, s.scan in (LOOK, SEARCH)
        if over:
            s.peak = front(s.points, s.own_point, s.depth, s.columns(), [falls(c, s.places, s.depth) for c in s.contrasts]) if scan == SEARCH and s.ran else None
            s.scan = SEARCH                                 # its record ends it, also if there was only the look
        super().by_contrast(time, follower, lens)
        if over and not s.ran:                              # planned, but the camera has not scanned: nothing was searched
            s.away, s.scan = away, s.scan and scan

    def columns(s):
        """Half of a subject 32 cm wide, in points: 160 mm / the distance is as much as .16 m x the lens's way in the picture / focal length ^ 2, a point is 1.65 mm. If the lens doesn't say
        how far its unit goes, or its focal length, every point beside the own one is taken for the background."""
        return fractions.Fraction((s.goal - s.infinity) * s.unit, 100 * s.focal) if s.focal and 0 < s.unit < 1 << 15 else 0

    def on_plan(s, before, plan, lens, place, slowest, limits):
        look = before == NEW and s.wish
        if before == NEW:
            plan = super().on_plan(before, plan, lens, place, slowest, limits)
            if s.scan != SEARCH:
                return plan
            step = abs(plan.step)
            start, end = lens - 3 * step // 2, lens + 3 * step // 2
            s.start, s.reach, s.scan = lens, look, LOOK
        else:
            side = sharper_side(s.contrast) if s.scan == LOOK and s.reach else 0
            if not side:
                return dataclasses.replace(plan, kind=NO_MORE) if s.scan else plan
            plan, step = s.kept, abs(s.kept.step)
            start, end, s.scan = s.start, s.start + side * s.reach, SEARCH
        a, b = (min(max(v, limits[0]), limits[1]) for v in (start, end))
        if s.scan == LOOK and (a, b) != (start, end):
            s.reach = 0                                     # the pictures are not where they were meant to be
        if a == b:
            b -= 1
        s.kept = dataclasses.replace(plan, start=a, end=b, step=step if b > a else -step)
        return s.kept

AHEAD = 'ahead'

def clearly(a, b):
    """Sharper by a tenth."""
    return a > b and a - b > b // 10

def rises(contrast):
    """The own point in the first two pictures of a scan, the second one is taken a step farther on: 1 clearly sharper in it, -1 clearly less so."""
    return clearly(contrast[1], contrast[0]) - clearly(contrast[0], contrast[1]) if len(contrast) > 2 else 0

class Straight(BothSides):
    """ultratrack/follow/ with STRAIGHT (ultratrack/docs/study/focus-pulse.md). The ask also says by how much the size has changed (`changed`, 3/512), and with it how far the subject has moved and which way. If the lens's
    way from infinity is known the first scan goes there at once, PAST depths farther than that. Its place counts as after a look, and only if the own point got sharper from the first picture to the
    second. Otherwise the look to both sides follows in the same request, and a search only to the side that was not tried. But if the own point did not get sharper on that way and the look
    says that very side, the peak is between: the scan began beyond it. Then a search there after all, from a step before the old place on, so that the peak has a picture before it.
    A search that finds nothing is not over: the follower keeps its look at the size and asks again after PAUSE, TRIES times in all. Unless the look says that it is sharpest where it was, or near:
    clearly sharper there than on both sides; or than on one, neither side better, if it clearly got less sharp on that way; or that search has been. When the size has moved the goal, or the
    follower's look is gone as the subject is not held at the side any more, all of this begins anew."""
    FAR, PAST, TRIES = 3, 5, 3                  # depths: less than that says no way; so much farther than the size says; searches without a result until the size is taken anew
    def __init__(s, asked=0):
        super().__init__(asked)
        s.changed = s.straight = s.tries = s.went = 0       # went: rises() of the scan that way
        s.needless = False

    def done(s, *a, **kw):
        if s.grown:                             # what the size says is in the goal now, and the look at it was taken for the old one
            s.away, s.held = True, False
        super().done(*a, **kw)
        if s.grown or not s.held:
            s.tries = 0
        if s.wish:
            way = s.changed * max(s.goal - s.INFINITY, 0) * 3
            way = abs(way) // 512 * (1 if way > 0 else -1)
            go = min(max(abs(way) + s.PAST * s.depth, s.wish), 2 * s.wish)
            s.straight = 0 if abs(way) < s.FAR * s.depth else go if way > 0 else -go

    def by_contrast(s, time, follower, lens):
        scan, away = s.scan, s.away
        if scan not in (AHEAD, LOOK, SEARCH):
            return super().by_contrast(time, follower, lens)
        s.away, goal = False, s.goal
        if scan == AHEAD:                       # broken off
            s.scan = LOOK
        super().by_contrast(time, follower, lens)
        if s.away and not s.grown:              # a scan was run, and it counts
            found = scan == SEARCH and s.peak is not None and s.sure_of_it and not s.lost
            s.tries += 1
            s.away = found or s.needless or s.tries >= s.TRIES
            if s.away or not s.held:
                s.tries = 0
        if s.goal != goal:
            s.steer = s.goal
        s.away |= away

    def found_ahead(s):
        return s.went > 0 and front(s.points, s.own_point, s.depth, s.columns(), [falls(c, s.places, s.depth) for c in s.contrasts]) is not None

    def on_plan(s, before, plan, lens, place, slowest, limits):
        if before == NEW:
            s.needless, s.went = False, 0
            look = super().on_plan(before, plan, lens, place, slowest, limits)
            if s.scan != LOOK or not s.straight:
                return look
            s.look, s.scan = look, AHEAD
            a, b = (min(max(v, limits[0]), limits[1]) for v in (lens, min(max(lens + s.straight, -1 << 15), (1 << 15) - 1)))
            b -= a == b
            return dataclasses.replace(look, start=a, end=b, step=abs(look.step) * (1 if b > a else -1))
        if s.scan == AHEAD:
            s.went = rises(s.contrasts[s.own_point])
            s.scan = SEARCH if s.found_ahead() else LOOK
            return dataclasses.replace(plan, kind=NO_MORE) if s.scan == SEARCH else s.look
        if s.scan == LOOK and s.reach:
            side, c = sharper_side(s.contrast), s.contrast
            if side * s.straight > 0:
                if s.went > 0:
                    s.reach = 0                 # there it has been
                else:
                    step, s.needless = side * abs(s.kept.step), True
                    s.start, s.reach = s.start - step, s.reach + abs(step)
            elif not side and len(c) > 2:
                s.needless = clearly(c[1], c[0]) + clearly(c[1], c[2]) > (s.went >= 0)
        return super().on_plan(before, plan, lens, place, slowest, limits)
