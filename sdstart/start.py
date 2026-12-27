#!/usr/bin/env python3
"""A power-on in the model of boot-rom/bootrom.py, further than there: the real ROM, the real block 0 of flash with or without our starter, the starter itself with a
card in the slot, until the jump to address 0, where the camera's loader or our file then is (docs/sd-start.md). Prints the table of all cases; test_sdstart.py checks them.
Real code runs; the devices are OUR MODEL: the card and its controller answer as the ROM's code expects it, with the faults asked for. Not modelled: real time, electronics."""
import capstone, collections, ctypes, os, random, struct, sys, zlib
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('card', 'boot-rom')]
import bootrom, make
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from bootrom import A, DRAM, DRAM_LEN, FLASH, HIGH, NOR, SD, SRAM, fat32

BUILD = os.path.join(ROOT, 'work', 'sdstart', 'build')
END, BLOCK = 0x40000, 0x10000           # the part of flash that is modelled; the smallest part that Fujifilm's update erases
STUB, REDIRECT = 0x30000, 0x38          # the starter, in the empty 64 KB behind the loader; the one word of block 0 that changes
STOCK, NEW, REMOVED = 0xe3a0e000, 0xe1a0e000, 0xea000000        # the word at REDIRECT, `mov lr, #0` before and `mov lr, r0` after; the word at STUB after `remove`
SWITCH, MUX, GATE, PINS = 0xfff0c294, 0xfff0a070, 0xfff0a008, 0xfff0c28c
STEP = 20000                            # clock cycles that pass between two looks at the counter

def symbols(name='stub'):
    return {n: int(v, 16) for v, _, n in map(str.split, bootrom.load(os.path.join(BUILD, name + '.sym')).decode().splitlines())}

def stub():
    return bootrom.load(os.path.join(BUILD, 'stub.bin'))

def installed(flash, removed=False):
    """These first blocks of flash with our starter in them."""
    out, code = bytearray(flash), stub()
    if any(b != 0xff for b in flash[STUB:STUB + BLOCK]) or flash[REDIRECT:REDIRECT + 4] != struct.pack('<I', STOCK):
        raise SystemExit('not the first blocks of 4.41')
    out[STUB:STUB + len(code)], out[REDIRECT:REDIRECT + 4] = code, struct.pack('<I', NEW)
    if removed: out[STUB:STUB + 4] = struct.pack('<I', REMOVED)
    return bytes(out)

def yes(boot):
    """FFAUTO.BIN for this ffboot.bin, in FujiMod's form."""
    return struct.pack('<4s3I', b'FMAS', 1, len(boot), zlib.crc32(boot))

