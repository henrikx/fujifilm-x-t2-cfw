#!/usr/bin/env python3
"""Runs the X-T2's boot ROM from its reset vector until it jumps into ffboot.bin, into flash, or switches the camera off (boot-rom.md).

The ROM is firmware/xt2-bootrom/rom-64k.bin (not here); only its first 32 KiB are used. All devices here are OUR MODEL, written from what the ROM reads
and waits for, not from a camera. Marked MODEL where an answer is made up. Not modelled: time, caches, DRAM that needs its settings, card errors."""
import hashlib, os, struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as A

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ROM = os.path.join(ROOT, 'firmware', 'xt2-bootrom', 'rom-64k.bin')
ROM_SHA = '632445259ac679bf36281ea3f707b127759e0802bd507ba2b8d5b926492fd59f'
CARD = os.path.join(ROOT, 'work', os.environ.get('CARD_FILES', 'card'))         # or card-long, all-locked ...
HIGH, DRAM, DRAM_LEN, SRAM, FLASH = 0xfff00000, 0x40000000, 0x1000000, 0xfff0d000, 0xf0000000
STRAP, SUPPLY, REMAP, SENDER = 0xfff0a000, 0xfff10004, 0xff000000, 0xffff1f00
SD, NOR = 0xfff92000, 0xfff14000
DIAL, FN1 = 8, 16                       # bits of STRAP, low while pressed; which is which: MODEL, the ROM needs both low
FILL = 0xa5                             # what memory holds before anything is loaded
SIGNATURE = struct.pack('<4I', 0xffffffff, 0, 0x55555555, 0xaaaaaaaa)      # flash 0: what the ROM looks for before it starts from flash

def load(path):
    with open(path, 'rb') as f:
        return f.read()

def rom():
    data = load(ROM)[:0x8000]
    if hashlib.sha256(data).hexdigest() != ROM_SHA:
        raise SystemExit('another ROM')
    return data

