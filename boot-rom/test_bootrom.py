"""The boot ROM, run with our model of the card (bootrom.py, boot-rom.md). Skipped without the ROM file, which is not here."""
import os, struct, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import bootrom as b
    READY = os.path.exists(b.ROM) and os.path.exists(os.path.join(b.CARD, 'ffboot.bin'))
except ImportError:
    READY = False

@unittest.skipUnless(READY, 'needs the boot ROM, the files in work/card and unicorn')
class BootRom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = b.files()
        cls.sys, cls.boot = cls.files['FFSYS   BIN'], cls.files['FFBOOT  BIN']
        cls.good = b.fat32(cls.files)
        cls.both = b.DIAL | b.FN1

    def run_rom(self, card, keys, **kw):
        c = b.Camera(card, keys, **kw)
        c.run()
        return c

    def test_card_start_loads_the_file(self):
        for card in (self.good, b.fat32(self.files, mbr=False), b.fat32(self.files, spc=64)):
            c = self.run_rom(card, self.both)
            self.assertEqual(c.end, 'card')
            self.assertEqual(c.memory(len(self.boot)), self.boot)
            self.assertEqual(c.strap_reads, 1)
            self.assertFalse([a for a, _ in c.writes if b.NOR <= a < b.NOR + 0x1000 or b.FLASH <= a < b.FLASH + 0x1000])
            self.assertFalse([a for a, _ in c.writes if a == b.SENDER])                 # core 1 is not called

    def test_state_at_the_jump_is_the_same_from_card_and_flash(self):
        card, flash = self.run_rom(self.good, self.both), self.run_rom(self.good, 0)
        self.assertEqual((card.end, flash.end), ('card', 'flash'))
        self.assertEqual(card.state(), flash.state())
        self.assertEqual(card.state(), {'mode': 0x13, 'irq off': 1, 'fiq off': 1, 'mmu': 0, 'data cache': 0, 'instruction cache': 0, 'sp': 0xfff0de00})

    def test_one_key_is_a_normal_start(self):
        for key in (b.DIAL, b.FN1):
            c = self.run_rom(self.good, key)
            self.assertEqual((c.end, c.commands), ('flash', []))

    def test_bad_cards(self):
        f = self.files
        exfat = bytes(3) + b'EXFAT   ' + bytes(499) + b'\x55\xaa'
        for name, card, end in (('no ffsys', b.fat32({'FFBOOT  BIN': self.boot}), 'off'), ('no ffboot', b.fat32({'FFSYS   BIN': self.sys}), 'off'),
                                ('exfat', b.fat32(f, boot=exfat), 'off'), ('chain broken', b.fat32(f, broken=['FFBOOT  BIN']), 'off'), ('no card', None, 'waits for a card')):
            with self.subTest(name):
                self.assertEqual(self.run_rom(card, self.both).end, end)

    def test_a_short_file_is_started_all_the_same(self):
        half = self.boot[:len(self.boot) // 2]
        c = self.run_rom(b.fat32({**self.files, 'FFBOOT  BIN': half}), self.both)
        self.assertEqual(c.end, 'card')
        self.assertEqual(c.memory(len(half) + 4), half + bytes([b.FILL]) * 4)

    def test_flash_plays_no_part_in_a_card_start(self):
        self.assertEqual(self.run_rom(self.good, self.both, flash=b'').end, 'card')
        self.assertEqual(self.run_rom(self.good, 0, flash=b'').end, 'off')

    def test_ffsys_is_a_list_of_writes_to_any_address(self):
        n = struct.unpack_from('<I', self.sys, 0x3c)[0]
        at = 0x40 + 8 * n
        bad = bytearray(self.sys)
        bad[0x3c:0x40], bad[at:at + 8] = struct.pack('<I', n + 1), struct.pack('<2I', b.NOR, 0x1234)
        want = list(struct.iter_unpack('<2I', self.sys[0x40:at]))
        self.assertEqual([w for w in self.run_rom(self.good, self.both).writes if w in want], want)
        self.assertIn((b.NOR, 0x1234), self.run_rom(b.fat32({**self.files, 'FFSYS   BIN': bytes(bad)}), self.both).writes)

    def test_core_1_is_held_and_our_wait_lets_it_through(self):
        c = b.Camera(core=1)
        self.assertEqual(c.run(), 'held')
        self.assertEqual(c.writes, [(0xffff1000, 3), (0xffff2000, 0x67), (0xffff2004, 0xf)])       # the interrupts that can wake it, and nothing else
        self.assertEqual(c.strap_reads, 0)
        c.wake(self.boot)
        u = c.uc
        def who(u, at, *_):                                                                         # "which core": Unicorn would say 0
            if bytes(u.mem_read(at, 4)) == struct.pack('<I', 0xee100fb0):
                u.reg_write(b.A.UC_ARM_REG_R0, 0x80000001)
                u.reg_write(b.A.UC_ARM_REG_PC, at + 4)
        u.hook_add(b.UC_HOOK_CODE, who, begin=0x24000, end=0x24fff)
        u.emu_start(0, 0x180, count=50000)
        self.assertTrue(0x24000 <= u.reg_read(b.A.UC_ARM_REG_PC) < 0x25000)                         # called too early: waits
        u.mem_write(0xe974, bytes(4))                                                               # what core 0 does at 0x550, before it calls core 1 at 0x584
        u.emu_start(u.reg_read(b.A.UC_ARM_REG_PC), 0x180, count=50000)
        self.assertEqual(u.reg_read(b.A.UC_ARM_REG_PC), 0x180)

if __name__ == '__main__':
    unittest.main()
