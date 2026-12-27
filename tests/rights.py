"""The camera's memory rights for Unicorn, so that a wrong read or write stops a test as it stops the camera: its handler at 0x57bc4 is a loop without end.

From the firmware's own page table, both cores' (the word at 0x5bacc points to it, 0x108000): `room/places.py rights RAM`. r 1, w 2, x 4. The emulator of the whole
camera uses the table itself."""
import unicorn

RIGHTS = [(0, 0x4000, 0), (0x4000, 0xb51000, 7), (0xb51000, 0xdf8000, 5), (0xdf8000, 0xf98000, 1), (0xf98000, 0xf99000, 7), (0xf99000, 0x1188000, 3),
          (0x1188000, 0x1189000, 0), (0x1189000, 0x13d4000, 3), (0x13d4000, 0x190c000, 5), (0x190c000, 0x1a8a000, 1), (0x1a8a000, 0x24b7000, 3),
          (0x24b7000, 0x40000000, 7),                            # from 0x2c67000 on the camera has 3; here everything, the tests have code of their own there
          (0x40000000, 0x80000000, 1), (0x80000000, 0xf0000000, 0), (0xf0000000, 0x100000000, 7)]
OURS = (0x40000000, 0x40100000), (0x50000000, 0x50200000), (0x60000000, 0x60001000), (0x70000000, 0x70020000)    # not the camera's: stack, settings and end of ultratrack/sim/tracker.py, questions
                                                                                                                 # of ultratrack/sim/small.py. Moving them would make every kept run anew
EARLIER = 'test_all', 'test_card'               # what they run comes before the table is made, or before the code becomes read-only
STALE = 'test_measure',         # Unicorn ran a wrong translation of our code here (a jump to 0x2cfe6 left it out and went on behind it), also with nothing forbidden; not when it translates anew
real = unicorn.Uc.emu_start

def protect(uc):
    regions = list(uc.mem_regions())
    if getattr(uc, 'camera_rights', None) != regions:           # memory was added since
        for a, b, now in regions:
            if any(start <= a and b < end for start, end in OURS):
                continue
            for start, end, may in RIGHTS:
                if start <= b and end > a and may != now:
                    uc.mem_protect(max(a, start), min(b + 1, end) - max(a, start), may)
        uc.camera_rights = list(uc.mem_regions())

def enable(module):
    def emu_start(uc, *a, **kw):
        protect(uc)
        if module in STALE:
            uc.ctl_flush_tb()
        return real(uc, *a, **kw)
    unicorn.Uc.emu_start = real if module in EARLIER else emu_start
