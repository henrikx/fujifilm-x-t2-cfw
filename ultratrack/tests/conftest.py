import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'tests'))
import pytest
from shared import fast_simulator, pytest_runtest_call

@pytest.fixture(autouse=True)
def the_usual_lens():
    """ultratrack/sim/rebuild/nearer.py sets its own lens when a test first imports it: put back for the tests behind that one."""
    import point_choice, readings
    kept = [(m, n, getattr(m, n)) for m, n in ((point_choice, 'DEPTH'), (point_choice, 'UNIT'), (point_choice, 'LENS'), (readings, 'PER_UNIT'), (readings, 'SHIFTS'))]
    yield
    for m, n, v in kept:
        setattr(m, n, v)
