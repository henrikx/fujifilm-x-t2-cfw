#!/usr/bin/env python3
"""The still picture before the emulated camera's lens: squares in many colours, white above and below, red at the left, blue at the right.
work/venv/bin/python emulator/chart.py writes it to work/emu-py/frames/chart.bmp, for the scripts that read it there."""
import os, struct
import numpy as np

def picture():
    a = np.kron(np.random.default_rng(1).integers(40, 220, (30, 45, 3)), np.ones((16, 16, 1), int)).astype(np.uint8)
    a[:8] = a[-8:] = 255; a[:, :8] = 255, 0, 0; a[:, -8:] = 0, 0, 255
    rows = a[::-1, :, ::-1].tobytes()
    return b'BM' + struct.pack('<IHHI', 54 + len(rows), 0, 0, 54) + struct.pack('<IiiHHIIiiII', 40, 720, 480, 1, 24, 0, len(rows), 2835, 2835, 0, 0) + rows

if __name__ == '__main__':
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work', 'emu-py', 'frames', 'chart.bmp'); os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f: f.write(picture())
