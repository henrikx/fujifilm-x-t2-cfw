"""The marks for a follower and its focus, one way for every design (ultratrack/sim/guard.py, ultratrack/sim/rebuild).

    score([Seen, ...]) -> Score          one run; leave out the frame the follower was started on
    table([(label, {version: Score})], versions) -> text; not_as_good(...) -> cases where a version is worse than the first

A Seen is one frame: where the spot that the follower was started on really is, and what the follower reported. Pass the
spot, not the subject's centre, if it started beside the centre.

On each frame that counts the follower is on the spot, OFF (reports a match more than LIMIT px or half the subject's
size away) or LOST (reports no match; its place is then not looked at). Frames count while the spot is visible and at
least `margin` px (EDGE) inside the picture: a follower whose box must lie inside the picture cannot report it farther out. When
the spot is hidden or outside the picture LOST is right and a match far from it is OFF; between the two nothing is judged.

  outcome    kept   never OFF, and never LOST for more than BLINK frames in a row (`blinks` counts those that were allowed)
             back   not kept, but on the spot at the end
             lost   LOST at the end        slip   OFF at the end, within half the size    drift   OFF at the end, farther away
             The end is the last frame that counts; if the spot is gone after it, a match reported on the last frame is drift.
  miss       ms, the longest time without being on the spot, allowed blinks included
  wrong      share of all judged frames that are OFF        lost   share of the counting frames that are LOST
  updates    share of all frames that gave the focus a new measurement: a version that never updates has right = 1 too
  right      share of the measurements, while the spot is visible, after which the focus is right (None: no focus given)
  jitter     px rms: how much the box moves against the spot from one frame to the next, over neighbouring frames with a match
  worst      px, largest distance while a match is reported
Focus, over the frames with a measurement while the spot is visible, if Seen.focus has its third value (else None):
  error, error90   depths of field, median and 90 % of how far the focus is off, either way
  soft       ms, the longest time in a row that the focus is not right (from one measurement to the next)
  jumps      per second: the focus changes by more than one depth of field against the subject from one measurement to the next
  behind     share of the time that the focus is more than one depth of field behind the subject
"""
import collections, dataclasses
import numpy as np

LIMIT, BLINK, EDGE = 20, 2, 40
OUTCOMES = 'kept', 'back', 'lost', 'slip', 'drift'

@dataclasses.dataclass
class Seen:
    time: float             # ms
    x: float                # the spot, 640x480 pixels
    y: float
    size: float             # of the subject
    visible: bool
    at: tuple               # the reported place
    found: bool
    focus: tuple = None     # None: no measurement on this frame; else (did it move the focus, is the focus right now[, how far it is
                            # in front of the subject, in depths of field; None: no focus yet])

@dataclasses.dataclass
class Score:
    outcome: str
    miss: float
    wrong: float
    lost: float
    updates: float
    right: float
    jitter: float
    worst: float
    blinks: int
    judged: int             # frames that count
    error: float = None
    error90: float = None
    soft: float = None
    jumps: float = None
    behind: float = None

def focus_marks(seen):
    """The last five marks of a Score."""
    x = [(s.time, s.focus[1], s.focus[2]) for s in seen if s.focus and len(s.focus) > 2 and s.visible]
    if not x or all(e is None for _, _, e in x):
        return {}
    since, soft = None, 0.
    for t, right, _ in x:
        since = None if right else t if since is None else since
        soft = max(soft, t - since if since is not None else 0.)
    if since is not None or soft:
        soft += float(np.median(np.diff([t for t, _, _ in x]))) if len(x) > 1 else 0.
    e = np.array([e for _, _, e in x if e is not None])
    return dict(error=float(np.median(abs(e))), error90=float(np.percentile(abs(e), 90)), soft=float(soft),
                jumps=float((abs(np.diff(e)) > 1).sum() / max(x[-1][0] - x[0][0], 1) * 1000), behind=float(np.mean(e < -1)))

