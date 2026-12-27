"""The original code that makes one reading of an AF point's 12 parts (0x18a5b54, mode 8), to check readings.combine against it."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import readings as rd
import tracker

JOIN, PART, STEP = 0x18a5b54, 0x834, 0x9c
AT = tracker.STACK + 0x4000                     # the blocks this caller makes up

class Combine:
    def __init__(s):
        s.e = tracker.Emulator()
        s.sets = [AT + 0x1000 * (k + 1) for k in range(3)]
        s.result, s.copy, s.head = AT + 0x5000, AT + 0x6000, AT + 0x7000

    def __call__(s, parts, valid):
        """parts: 12 defocus values relative to the lens, set by set -> (value or None, outcome). The contrast test and the
        test of the two lines' brightness are left out: `valid` stands for them, and the whole-area reading is invalid."""
        e, byte = s.e, lambda i: s.e.cfg(i)
        e.uc.mem_write(AT, bytes(0x8000))
        for k, a in enumerate(s.sets):
            for i in range(4):
                at = a + PART + i * STEP
                e.write(at + 0x98, 'i', int(round(parts[4 * k + i])) << 16)
                e.write(at + 0x84, 'I', 0 if valid[4 * k + i] else 0x10)
                e.write(at + 0x38, 'i', 0x100 if k else 0)      # centre of the brightness test
            e.write(a + 0xb50, 'I', 2)
        p = struct.pack('<IIBBxxIIIII', s.head, s.head, 8, 1, 0x100, 0, round(rd.NEEDED), 255, byte(0x1133c))
        p += struct.pack('<HHHBxHBBBBBx', 0, 255, 0, 0, round(rd.NEAR), byte(0x11335), byte(0x11336), byte(0x11337), byte(0x11338), byte(0x11339))
        p += struct.pack('<hBB', round(rd.GAP), byte(0x1133e), byte(0x11333)) + struct.pack('<5I', *s.sets, s.copy, s.result)
        assert len(p) == 0x48
        e.uc.mem_write(AT, p)
        e.call(JOIN, AT)
        outcome, quality = e.read(s.result + 0x7c, 'I'), e.read(s.result + 4, 'I')
        return (e.read(s.result + 0x14, 'h') if quality < 2 else None), outcome
