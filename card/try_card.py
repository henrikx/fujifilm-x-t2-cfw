#!/usr/bin/env python3
"""The start with our ffboot.bin in the whole emulated camera, next to a normal start (docs/card-test.md).

emulator/python.sh card/try_card.py stock | card | idle stock | idle card | broken | watch | first
emulator/python.sh card/try_card.py early: the second core let go at other moments
emulator/python.sh card/try_card.py other: the main part of the firmware is not the one of 4.41, or was misread
Any of them with a folder in work/ behind it for other files, as card-long (LONG_FILE=1 card/build.sh).
What the processor's ROM does (reading the card, setting up memory) is not run: memory starts full of rubbish, the file is put at address 0
and the first core started there, as the ROM would. The second core waits until the first one wakes it, except in `early`.
"""
import itertools, json, os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'emulator'))
from camera import Camera, FOCUS, OUT, ROOT

ARGS = sys.argv[1:] if __name__ == '__main__' else []
CARD = os.path.join(ROOT, 'work', ([a for a in ARGS[1:] if (ARGS[0], a) not in (('idle', 'stock'), ('idle', 'card'))] or ['card'])[0])
SYM = {n: int(v, 16) for v, _, n in (l.split() for l in open(os.path.join(CARD, 'starter.sym')))}
OURS = 0x22e00                          # the first of our places in all/ (docs/room.md); in the start alone nothing before 0x24000
OLD, NEW = ('AF MODE\0'.encode('utf-16le'), 'AF TEST\0'.encode('utf-16le'))
PARK, WOKEN = 0x3f00000, 0x588                          # where core 1 waits here; loader: behind the message that wakes it
CALL, APPLICATION = 0x69c, 0x57980                      # loader: everything is unpacked; the firmware's first instruction
REASON = 0x1bc18                                        # loader: start reason, read by core 1; 0x10 is the power switch, 0 a reset of the settings
LOAD_UI, LOAD_TEXTS, TEXTS_LOADED = 0xce43ac, 0xce50a0, 0xce515c
EXCEPTIONS = [0x58b40 + 4 * n for n in (1, 3, 4)]       # undefined instruction, instruction and data fault (VBAR, set at 0x57a50)

def loader_from_flash():
    """The first 64 KB of the loader: what block 0 copies to address 0 at a normal start (0x1c0 of block 0)."""
    with open(os.path.join(ROOT, 'firmware', '4.41', 'FWUP0010.DAT'), 'rb') as f:
        f.seek(0x25c + 0x20000)
        return f.read(0x10000).translate(bytes(range(255, -1, -1)))

def file():
    return open(os.path.join(CARD, 'ffboot.bin'), 'rb').read()

class Start:
    def __init__(s, image, rubbish=0xa5, at_call=None, second=WOKEN):
        """second: core 0 gets to this address, then core 1 starts at address 0; None: never by itself."""
        s.c, s.log, s.at_call, s.second = Camera('C', run_to_rec=False), [], at_call, second
        b = s.c.b
        for a in range(0, 0x4000000, 0x400000):
            s.c.write(a, bytes([rubbish]) * 0x400000)
        s.c.write(0, image); s.c.write(PARK, struct.pack('<I', 0xeafffffe))
        for core, pc in ((0, 0), (1, PARK)):
            b.reg_write(core, '"Pstate"', 0xd3); b.reg_write(core, '"Pc"', pc)
            for r in range(13):
                b.reg_write(core, json.dumps({'Arm32': {'R': r}}), 0x5a5a5a5a)
        s.stops = {a: s.note for a in ({WOKEN, second} - {None}) | {CALL, APPLICATION, LOAD_UI, LOAD_TEXTS, TEXTS_LOADED, SYM['stop'], SYM['language_loaded'], *EXCEPTIONS}}
    def note(s, core):
        pc = s.c.b.reg_read(core, '"Pc"')
        s.log.append((round(s.c.ms, 1), core, hex(pc), hex(s.c.reg(core, 'r0'))))
        if pc == s.second and core == 0: s.let_go()
        if pc == APPLICATION: s.reason = s.c.word(REASON)
        if pc == CALL and s.at_call:
            s.at_call(s.c)
    def let_go(s):
        if s.c.b.reg_read(1, '"Pc"') == PARK: s.c.b.reg_write(1, '"Pc"', 0)
    def run(s, ms):
        s.c.run(ms, s.stops)
    def key(s, *names):
        for n in names:
            s.c.key(n); s.run(150); s.c.key(n, False); s.run(700)
    def flash(s):
        """What was written to the emulated flash since power-on: its changed bytes, and every finished erase or program command seen."""
        states = json.loads(s.c.b.device_states('xpp-flash'))
        return [x['aperture_contents']['overlay'] for x in states], [r for r in json.loads(s.c.b.device_records()) if 'flash erase' in r['name'] or 'flash program' in r['name']]
    def text(s):
        return s.c.read(SYM['TEXT'], 16).decode('utf-16le', 'replace').rstrip('\0')
    def report(s, what):
        print(f'{s.c.ms / 1000:7.2f} s  {what}: text {s.text()!r}, flash written {s.flash()}, failure {s.c.b.failure()[:200]}', flush=True)

