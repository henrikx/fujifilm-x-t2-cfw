#!/usr/bin/env python3
"""Places in memory for our code and data (docs/room.md): who may do what there, and who points into them.

  work/venv/bin/python room/places.py rights RAM          the page table of a memory image of room/survey.py, in stretches with the same rights
  work/venv/bin/python room/places.py refs START END      every pointer, word and jump into START..END in all unpacked parts of the firmware and the loader
"""
import os, sys
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CODE_PLACE, DATA_PLACE = (0x21100, 0x40000), (0x170000, 0x1e0000)
WATCH = [CODE_PLACE, DATA_PLACE]
TABLE = 0x5bacc                         # word: the first-level page table, used by both cores (0x58868)
LOADER_LEN, KERNEL_LEN = 0x10000, 0x1bb00

def runs(flags, step):
    """[start, end) of every stretch of True at least step/16 long."""
    edge = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(flags, np.int8), [0]])))
    return [(int(a), int(b)) for a, b in zip(edge[::2], edge[1::2]) if (b - a) * 16 >= step]

def rights(words):
    """[(start, end, 'rwx c', shift)], short descriptors, for all 4 GB. c: cached, else -; shift: physical minus virtual."""
    l1 = words[words[TABLE // 4] // 4:][:4096]
    def one(base, size, e, ap, apx, xn, kind):
        write = ap and not apx
        s = ('r' if ap else '-') + ('w' if write else '-') + ('-' if xn or not ap else 'x')
        return [base, base + size, s + (' cached' if kind else ' not cached'), 0]
    out = []
    def add(row):
        if out and out[-1][1] == row[0] and out[-1][2:] == row[2:]:
            out[-1][1] = row[1]
        else:
            out.append(row)
    for i, e in enumerate(map(int, l1)):
        va = i << 20
        if e & 3 == 2:
            row = one(va, 1 << 20, e, e >> 10 & 3, e >> 15 & 1, e >> 4 & 1, e >> 14 & 1 or e >> 3 & 1); row[3] = (e & 0xff000000) - (va & 0xff000000) if e >> 18 & 1 else (e & 0xfff00000) - va
            add(row)
        elif e & 3 == 1:
            for k, p in enumerate(map(int, words[(e & 0xfffffc00) // 4:][:256])):
                a = va + (k << 12)
                if p & 3 == 0:
                    add([a, a + 0x1000, 'nobody', 0])
                elif p & 2:
                    row = one(a, 0x1000, p, p >> 4 & 3, p >> 9 & 1, p & 1, p >> 8 & 1 or p >> 3 & 1); row[3] = (p & 0xfffff000) - a
                    add(row)
                else:
                    row = one(a, 0x1000, p, p >> 4 & 3, p >> 9 & 1, p >> 15 & 1, p >> 14 & 1 or p >> 3 & 1); row[3] = (p & 0xffff0000) - (a & 0xffff0000)
                    add(row)
        else:
            add([va, va + (1 << 20), 'nobody', 0])
    return out

def parts():
    """{name: (address, bytes)}: everything of 4.41 that runs."""
    with open(os.path.join(ROOT, 'firmware', '4.41', 'FWUP0010.DAT'), 'rb') as f:
        flash = f.read()[0x25c:].translate(bytes(range(255, -1, -1)))
    out = {'loader': (0, flash[0x20000:0x20000 + LOADER_LEN]), 'kernel': (0x40000, flash[0x60000:0x60000 + KERNEL_LEN])}
    for name, base, file in ('main', 0xb51000, 'seg_230000.bin'), ('rec', 0x13d4000, 'seg_440000.bin'), ('ui', 0x24b7000, 'seg_820000.bin'):
        with open(os.path.join(ROOT, 'work', file), 'rb') as f:
            out[name] = base, f.read()
    return out

def refs(start, end, d=None):
    """[(part, where, kind, target)]. pair: movw and movt of one register at most 24 instructions apart; literal: a word that an ldr reads; word: any other
    word with such a value, mostly sizes and picture data; mov: one instruction; jump: b or bl."""
    out = []
    for name, (base, raw) in (d or parts()).items():
        w = np.frombuffer(raw[:len(raw) & ~3], '<u4').astype(np.int64)
        at = base + np.arange(len(w)) * 4
        low, high = (w & 0x0ff00000) == 0x03000000, (w & 0x0ff00000) == 0x03400000
        imm, rd = (w >> 4 & 0xf000) | (w & 0xfff), w >> 12 & 15
        i = np.flatnonzero(low)                         # each movw with the next movt of its register, unless another movw comes first
        for k in range(1, 25):
            i = i[i + k < len(w)]
            same = rd[i] == rd[i + k]
            j = i[same & high[i + k]]
            v = imm[j + k] << 16 | imm[j]
            hit = (v >= start) & (v < end)
            out += [(name, int(at[x]), 'pair', int(y)) for x, y in zip(j[hit], v[hit])]
            i = i[~(same & (high[i + k] | low[i + k]))]
        turn, small = (w >> 8 & 15) * 2, w & 0xff       # mov or mvn with a number: eight bits, turned
        v = (small >> turn | small << 32 - turn) & 0xffffffff
        for op, v in (0x03a00000, v), (0x03e00000, v ^ 0xffffffff):
            i = np.flatnonzero(((w & 0x0fef0000) == op) & (v >= start) & (v < end) & (w >> 28 != 15))
            out += [(name, int(at[x]), 'mov', int(v[x])) for x in i]
        i = np.flatnonzero((w & 0x0e000000) == 0x0a000000)
        t = at[i] + 8 + (((w[i] & 0xffffff) ^ 0x800000) - 0x800000) * 4
        hit = (t >= start) & (t < end) & (w[i] >> 28 != 15)
        out += [(name, int(a), 'jump', int(x)) for a, x in zip(at[i[hit]], t[hit])]
        i = np.flatnonzero((w & 0x0f7f0000) == 0x051f0000)
        t = at[i] + 8 + np.where(w[i] >> 23 & 1, 1, -1) * (w[i] & 0xfff)
        read = set(t.tolist())
        i = np.flatnonzero((w >= start) & (w < end))
        out += [(name, int(at[j]), 'literal' if int(at[j]) in read else 'word', int(w[j])) for j in i]
    return sorted(set(out))

CODE = {'loader': LOADER_LEN, 'kernel': 0x5b000, 'main': 0xdf8000, 'rec': 0x190c000, 'ui': 0x2c67000}      # end of what the page table lets run

def use(d, name, where, target, steps=14):
    """What the code does first with the number of a pair at `where`: 'memory' (base of a load or store), 'call r0' to 'r3' (argument of a call), or the instruction."""
    import capstone, capstone.arm as arm
    base, raw = d[name]
    cs = use.cs = getattr(use, 'cs', None) or capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM); cs.detail = True
    reg = None
    for k in range(steps + 13):
        i = next(cs.disasm(raw[where - base + 4 * k:][:4], where + 4 * k), None)
        if i is None:
            return 'not code'
        if k == 0:
            reg = i.operands[0].reg
            continue
        if i.mnemonic[:4] in ('movw', 'movt'):
            if i.operands[0].reg == reg and i.mnemonic[:4] == 'movw' and i.operands[1].imm != target & 0xffff:
                return 'overwritten'
            continue
        if any(o.type == arm.ARM_OP_MEM and o.mem.base == reg for o in i.operands):
            return 'memory'
        if i.mnemonic in ('bl', 'blx') and i.reg_name(reg) in ('r0', 'r1', 'r2', 'r3'):
            return 'call ' + i.reg_name(reg)
        read, written = i.regs_access()
        if reg in read:
            return i.mnemonic + ' ' + i.op_str
        if reg in written:
            return 'overwritten'
    return 'not seen'

if __name__ == '__main__':
    if sys.argv[1] == 'rights':
        for a, b, what, shift in rights(np.fromfile(sys.argv[2], '<u4')):
            print(f'{a:#x}..{b:#x} {what}' + (f' -> {a + shift:#x}' if shift else ''))
    else:
        d = parts()
        for name, where, kind, target in refs(*(int(x, 0) for x in sys.argv[2:4]), d):
            if kind != 'word' and where < CODE[name]:
                print(f'{name} {where:#x} {kind} {target:#x}', use(d, name, where, target) if kind in ('pair', 'mov') else '')
            elif kind == 'word':
                print(f'{name} {where:#x} word {target:#x}')
