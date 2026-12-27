#!/usr/bin/env python3
"""Which single bits of flash block 0, cleared, lead a power-on to a place that is empty today (docs/sd-start.md)? search.py [pairs PART OF_PARTS]
Every 1-bit of every word that block 0 runs or loads from itself in a stock start is cleared, one at a time; the model of start.py goes on from the ROM's jump into block 0, with
all 64 MB of flash in its window, until block 0 is left. Only core 0: core 1's way through block 0 (0x20, 0x34, 0x4c, 0x38) is never taken with the ROM that we know (test_core_1). pairs: first a bit with which the start stays as stock in everything, then a second one."""
import collections, ctypes, os, random, struct, sys
import capstone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import start
from start import A, FLASH, HIGH, DRAM_LEN, SRAM
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UcError
WHOLE, END, LIMIT, SETTINGS = 0x4000000, 0xba0, 60000 if len(sys.argv) == 1 else 20000, 0x210          # LIMIT: instructions; stock needs 14,000
NAMES = [f'R{k}' for k in range(13)] + ['SP', 'LR']
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)

def text(word, at):
    i = next(md.disasm(struct.pack('<I', word), FLASH + at), None)
    return f'{i.mnemonic} {i.op_str}' if i else '?'

class Search(start.Camera):
    def __init__(self):
        self.all = start.make.flash().ljust(WHOLE, b'\xff')
        super().__init__(None, flash=self.all[:0x20000])
        u = self.uc
        u.emu_start(0, HIGH + 0x20c)
        u.mem_unmap(0, 0x8000); u.mem_map_ptr(0, DRAM_LEN, 7, ctypes.addressof(self.memory_))
        u.emu_start(HIGH + 0x20c, FLASH + 0x10)
        size = next(e - b + 1 for b, e, _ in u.mem_regions() if b == FLASH)
        u.mem_unmap(FLASH, size); u.mem_map(FLASH, WHOLE, 5); u.mem_write(FLASH, self.all)
        self.at_jump, self.sram, self.regs_at_jump, self.trace, self.out = u.context_save(), bytes(u.mem_read(SRAM, 0x1000)), dict(self.regs), None, None
        u.hook_add(UC_HOOK_CODE, self.step)
        u.hook_add(UC_HOOK_MEM_WRITE, self.stored, begin=0, end=0xefffffff)
    def step(self, u, at, size, _):
        if FLASH + 0x10 <= at < FLASH + END:
            if self.trace is not None: self.trace.add(at - FLASH)
        else: self.out = at; u.emu_stop()
    def stored(self, u, access, at, size, value, _):
        if at >= 0x10000 or size != 4: self.strange.add(at)
    def go(self, changes=(), fill=0xa5, others=None):
        """(how it ended, where, lr, r0; what the loader would see)"""
        u = self.uc
        ctypes.memset(self.memory_, fill, 0x20000 if not getattr(self, 'strange', None) else DRAM_LEN)
        u.context_restore(self.at_jump); u.mem_write(SRAM, self.sram if fill == 0xa5 else bytes([fill]) * 0x1000)
        self.regs = dict(self.regs_at_jump); self.writes, self.strange, self.out, self.cycles = [], set(), None, 0
        self.data_reads = collections.Counter()
        if others:
            for n in NAMES[:13]: u.reg_write(getattr(A, 'UC_ARM_REG_' + n), others.getrandbits(32))
        for at, word in changes: u.mem_write(FLASH + at, struct.pack('<I', word))
        u.ctl_flush_tb()
        try:
            u.emu_start(FLASH + 0x10, 0xfffffff0, count=LIMIT); how = 'leaves' if self.out is not None else 'hangs'
        except UcError as e: how = 'fault ' + str(e).split('(')[-1].rstrip(')')
        for at, _ in changes: u.mem_write(FLASH + at, self.all[at:at + 4])
        pc = self.out if self.out is not None else u.reg_read(A.UC_ARM_REG_PC)
        regs = tuple(u.reg_read(getattr(A, 'UC_ARM_REG_' + n)) for n in NAMES)
        return how, pc, u.reg_read(A.UC_ARM_REG_CPSR), regs, self.at_zero(0x10000) == self.all[0x20000:0x30000], tuple(self.writes), frozenset(self.strange)