def exfat(files, contiguous=True, spc=64, mbr=True):
    """As fat32 of bootrom.py, for exFAT. files: {'FFBOOT.BIN': bytes}."""
    base = 32768 if mbr else 0
    out, fat_at, heap, clusters, root = {}, 2048, 4096, 60000, 2
    if mbr: out[0] = bytes(446) + struct.pack('<8B2I', 0, 0, 0, 0, 7, 0, 0, 0, base, heap + clusters * spc) + bytes(48) + b'\x55\xaa'
    s = bytearray(512); s[:11] = b'\xeb\x76\x90EXFAT   '
    struct.pack_into('<2Q5I', s, 64, base, heap + clusters * spc, fat_at, 1024, heap, clusters, root)
    s[108], s[109], s[110], s[510:] = 9, spc.bit_length() - 1, 1, b'\x55\xaa'
    out[base] = bytes(s)
    fat, entries, free = {0: 0xfffffff8, 1: 0xffffffff, root: 0xffffffff}, bytearray(struct.pack('<BB22x', 0x83, 0) + bytes(8)), 3
    for name, data in files.items():
        n = -(-len(data) // (512 * spc)); step = 1 if contiguous else 2        # else every other cluster
        chain = [free + i * step for i in range(n)]; free += n * step
        entries += struct.pack('<BBHH26x', 0x85, 2, 0, 0x20) + struct.pack('<BBxBHHQ4xIQ', 0xc0, 3 if contiguous else 1, len(name), 0, 0, len(data), chain[0], len(data))
        entries += b'\xc1\0' + name.encode('utf-16le').ljust(30, b'\0')
        if not contiguous: fat.update(zip(chain, chain[1:] + [0xffffffff]))
        for i in range(0, len(data), 512):
            c, k = divmod(i // 512, spc)
            out[base + heap + (chain[c] - 2) * spc + k] = data[i:i + 512].ljust(512, b'\0')
    for i in range(0, len(entries), 512): out[base + heap + i // 512] = bytes(entries[i:i + 512]).ljust(512, b'\0')
    table = bytearray((max(fat) + 1) * 4)
    for k, v in fat.items(): struct.pack_into('<I', table, 4 * k, v)
    for i in range(0, len(table), 512): out[base + fat_at + i // 512] = bytes(table[i:i + 512]).ljust(512, b'\0')
    return out

def two(first, second, behind=1 << 22):
    """One card with the partitions of two: the second one's sectors move `behind` further, here 2 GB."""
    table = bytearray(first[0]); entry = bytearray(second[0][446:462]); at = struct.unpack_from('<I', entry, 8)[0]
    struct.pack_into('<I', entry, 8, at + behind); table[462:478] = entry
    boot = bytearray(second[at])
    if boot[3:8] == b'EXFAT': struct.pack_into('<Q', boot, 64, at + behind)
    return first | {k + behind: v for k, v in second.items() if k} | {0: bytes(table), at + behind: bytes(boot)}

class Camera(bootrom.Camera):
    """flash: the first 256 KB. exact: every access to memory is checked for what ARM leaves open, into `odd`. switch: the slot's own switch, by itself as the card says. faults, of the card:
    {'dead': n} no answer from command n on; {'bad': {sectors}} read error; {'silent': {sectors}} answer but never the data; 'stuck' controller reset never ends;
    'no clock'; {'slow': ms} each sector takes this long; 'unstable' never sure whether a card is there; {'clock stops': n} the cycle counter stands still from our n-th look at it on; {'flip': (sector, byte)} one wrong bit, not noticed by the card."""
    def __init__(self, card=None, keys=0, flash=None, switch=None, faults=None, exact=False, **kw):
        self.starting = False
        super().__init__(card, keys, flash=flash, **kw)
        self.faults, self.sectors, self.since_stub, self.steps, self.looks = faults or {}, [], None, 0, 0
        self.switch = (card is not None) if switch is None else switch
        u = self.uc
        u.mmio_map(0xfff1a000, 0x1000, self.read, 0xfff1a000, self.write, 0xfff1a000)            # block 0's timer
        u.mem_unmap(FLASH, 0x1000); u.mem_map(FLASH, END, 5)                                    # read and run only: a write here stops the run with an error
        u.mem_write(FLASH, flash.ljust(END, b'\xff'))
        self.memory_ = ctypes.create_string_buffer(bytes([bootrom.FILL]) * DRAM_LEN, DRAM_LEN)  # one memory, seen at 0 and at DRAM
        u.mem_unmap(DRAM, DRAM_LEN); u.mem_map_ptr(DRAM, DRAM_LEN, 7, ctypes.addressof(self.memory_))
        s = symbols()
        self.each = u.hook_add(bootrom.UC_HOOK_CODE, self.look, begin=FLASH + STUB, end=FLASH + STUB + 0x1fff); self.at, self.ours_read = 0, set()
        self.ticks, self.data_reads = s['ticks'] & ~1, collections.Counter()
        u.hook_add(UC_HOOK_MEM_READ, self.data_read, begin=FLASH, end=FLASH + END - 1)
        self.once = 0; u.hook_add(bootrom.UC_HOOK_CODE, self.at_redirect, begin=FLASH + REDIRECT, end=FLASH + REDIRECT)
        self.odd, self.many = [], {}
        if exact:
            u.hook_add(bootrom.UC_HOOK_CODE, self.several, begin=FLASH, end=FLASH + END - 1); u.hook_add(bootrom.UC_HOOK_CODE, self.several, begin=0xfff0d000, end=0xfff0dfff)
            u.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, self.aligned)
    def at_redirect(self, *_): self.once += 1
    def aligned(self, u, access, at, size, *_):
        if at % size: self.odd.append(('not aligned', hex(u.reg_read(A.UC_ARM_REG_PC)), hex(at)))
    def several(self, u, at, size, _):
        """With the MMU off all memory is Strongly-ordered. There one instruction for several words must not cross a 4 KB boundary, else it is UNPREDICTABLE (ARM DDI 0406C, "Memory access restrictions")."""
        if at not in self.many:
            md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB if u.reg_read(A.UC_ARM_REG_CPSR) & 32 else capstone.CS_MODE_ARM); md.detail = True
            i = next(md.disasm(bytes(u.mem_read(at, size)), at), None); name = i.mnemonic if i else ''; regs = [o.reg for o in i.operands] if i and name[:3] in ('ldm', 'stm', 'pus', 'pop') else []
            if name[:3] in ('pus', 'pop'): self.many[at] = 'SP', len(regs), -4 * len(regs) if name[:3] == 'pus' else 0
            elif regs: self.many[at] = i.reg_name(regs[0]).upper(), len(regs) - 1, {'db': -4 * len(regs) + 4, 'da': -4 * len(regs) + 8, 'ib': 4}.get(name[3:5], 0)
            elif name[:4] in ('ldrd', 'strd'):
                m = i.operands[2].mem; assert not m.index and len(i.operands) == 3, i.op_str
                self.many[at] = i.reg_name(m.base).upper(), 2, m.disp
            else: self.many[at] = None
            assert not name.startswith(('ldrex', 'strex', 'v', 'swp')), name                     # none in stock's way nor in ours; the rules for them are others
        if self.many[at]:
            base, n, off = self.many[at]
            start = u.reg_read(getattr(A, 'UC_ARM_REG_' + {'SB': 'R9', 'SL': 'R10', 'FP': 'R11', 'IP': 'R12'}.get(base, base))) + off
            if start % 4: self.odd.append(('not aligned', hex(at), hex(start)))
            if start >> 12 != start + 4 * n - 1 >> 12: self.odd.append(('crosses 4 KB', hex(at), hex(start)))
    def data_read(self, u, access, at, size, *_):
        for word in range(at - FLASH & ~3, at - FLASH + size, 4): self.data_reads[word] += 1
        if self.since_stub is not None: self.ours_read.add((self.at, at - FLASH, size))             # which instruction of the starter, where, how much
    def window(self, opcode):
        if self.starting: super().window(opcode)
    def look(self, u, at, *_):
        self.steps += 1; self.at = at
        if self.since_stub is None:                                                             # `run` goes on from here
            self.since_stub, self.regs_before = len(self.writes), dict(self.regs); u.emu_stop(); return
        if at == self.ticks:
            self.looks += 1; self.cycles += STEP
            if self.looks == self.faults.get('clock stops'): u.emu_stop(); return
            u.reg_write(A.UC_ARM_REG_R0, self.cycles & 0xffffffff)
            u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))
    def read(self, u, off, size, page):
        a = page + off
        if a == SWITCH: return 0 if self.switch else 0x10
        if page == SD and self.since_stub is not None:
            if off == 0 and 'stuck' in self.faults: return 1
            if off == 0x224: return 0xf00000 | (0x30000 if self.card is not None else 0x20000) & ~(0x20000 if 'unstable' in self.faults else 0)
            if off == 0x22c and 'no clock' in self.faults: return 1
        return super().read(u, off, size, page)
    def command(self, n, mode):
        if self.since_stub is None: return super().command(n, mode)
        if len(self.commands) >= self.faults.get('dead', 1 << 30): self.commands.append((n, 0)); return
        super().command(n, mode)
        if n == 8 and 'old' in self.faults: self.status = 0x18000                               # does not know the command: the time is up
        if n != 17: return
        self.cycles += self.faults.get('slow', 0) * 476190
        assert not mode & 1, 'DMA'
        at = self.commands[-1][1] // (1 if self.sdhc else 512); self.sectors.append(at)
        if at in self.faults.get('silent', ()): self.fifo, self.status = b'', 1
        if at in self.faults.get('bad', ()): self.fifo, self.status = b'', 0x208001
        if at == self.faults.get('flip', (None,))[0]:
            k = self.faults['flip'][1]; self.fifo = self.fifo[:k] + bytes([self.fifo[k] ^ 4]) + self.fifo[k + 1:]
    def run(self):
        """'loader' at address 0 from flash, 'card' our file there; or as in bootrom.py."""
        u = self.uc
        u.emu_start(0, HIGH + 0x20c)
        if self.end: return self.end
        u.mem_unmap(0, 0x8000); u.mem_map_ptr(0, DRAM_LEN, 7, ctypes.addressof(self.memory_))
        by_card = u.reg_read(A.UC_ARM_REG_R2) == 0
        u.emu_start(HIGH + 0x20c, 0 if by_card else FLASH + 0x10)
        if not by_card:
            u.emu_start(FLASH + 0x10, 0, count=3000000)
            if self.since_stub is not None:
                assert u.reg_read(A.UC_ARM_REG_PC) == FLASH + STUB and self.at_zero(0x10000) == self.loader     # the camera's loader is in its place already
                u.emu_start(FLASH + STUB, 0)
                if self.looks == self.faults.get('clock stops'): self.go_on_without_clock()
        assert u.reg_read(A.UC_ARM_REG_PC) == 0
        self.end = 'by the buttons' if by_card else 'loader' if self.at_zero(0x10000) == self.loader else 'card'
        return self.end
    def go_on_without_clock(self):
        """From a look at the counter to address 0, millions of steps, so without our hook on each: `ticks` goes to three words at the end of what is modelled, which give the same number always."""
        u, spare = self.uc, FLASH + END - 12
        u.hook_del(self.each); u.mem_write(spare, struct.pack('<3I', 0xe59f0000, 0xe12fff1e, self.cycles & 0xffffffff))
        u.mem_write(self.ticks, struct.pack('<I', 0xea << 24 | (spare - self.ticks - 8) // 4)); u.ctl_remove_cache(self.ticks, self.ticks + 4)
        u.emu_start(self.ticks, 0)
    def first_look(self, program, card=None, faults=None, switch=True, rom=None, control=0):
        """After a start of this card program by the buttons: from address 0 to the loader's first instruction, with this card in the slot and these bytes where the ROM is.
        What `first_look` of program.c saw, by name. control: bits added to what the processor says about MMU and caches."""
        u, s, code = self.uc, symbols(program), stub()
        assert self.end == 'by the buttons' and self.at_zero(0x20000).count(code[:64]) <= 1
        at = self.at_zero(0x31000).find(code); assert at % 4 == 0 and self.at_zero(at + 0x1000).count(code) == 1         # the starter as it goes to flash, byte for byte
        self.card, self.switch, self.faults, self.since_stub, self.commands, self.cycles, self.sectors = card, switch, faults or {}, len(self.writes), [], 0, []
        for base in (HIGH,) if rom is not None else (): u.mem_write(base, rom)
        self.ticks = at + (symbols()['ticks'] & ~1) - FLASH - STUB; u.hook_add(bootrom.UC_HOOK_CODE, self.look, begin=self.ticks, end=self.ticks)
        if control: u.hook_add(bootrom.UC_HOOK_CODE, lambda *_: u.reg_write(A.UC_ARM_REG_R0, u.reg_read(A.UC_ARM_REG_R0) | control), begin=s['control_read'], end=s['control_read'])
        u.ctl_remove_cache(0, 0x1000)
        u.emu_start(0, 0x180, count=60000000)
        assert u.reg_read(A.UC_ARM_REG_PC) == 0x180
        return dict(zip(('ran', 'control', 'sum', 'again', 'accepted', 'took', 'maker'), struct.unpack_from('<7I', self.at_zero(0x31000), s['seen'])))
    @property
    def loader(self): return bytes(self.uc.mem_read(FLASH + 0x20000, 0x10000))
    def at_zero(self, n): return ctypes.string_at(self.memory_, n)
    def everything(self):
        """What the loader could see: the processor's registers, the devices' registers, and which writes to them came since block 0 left its own way."""
        u = self.uc
        core = [u.reg_read(getattr(A, 'UC_ARM_REG_' + n)) for n in [f'R{k}' for k in range(13)] + ['SP', 'LR', 'CPSR']] + [self.state()]
        return core, {a: v for a, v in self.regs.items() if v or a in (PINS, MUX, GATE)}

def differences(a, b):
    """{address: (in b, in a)} of two results of everything(). The card's controller is left out: it has been reset. In PINS only the lower half is the state."""
    low = lambda k, v: v & 0xffff if k == PINS else v
    return {hex(k): (hex(b[1].get(k, 0)), hex(a[1].get(k, 0))) for k in sorted(a[1].keys() | b[1].keys())
            if low(k, a[1].get(k, 0)) != low(k, b[1].get(k, 0)) and not SD <= k < SD + 0x1000}

def flash_441():
    return make.flash()[:END]

def ours(name=os.environ.get('BUILD', 'all-long')):
    return bootrom.load(os.path.join(ROOT, 'work', name, 'ffboot.bin'))

def on_card(boot, **more):
    return {'FFSYS   BIN': make.flash()[0x210:0xa10], 'FFBOOT  BIN': boot, 'FFAUTO  BIN': yes(boot)} | more

def long_names(files):
    return {n[:8].strip() + '.' + n[8:]: v for n, v in files.items()}

def cases():
    """(what, card, options of Camera, how it must end)"""
    boot = ours(); good = on_card(boot); card = fat32(good); photos = fat32({'DSCF0001JPG': bytes(9999)})
    data = 2048 + 32 + 2 * 1024                                                                 # first sector of the files' area in fat32()
    first_boot = data + 3 * 8 - 2 * 8 + 8                                                       # behind ffsys.bin
    but = lambda **k: fat32(good | {n + ' ' * (8 - len(n)) + 'BIN': v for n, v in k.items()})
    without = lambda n: fat32({k: v for k, v in good.items() if k != n})
    y = yes(boot)
    return [
        ('good card, FAT32', card, {}, 'card'), ('good card, no partition table', fat32(good, mbr=False), {}, 'card'), ('good card, old small one', card, {'sdhc': False}, 'card'),
        ('old card that does not know command 8', card, {'sdhc': False, 'faults': {'old': 1}}, 'card'),
        ('good card, exFAT', exfat(long_names(good)), {}, 'card'), ('good card, exFAT in pieces', exfat(long_names(good), contiguous=False), {}, 'card'),
        ('good card, exFAT, small letters', exfat({k.lower(): v for k, v in long_names(good).items()}), {}, 'card'),
        ('large card: start files on FAT32, photos on exFAT behind', two(card, exfat({'DSCF0001.JPG': bytes(9999)})), {}, 'card'),
        ('large card: photos on exFAT, start files on FAT32 behind', two(exfat({'DSCF0001.JPG': bytes(9999)}), card), {}, 'loader'),
        ('large card: FAT32 without start files, exFAT with them behind', two(photos, exfat(long_names(good))), {}, 'loader'),
        ('no card', None, {}, 'loader'), ('no card, switch says there is one', None, {'switch': True}, 'loader'), ('card, switch says none', card, {'switch': False}, 'loader'),
        ('rear dial held', card, {'keys': bootrom.DIAL}, 'loader'), ('Fn1 held', card, {'keys': bootrom.FN1}, 'loader'),
        ('card with photos, FAT32', photos, {}, 'loader'), ('card with photos, exFAT', exfat({'DSCF0001.JPG': bytes(9999)}), {}, 'loader'),
        ('never formatted, zeros', {}, {}, 'loader'), ('sector 0 all ones', {0: b'\xff' * 512}, {}, 'loader'), ('rubbish as partition table', {0: bytes(range(256)) + bytes(range(254)) + b'\x55\xaa'}, {}, 'loader'),
        ('no FFAUTO.BIN', without('FFAUTO  BIN'), {}, 'loader'), ('no ffboot.bin', without('FFBOOT  BIN'), {}, 'loader'),
        ('FFAUTO.BIN empty', but(FFAUTO=b''), {}, 'loader'), ('FFAUTO.BIN too long', but(FFAUTO=y + bytes(4)), {}, 'loader'), ('FFAUTO.BIN cut', but(FFAUTO=y[:12]), {}, 'loader'),
        ('other mark', but(FFAUTO=b'FMAX' + y[4:]), {}, 'loader'), ('other version', but(FFAUTO=y[:4] + b'\2' + y[5:]), {}, 'loader'),
        ('wrong length', but(FFAUTO=y[:8] + struct.pack('<I', len(boot) - 4) + y[12:]), {}, 'loader'), ('wrong sum', but(FFAUTO=y[:12] + bytes([y[12] ^ 1]) + y[13:]), {}, 'loader'),
        ('another ffboot.bin', but(FFBOOT=boot[:-1] + b'\0'), {}, 'loader'), ('ffboot.bin cut', but(FFBOOT=boot[:100000]), {}, 'loader'),
        ('ffboot.bin much too long', but(FFBOOT=bytes(1 << 21), FFAUTO=yes(bytes(1 << 21))), {}, 'loader'), ('ffboot.bin much too short', but(FFBOOT=bytes(512), FFAUTO=yes(bytes(512))), {}, 'loader'),
        ('ffboot.bin: chain broken', fat32(good, broken=['FFBOOT  BIN']), {}, 'loader'),
        ('one bit wrong in ffboot.bin', card, {'faults': {'flip': (first_boot + 200, 77)}}, 'loader'),
        ('read error in sector 0', card, {'faults': {'bad': {0}}}, 'loader'), ('read error in the folder', card, {'faults': {'bad': {data}}}, 'loader'),
        ('read error in ffboot.bin', card, {'faults': {'bad': {first_boot + 300}}}, 'loader'), ('no data for a sector of ffboot.bin', card, {'faults': {'silent': {first_boot + 300}}}, 'loader'),
        ('card never answers', card, {'faults': {'dead': 0}}, 'loader'), *((f'card stops at command {n}', card, {'faults': {'dead': n}}, 'loader') for n in (1, 2, 3, 5, 6, 7, 8, 10, 11, 12, 15, 100)),
        ('very slow card', card, {'faults': {'slow': 100}}, 'loader'), ('slow card', card, {'faults': {'slow': 5}}, 'card'),
        ('controller reset never ends', card, {'faults': {'stuck': 1}}, 'loader'), ('controller has no clock', card, {'faults': {'no clock': 1}}, 'loader'), ('card contact unsure', card, {'faults': {'unstable': 1}}, 'loader')]

def half_written(tries=12, late=40):
    """[(what, flash)]: the supply gone behind or in the middle of every step of `install` and `remove`. Half written: any part of the bits that should become 0 did."""
    stock = flash_441(); new, code, r = installed(stock), stub(), random.Random(1)
    tear = lambda a, b: bytes(y if x == y else x & (y | r.getrandbits(8)) for x, y in zip(a, b))
    states, now = [], stock
    for n, (at, size) in enumerate([(at, 0x100) for at in range(STUB, STUB + len(code), 0x100)] + [(REDIRECT, 4)], 1):
        then = now[:at] + new[at:at + size] + now[at + size:]; what = 'the last bit' if at == REDIRECT else f'page {n}'
        states += [(f'install, within {what}', tear(now, then)) for _ in range(tries if size > 4 else late)] + [(f'install, behind {what}', then)]; now = then
    return states + [('remove', tear(new, installed(stock, True))) for _ in range(4)] + [('remove done', installed(stock, True))]

def interrupted(card, **more):
    """A power-on with this card from every one of them. [(what, how it ended, right)]: right is the camera's own start as from stock, or our file whole if all of the starter is there."""
    stock = flash_441(); plain = Camera(card, flash=stock); plain.run(); p, out = plain.everything(), []
    for what, flash in half_written(**more):
        c = Camera(card, flash=flash); end = c.run(); a = c.everything()
        own = end == 'loader' and a[0] == p[0] and not differences(a, p) and same_memory(c, plain)
        out.append((what, end, own or end == 'card' and card is not None and flash == installed(stock) and c.at_zero(len(ours())) == ours()))
    return out

def same_memory(a, b):
    """All of the memory as in the other start. Where our file was read to and refused, there are zeros behind the loader in place of what was there before."""
    x, y = a.at_zero(DRAM_LEN), b.at_zero(DRAM_LEN)
    return x[:0x10000] == y[:0x10000] and x[0x100000:] == y[0x100000:] and not any(a for a, b in zip(x[0x10000:0x100000], y[0x10000:0x100000]) if a != b)

def by_buttons(program):
    """The camera at address 0 with this program in memory, after the ROM's start from its card."""
    c = Camera(fat32({'FFSYS   BIN': make.flash()[0x210:0xa10], 'FFBOOT  BIN': bootrom.load(os.path.join(ROOT, 'work', 'sdstart', program[0], 'ffboot.bin'))}), bootrom.DIAL | bootrom.FN1, flash_441())
    c.run(); return c

def rubbish(n, seed=1):
    """n power-ons with a good card on which some bytes of its tables or files are changed: (seconds, how it ended). Our file whole, or the camera's own start; nothing else."""
    r, boot, new, out = random.Random(seed), ours(), installed(flash_441()), []
    good = fat32(on_card(boot)), exfat(long_names(on_card(boot))), exfat(long_names(on_card(boot)), contiguous=False)
    for _ in range(n):
        card = dict(r.choice(good)); known = sorted(card)
        for _ in range(r.choice((1, 1, 2, 5))):
            at = r.choice([k for k in known if any(card[k]) and k < known[-1]][:r.choice((2, 4, 6, 8, 400))]); s = bytearray(card[at])
            for _ in range(r.choice((1, 2, 8, 64))): s[r.choice([k for k in range(512) if s[k]] or [0]) if r.random() < .7 else r.randrange(512)] = r.choice((0, 1, 0x7f, 0x80, 0xff, r.randrange(256)))
            card[at] = bytes(s)
        c = Camera(card, flash=new); end = c.run()
        if end == 'card' and c.at_zero(len(boot)) != boot: end = 'something else'
        out.append((c.cycles / 476190e3, end))
    return out

if __name__ == '__main__':
    stock, bad = flash_441(), 0
    new = installed(stock)
    for what, card, options, want in cases():
        plain = Camera(card, flash=stock, **options); assert plain.run() == 'loader'
        c = Camera(card, flash=new, **options); end = c.run(); a, b = c.everything(), plain.everything()
        same, regs = a[0] == b[0], differences(a, b)
        good = end == want and (end == 'card' and c.at_zero(len(ours())) == ours() or end == 'loader' and same and not regs and same_memory(c, plain))
        bad += not good
        print('good' if good else 'BAD ', f'{what:42} {end:7} {c.cycles / 476190:7.0f} ms, {len(c.sectors):4} sectors, processor {"same" if same else "differs"}, devices that differ: {list(regs) or "none"}')
        assert not [w for w in c.writes[c.since_stub or 0:] if NOR <= w[0] < NOR + 0x1000]
    boot = fat32(on_card(ours()))                                                               # the two ways to our file, and Fujifilm's own start
    a, b, n = Camera(boot, flash=new), Camera(boot, bootrom.DIAL | bootrom.FN1, new), Camera(None, flash=stock); a.run(); b.run(); n.run(); x, y, z = (c.everything() for c in (a, b, n))
    print('our file by the starter against by the buttons:', a.at_zero(len(ours())) == b.at_zero(len(ours())), x[0][13:], y[0][13:], differences(x, y))
    print('our file by the starter against the camera\'s own start:', differences(x, z))
    cut = interrupted(None) + interrupted(boot); wrong = [x for x in cut if not x[2]]; bad += len(wrong)
    print(f'interrupted: {len(cut)} starts, wrong:', wrong)
    odd = rubbish(400); ends = collections.Counter(e for _, e in odd); print('changed cards:', dict(ends), f'longest {max(t for t, _ in odd):.2f} s'); bad += len(set(ends) - {'card', 'loader'})
    print('bad:', bad); sys.exit(bool(bad))
