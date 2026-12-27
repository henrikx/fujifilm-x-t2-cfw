import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', *p) for p in (('sim', 'rebuild'), ('sim',), ('scene',))]

def test_drawing_a_scene_leaves_the_bench_as_it_was():
    import bench, ultra
    before = bench.trace
    ultra.pictures('small:hard:24', 3300)
    assert bench.trace is before
