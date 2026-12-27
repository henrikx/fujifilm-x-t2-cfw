#!/usr/bin/env python3
"""Birds of every size, background and picture noise, compared as ultratrack/sim/versus.py does it, with its store, scenes and marks.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/ultra_versus.py --first 600 [--seeds 2] [--jobs 3] [VERSION ...]     # versions as in ultratrack/sim/versus.py

Rows: by background, and in a clear sky by size and by noise. The files are used as they are now: don't edit them during a run.
"""
import argparse, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
import seeds, versus

BACK = 'cloud', 'blue', 'trees', 'branch', 'side', 'start', 'tones'            # start: pressed before leaves; tones: dark wings, light belly
CASES = ([(f'clear {v} px', f'bird:clear:{v}:{n}') for v in (12, 16, 25, 35, 60) for n in (.5, 2, 4)] +
         [(f'{k} {"12-25" if v <= 25 else "35-60"} px', f'bird:{k}:{v}') for k in BACK for v in (12, 16, 25, 35, 45, 60)])

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('versions', nargs='*', metavar='VERSION')
    ap.add_argument('--first', type=int, required=True)
    ap.add_argument('--seeds', type=int, default=2)
    ap.add_argument('--jobs', type=int, default=3)
    a = ap.parse_args()
    names, t = a.versions or ['stock', 'movement', 'new', 'rebuild'], time.time()
    c = versus.Comparison(names, a.jobs)
    out = c.run([versus.scene(row, 'bench', case, seeds.case_seed(case, a.first + s)) for row, case in CASES for s in range(a.seeds)])
    print(f'# birds, seeds from {a.first}, {time.time() - t:.0f} s')
    versus.show(*out, names)
    for what, _, e in c.errors[:5]:
        print(f'ERROR in {what}: {e["error"]}')

if __name__ == '__main__':
    main()
