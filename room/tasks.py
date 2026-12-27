#!/usr/bin/env python3
"""The firmware's tasks in a memory image of room/survey.py: number, name, priority (0 first), cores it may use, stack, runs so far.
work/venv/bin/python room/tasks.py RAM"""
import sys
import numpy as np

def tasks(words):
    """ThreadX for two cores; +0x98: cores a task may not use, seen from the two idle tasks (0 and 1), of which each must have its own core."""
    out = {}
    for i in np.flatnonzero(words == 0x54485244):       # "THRD"
        t = words[i:i + 0x54]
        if len(t) == 0x54 and 0 < t[0x33] < 0x200 and t[11] < 32:
            name = t[0x34:0x37].tobytes().split(b'\0')[0].decode('latin1').strip()
            out[int(t[0x33])] = dict(name=name, priority=int(t[0x11 - 6]), cores=[c for c in (0, 1) if not t[0x26] >> c & 1], stack=int(t[5]), runs=int(t[1]))
    return out

if __name__ == '__main__':
    for n, t in sorted(tasks(np.fromfile(sys.argv[1], '<u4')).items(), key=lambda x: (x[1]['cores'], x[1]['priority'], x[0])):
        print(f"{n:#x} {t['name']!r} priority {t['priority']} cores {t['cores']} stack {t['stack']} runs {t['runs']}")
