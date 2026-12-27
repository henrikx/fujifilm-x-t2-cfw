"""The starter in flash block 0 and its cards (sdstart/, docs/sd-start.md). Skipped without the built files. The programs themselves run in the emulated camera: try_sdstart.py."""
import os, random, struct, sys, unittest, zlib
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'sdstart'))
try:
    import start, cards, backup, rescue
    READY = all(os.path.exists(os.path.join(cards.OUT, f, 'ffboot.bin')) for f in [*cards.PROGRAMS.values(), '2-rescue', '6-daily'])
except (ImportError, OSError):
    READY = False

@unittest.skipUnless(READY, 'needs sdstart/build.sh, the boot ROM and unicorn')
class PowerOn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = start.flash_441(); cls.new = start.installed(cls.stock)

    def test_every_card_and_every_doubt(self):
        """Our file from a right card; else the camera's loader, with processor and devices as without the starter."""
        for what, card, options, want in start.cases():
            with self.subTest(what):
                plain, c = start.Camera(card, flash=self.stock, **options), start.Camera(card, flash=self.new, **options)
                self.assertEqual(plain.run(), 'loader'); self.assertEqual(c.run(), want)
                self.assertLess(c.cycles / 476190, 4200)
                if want == 'loader':
                    a, b = c.everything(), plain.everything()
                    self.assertEqual(a[0], b[0]); self.assertEqual(start.differences(a, b), {}); self.assertTrue(start.same_memory(c, plain))
                else: self.assertEqual(c.at_zero(len(start.ours())), start.ours())

    def test_interrupted_never_dark(self):
        for card in None, start.fat32(start.on_card(start.ours())):
            self.assertEqual([w for w, _, right in start.interrupted(card, tries=2, late=12) if not right], [])

    def test_nobody_reads_what_we_change_as_data(self):
        good = start.fat32(start.on_card(start.ours()))
        for card, keys in (None, 0), (good, 0), (None, start.bootrom.DIAL | start.bootrom.FN1), (good, start.bootrom.DIAL | start.bootrom.FN1), (good, start.bootrom.FN1):
            c = start.Camera(card, keys, flash=self.stock); c.run()
            for at in start.REDIRECT, *range(cards.USED, 0x20000, 4), *range(start.STUB, start.END, 4): self.assertEqual(c.data_reads[at], 0, hex(at))

    def test_no_access_that_arm_leaves_open(self):
        """With the MMU off no instruction may load or store several words over a 4 KB boundary, and nothing unaligned: not without a card, not with a good one, not after one refused."""
        good = start.on_card(start.ours()); bad = start.fat32(good | {'FFAUTO  BIN': good['FFAUTO  BIN'][:12] + bytes(4)})
        for card, flash, end in (None, self.stock, 'loader'), (None, self.new, 'loader'), (start.fat32(good), self.new, 'card'), (bad, self.new, 'loader'), (None, start.installed(self.stock, True), 'loader'):
            c = start.Camera(card, flash=flash, exact=True); self.assertEqual((c.run(), c.odd), (end, []))
        old = bytearray(self.stock); old[0x1c0] = 0x40                      # the way given up: the loop from 0x210
        c = start.Camera(None, flash=bytes(old), exact=True)
        c.run(); self.assertEqual([what for what, *_ in c.odd], ['crosses 4 KB'] * 16)

    def test_starter_finds_everything_as_the_loader_would(self):
        """At the starter's first instruction: the loader in its place, processor and devices as at the jump to address 0 in a stock start, but for lr, which leads here."""
        plain, c = start.Camera(None, flash=self.stock), start.Camera(None, flash=self.new); plain.run(); seen = []
        c.uc.hook_add(start.bootrom.UC_HOOK_CODE, lambda *_: seen or seen.append((c.everything(), c.at_zero(start.DRAM_LEN), list(c.writes))), begin=start.FLASH + start.STUB, end=start.FLASH + start.STUB)
        c.run(); (core, regs), memory, writes = seen[0]; want, wanted = plain.everything()
        self.assertEqual(core[14], 0xf0030000); core[14] = 0
        self.assertEqual(core, want); self.assertEqual(regs, wanted); self.assertEqual(memory, plain.at_zero(start.DRAM_LEN)); self.assertEqual(writes, plain.writes)

    def test_weak_bits_of_the_way_out(self):
        """After `remove` only four words of ours are run: nothing else of the starter may matter."""
        off = bytearray(start.installed(self.stock, True)); off[start.STUB + 16:start.END] = bytes(start.END - start.STUB - 16)
        plain, c = start.Camera(None, flash=self.stock), start.Camera(start.fat32(start.on_card(start.ours())), flash=bytes(off)); plain.run()
        self.assertEqual(c.run(), 'loader'); self.assertEqual(c.everything()[0], plain.everything()[0]); self.assertEqual(c.writes, plain.writes)

    def test_last_bit_read_either_way(self):
        """A weakly written bit may read differently each time. It is fetched once a start, and both answers start."""
        card = start.fat32(start.on_card(start.ours())); old = self.new[:start.REDIRECT] + struct.pack('<I', start.STOCK) + self.new[start.REDIRECT + 4:]
        for flash, want in (old, 'loader'), (self.new, 'card'), (old, 'loader'), (self.new, 'card'):
            c = start.Camera(card, flash=flash); self.assertEqual((c.run(), c.once), (want, 1))

    def test_changed_cards(self):
        for seconds, end in start.rubbish(80, seed=7):
            self.assertIn(end, ('card', 'loader')); self.assertLess(seconds, 4.2)

    def test_buttons_do_not_need_block_0(self):
        c = start.Camera(start.fat32(start.on_card(start.ours())), start.bootrom.DIAL | start.bootrom.FN1, bytes(start.END))
        self.assertEqual(c.run(), 'by the buttons')

    def test_only_what_was_loaded_is_cleared(self):
        good = start.on_card(start.ours()); c = start.Camera(start.fat32(good | {'FFAUTO  BIN': good['FFAUTO  BIN'][:12] + bytes(4)}), flash=self.new); self.assertEqual(c.run(), 'loader')
        n = len(start.ours()); self.assertFalse(any(c.at_zero(n)[0x10000:])); self.assertEqual(set(c.at_zero(0x100000)[n:]), {start.bootrom.FILL})

    def test_core_1(self):
        """The cleared bit is on a way through block 0 that core 1 has too, with r0 = 1. Our ROM never sends it there; with another ROM it would be wrong. So the ROM is checked."""
        c = start.bootrom.Camera(core=1); flash = []                        # what the ROM does: sleep, and when woken go to address 0, ARM, without a look at flash
        c.uc.hook_add(start.bootrom.UC_HOOK_CODE, lambda u, at, *_: flash.append(at), begin=start.FLASH, end=start.FLASH + 0xfff)
        c.uc.hook_add(start.UC_HOOK_MEM_READ, lambda u, a, at, *_: flash.append(at), begin=start.FLASH, end=start.FLASH + 0xfff)
        self.assertEqual(c.run(), 'held'); c.wake(self.stock[0x20000:0x30000].ljust(start.DRAM_LEN, b'\0'))
        self.assertEqual((c.uc.reg_read(start.A.UC_ARM_REG_PC), c.uc.reg_read(start.A.UC_ARM_REG_CPSR) & 32, flash), (0, 0, []))
        self.assertEqual(struct.unpack_from('<I', start.bootrom.rom(), 0x344)[0], 0)
        for flash, lr in (self.stock, 0), (self.new, 1):                    # block 0's own way for it, up to the `bx lr`: address 0 in stock, with the bit 1, which is Thumb
            c = start.Camera(None, flash=flash); u = c.uc
            u.hook_add(start.bootrom.UC_HOOK_CODE, lambda u, *_: u.reg_write(start.A.UC_ARM_REG_R0, 0x80000001), begin=start.FLASH + 0x44, end=start.FLASH + 0x44)
            seen = []; u.hook_add(start.bootrom.UC_HOOK_CODE, lambda u, at, *_: seen.append(at - start.FLASH), begin=start.FLASH, end=start.FLASH + 0xb9f)
            u.emu_start(start.FLASH + 0x10, start.FLASH + 0x4c); u.emu_start(start.FLASH + 0x50, start.FLASH + 0x3c)        # the wfi, woken
            self.assertEqual((seen[-2:], u.reg_read(start.A.UC_ARM_REG_LR)), ([0x50, 0x38], lr))

    def test_same_code_runs_anywhere(self):
        """`check` runs the starter from its own memory: no address of the place in flash may be in it."""
        self.assertEqual([hex(w) for w, in struct.iter_unpack('<I', start.stub()) if 0xf0030000 <= w < 0xf0031000], [])

