"""Joining the saved runs of several versions (ultratrack/sim/rebuild/compare.py)."""
import json, os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import compare

def line(who, x=300, case='bird:clear:25', seed=200, off=0):
    return json.dumps((json.dumps([case, seed, [who]]), case, dict(band=27, truth=[[33 * i, x, 200, 90, True] for i in range(4)],
                       out={who: [(x + off, 200, 1, 0)] * 4})))

def test_versions_of_the_same_run_are_joined_and_a_later_one_replaces():
    runs = compare.merge([line('stock'), line('guard', off=9), line('guard', off=50), line('stock', seed=201)])
    assert len(runs) == 2
    first = runs[next(iter(runs))]
    assert set(first['out']) == {'stock', 'guard'} and first['out']['guard'][0][0] == 350

def test_other_frames_are_an_error():
    with pytest.raises(ValueError):
        compare.merge([line('stock'), line('guard', x=301)])

def test_groups_and_who_is_better():
    assert [compare.group(c) for c in ('smallwalk:hard:16', 'small:hard:16', 'covered:95', 'outdoor fern f35')] == ['Small', 'Small', 'Hidden or covered', 'Rendered']
    runs = compare.merge([line('rebuild'), line('guard', off=80)])
    marked = [(k[0], compare.bench.marks(r)) for k, r in runs.items()]
    assert list(compare.differences(list(runs), marked, 'rebuild', 'guard')) == ['bird:clear:25']
    assert not compare.differences(list(runs), marked, 'guard', 'rebuild')

def test_rates_noise_and_moving_subjects_are_kept_apart():
    assert compare.group('runner:hard:50@60') == 'Moving, 60 frames/s'
    assert compare.group('bird:clear:35:0.5') == 'Birds, picture noise 0.5'
    assert compare.group('outdoor fern f35 30/s 120deg/s hand') == 'Rendered'
    assert compare.group('outdoor fern f35 60/s 120deg/s hand') == 'Rendered, 60 frames/s'
    assert [compare.moves(c) for c in ('runner:hard:50@60', 'walkhidden:hard:800', 'hidden:hard:800', 'lookalike:hard:60', 'outdoor fern')] == [True, True, False, False, False]
    marked = [(k[0], compare.bench.marks(r)) for k, r in compare.merge([line('rebuild', case=c) for c in ('crossing:hard:15', 'walkhidden:hard:800')]).items()]
    text = compare.tables(marked, ['rebuild'])
    assert '| **all, fixed** | 1 |' in text and '| **all, moving** | 1 |' in text
    assert '| Synthetic, moving | 1 |' in text and '| Synthetic, fixed | 1 |' in text