def fat32(files, mbr=True, spc=8, broken=(), boot=None):
    """A card as {sector: 512 bytes}. files: {'FFBOOT  BIN': bytes}. broken: files whose cluster chain ends after half. boot: other first sector of the file system."""
    base, reserved, fat_len, clusters = 2048 if mbr else 0, 32, 1024, 100000
    out = {}
    if mbr:
        entry = struct.pack('<8B2I', 0, 0, 0, 0, 0x0c, 0, 0, 0, base, 0x100000)
        out[0] = bytes(446) + entry + bytes(48) + b'\x55\xaa'
    data = base + reserved + 2 * fat_len
    s = bytearray(512)
    struct.pack_into('<HBHB', s, 11, 512, spc, reserved, 2)
    struct.pack_into('<2I', s, 32, reserved + 2 * fat_len + clusters * spc, fat_len)
    struct.pack_into('<I', s, 44, 2)
    s[0x52:0x5a], s[510:] = b'FAT32   ', b'\x55\xaa'
    out[base] = bytes(s) if boot is None else boot
    fat, root, free = [0x0ffffff8, 0x0fffffff, 0x0fffffff], bytearray(b'CARD       \x08' + bytes(20)), 3
    for name, content in files.items():
        n = -(-len(content) // (512 * spc))
        root += struct.pack('<11sB8xH4xHI', name.encode(), 0x20, free >> 16 if n else 0, free & 0xffff if n else 0, len(content))
        for i in range(0, len(content), 512):
            out[data + (free - 2) * spc + i // 512] = content[i:i + 512].ljust(512, b'\0')
        chain = [free + i + 1 for i in range(n)]
        if n:
            chain[-1] = 0x0fffffff
        if name in broken:
            chain[n // 2] = 0x0fffffff
        fat += chain
        free += n
    raw = struct.pack('<%dI' % len(fat), *fat)
    for i in range(0, len(raw), 512):
        out[base + reserved + i // 512] = raw[i:i + 512].ljust(512, b'\0')
    out[data] = bytes(root).ljust(512, b'\0')
    return out

class Camera:
    """card: sectors or None for an empty slot; keys: what is held; flash: the start of the flash chip; core: 0 or 1."""
    def __init__(self, card=None, keys=0, flash=SIGNATURE, core=0, sdhc=True, memory=None):
        self.card, self.keys, self.flash, self.core, self.sdhc = card, keys, flash, core, sdhc
        self.regs, self.writes, self.strap_reads, self.commands, self.end = {}, [], 0, [], None
        self.waits, self.status, self.fifo, self.cycles = 0, 0, b'', 0
        u = self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
        self.rom = rom()
        u.mem_map(0, 0x8000); u.mem_write(0, self.rom)                              # the ROM answers at 0 and at 0xfff00000
        u.mem_map(HIGH, 0x8000); u.mem_write(HIGH, self.rom)
        u.mem_map(DRAM, DRAM_LEN); u.mem_write(DRAM, bytes([FILL]) * DRAM_LEN if memory is None else memory)
        u.mem_map(SRAM, 0x1000); u.mem_write(SRAM, bytes([FILL]) * 0x1000)
        u.mem_map(FLASH, 0x1000); self.window(0)
        for page, pages in ((0xfff0a000, 3), (0xfff0e000, 1), (0xfff10000, 1), (NOR, 1), (SD, 1), (0xfff94000, 1), (0xffff1000, 2), (REMAP, 1), (0xff242000, 7)):
            u.mmio_map(page, pages * 0x1000, self.read, page, self.write, page)
        u.hook_add(UC_HOOK_MEM_WRITE, lambda *a: self.writes.append((a[3], a[5])), begin=FLASH, end=FLASH + 0xfff)
        for at in (0x1e6c, HIGH + 0x1e6c):
            u.hook_add(UC_HOOK_CODE, self.counter, begin=at, end=at)
        u.hook_add(UC_HOOK_CODE, self.who, begin=0x54, end=0x54)

    def who(self, u, *_):                                                           # MODEL: the core number, else always 0 here
        u.reg_write(A.UC_ARM_REG_R0, 0x80000000 | self.core)
    def counter(self, u, *_):                                                       # MODEL: the cycle counter, ahead by a lot at each look
        self.cycles += 0x400000
        u.reg_write(A.UC_ARM_REG_R0, self.cycles)
        u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))
    def window(self, opcode):
        """The flash chip as seen at 0xf0000000. For opcode 0x5a its own table (SFDP): MODEL, numbers made up."""
        table = b'SFDP' + bytes(8) + struct.pack('<I', 0x30) + bytes(0x20) + struct.pack('<3I', 1 << 18, 0, 0xeb44)
        self.uc.mem_write(FLASH, (table if opcode == 0x5a else self.flash[:0x1000]).ljust(0x1000, b'\xff'))
    def stop(self, why):
        self.end = why
        self.uc.emu_stop()

    def read(self, u, off, size, page):
        a = page + off
        if a == STRAP:
            self.strap_reads += 1
            return 0x18 & ~self.keys
        if a == 0xfff1002c: return 0xc0000000                                       # clocks ready
        if a == 0xfff0e14c: return 8                                                # memory ready
        if page == SD:
            if off == 0: return 0                                                   # reset done
            if off == 0x210: return self.answer
            if off == 0x220:
                (word,), self.fifo = struct.unpack('<I', self.fifo[:4]), self.fifo[4:]
                return word
            if off == 0x224:
                self.waits += 1
                if self.card is None and self.waits > 1000: self.stop('waits for a card')
                return 0xf00000 | (0x10000 if self.card is not None else 0)         # data lines high, card in the slot, not busy
            if off == 0x22c: return self.regs.get(a, 0) & ~0x7000000 | 2            # clock stable, resets done
            if off == 0x230: return self.status
        return self.regs.get(a, 0)

    def write(self, u, off, size, value, page):
        a = page + off
        self.writes.append((a, value))
        self.regs[a] = value
        if a == SUPPLY and value == 0: self.stop('off')
        if a == NOR: self.window(value)
        if a == SD + 0x230: self.status &= ~value
        if a == SD + 0x20c: self.command(value >> 24 & 63, value & 0xffff)

    def command(self, n, mode):
        """MODEL of the card: always good, at once. n: number of the SD command."""
        arg = self.regs.get(SD + 0x208, 0)
        self.commands.append((n, arg))
        self.answer = {8: arg & 0xfff, 41: 0x80ff8000 | self.sdhc << 30, 3: 0x12340000}.get(n, 0x900)
        self.status |= 3
        if n == 17:
            sector = self.card.get(arg if self.sdhc else arg // 512, bytes(512))
            if mode & 1: self.uc.mem_write(self.regs[SD + 0x200], sector)
            else: self.fifo, self.status = sector, self.status | 0x20

    def run(self):
        """'card', 'flash', 'off', 'waits for a card'; for core 1 'held'."""
        u = self.uc
        if self.core:
            u.emu_start(0, HIGH + 0x28c)                                            # its wfi
            self.end = 'held'
            return self.end
        u.emu_start(0, HIGH + 0x20c)                                                # behind the write that puts memory at address 0, and MMU off
        if self.end: return self.end
        assert self.regs[REMAP] == 1                                                # we swap six instructions late: the ROM's page table is at 0x4000, and
                                                                                    # a processor still has the entry it needs, Unicorn does not
        u.mem_unmap(0, 0x8000)
        u.mem_map(0, DRAM_LEN); u.mem_write(0, bytes(u.mem_read(DRAM, DRAM_LEN)))    # a copy: nothing is run behind the jump
        end = 0 if u.reg_read(A.UC_ARM_REG_R2) == 0 else FLASH + 0x10
        u.emu_start(HIGH + 0x20c, end)
        assert u.reg_read(A.UC_ARM_REG_PC) == end
        self.end = 'flash' if end else 'card'
        return self.end

    def state(self):
        cpsr = self.uc.reg_read(A.UC_ARM_REG_CPSR)
        sctlr = self.uc.reg_read(A.UC_ARM_REG_CP_REG, (15, 0, 0, 1, 0, 0, 0))
        return {'mode': cpsr & 31, 'irq off': cpsr >> 7 & 1, 'fiq off': cpsr >> 6 & 1, 'mmu': sctlr & 1, 'data cache': sctlr >> 2 & 1,
                'instruction cache': sctlr >> 12 & 1, 'sp': self.uc.reg_read(A.UC_ARM_REG_SP)}
    def memory(self, n):
        return bytes(self.uc.mem_read(0 if self.end == 'card' else DRAM, n))

    def wake(self, memory):
        """Core 1, woken: from the wfi until it is at address 0 with this memory there."""
        u = self.uc
        u.mem_unmap(0, 0x8000)
        u.mem_map(0, DRAM_LEN); u.mem_write(0, memory)
        u.emu_start(HIGH + 0x290, 0)
        assert u.reg_read(A.UC_ARM_REG_PC) == 0
        u.ctl_remove_cache(0, 0x1000)                                               # Unicorn keeps the stop at 0 otherwise

def files():
    return {'FFSYS   BIN': load(os.path.join(CARD, 'ffsys.bin')), 'FFBOOT  BIN': load(os.path.join(CARD, 'ffboot.bin'))}

if __name__ == '__main__':
    f = files()
    sys_, boot = f['FFSYS   BIN'], f['FFBOOT  BIN']
    both, good = DIAL | FN1, fat32(f)
    exfat = bytes(3) + b'EXFAT   ' + bytes(499) + b'\x55\xaa'
    for name, card, keys, kw in (
            ('both keys', good, both, {}), ('both keys, card without partition table', fat32(f, mbr=False), both, {}), ('both keys, small old card (SDSC)', good, both, {'sdhc': False}),
            ('no keys', good, 0, {}), ('only the dial', good, DIAL, {}), ('only Fn1', good, FN1, {}), ('both keys, no card', None, both, {}),
            ('no ffsys.bin', fat32({'FFBOOT  BIN': boot}), both, {}), ('no ffboot.bin', fat32({'FFSYS   BIN': sys_}), both, {}), ('empty card', fat32({}), both, {}),
            ('exFAT', fat32(f, boot=exfat), both, {}), ('ffboot.bin cut to half', fat32({**f, 'FFBOOT  BIN': boot[:len(boot) // 2]}), both, {}),
            ('ffboot.bin empty', fat32({**f, 'FFBOOT  BIN': b''}), both, {}), ('ffboot.bin: chain broken', fat32(f, broken=['FFBOOT  BIN']), both, {}),
            ('ffsys.bin cut to half', fat32({**f, 'FFSYS   BIN': sys_[:1024]}), both, {}), ('ffboot.bin 8 MB', fat32({**f, 'FFBOOT  BIN': boot.ljust(8 << 20, b'x')}), both, {}),
            ('flash empty, both keys', good, both, {'flash': b''}), ('flash empty, no keys', good, 0, {'flash': b''})):
        c = Camera(card, keys, **kw)
        end = c.run()
        same = 0
        if end == 'card':
            m = c.memory(8 << 20)
            same = next((i for i in range(0, len(boot), 512) if m[i:i + 512] != boot[i:i + 512]), len(boot))
        print(f"{name:42} {end:17} strap read {c.strap_reads}x, {sum(n == 17 for n, _ in c.commands):6} sectors, same as ffboot.bin: {same}, "
              f"flash controller written {sum(NOR <= a < NOR + 0x1000 for a, _ in c.writes)}x, core 1 called {sum(a == SENDER for a, _ in c.writes)}x")
        if name in ('both keys', 'no keys'): print('   ', c.state())
