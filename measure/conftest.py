import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tests'), HERE, os.path.join(HERE, '..', 'ultratrack', 'tests')]
from shared import fast_simulator, pytest_runtest_call
