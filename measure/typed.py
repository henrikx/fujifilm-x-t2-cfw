#!/usr/bin/env python3
"""The pages of single contrast points in the measuring build (measure/focus_log.c), typed off a photograph of the screen or from the card.

  work/venv/bin/python -I measure/typed.py [FILE]       XT2LOG.TXT from the card (measure/card_log.c): all pages; or the rows, in any order, of one or more visits (an empty
                                                          line between two visits); without FILE from the keyboard

Each row begins with its name: A the last scan, B and C the ones before it; 1 to 5 the rows of points, 6 to 8 what else is known. Shown as the 5 x 5 points in depths of
field from Fuji's pick: larger is nearer, [ ] the follower's own point, * Fuji's pick, . no peak, ' of the kind that
Fuji gives only in its long scans. A point whose contrast only rose or fell has its place at that end of the scan (see 'from .. to')."""
import re, sys

NAMES = {6: ('flags', 'output', 'pick', 'own', 'start', 'end'), 7: ('peak', 'goal', 'depth'), 8: ('time', 'center', 'count', 'long', 'long_2')}

def cells(text):
    """'-' alone: nothing. Numbers may touch if the second has a sign."""
    if re.sub(r'-?\d+|-|\s', '', text):
        raise ValueError(f'not a number in {text!r}')
    return [None if t == '-' else int(t) for t in re.findall(r'-?\d+|-', text)]

def read(text):
    """{'A': {'points': 25 of depths or None, 'peak': .., ...}, ...} of one visit."""
    rows = {}
    for line in filter(None, map(str.strip, text.upper().splitlines())):
        m = re.fullmatch(r'([ABC])\s*([1-8])(\s.*)', line)
        if not m:
            raise ValueError(f'not a row of these pages: {line!r}')
        name, n, v = m[1], int(m[2]), cells(m[3])
        if len(v) != len(NAMES.get(n, range(5))):
            raise ValueError(f'{len(v)} numbers in {line!r}')
        if (name, n) in rows and rows[name, n] != v:
            raise ValueError(f'row {name}{n} twice, and not the same')
        rows[name, n] = v
    out = {}
    for name in sorted({k[0] for k in rows}):
        missing = [n for n in range(1, 9) if (name, n) not in rows]
        if missing:
            raise ValueError(f'scan {name}: row {missing} is missing')
        out[name] = {'points': [None if v is None else v / 10 for n in range(1, 6) for v in rows[name, n]]}
        for n, names in NAMES.items():
            out[name] |= dict(zip(names, rows[name, n]))
    return out

def show(name, s):
    who, bits = 'our short search' if s['flags'] & 2 else "Fuji's scan", s['long'] | s['long_2'] << 13
    out = [f"{name}: {who} number {s['count']}, {s['time'] / 100:.2f} s after the press, from {s['start'] / 10:+.1f} to {s['end'] / 10:+.1f}; {'a peak' if s['flags'] & 1 else 'NO PEAK'} at {s['peak']}, "
           f"one depth of field is {s['depth']}; Fuji's tracker would go to {s['output'] / 10:+.1f}"]
    out.append(f"   the window's middle is in column {s['center'] % 13}, row {s['center'] // 13}" + ('' if s['own'] is not None else '; the square is not in it, or the subject was lost'))
    if s['goal'] is not None:
        out.append(f"   the subject was at {s['goal']} before: {(s['goal'] - s['peak']) / max(s['depth'], 1):+.1f}")
    for r in range(5):
        row = ''
        for k in range(5 * r, 5 * r + 5):
            v = s['points'][k]
            t = ('.' if v is None else f'{v:+.1f}' + "'" * (bits >> k & 1)) + '*' * (k == s['pick'])
            row += f"{'[' + t + ']' if k == s['own'] else t + ' ':>10}"
        out.append(row)
    return '\n'.join(out)

def read_file(text):
    """XT2LOG.TXT: [({'log': .., 'ms': .., 'build': ..}, {'1': its four rows, ...}, read() of the scans)], one for each time the list was opened. `log` begins again with 1 when the
    camera was switched on again."""
    out = []
    for part in re.split(r'^(?=XT2 LOG )', text.replace('\r', ''), flags=re.M):
        if not part.strip():
            continue
        head, *pages = re.split(r'^PAGE ', part, flags=re.M)
        m = re.fullmatch(r'XT2 LOG (\d+) MS (\d+) BUILD (\d+)\s*', head)
        if not m:
            raise ValueError(f'not from the measuring build: {head[:60]!r}')
        rows = {name: rest for name, *rest in (p.strip().split('\n') for p in pages)}
        out.append((dict(zip(('log', 'ms', 'build'), map(int, m.groups()))), {k: v for k, v in rows.items() if k.isdigit()},
                    read('\n'.join(r for k, v in rows.items() if not k.isdigit() for r in v))))
    return out

def show_file(text):
    out = []
    for head, pages, scans in read_file(text):
        out.append(f"=== file {head['log']}, {head['ms'] / 1000:.0f} s after the start of the camera, build {head['build']}")
        out += [f'{k}: ' + ' | '.join(v) for k, v in pages.items()] + [show(k, s) for k, s in scans.items()] + ['']
    return '\n'.join(out)

if __name__ == '__main__':
    text = open(sys.argv[1]).read() if sys.argv[1:] else sys.stdin.read()
    if text.startswith('XT2 LOG '):
        print(show_file(text)); sys.exit()
    for visit in re.split(r'\n\s*\n', text.strip()):
        print('\n'.join(show(k, s) for k, s in read(visit).items()), '\n')
