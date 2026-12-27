#!/usr/bin/env python3
"""The designs side by side from the --save files of bench.py.

  work/venv/bin/python -I ultratrack/sim/rebuild/compare.py [--who stock,movement,guard,rebuild] [--seeds] FILE.jsonl ...

Files are joined by case, seed and frames; a run counts only if every version has it, and it is an error if the truth differs.
A later file's version replaces an earlier one's (give version 1 of the rebuild before version 2).
"""
import argparse, collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bench, score

GROUPS = (('Moving', ('runner', 'panwalk', 'dullwalk')), ('Hidden or covered', ('hidden', 'walkhidden', 'crossing', 'covered')), ('Lookalike', ('lookalike',)),
          ('Small', ('small', 'smallwalk')), ('Leaving and returning', ('leaves', 'returns')), ('Birds', ('bird',)),
          ('Other', ('reversal', 'dull', 'gaps', 'flat', 'grows', 'morphs', 'same', 'nodetail')), ('Rendered', ('outdoor',)))

MOVING = 'runner', 'panwalk', 'dullwalk', 'walkhidden', 'smallwalk', 'leaves', 'returns', 'bird', 'flat', 'morphs'    # lookalike: 25 px, counts as fixed

def first(label):
    return label.replace(' ', ':').split(':')[0]

def group(label):
    """With the rate (30 is not mentioned, birds are always at 60) and the picture noise of a bird if it is not the usual one."""
    name = next(name for name, cases in GROUPS if first(label) in cases)
    if name == 'Birds' and label.count(':') == 3:
        return f'{name}, picture noise {label.split(":")[3]}'
    return name + ', 60 frames/s' * (label.endswith('@60') or ' 60/s' in label)

def moves(label):
    """The subject moves against the scene; else it is fixed in it, or nearly."""
    return first(label) in MOVING

def merge(lines):
    """{(label, run): {band, truth, out}} of the lines of several files."""
    runs = {}
    for key, label, run in map(json.loads, lines):
        k = [os.path.basename(v) if isinstance(v, str) else v for v in json.loads(key)[:-1]]
        k = label, json.dumps([v for v in k if not isinstance(v, dict)])
        if run is None:
            continue
        if runs.setdefault(k, dict(run, out={}))['truth'] != run['truth']:
            raise ValueError(f'{k}: other frames')
        runs[k]['out'].update(run['out'])
    return runs

def cell(x):
    n = '/'.join(str(sum(s.outcome == o for s in x)) for o in score.OUTCOMES)
    return f'{n}, {max(s.miss for s in x):.0f}, {100 * np.mean([s.wrong for s in x]):.0f}, {100 * np.mean([s.lost for s in x]):.0f}, {np.median([s.jitter for s in x]):.1f}'

def tables(marked, who):
    out, names, line = [], [n for n, _ in GROUPS], lambda label, r: f'| {label} | {len(r)} | ' + ' | '.join(cell([m[w] for m in r]) for w in who) + ' |'
    for name in sorted({group(l) for l, _ in marked}, key=lambda n: (names.index(n.split(',')[0]), n)):
        rows = collections.OrderedDict()
        for label, m in marked:
            if group(label) == name:
                rows.setdefault(label, []).append(m)
        if rows:
            out += [f'\n### {name}\n', '| case | runs | ' + ' | '.join(who) + ' |', '|---|---|' + '---|' * len(who)]
            for own in (False, True):
                part = [(l, r) for l, r in rows.items() if moves(l) == own]
                out += [line(f'{l} ({"moving" if own else "fixed"})', r) for l, r in part]
                if len(rows) > 1 and part:
                    out.append(line(f'**all, {"moving" if own else "fixed"}**', [m for _, r in part for m in r]))
    kinds = collections.OrderedDict()
    for l, m in marked:
        kinds.setdefault((group(l) if first(l) in ('bird', 'outdoor') else 'Synthetic' + ', 60 frames/s' * l.endswith('@60')) + (', moving' if moves(l) else ', fixed'), []).append(m)
    out += ['\n### Together\n', '| pictures and subject | runs | ' + ' | '.join(who) + ' |', '|---|---|' + '---|' * len(who)] + [line(*k) for k in sorted(kinds.items())]
    return '\n'.join(out)

def differences(runs, marked, a, b):
    """{label: seeds} in which a keeps the subject (or ends on it) and b does worse."""
    out = collections.OrderedDict()
    level = lambda s: {'kept': 2, 'back': 1}.get(s.outcome, 0)
    for (label, seed), (_, m) in zip(runs, marked):
        if level(m[a]) > level(m[b]):
            out.setdefault(label, []).append(f'{json.loads(seed)[1:]}:{m[a].outcome}>{m[b].outcome}')
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--who', default='stock,movement,guard,rebuild')
    ap.add_argument('--seeds', action='store_true', help='list the runs in which guard and rebuild differ')
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    who, runs = a.who.split(','), merge(l for f in a.files for l in open(f))
    part = sum(not set(who) - {'rebuild+held'} <= set(r['out']) for r in runs.values())
    runs = {k: r for k, r in runs.items() if set(who) - {'rebuild+held'} <= set(r['out'])}
    marked = [(k[0], bench.marks(r)) for k, r in runs.items()]
    print(f'{len(runs)} runs; {part} left out, not run by every version; {sum(m is None for _, m in marked)} never inside the picture')
    runs = [k for k, (_, m) in zip(runs, marked) if m]
    marked = [x for x in marked if x[1]]
    print('kept/back/lost/slip/drift, longest miss ms, % of frames wrong, % reported lost, box jitter px')
    print(tables(marked, who))
    if a.seeds:
        for x, y in (('rebuild', 'guard'), ('guard', 'rebuild')):
            print(f'\n{x} better than {y}')
            for label, s in differences(runs, marked, x, y).items():
                print(f'{label}: {len(s)}  {" ".join(s)}')

if __name__ == '__main__':
    main()