def score(seen, band=27, margin=EDGE, size=(640, 480)):
    """band: black rows above and below the picture (27 at 3:2, 60 at 16:9)."""
    inside = lambda s, m: m <= s.x <= size[0] - m and band + min(m, 16) <= s.y <= size[1] - band - min(m, 16)
    state, error = [], []
    for s in seen:
        e = float(np.hypot(s.at[0] - s.x, s.at[1] - s.y))
        off = s.found and e > min(LIMIT, s.size / 2)
        gone = not s.visible or not inside(s, 0)
        state.append(('off' if off else 'gone') if gone else None if not inside(s, margin) else 'lost' if not s.found else 'off' if off else 'on')
        error.append(e)
    counts = [i for i, s in enumerate(state) if s in ('on', 'lost') or s == 'off' and seen[i].visible and inside(seen[i], margin)]
    if not counts:
        raise ValueError('the spot is never inside the picture')
    runs, run, miss, since = [], 0, 0., None        # lengths of the LOST runs
    for i in counts:
        run = run + 1 if state[i] == 'lost' else 0
        if run:
            runs[-1:] = [run] if run > 1 else runs[-1:] + [run]
        if state[i] == 'on':
            miss, since = max(miss, seen[i].time - since if since is not None else 0), None
        elif since is None:
            since = seen[i].time
    if since is not None:
        step = float(np.median(np.diff([s.time for s in seen]))) if len(seen) > 1 else 0.
        miss = max(miss, seen[counts[-1]].time - since + step)
    clean = 'off' not in state and max(runs, default=0) <= BLINK
    end = counts[-1]
    if state[-1] == 'off':
        end = len(seen) - 1
    blink = state[end] == 'lost' and runs[-1] <= BLINK      # the run ends inside an allowed blink
    outcome = ('kept' if clean else 'back' if state[end] == 'on' or blink else 'lost' if state[end] == 'lost' else
               'slip' if error[end] <= seen[end].size / 2 and seen[end].visible else 'drift')
    steps = [np.hypot(b.at[0] - b.x - a.at[0] + a.x, b.at[1] - b.y - a.at[1] + a.y) for a, b, u, v in zip(seen, seen[1:], state, state[1:])
             if u in ('on', 'off') and v in ('on', 'off')]
    judged = [s for s in state if s]
    right = [s.focus[1] for s in seen if s.focus and s.visible]
    return Score(outcome, float(miss), judged.count('off') / len(judged), sum(state[i] == 'lost' for i in counts) / len(counts),
                 float(np.mean([bool(s.focus and s.focus[0]) for s in seen])), float(np.mean(right)) if right else None,
                 float(np.sqrt(np.mean(np.square(steps)))) if steps else 0., max((e for e, s in zip(error, seen) if s.found), default=0.),
                 sum(r for r in runs if r <= BLINK), len(counts), **focus_marks(seen))

def cell(x):
    """x: the Scores of one row and version."""
    n = [sum(s.outcome == o for s in x) for o in OUTCOMES]
    right = [s.right for s in x if s.right is not None]
    return ('/'.join(f'{k:2d}' for k in n) + f' {max(s.miss for s in x):5.0f} {100 * np.mean([s.wrong for s in x]):3.0f} {100 * np.mean([s.lost for s in x]):3.0f} '
            f'{100 * np.mean([s.updates for s in x]):3.0f} ' + (f'{100 * np.mean(right):3.0f}' if right else '  -') + f' {np.median([s.jitter for s in x]):4.1f}')

def table(results, versions):
    rows = collections.OrderedDict()
    for label, r in results:
        rows.setdefault(label, []).append(r)
    out = ['per version: kept/back/lost/slip/drift, longest miss of all runs (ms), % of frames wrong, % reported lost, % of frames with a focus update, focus right %, box jitter px (median)',
           f'{"":44}{"n":>4} ' + ''.join(f'| {v:^40}' for v in versions)]
    for label, r in [*sorted(rows.items()), ('all', [r for _, r in results])]:
        out.append(f'{label:44}{len(r):4} ' + ''.join(f'| {cell([k[v] for k in r]):40}' for v in versions))
    return '\n'.join(out)

def focus_table(results, versions):
    """The focus marks, mean over the runs; soft: median and longest."""
    rows, out = collections.OrderedDict(), []
    for label, r in results:
        rows.setdefault(label, []).append(r)
    out = ['per version: focus right %, error median / 90 % (depths of field), longest time not right (ms: median run, worst run), jumps per s, % behind the subject',
           f'{"":44}{"n":>4} ' + ''.join(f'| {v:^38}' for v in versions)]
    for label, r in [*sorted(rows.items()), ('all', [r for _, r in results])]:
        out.append(f'{label:44}{len(r):4} ')
        for v in versions:
            x = [k[v] for k in r if k[v].error is not None]
            m = lambda name, f=np.mean: f([getattr(s, name) for s in x])
            none = 'no focus at all'
            out[-1] += '| ' + (f'{100 * m("right"):3.0f} {m("error"):5.2f}/{m("error90"):5.2f} {m("soft", np.median):5.0f} {m("soft", max):5.0f} {m("jumps"):4.1f} {100 * m("behind"):3.0f}' if x else none).ljust(37) + ' '
    return '\n'.join(out)

def not_as_good(results, versions):
    """For each version, the rows in which it ends off the subject or does not keep it, and the first version does; and the other way round."""
    base, out = versions[0], []
    for what, good in (('on the subject at the end', ('kept', 'back')), ('kept', ('kept',))):
        for v in versions[1:]:
            worse = collections.Counter(l for l, r in results if r[base].outcome in good and r[v].outcome not in good)
            better = sum(r[v].outcome in good and r[base].outcome not in good for _, r in results)
            out.append(f'{what}: {base} but not {v}: {sum(worse.values())} {dict(worse) or ""}; {v} but not {base}: {better}')
    return '\n'.join(out)