@unittest.skipUnless(READY, 'needs sdstart/build.sh, the boot ROM and unicorn')
class StarterItself(unittest.TestCase):
    """What the table of cards does not have: numbers on the card that lead nowhere, answers that are not right, the other cores, where it writes."""
    @classmethod
    def setUpClass(cls):
        cls.stock = start.flash_441(); cls.new = start.installed(cls.stock); cls.good = start.on_card(start.ours())
        cls.fat, cls.exfat = start.fat32(cls.good), start.exfat(start.long_names(cls.good))
        cls.plain = start.Camera(None, flash=cls.stock); cls.plain.run()

    def ends(self, card, want, kind=start.Camera if READY else None, **more):
        c = kind(card, flash=self.new, **more); self.assertEqual(c.run(), want); self.assertLess(c.cycles / 476190, 4200)
        if want == 'loader':
            a, b = c.everything(), self.plain.everything()
            self.assertEqual(a[0], b[0]); self.assertEqual(start.differences(a, b), {}); self.assertTrue(start.same_memory(c, self.plain))
        else: self.assertEqual(c.at_zero(len(start.ours())), start.ours())
        return c

    @staticmethod
    def changed(card, sector, *fields):
        s = bytearray(card[sector])
        for form, at, value in fields: struct.pack_into('<' + form, s, at, value)
        return card | {sector: bytes(s)}

    def test_numbers_that_lead_nowhere(self):
        entry = 32 * (1 + list(self.good).index('FFBOOT  BIN')); root = 2048 + 32 + 2 * 1024
        for field in [('H', 11, 4096), ('B', 13, 0), ('B', 13, 3), ('H', 14, 0), ('B', 16, 0), ('B', 16, 3), ('B', 16, 255), ('H', 17, 512), ('H', 22, 9), ('I', 32, 0), ('I', 32, 0xffffffff), ('I', 32, 2080),
                      ('I', 36, 0), ('I', 36, 5), ('I', 36, 0x7fffffff), ('I', 36, 0xffffffff), ('H', 40, 0x82), ('H', 42, 1), ('I', 44, 0), ('I', 44, 1), ('I', 44, 100002), ('I', 44, 0xffffffff), ('H', 510, 0)]:
            with self.subTest(fat32=field): self.ends(self.changed(self.fat, 2048, field), 'loader')
        for field in [('I', 72, 0xffffffff), ('I', 76, 1), ('I', 80, 0), ('I', 80, 0xffffffff), ('I', 84, 0), ('I', 84, 0xffffffff), ('I', 88, 0), ('I', 88, 0xffffffff), ('I', 92, 0), ('I', 92, 0xffffffff),
                      ('I', 96, 0), ('I', 96, 60002), ('I', 96, 0xffffffff), ('B', 108, 12), ('B', 109, 17), ('B', 109, 255), ('B', 110, 2)]:
            with self.subTest(exfat=field): self.ends(self.changed(self.exfat, 32768, field), 'loader')
        for fields in [[('H', entry + 26, 1)], [('H', entry + 26, 0)], [('H', entry + 20, 0xfff)], [('B', entry + 11, 0x10)], [('B', entry + 11, 8)], [('I', entry + 28, 0xffffffff)]]:
            with self.subTest(entry=fields): self.ends(self.changed(self.fat, root, *fields), 'loader')
        for fields in [[('I', 454, 0)], [('I', 454, 0xffffffff)], [('B', 450, 0)]]:
            with self.subTest(partition=fields): self.ends(self.changed(self.fat, 0, *fields), 'loader')
        self.ends(self.changed(self.fat, 0, ('I', 454, 0x900000)), 'loader', sdhc=False)                    # more bytes than an old card can count

    def test_folder_without_end(self):
        root = 2048 + 32 + 2 * 1024
        full = self.changed(self.fat, 2048 + 32, ('I', 8, 2)) | {root + i: b'PHOTO   JPG\x20'.ljust(32, b'\0') * 16 for i in range(8)}
        self.assertLessEqual(len(self.ends(full, 'loader').sectors), 4096 + 1200)

    def test_more_that_is_right(self):
        root = 2048 + 32 + 2 * 1024; spoilt = {2080 + i: b'\x07' * 512 for i in range(1024)}
        second = self.changed(self.fat, 2048, ('H', 40, 0x81)) | {3104 + i: self.fat[2080 + i] for i in range(1024) if 2080 + i in self.fat} | spoilt
        self.ends(second, 'card')                                               # only the second table is in use
        behind = self.changed(self.fat, 2080, ('I', 8, 9000)); far = root + 9000 * 8 - 16
        behind |= {2080 + 9000 // 128: struct.pack('<I', 0x0fffffff).rjust(4 * (9000 % 128) + 4, b'\0').ljust(512, b'\0'), far: self.fat[root]} | {root + i: b'PHOTO   JPG\x20'.ljust(32, b'\0') * 16 for i in range(8)}
        self.ends(behind, 'card')                                               # the files in the folder's second cluster
        old = {'FFBOOT  BIN': self.good['FFBOOT  BIN'], 'FFAUTO  BIN': self.good['FFAUTO  BIN']}
        for size in 0x20000, 0x20004, 0x100000:                                 # the shortest, one with a rest in the last sector, the longest
            boot = (start.ours() * 5)[:size]; c = start.Camera(start.fat32(old | {'FFBOOT  BIN': boot, 'FFAUTO  BIN': start.yes(boot)}), flash=self.new)
            self.assertEqual((c.run(), c.at_zero(size) == boot, c.at_zero(size + 512)[size:]), ('card', True, bytes([start.bootrom.FILL]) * 512))
        for size in 0x1fffc, 0x20002, 0x100004:
            boot = (start.ours() * 5)[:size]; self.ends(start.fat32(old | {'FFBOOT  BIN': boot, 'FFAUTO  BIN': start.yes(boot)}), 'loader')

    def test_answers_that_are_not_right(self):
        class Wrong(start.Camera):
            def command(self, n, mode):
                super().command(n, mode)
                if self.since_stub is not None and n == self.which: self.answer = self.says
        for which, says in (8, 0x1ab), (8, 0), (17, 0x80000900), (17, 0x00200900), (41, 0):
            with self.subTest(which=which, says=says):
                kind = type('Wrong', (Wrong,), {'which': which, 'says': says})
                c = self.ends(self.fat, 'loader', kind)
                if which == 41: self.assertGreater(c.cycles / 476190, 1200)     # a card may take a second to start

    def test_counter_that_stands_still(self):
        """No wait would have an end: so none is begun."""
        class Still(start.Camera): cycles = property(lambda self: 7, lambda self, value: None)
        self.assertEqual(self.ends(self.fat, 'loader', Still).commands, [])

    def test_counter_that_stops_later(self):
        """Then every wait ends at once: at the first one, in the wait for the supply, at a card that is never ready, that doesn't answer; and nothing changes for a card that is right."""
        class Never(start.Camera):
            def command(self, n, mode):
                super().command(n, mode)
                if self.since_stub is not None and n == 41: self.answer = 0
        for looks, kind, faults, want in (4, start.Camera, {'stuck': 1}, 'loader'), (4, start.Camera, {}, 'card'), (3000, start.Camera, {}, 'card'), (6300, Never, {}, 'loader'), (6300, start.Camera, {'dead': 3}, 'loader'), \
                (6500, start.Camera, {}, 'card'):
            with self.subTest(looks=looks, faults=faults, want=want):
                c = self.ends(self.fat, want, kind, faults=faults | {'clock stops': looks}); self.assertEqual(c.looks, looks)

    def test_flash_is_read_by_whole_words(self):
        """All that the starter reads from flash as data: by `ldr` and nothing else, 4 bytes, aligned. Nothing narrower is known to work there."""
        listing = cards.read(cards.BUILD, 'stub.asm').decode(); names = {int(l.split(':')[0], 16): l.split('\t')[2] for l in listing.splitlines() if l.count('\t') >= 2}
        for line in listing.splitlines():
            if any('\t' + n in line for n in ('ldrb', 'ldrh', 'ldrs', 'ldrd', 'ldm', 'tb', 'vld')): self.assertNotIn('[pc', line)
        bad = start.fat32(self.good | {'FFAUTO  BIN': self.good['FFAUTO  BIN'][:12] + bytes(4)}); seen = set(); fast, where = 0xfff0d200, start.symbols()['fast']
        for card, more in (self.fat, {}), (self.exfat, {}), (bad, {}), (None, {}), (start.fat32({'DSCF0001JPG': bytes(9999)}), {}), (start.exfat({'DSCF0001.JPG': bytes(9999)}), {}), (self.fat, {'sdhc': False, 'faults': {'old': 1}}), (self.fat, {'faults': {'dead': 9}}):
            c = start.Camera(card, flash=self.new, **more)
            c.uc.hook_add(start.bootrom.UC_HOOK_CODE, lambda u, at, *_: setattr(c, 'at', at - fast + where), begin=fast, end=fast + 0xff); c.run(); seen |= c.ours_read
        self.assertTrue(any(at >= 0x30000 for _, at, _ in seen)); self.assertTrue(any(at < 0x30000 for _, at, _ in seen))            # our constants, and the loader a second time
        self.assertEqual({(hex(pc), names[pc], hex(at), size) for pc, at, size in seen if size != 4 or at % 4 or names[pc].split()[0] not in ('ldr', 'ldr.w')}, set())

    def test_other_cores_go_on_at_once(self):
        for core in 1, 2, 3:
            c, seen, at = start.Camera(self.fat, flash=self.new), [], start.FLASH + start.STUB
            c.uc.hook_add(start.bootrom.UC_HOOK_CODE, lambda u, *_: u.reg_write(start.A.UC_ARM_REG_LR, core), begin=at + 0x4c, end=at + 0x4c)
            c.uc.hook_add(start.bootrom.UC_HOOK_CODE, lambda u, pc, *_: seen.append(pc - at), begin=at, end=at + 0xffff)
            self.assertEqual(c.run(), 'loader'); self.assertEqual((c.everything(), c.writes), (self.plain.everything(), self.plain.writes))
            self.assertEqual(seen, [0, 0x48, 0x4c, 0x50, 0x58 + 4 * core, 8, 12])
            self.assertEqual(c.uc.mem_read(start.SRAM, 0x1000), self.plain.uc.mem_read(start.SRAM, 0x1000))

    def test_writes_only_where_it_may(self):
        """Memory for the file, 2 KB of inner memory, the card's controller, its clock, supply and pins."""
        bad = start.fat32(self.good | {'FFAUTO  BIN': self.good['FFAUTO  BIN'][:12] + bytes(4)})
        for card, devices in (self.fat, True), (self.exfat, True), (bad, True), (None, False):
            c, places = start.Camera(card, flash=self.new, exact=True), set()
            c.uc.hook_add(start.UC_HOOK_MEM_WRITE, lambda u, a, at, size, *_: c.since_stub is None or places.add((at, size)))
            c.run(); self.assertEqual(c.odd, [])
            for at, size in places:
                inner, device = start.SRAM <= at < start.SRAM + 0x800, start.SD <= at < start.SD + 0x300 or at in (start.MUX, start.GATE, start.PINS)
                self.assertTrue(size == 4 and (at < len(start.ours()) or inner or device), (hex(at), size))
            self.assertEqual(any(at >= start.SD for at, _ in places), devices)

    def test_no_instruction_that_only_one_processor_has(self):
        """The model is a Cortex-A7, other programs here are built for a Cortex-A9, which can't divide."""
        listing = cards.read(cards.BUILD, 'stub.asm').decode()
        for name in 'udiv', 'sdiv', 'ldrex', 'strex', 'vld', 'vst': self.assertNotIn('\t' + name, listing)

@unittest.skipUnless(READY, 'needs sdstart/build.sh, the boot ROM and unicorn')
class FirstLook(unittest.TestCase):
    """What `check` and `install` see before the loader runs, with the real ROM code around it."""
    def look(self, name='check', **more):
        return start.by_buttons([cards.PROGRAMS[name]]).first_look(name, **more)
    def known(self, seen): return seen['ran'] == cards.RAN and not seen['control'] & 5 and seen['sum'] == seen['again'] == cards.ROM_SUM

    def test_rom(self):
        rom = start.bootrom.rom(); self.assertEqual(zlib.crc32(rom), cards.ROM_SUM)
        for name in 'check', 'install':
            self.assertTrue(self.known(self.look(name)))
            for other in [bytes(0x8000), b'\xff' * 0x8000, rom[4:] + rom[:4], struct.pack('<I', 0x5a5a5a5a) * 0x2000] + [rom[:at] + bytes([rom[at] ^ 1]) + rom[at + 1:] for at in (0, 0x28c, 0x344, 0x7fff)]:
                seen = self.look(name, rom=other); self.assertEqual((seen['ran'], seen['sum'], seen['again']), (cards.RAN, zlib.crc32(other), zlib.crc32(other))); self.assertFalse(self.known(seen))
            for bit in 1, 4: self.assertFalse(self.known(self.look(name, control=bit)))       # an MMU or a data cache that is on: it may be something else than the ROM
        for name in 'check', 'install':                                     # in the file nothing is seen yet: a look that never ran is not green
            at = cards.symbols(name)['seen']; self.assertEqual(cards.read(cards.OUT, cards.PROGRAMS[name], 'ffboot.bin')[at:at + 28], bytes(28))

    def test_dry_run_says_what_the_starter_would_do(self):
        for what, card, options, want in start.cases():
            if what in ('rear dial held', 'Fn1 held'): continue
            with self.subTest(what):
                real = start.Camera(card, flash=start.installed(start.flash_441()), **options); real.run()
                c = start.by_buttons([cards.PROGRAMS['check']]); c.sdhc = options.get('sdhc', True); before = c.at_zero(0x31000); writes = len(c.writes)
                seen = c.first_look('check', card=card, faults=options.get('faults'), switch=options.get('switch', card is not None))
                self.assertEqual(seen['accepted'], want == 'card'); self.assertTrue(self.known(seen))
                self.assertLess(abs(seen['took'] - real.cycles) if card is not None and options.get('switch', True) else 0, 40 * start.STEP)
                self.assertFalse([w for w in c.writes[writes:] if start.NOR <= w[0] < start.NOR + 0x1000])            # nothing to the flash chip
                after = c.at_zero(0x31000); at = cards.symbols('check')['seen']; started = cards.card.symbols()['started']
                self.assertEqual([k for k in range(0, 0x31000, 4) if before[k:k + 4] != after[k:k + 4] and not at <= k < at + 28 and k != started], [])

    def test_check_accepts_its_own_card(self):
        files = {n: cards.read(cards.OUT, cards.PROGRAMS['check'], n) for n in ('ffboot.bin', 'ffsys.bin', 'FFAUTO.BIN')}
        for card in start.fat32({'FFBOOT  BIN': files['ffboot.bin'], 'FFSYS   BIN': files['ffsys.bin'], 'FFAUTO  BIN': files['FFAUTO.BIN']}), start.exfat({k.upper(): v for k, v in files.items()}):
            seen = self.look(card=card); self.assertEqual(seen['accepted'], 1); self.assertGreater(seen['took'], 125000000)

class Firmware:
    """A card program at its place, called as the ui's task calls it. The firmware's functions that it uses are OUR MODEL. flash: the first 256 KB.
    reading: called with (address, how often it was read, bytes), returns the bytes that come or None: nothing done. sending: called with (page before, page sent), returns the page after."""
    READ, SEND, TIME, FILE = 0xc5aea8, 0xc59ee4, 0xcefe34, 0x15640e0
    def __init__(self, name, flash, reading=None, sending=None):
        self.name, self.flash, self.reading, self.sending = name, bytearray(flash), reading or (lambda at, n, data: data), sending or (lambda old, new: bytes(a & b for a, b in zip(old, new)))
        self.ms, self.reads, self.sent, self.files, self.sym = 1000, {}, [], [], cards.symbols(name)
        u = self.uc = start.bootrom.Uc(start.bootrom.UC_ARCH_ARM, start.bootrom.UC_MODE_ARM); u.mem_map(0, 0x2000000)
        u.mem_write(self.sym['CODE'], cards.read(cards.BUILD, name + '.bin'))
        for at in self.READ, self.SEND, self.TIME, self.FILE, 0xc57580, 0xcef4ac, 0xcef4f8, 0xc739a0, 0xc5956c, 0xc5f2f0:
            u.mem_write(at, struct.pack('<I', 0xe12fff1e)); u.hook_add(start.bootrom.UC_HOOK_CODE, self.called, begin=at, end=at)
        self.word(0x1000220, 0x77666555); self.word(0x1000230, 0x100); self.word(0x1000234, 0x1000); self.battery(True); self.screen(3)
        if 'seen' in self.sym: u.mem_write(self.sym['seen'], struct.pack('<4I', cards.RAN, 0, cards.ROM_SUM, cards.ROM_SUM))
    def word(self, at, value=None):
        if value is None: return struct.unpack('<I', self.uc.mem_read(at, 4))[0]
        self.uc.mem_write(at, struct.pack('<I', value))
    def screen(self, mode): self.uc.mem_write(0x1218a70, bytes([mode]))
    def battery(self, good): self.uc.mem_write(0x1226188, b'\x80'); self.uc.mem_write(0x1218d74, bytes([good]))
    def called(self, u, at, *_):
        a, b, c, d = (u.reg_read(getattr(start.A, f'UC_ARM_REG_R{k}')) for k in range(4)); out = 0
        if at == self.READ:
            b -= start.FLASH; n = self.reads[b] = self.reads.get(b, 0) + 1
            data = self.reading(b, n, bytes(self.flash[b:b + c]).ljust(c, b'\xff'))
            for k, part in enumerate(data if isinstance(data, list) else [data or b'']): u.mem_write(a + 0x140 * k, part)       # a list: the parts from 0 and from 0x140, nothing between
        elif at == self.SEND:
            a -= start.FLASH; new = bytes(u.mem_read(b, 0x100)); assert self.word(0x1000234) == 0x100 and a % 0x100 == 0
            self.sent.append((a, new)); self.flash[a:a + 0x100] = self.sending(bytes(self.flash[a:a + 0x100]), new)
        elif at == self.TIME: out = self.ms - 10 * a
        elif at == self.FILE: self.files.append((bytes(u.mem_read(a, 12)), b, bytes(u.mem_read(c, d))))
        u.reg_write(start.A.UC_ARM_REG_R0, out)
    def turn(self, ms=0):
        self.ms += ms; self.uc.reg_write(start.A.UC_ARM_REG_SP, 0x1ff0000); self.uc.reg_write(start.A.UC_ARM_REG_LR, 0x1ff8000); self.uc.emu_start(self.sym['turn'], 0x1ff8000)
        return self
    def told(self): return dict(zip(('since', 'block', 'result', 'wrote', 'done', 'waiting', 'busy', 'missing'), struct.unpack('<8I', self.uc.mem_read(self.sym['told'], 32))))
    def work(self): self.turn(); self.turn(500); told = self.told(); return ('stock', 'installed', 'removed', 'half', 'unknown', 'unreadable', 'other rom')[told['block']], ('', 'good', 'refused', 'battery', 'failed')[told['result']]

@unittest.skipUnless(READY, 'needs sdstart/build.sh and unicorn')
class Programs(unittest.TestCase):
    """The work of the card programs, with readings and writings that go wrong. In the whole camera: try_sdstart.py."""
    @classmethod
    def setUpClass(cls):
        cls.stock = start.flash_441(); cls.new = start.installed(cls.stock); cls.before_bit = cls.new[:start.REDIRECT] + cls.stock[start.REDIRECT:start.REDIRECT + 4] + cls.new[start.REDIRECT + 4:]
        cls.pages = [*range(start.STUB, start.STUB + len(start.stub()), 0x100), 0]

    def test_when_it_begins(self):
        c = Firmware('check', self.stock)
        for ms, screen, begun in (0, 5, 0), (9000, 5, 0), (0, 3, 0), (490, 3, 0), (5, 5, 0), (5, 3, 0), (490, 3, 0), (10, 3, 1), (10, 3, 1):
            c.screen(screen); c.turn(ms); self.assertEqual((bool(c.reads), c.told()['done']), (bool(begun), begun))
        self.assertEqual(c.reads[0], 8)                                     # and only once
        c = Firmware('check', self.stock); c.word(0x1000220, 0); c.turn(); c.turn(900); self.assertEqual(c.reads, {}); c.word(0x1000220, 0x77666555); c.turn(); self.assertEqual(c.told()['done'], 1)

    def test_goes_on_while_it_waits_for_the_battery(self):
        for better in True, False:
            c = Firmware('install', self.stock); c.battery(False); self.assertEqual(c.work(), ('stock', '')); c.turn(5000); self.assertEqual((c.told()['done'], c.sent), (0, []))
            c.battery(better); c.turn(4990); c.turn(20); told = c.told()
            self.assertEqual((told['done'], told['result'], bytes(c.flash)), (1, 1, self.new) if better else (1, 3, self.stock))

    def test_read_more_than_once(self):
        c = Firmware('check', self.new); self.assertEqual(c.work()[0], 'installed')
        self.assertEqual(c.reads, {at: 8 if at == 0 or 0 <= at - start.STUB < len(start.stub()) else 2 for at in range(0, start.END, 0x1000) if not 0x20000 <= at < 0x30000})

    def test_reading_that_did_nothing(self):
        for name, flash in ('check', self.stock), ('check', self.new), ('install', self.before_bit), ('remove', self.new):
            c = Firmware(name, flash, lambda *_: None); self.assertEqual(c.work()[0], 'unreadable'); self.assertEqual(c.sent, [])
            for piece, times in (0, 8), (0x1000, 2), (start.STUB, 8):
                for which in [{n} for n in range(1, times + 1)] + [{1, 2}, set(range(1, times + 1, 2)), set(range(2, times + 1, 2)), set(range(1, times)), set(range(2, times + 1))]:
                    with self.subTest(name, piece=piece, which=which):
                        c = Firmware(name, flash, lambda at, n, data: None if at == piece and n in which else data); self.assertEqual(c.work()[0], 'unreadable'); self.assertEqual(c.sent, [])
                        c = Firmware(name, flash, lambda at, n, data: data[:-64] if at == piece and n in which else data); self.assertEqual(c.work()[0], 'unreadable'); self.assertEqual(c.sent, [])

    def test_reading_that_left_out_some_of_our_words(self):
        """A difference in them can be a weak bit, so here nothing else shows it."""
        for name, flash in ('check', self.stock), ('check', self.new), ('install', self.before_bit), ('remove', self.new):
            for which in [{n} for n in range(1, 9)] + [{1, 2}, set(range(1, 9))]:
                with self.subTest(name, which=which):
                    c = Firmware(name, flash, lambda at, n, data: [data[:0x100], data[0x140:]] if at == start.STUB and n in which else data); self.assertEqual((c.work()[0], c.sent), ('unreadable', []))

    def test_bits_that_read_differently(self):
        def weak(where, which): return lambda at, n, data: data if not at <= where < at + len(data) or n not in which else data[:where - at] + bytes([data[where - at] | 1 << bit]) + data[where - at + 1:]
        where = start.STUB + 0x48; bit = next(b for b in range(8) if not self.new[where] >> b & 1)
        for n in range(1, 9): self.assertEqual(Firmware('check', self.new, weak(where, {n})).work()[0], 'half')
        for where in 0x300, 0x5000, start.STUB + 0xffc:
            flash = bytearray(self.new); flash[where] &= 0xfe; bit = 0
            for n in range(1, 3): self.assertEqual(Firmware('check', flash, weak(where, {n})).work()[0], 'unreadable')

    def test_what_is_sent(self):
        c = Firmware('install', self.stock); self.assertEqual(c.work(), ('installed', 'good')); self.assertEqual([at for at, _ in c.sent], self.pages); self.assertEqual(bytes(c.flash), self.new)
        for at, page in c.sent:
            for k in range(0, 0x100, 4): self.assertIn(page[k:k + 4], (b'\xff' * 4, self.new[at + k:at + k + 4]))
        self.assertEqual([k for k in range(0, 0x100, 4) if c.sent[-1][1][k:k + 4] != b'\xff' * 4], [start.REDIRECT])
        half = bytearray(self.new); half[start.STUB + 0x120:start.STUB + 0x124] = b'\xff' * 4; c = Firmware('install', half); self.assertEqual(c.work(), ('installed', 'good'))
        (at, page), = c.sent; self.assertEqual((at, page), (start.STUB + 0x100, bytes(self.new[at + 0x20:at + 0x24]).rjust(0x24, b'\xff').ljust(0x100, b'\xff')))       # only what was missing
        self.assertEqual(Firmware('install', self.new).work(), ('installed', 'good')); c = Firmware('remove', self.new); self.assertEqual(c.work(), ('removed', 'good'))
        self.assertEqual(c.sent, [(start.STUB, struct.pack('<I', start.REMOVED).ljust(0x100, b'\xff'))])

    def test_page_that_does_not_come_out_right(self):
        c = Firmware('install', self.stock, sending=lambda old, new: old); self.assertEqual(c.work(), ('stock', 'failed')); self.assertEqual([at for at, _ in c.sent], [start.STUB] * 2)
        done = []
        def torn(old, new): done.append(1); return bytes(a & (b | 0x0f * (len(done) % 2)) for a, b in zip(old, new))                                            # the first time some bits stay
        c = Firmware('install', self.stock, sending=torn); self.assertEqual(c.work(), ('installed', 'good')); self.assertEqual(bytes(c.flash), self.new); self.assertLessEqual(max(map([at for at, _ in c.sent].count, self.pages)), 2)
        c = Firmware('install', self.stock, sending=lambda old, new: bytes(0x100)); self.assertEqual(c.work(), ('stock', 'failed')); self.assertEqual(len(c.sent), 1)          # more than asked for: not sent again

    def test_never_asks_for_a_bit_that_only_an_erase_brings_back(self):
        lost = lambda at, n, data: data if at != start.STUB or n <= 8 else data[:0x20] + bytes(4) + data[0x24:]                                                 # good when looked at, bad before the write
        c = Firmware('install', self.stock, lost); self.assertEqual(c.work(), ('stock', 'failed')); self.assertEqual(c.sent, [])

    def test_backup_of_what_was_not_read(self):
        c = Firmware('backup', self.new, lambda at, n, data: None if at == 0x18000 else data); c.work(); self.assertEqual(c.told()['result'], 1)
        files = {name: b''.join(d for n, _, d in c.files if n == name) for name in dict.fromkeys(n for n, *_ in c.files)}; a, b = files.values()
        self.assertEqual((len(a), len(b)), (backup.SIZE, backup.SIZE)); self.assertEqual((a[:0x18000], a[0x20000:]), (b[:0x18000], b[0x20000:])); self.assertEqual(a[:0x18000], self.new[:0x18000])
        self.assertFalse(any(x == y for x, y in zip(a[0x18000:0x20000], b[0x18000:0x20000])))

@unittest.skipUnless(READY, 'needs sdstart/build.sh')
class Cards(unittest.TestCase):
    def boot(self, name): return cards.read(cards.OUT, cards.PROGRAMS[name], 'ffboot.bin')

    def test_only_bits_are_cleared(self):
        self.assertEqual(bin(cards.NEW ^ cards.STOCK).count('1'), 1); self.assertEqual(cards.NEW & ~cards.STOCK, 0)
        self.assertEqual((cards.STUB, cards.REDIRECT, cards.STOCK, cards.NEW), (start.STUB, start.REDIRECT, start.STOCK, start.NEW))
        first, = struct.unpack_from('<I', cards.read(cards.BUILD, 'stub.bin'))
        self.assertEqual(bin(first ^ start.REMOVED).count('1'), 1)              # `remove` clears a single bit
        self.assertEqual(start.REMOVED & ~first, 0)

    def test_only_install_and_remove_can_write_flash(self):
        def words(name): return {w for w, in struct.iter_unpack('<I', cards.read(cards.BUILD, name + '.bin'))}
        def reaches(name, at):
            """at as a constant in the code: a word, or a movw with a movt."""
            half = lambda op, v: {op | v >> 12 << 16 | r << 12 | v & 0xfff for r in range(15)}
            w = words(name)
            return at in w or bool(w & half(0xe3000000, at & 0xffff)) and bool(w & half(0xe3400000, at >> 16))
        for name in cards.PROGRAMS:
            for at in 0xc59ee4, 0xc5f2f0: self.assertEqual(reaches(name, at), name in ('install', 'remove'), (name, hex(at)))
            for at in 0xc5a63c, 0xc5aedc, 0xc5b6d0, 0xc5b74c, 0xce3da4, 0xce3d40: self.assertFalse(reaches(name, at), (name, hex(at)))

    def test_every_program_shuts_all_other_writing(self):
        for name in cards.PROGRAMS:
            boot, sym = self.boot(name), cards.symbols(name)
            table = boot[sym['TABLE'] + 12:sym['TABLE_END']]
            changed = {at: new for at, _, new in struct.iter_unpack('<3I', table[:len(table) // 12 * 12])}
            for at, (_, to) in cards.LOCKED.items(): self.assertEqual(changed[at], cards.jump(at, sym[to]), (name, hex(at)))

    def test_nothing_that_writes_flash_starts_by_itself(self):
        for folder in (f for n, f in cards.PROGRAMS.items() if n != 'check'): self.assertNotIn('FFAUTO.BIN', os.listdir(os.path.join(cards.OUT, folder)))
        boot, yes = (cards.read(cards.OUT, '6-daily', f) for f in ('ffboot.bin', 'FFAUTO.BIN'))
        self.assertEqual(yes, struct.pack('<4s3I', b'FMAS', 1, len(boot), zlib.crc32(boot)))
        self.assertEqual(boot, start.ours())

    def test_rescue_mark_is_all_that_is_added(self):
        """Fujifilm's parts, the changes of the recipe, and the mark: nothing else differs."""
        out = bytearray(cards.read(cards.OUT, '2-rescue', 'ffboot.bin')); mark = cards.read(cards.BUILD, 'mark.bin')
        self.assertEqual(out[rescue.MARK:rescue.MARK + len(mark)], mark); self.assertEqual(struct.unpack_from('<I', out, rescue.UI)[0], cards.jump(rescue.UI, rescue.MARK))
        out[rescue.MARK:rescue.MARK + len(mark)] = b'\xff' * len(mark); struct.pack_into('<I', out, rescue.UI, 0xe92d4ff0)
        for at, (old, new) in rescue.EDITS.items(): self.assertEqual(struct.unpack_from('<I', out, at)[0], new); struct.pack_into('<I', out, at, old)
        flash = cards.card.flash()
        for at, where, length, unpacked, _ in rescue.PARTS:
            want = cards.read(cards.ROOT, 'work', unpacked)[:length] if unpacked else flash[where:where + length]
            self.assertTrue(out[at:at + length] == want, hex(at)); out[at:at + length] = bytes(length)
        self.assertFalse(any(out))

    def test_backup_check(self):
        stock = random.Random(1).randbytes(0x100000) * 51
        stock = b''.join(struct.pack('<I', i) + stock[4:0x1000] for i in range(0x3310)); one = bytearray(stock + b'\xff' * (backup.SIZE - len(stock)))
        one[backup.MARK:backup.MARK + 2] = b'\xaa\xaa'; one[backup.ADJUSTMENTS:backup.ADJUSTMENTS + 0x1000] = random.Random(2).randbytes(0x1000)
        one[backup.ADJUSTMENTS + 0x202:backup.ADJUSTMENTS + 0x204] = b'\x55\xaa'
        good = lambda a, b: all(g for _, g in backup.checks(bytes(a), bytes(b), stock))
        self.assertTrue(good(one, one))
        for at in 5, backup.ADJUSTMENTS + 9: other = bytearray(one); other[at] ^= 1; self.assertFalse(good(one, other))
        self.assertFalse(good(one[:-1], one)); other = bytearray(one); other[0x1d8] ^= 1; self.assertFalse(good(other, other))
        self.assertEqual(backup.empty(one), [(backup.ADJUSTMENTS + 0x1000, backup.ADJUSTMENTS_END)])                                    # good, and nearly nothing in it: said aloud
        full = bytearray(one); full[backup.ADJUSTMENTS:backup.ADJUSTMENTS_END] = random.Random(3).randbytes(backup.ADJUSTMENTS_END - backup.ADJUSTMENTS)
        self.assertEqual(backup.empty(full), []); full[backup.ADJUSTMENTS_END - 0x10000:backup.ADJUSTMENTS_END] = bytes(0x10000)
        self.assertEqual(backup.empty(full), [(backup.ADJUSTMENTS_END - 0x10000, backup.ADJUSTMENTS_END)])

if __name__ == '__main__':
    unittest.main()