def use(name, image):
    """Shooting screen, menu, half press, focus switch, playback and back."""
    s = Start(image)
    s.run(16500); print(*s.log, sep='\n'); s.log.clear(); s.report('started'); s.c.screenshot(name + '-1-shooting')
    s.key('menu', 'left', 'down', 'right'); s.run(500); s.c.screenshot(name + '-2-menu'); s.report('menu')
    s.key('down', 'right'); s.run(800); s.c.screenshot(name + '-3-list')
    s.key('back', 'back', 'back'); s.run(1500); s.c.screenshot(name + '-4-back')
    s.c.half_press(); s.run(1500); s.c.screenshot(name + '-5-half-press'); s.c.half_press(False); s.run(1000); s.report('half press')
    for mode in 'SMC':
        for pin, high in zip((9, 10), FOCUS[mode]):
            s.c.pin((10, pin), bool(high))
        s.run(1200); s.c.screenshot(f'{name}-6-switch-{mode}')
    s.key('play'); s.run(15000); s.c.screenshot(name + '-7-playback'); s.report('playback')
    s.c.half_press(); s.run(300); s.c.half_press(False); s.run(8000); s.c.screenshot(name + '-8-shooting-again')
    s.key('menu'); s.run(500); s.c.screenshot(name + '-9-menu-again'); s.report('menu again')
    print('later:', *s.log)
    n = SYM['IMAGE_SUM'] + 4 - OURS
    if image == file():
        now, then = s.c.read(OURS, n), image[OURS:]
        print('our part of memory, changed words:', [hex(OURS + i) for i in range(0, n, 4) if now[i:i + 4] != then[i:i + 4]])
    return s

def quick(name, image, ms=16500, **k):
    s = Start(image, **k); s.run(ms); print(name, *s.log, sep='\n  '); s.report(name); s.c.screenshot('card-' + name)
    return s

def early():
    """Core 1 at every moment the ROM could let it go. Each must be a normal start: the text, start reason 0x10, nothing written to flash."""
    bad = 0
    def judge(what, s):
        nonlocal bad
        s.run(6000 - s.c.ms)
        overlay, commands = s.flash(); reason = getattr(s, 'reason', None)
        good = s.text() == 'AF TEST' and reason == 0x10 and not any(overlay) and not commands and s.c.b.failure() == 'null'
        bad += not good
        print('good' if good else 'BAD ', what, f'text {s.text()!r}, reason {reason}, cores at', [hex(s.c.b.reg_read(k, '"Pc"')) for k in (0, 1)],
              f'flash commands {len(commands)}', *sorted({r['name'] for r in commands}), 'changed' if any(overlay) else '', flush=True)
    s = Start(file(), second=None); s.let_go(); judge('both at once', s)
    for at in (0x40, 0x8000, 0xe970, 0x18000, 0x24080, 0x2a000, 0x30000, SYM['IMAGE_SUM'] - 0xfc):      # how far core 0 has added up
        s = Start(file(), second=None)
        while not (SYM['start'] < s.c.b.reg_read(0, '"Pc"') < SYM['stop'] and at <= s.c.reg(0, 'r1') < SYM['IMAGE_SUM'] + 4): s.c.run(0.002)
        now = s.c.reg(0, 'r1'); s.let_go(); judge(f'sum at {now:#x}', s)
    for at in (0x180, 0x130, 0x148, 0x434, 0x464, 0x4b0, 0x544, 0x550, 0x554, 0x558, 0x584, WOKEN, CALL, 0x724):    # places in the loader
        judge(f'loader at {at:#x}', Start(file(), second=at))
    s = Start(file(), second=None); s.run(100); s.let_go(); judge('100 ms late, core 0 waiting for it', s)
    print('failed:', bad); sys.exit(bool(bad))

