"""Which scene a case and a seed make.

The benches draw background, subject and hand from the number they are given alone, so runner, panwalk, turn, hidden and lookalike
with one number are the same pictures moved in other ways. New comparisons therefore give every case its own number, case_seed().
The job functions still take the plain number: with it (--old-seeds) the results from at first come out again.
"""
import collections, hashlib, json

def case_seed(case, seed):
    """The number a case is drawn with: always the same for the same case and seed, another one for another case."""
    return int.from_bytes(hashlib.sha256(json.dumps([case, seed]).encode()).digest()[:4], 'big') >> 1

def counted(rows):
    """[(label, scene, scores)] -> [(label with the number of different scenes behind the row, scores)]."""
    seen = collections.defaultdict(set)
    for label, scene, _ in rows:
        seen[label].add(scene)
    return [(f'{label} ({len(seen[label])} scenes)' if len(seen[label]) != 1 else f'{label} (1 scene)', r) for label, _, r in rows]

def different(rows):
    return f'{len(rows)} runs of {len({scene for _, scene, _ in rows})} different scenes (drawn: background, subject and hand; rendered: place and hand)'

def drawn(case, seed):
    """What makes a drawn scene another one. Plain and hard backgrounds of one number count as one scene."""
    kind = case.split(':')[0]
    return ('bird' if kind == 'bird' else 'plain subject' if kind in ('cup', 'same', 'nodetail', 'covered') else 'drawn'), seed

def rendered(params):
    """The same for a scene3d.rc.Params or its dict."""
    p = params if isinstance(params, dict) else vars(params)
    return p['scene'], p['subject'], p['seed']
