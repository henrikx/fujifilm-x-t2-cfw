"""Every drawn case has pictures of its own, and the old ones can still be had."""
import json, os, subprocess, sys
import numpy as np, pytest
import seeds, versus
import bench, guard_bench as gb

def test_number_is_stable_and_differs_per_case():
    assert seeds.case_seed('turn:hard:120', 700) == 101123179
    cases = [*versus.SYNTHETIC, *versus.BIRDS, *gb.SCENES]
    assert len({seeds.case_seed(c, s) for c in cases for s in range(700, 708)}) == 8 * len(set(cases))

def first_picture(case, seed):
    return gb.scene(case, seed, count=1)[0][0].image.astype(int)

def test_two_cases_of_one_seed_are_different_pictures():
    a, b = 'hidden:hard:300', 'lookalike:hard:60'
    old, new = [np.abs(first_picture(a, f(a)) - first_picture(b, f(b)))[80:400, :200].mean() for f in (lambda c: 700, lambda c: seeds.case_seed(c, 700))]
    assert new > 10                         # another background
    assert old < new / 2 or old < 10, 'the plain number is meant to give the old, shared scene'

@pytest.mark.parametrize('old', (False, True))
def test_full_set(old):
    out = [s for s in versus.full(700, 2, old) if s.kind in ('bench', 'scene')]
    numbers = {s.spec[2][1] for s in out}
    assert numbers == {700, 701} if old else len(numbers) == len({tuple(s.spec[2]) for s in out})

def test_rows_say_how_many_scenes_are_behind_them():
    rows = [('a', ('drawn', 1), 'x'), ('a', ('drawn', 1), 'y'), ('b', ('drawn', 1), 'z'), ('b', ('drawn', 2), 'z')]
    assert seeds.counted(rows) == [('a (1 scene)', 'x'), ('a (1 scene)', 'y'), ('b (2 scenes)', 'z'), ('b (2 scenes)', 'z')]
    assert seeds.different(rows).startswith('4 runs of 2 different scenes')

@pytest.mark.parametrize('old, number', ((['--old-seeds'], 3), ([], seeds.case_seed('turn:hard:200', 3))))
def test_benches_use_it(tmp_path, old, number):
    for script, more in (('rebuild/bench.py', ['--who', 'rebuild']), ('guard_bench.py', ['scenes', '--versions', 'stock', '--readings', 'dots'])):
        if script == 'guard_bench.py' and old:
            continue
        save, case = tmp_path / 'x.jsonl', 'turn:hard:200' if script != 'guard_bench.py' else 'turn:hard:120'
        save.unlink(missing_ok=True)
        r = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(versus.__file__), script), *more, '--cases', case, '--first', '3', '--seeds', '1',
                            '--processes', '1', '--save', str(save), *old], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        key = json.loads(json.loads(save.read_text())[0])
        assert key[0:2] == [case, number if case == 'turn:hard:200' else seeds.case_seed(case, 3)] and '(1 scene)' in r.stdout
