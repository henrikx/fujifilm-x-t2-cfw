import compare, scenarios

def test_scenarios_are_seeded():
    a, b, c = (scenarios.build('constant', seed=s) for s in (1, 1, 2))
    assert a.frames == b.frames
    assert a.frames != c.frames

def test_every_scenario_builds():
    for name in scenarios.NAMES:
        s = scenarios.build(name)
        times = [f.time for f in s.frames]
        assert times == sorted(times) and len(times) > 20

def fake(obstacle_frames=(2, 6), n=10):
    a, b = obstacle_frames
    fr = [scenarios.Frame(1000 + i * 100, 2000, 2000, 2800 if a <= i < b else 2000, 0,
                          2800 if a <= i < b else None) for i in range(n)]
    return scenarios.Scenario('fake', fr, start=a, end=b)

def test_metrics():
    out = [2000, 2000, 2000, 2000, 2800, 2800, 2800, 2000, 2000, 2000]
    m = compare.metrics(fake(), out, warmup=0)
    assert m['mean'] == 240 and m['p95'] == 800
    assert m['resisted_ms'] == 200          # frames 2, 3 stayed on the subject
    assert m['on_obstacle_ms'] == 200       # frames 4, 5
    assert m['reacquire_ms'] == 100         # obstacle gone at frame 6, back on the subject at frame 7

def test_never_reacquired():
    m = compare.metrics(fake(), [2000, 2000] + [2800] * 8, warmup=0)
    assert m['reacquire_ms'] is None

def test_higher_sensitivity_keeps_the_obstacle_out_longer():
    # averaged over seeds: with some noise sequences the real code accepts a nearer obstacle at once
    held = [compare.evaluate(sensitivity=x, obstacle_s=1.0)['obstacle']['resisted_ms'] for x in (0, 2, 4)]
    assert held[0] < held[1] < held[2]

def test_override_changes_the_result():
    s = scenarios.build('obstacle', seed=2)
    stock = compare.run(s)
    assert compare.run(s) == stock
    assert compare.run(s, {0x50c1: 0}) != stock     # hold 707 ms -> 1 ms
