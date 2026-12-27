#!/usr/bin/env python3
"""fn.py ADDR.. : print decompiled functions without local declarations and blank lines. -c: callers and callees only."""
import sys, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cq import F, containing
brief = '-c' in sys.argv
for a in [x for x in sys.argv[1:] if x != '-c']:
    a = containing(int(a, 16)); t = F[a]
    if brief:
        n = f'FUN_{a:08x}'
        print(hex(a), len(t), 'callers', [hex(k) for k, v in F.items() if n in v and k != a][:12],
              'callees', sorted(set(re.findall(r'FUN_([0-9a-f]{8})', t)) - {f'{a:08x}'})[:40])
    else:
        t = re.sub(r'\n\s*(undefined\d?|int|uint|byte|short|ushort|char|bool|longlong|ulonglong|undefined8|code|float|double) \**\w+( \[\d+\])*;', '', t)
        print(f'//@ {a:#x}'); print(re.sub(r'\n\s*\n', '\n', t))
