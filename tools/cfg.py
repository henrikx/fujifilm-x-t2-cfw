#!/usr/bin/env python3
"""cfg.py ID[:N] .. : factory tuning bytes from the update (per-camera store may differ)."""
import sys, os, hashlib
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work', 'full_inv.bin')
D = open(W, 'rb').read()[0xc0000 + 0x25c:][:0x40000]
if __name__ == '__main__':
    print('sha256', hashlib.sha256(D).hexdigest()[:16])
    for a in sys.argv[1:]:
        i, _, n = a.partition(':'); i = int(i, 16); print(f'{i:#06x}:', *D[i:i + int(n or 1)])