def other():
    """Each must stay dark, with both cores in a loop of ours or of the loader, no instruction of the firmware run, nothing written to flash. Then the right one."""
    start, n, bad = SYM['MAIN'], SYM['MAIN_END'] - SYM['MAIN'], 0
    flip = lambda at: lambda c: c.write(start + at, bytes([c.read(start + at, 1)[0] ^ 1]))
    for what, damage in {'first byte': flip(0), 'one bit in the middle': flip(0x2af001), 'last byte': flip(n - 1), 'at our hook': flip(SYM['HOOK'] - start),
                         '64 KB empty': lambda c: c.write(start + 0x100000, b'\xff' * 0x10000), 'all empty': lambda c: c.write(start, b'\xff' * n), 'right': None}.items():
        for second in (WOKEN, CALL):                    # core 1 already running, as in a normal start, or only coming when core 0 is at the check
            s = Start(file(), at_call=damage, second=second); s.run(1500 if damage else 6000)       # the firmware would start at 40 ms; both cores in a loop take long here
            cores, (overlay, commands) = [s.c.b.reg_read(k, '"Pc"') for k in (0, 1)], s.flash()
            started, clean = any(x[2] == hex(APPLICATION) for x in s.log), not any(overlay) and not commands and s.c.b.failure() == 'null'
            dark = not started and SYM['stop'] <= cores[0] <= SYM['stop'] + 8 and 0xa58 <= cores[1] <= 0xa84
            good = clean and (dark if damage else started and s.text() == 'AF TEST')
            bad += not good
            print('good' if good else 'BAD ', what, 'core 1 normal' if second == WOKEN else 'core 1 late', 'firmware started' if started else 'not started', 'cores at', [hex(c) for c in cores],
                  f'text {s.text()!r}, flash commands {len(commands)}', 'failure ' + s.c.b.failure()[:80], flush=True)
    s.c.screenshot('card-other-right'); print('failed:', bad); sys.exit(bool(bad))

if __name__ == '__main__':
    what = sys.argv[1]
    if what == 'early': early()
    if what == 'stock': use('card-stock', loader_from_flash())
    if what == 'card': use('card-ours', file())
    if what == 'idle':                                  # nothing touched until it switches itself off
        s = Start(file() if sys.argv[2] == 'card' else loader_from_flash())
        for n in range(8):
            s.run(20000); s.report('idle')
        s.c.screenshot('card-idle-' + sys.argv[2]); print(*s.log, sep='\n')
    if what == 'watch':                                 # everybody else's use of the memory our code stays in; very slow
        s = Start(file()); s.run(45)
        s.c.b.memory_watch_begin([(OURS, 0x25000)], 1000, exclude_pcs=[(OURS, 0x25000)])
        s.run(11000); s.c.key('menu'); s.run(200); s.c.key('menu', False); s.run(800)
        state = s.c.b.memory_watch_state(); print('others in our memory:', state['records'], state['violation']); s.report('watch')
    if what == 'other': other()
    if what == 'first':                                 # the file that only stops, then the battery out and a normal start
        stop = open(os.path.join(CARD, 'first', 'ffboot.bin'), 'rb').read()
        for rubbish in (0xa5, 0, 0xff):
            for second in ('at once', 'later', 'never'):
                s = Start(stop, rubbish, second=None)
                if second == 'at once': s.let_go()
                s.run(100)
                if second == 'later': s.let_go()
                s.run(3000 if rubbish else 30000)
                same = s.c.read(0, 0x4000000) == bytes(stop) + bytes([rubbish]) * (PARK - len(stop)) + struct.pack('<I', 0xeafffffe) + bytes([rubbish]) * (0x4000000 - PARK - 4)
                print(f'memory {rubbish:#x}, core 1 {second}: {s.c.ms / 1000:.1f} s, cores at', [hex(s.c.b.reg_read(k, '"Pc"')) for k in (0, 1)], 'memory unchanged' if same else 'MEMORY CHANGED',
                      'flash written', s.flash(), 'failure', s.c.b.failure()[:100], *s.log, flush=True)
        s.c.screenshot('card-first')
        quick('normal-start-after-first', loader_from_flash())
    if what == 'broken':
        f, r = file(), {}
        for name, image in {'one bit changed in the loader': f[:0x5000] + bytes([f[0x5000] ^ 4]) + f[0x5001:], 'cut at 512 bytes': f[:0x200], 'cut at half': f[:0x18000],
                            'cut in our code': f[:0x24050], 'cut near the end': f[:len(f) - 0x200], **({'cut at the old length': f[:0x31000]} if len(f) > 0x31000 else {})}.items():
            for rubbish, together in itertools.product((0xa5, 0, 0xff), (False, True)):
                s = Start(image, rubbish)
                if together: s.let_go()
                s.run(300)
                print(f'{name}, memory {rubbish:#x}{", both cores at once" * together}: cores at', [hex(s.c.b.reg_read(k, '"Pc"')) for k in (0, 1)], 'flash written', s.flash(), flush=True)
