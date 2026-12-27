"""What is made of a scan's 25 points: rules for trial.py. A rule gets the search q (its `own` point, the lens's way, d) and Fuji's answer o, and gives the new place or None (back to 0).
Places in depths from where the lens was, larger is nearer."""
import dataclasses
import numpy as np

OFF = 3                                         # further off than this is wrong: phase detection and the hold count as "there" within 3

@dataclasses.dataclass(frozen=True)
class Limits:
    alike: float = 2.                           # so near to the own point's place another one has the same
    share: float = .5                           # this share of the background's points with a peak must have the same
    least: int = 3                              # background points with a peak that are needed for it; fewer: nothing is said
    end: float = 0.                             # a place within this of the scan's last picture is no peak
    fits: float = 3.                            # depths from what the size says
    agree: int = 2                              # front(): so many points must have the same place, itself counted,
    near: float = 1.5                           # within this,
    reach: int = 1                              # of the 3 rows about the square and so many columns to each side
    better: float = .1                          # a look to both sides: so much better than the middle
    than: float = .1                            # and than the other side

def fuji(q, o, l):
    return o['peak'] if o['found'] else None

def tracker(q, o, l):
    """Where Fuji's own tracker would send the lens."""
    return o['output'] if o['found'] else None

def own(q, o, l):
    kind, place = o['points'][q['own']]
    if not kind or l.end and abs(place) > max(map(abs, o['at'])) - l.end:
        return None
    return place

def beside(q):
    """The points that show no subject 32 cm wide at the lens's distance: columns far enough from the square's."""
    need = int(np.ceil((.16 * 974 / q['d0']) / 44.8 + .5))
    return [k for k in range(25) if abs(k % 5 - q['own'] % 5) >= need]

def apart(q, o, l):
    p = own(q, o, l)
    if p is None:
        return None
    others = [o['points'][k][1] for k in beside(q) if o['points'][k][0]]
    if len(others) >= l.least and np.mean([abs(p - x) < l.alike for x in others]) >= l.share:
        return None
    return p

def front(q, o, l):
    """The nearest place that some points about the square agree on: what is behind the subject can't be in front of it. Not if the background's own points say the same place."""
    y, x = divmod(q['own'], 5)
    about = [o['points'][k][1] for k in range(25) if abs(k // 5 - y) <= 1 and abs(k % 5 - x) <= l.reach and o['points'][k][0]]
    groups = [[b for b in about if abs(a - b) <= l.near] for a in about]
    groups = [g for g in groups if len(g) >= l.agree]
    if not groups:
        return None
    p = float(np.median(max(groups, key=np.median)))
    others = [o['points'][k][1] for k in beside(q) if o['points'][k][0]]
    if l.share <= 1 and len(others) >= l.least and np.mean([abs(p - v) < l.alike for v in others]) >= l.share:
        return None
    return p

def front_sized(q, o, l):
    p = front(q, o, l)
    return p if p is not None and abs(p - said(q)) <= l.fits else None

def said(q):
    """What the size says: 3 % of error; for a needless ask a change that would have been enough to ask."""
    a = 71 / q['d0']                            # depths for a size of 1 at f/2
    return q['way'] * q['false'] * a if q['true'] == 'still' else q['place'] + .03 * a * q['size']

def sized(q, o, l):
    p = apart(q, o, l)
    return p if p is not None and abs(p - said(q)) <= l.fits else None

def own_sized(q, o, l):
    p = own(q, o, l)
    return p if p is not None and abs(p - said(q)) <= l.fits else None

def by_size(q, o, l):
    """The scan starts only where by_size.py speaks. It was never wrong for a subject that had not moved, and its place is right to 0.5 depths (median), so sigma 0.74."""
    p = own(q, o, l)
    return p if q['true'] != 'still' and p is not None and abs(p - q['place'] - .74 * q['size']) <= l.fits else None

def front_by_size(q, o, l):
    p = front(q, o, l)
    return p if q['true'] != 'still' and p is not None and abs(p - q['place'] - .74 * q['size']) <= l.fits else None

def side(q, l):
    """The look to both sides: which way, 0 none."""
    a, b, c = q['look']
    best, other = max(a, c), min(a, c)
    return 0 if best < b * (1 + l.better) or best < other * (1 + l.than) else 1 if c > a else -1

RULES = {'Fuji\'s pick': fuji, 'Fuji\'s tracker': tracker, 'own point': own, 'own, not where the background is': apart, 'own, fits the size': own_sized, 'both': sized, 'front': front, 'front, fits the size': front_sized, 'own, by_size speaks': by_size, 'front, by_size speaks': front_by_size}

def right(q, p):
    """1 found (or a needless search that left the focus where it was), -1 wrong by more than OFF, 0 back although it has moved."""
    if p is None:
        return int(q['true'] == 'still')
    return 1 if abs(p - q['place']) <= OFF else -1