def place(s, r):
    """Where it went, and whether that is flash that is empty today."""
    how, pc, cpsr, regs, copied, writes, strange = r
    if how != 'leaves': return how
    if FLASH <= pc < FLASH + WHOLE:
        at = pc - FLASH
        return ('EMPTY' if at + 16 <= 0x3310000 and s.all[at:at + 16] == b'\xff' * 16 else 'flash in use') + f' {at:#x}' + (' thumb' if cpsr & 32 else '')
    if pc < 0x10000 and copied: return f'loader {pc:#x}' + (' (source EMPTY)' if s.all[0x20000 + pc:][:4] == b'\xff' * 4 else '')
    return f'elsewhere {pc:#x}'

def look(s, stock, changes):
    """(kind, details) of a start with these changes, seen with two contents of all memory and registers."""
    r = s.go(changes)
    if r == stock: return 'as stock', ''
    p = place(s, r)
    if not p.startswith('EMPTY') and 'source EMPTY' not in p:
        what = [w for w, bad in {'loader not copied': not r[4], 'devices set otherwise': r[5] != stock[5], 'memory written elsewhere': bool(r[6]), 'registers': r[3] != stock[3]}.items() if bad]
        return p.split(' 0x')[0], f'{p}; {", ".join(what)}'
    again = [s.go(changes, fill, random.Random(fill)) for fill in (0x5a, 0x11)]
    sure = all(place(s, a) == p for a in again)
    return ('EMPTY, sure' if sure else 'EMPTY, by chance'), f'{p}; loader {"copied" if r[4] else "NOT copied"}, devices {"as stock" if r[5] == stock[5] else "OTHERWISE"}, ' \
        f'registers that differ: {[f"{n} {a:#x}" for n, a, b in zip(NAMES, r[3], stock[3]) if a != b][:6]}, memory elsewhere: {len(r[6])}'

if __name__ == '__main__':
    s = Search(); s.trace = set(); stock = s.go(); run, s.trace = s.trace, None
    assert stock[:2] == ('leaves', 0) and stock[4] and s.go() == stock
    words = sorted(run | {a for a in s.data_reads if a < END})
    code = [a for a in words if a in run or a < SETTINGS]
    word = lambda at: struct.unpack_from('<I', s.all, at)[0]
    bits = lambda some: [(at, word(at) & ~(1 << b)) for at in some for b in range(32) if word(at) >> b & 1]
    if len(sys.argv) == 1:
        print(f'{len(run)} words run, {len(words) - len(code)} settings and {len(code) - len(run)} other literals loaded; {len(bits(code))} + {len(bits(set(words) - set(code)))} bits')
        kinds = collections.Counter()
        for at, new in bits(words):
            kind, more = look(s, stock, [(at, new)]); kinds[kind] += 1
            if at < SETTINGS or kind != 'fault' and 'loader 0x0' not in more: print(f'{at:#05x} {word(at):08x} -> {new:08x}  {text(new, at) if at in run else "literal":34} {kind}: {more}')
        print(dict(kinds))
    else:
        part, parts = map(int, sys.argv[2:]); tried = 0; kinds = collections.Counter()
        firsts = [b for b in bits(range(0x10, SETTINGS, 4)) if look(s, stock, [b])[0] == 'as stock']           # also words that are not run today
        print(len(firsts), 'bits change nothing at all')
        seconds = bits(range(0x10, SETTINGS, 4)); alone = [b for b in seconds if look(s, stock, [b])[0] == 'EMPTY, sure']
        for at, new in firsts[part::parts]:
            for to, then in seconds:
                both = then & new if to == at else then
                if both == new and to == at: continue
                kind, more = look(s, stock, [(at, new), (to, both)]); kinds[kind] += 1; tried += 1
                if kind.startswith('EMPTY') and (to, then) not in alone: print(f'{at:#05x} {word(at):08x} -> {new:08x}, then {to:#05x} {word(to):08x} -> {both:08x}  {kind}: {more}', flush=True)
        print(tried, 'pairs,', len(alone), 'second bits lead to empty flash by themselves; not listed again')
        print(dict(kinds))
