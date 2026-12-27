#!/usr/bin/env python3
"""armdis.py IMAGE BASE START LENGTH : linear ARM disassembly, addresses = BASE + file offset."""
import sys, capstone
p, base, start, n = sys.argv[1], *[int(x, 0) for x in sys.argv[2:5]]
d = open(p, 'rb').read()[start:start + n]
cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM); cs.skipdata = True
for i in cs.disasm(d, base + start):
    print(f'{i.address:08x} {i.bytes.hex():8} {i.mnemonic:8} {i.op_str}')
