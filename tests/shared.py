"""What the tests of all folders have in common; each folder's conftest.py takes it from here."""
import os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'ultratrack', 'sim')]
import pytest
import rights

@pytest.fixture(autouse=True, scope='module')
def fast_simulator(request):
    """The fast versions of the simulator's slow functions (ultratrack/sim/fast.py), the same results; test_fast.py compares them with the slow ones itself."""
    import fast
    rights.enable(request.module.__name__)
    if request.module.__name__ != 'test_fast':
        sys.path.insert(1, os.path.join(ROOT, 'ultratrack', 'sim', 'rebuild'))
        fast.enable()
    yield
    fast.disable()

@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """The photographs are not in the repository: a test that needs one says so."""
    try:
        return (yield)
    except FileNotFoundError as e:
        if os.path.join('work', 'scenes') in str(e.filename):
            pytest.skip('needs the photographs: ultratrack/scene/fetch_photos.py')
        raise
