#!/usr/bin/env python3
"""Settings saved to flash by the real power-off, and new starts from that flash, with our three patches and without.

  emulator/python.sh store/try_store.py make          set, switch off, keep the flash in work/emu-out/store-*.pickle (our version and the original)
  emulator/python.sh store/try_store.py starts        start from that flash: our version, the original, ours again
  emulator/python.sh store/try_store.py damaged       start from a flash with damaged records, with and without our patches
With ALL_BUILT=work/all (or another folder of all/build.sh) in front, our version is that file, started from the memory card: the one for use. Results in store-card-*. Without it our three
patches of before, each put in by itself: build arm/, afmode/ and menu/ first.
  ALL_BUILT=work/all emulator/python.sh store/try_store.py shooting      switched off straight from the shooting view, ours and the original
  ALL_BUILT=work/all-long emulator/python.sh store/try_store.py single        ULTRATRACK (AF-S), only with the long file: its byte stored, with Fuji's firmware in between, with C1 to C7, and out of range. After `make`
  ALL_BUILT=work/all-long emulator/python.sh store/try_store.py release       AF-S ON RELEASE on the page ULTRATRACK, only with the long file: the same
  ALL_BUILT=work/all-highlight-zebra-log-long emulator/python.sh store/try_store.py log        the box SAVE LOG TO CARD, only with mods/log/: ticked, kept, with Fuji's firmware in between, unticked. After `make`
Ends with the number of checks that failed. docs/stored-data.md
"""
import hashlib, json, os, pickle, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path[:0] = [HERE, os.path.join(ROOT, 'emulator'), os.path.join(ROOT, 'afmode')]
import af_mode, camera, kept, records
CARD = 'ALL_BUILT' in os.environ
if CARD:
    sys.path[:0] = [os.path.join(ROOT, 'all'), os.path.join(ROOT, 'card')]
    ARGS, sys.argv = sys.argv, sys.argv[:1]
    import files, try_card
    sys.argv = ARGS
HEAD_CHECK = 0x5f                # of the power chip: with the 15 registers in front of it the sum is 0 (0xce9424). Started from the card the firmware reads them as they are, and resets the settings if this is wrong

KEPT, LENGTH, CHOICE, NEW = 0x122064c, 0xe84, 0xd00, 0x6e0      # settings as they go to flash
CUSTOM = 0x1221590                                              # C1 to C7 behind them, 7 x 0x100
HEAD = 0x1180b3c
MODE = 0x119f2bc
PAGE, CUSTOM_PAGE, CONFIGURATION = 0x10a8c08, 0x10aac14, 0x1025344     # the record to be written; the custom one as read; where the 2 MB are
RESET, STORE, PROGRAM, ERASE, POWER_OFF = 0xce92fc, 0xce6ffc, 0xce3da4, 0xce3f28, 0x16f3ff8
FIRMWARE = [0xce3d40, 0xce457c]                                 # program and erase of the firmware's own blocks
STOCK = 'stock' if CARD else False      # Fuji's own firmware, started in the same way as ours
failed = 0

def check(what, good, more=''):
    global failed
    failed += not good
    print('ok  ' if good else 'BAD ', what, more, flush=True)

class Run:
    def __init__(s, name, patched, focus='S', flash=None):
        s.name, s.log, s.card = name, [], patched and CARD
        if s.card: return s._from_card(focus, flash, patched == 'stock')
        c = s.c = camera.Camera(focus)
        if flash: kept.put(c, flash)
        s.stops = {a: s._note(a) for a in (RESET, STORE, PROGRAM, ERASE, POWER_OFF, *FIRMWARE)}
        c.run(100, s.stops)
        if patched: s._load(af_mode.patches())
        c.run(7900, s.stops)
        for part in ('arm', 'menu') if patched else ():
            with open(os.path.join(ROOT, 'work', part, 'patch.json')) as f:
                s._load((int(a, 16), bytes.fromhex(b)) for a, b in json.load(f)['patch'].items())
        c.run(8000, s.stops)
        c.screenshot(f'store-{name}-started')

    def _from_card(s, focus, flash, stock):
        image = try_card.loader_from_flash() if stock else files.read('ffboot.bin')
        start = try_card.Start(image)
        c = s.c = start.c
        for pin, high in zip((9, 10), camera.FOCUS[focus]): c.pin((10, pin), bool(high))
        s.chip = flash['chip'][HEAD_CHECK]
        kept.put(c, {'flash': dict(flash['flash']), 'chip': [*flash['chip'][:HEAD_CHECK], -sum(flash['chip'][0x50:HEAD_CHECK]) & 0xff, *flash['chip'][HEAD_CHECK + 1:]]})
        s.stops = {a: s._note(a) for a in (RESET, STORE, PROGRAM, ERASE, POWER_OFF, *FIRMWARE)} | start.stops
        c.run(16500, s.stops)
        check(f'{s.name}: started from the card', any(int(x[2], 16) == try_card.APPLICATION for x in start.log) and all((c.word(a) == new) != stock for part in files.changes() for a, (_, new) in part.items()), hashlib.sha256(image).hexdigest()[:16])
        c.screenshot(f'store-{s.name}-started')

    def _load(s, patches):
        for a, b in patches: s.c.write(a, b)

    def _note(s, a):
        def note(core):
            if a == STORE and s.c.reg(core, 'r2') == PAGE: s.saved = s.state()
            s.log.append((round(s.c.ms), hex(a), *(hex(s.c.reg(core, f'r{k}')) for k in range(3)), 'from', hex(s.c.reg(core, 'lr'))))
        return note

    def keys(s, names):
        for n in names.split():
            s.c.key(n); s.c.run(150, s.stops); s.c.key(n, False); s.c.run(900, s.stops)

    def turn(s, at):
        for pin, high in zip((9, 10), camera.FOCUS[at]): s.c.pin((10, pin), bool(high))
        s.c.run(1500, s.stops)

    def called(s, *addresses):
        return [x for x in s.log if int(x[1], 16) in addresses]

    def state(s):
        r = s.c.read(KEPT, LENGTH)
        return {'settings': r, 'custom': s.c.read(CUSTOM, 0x700), 'head': s.c.read(HEAD, 16)}

    def ours(s):
        r = s.c.read(KEPT, LENGTH)
        return list(r[NEW:NEW + 9]), list(r[CHOICE:CHOICE + 2])

    def mode(s): return s.c.word(MODE, 'B')

    def off(s, view=False):
        """Playback, then the switch: from the shooting view the emulated camera doesn't get to the end. Returns what stays without power.
        view: from there all the same, with much more time."""
        c = s.c
        if not view: s.keys('play'); c.run(6000, s.stops)
        s.saved = None; kept.switch(c, False)
        end = c.ms + (90000 if view else 5000)
        try:
            while c.ms < end: c.run(500, s.stops)
            check(f'{s.name}: switched off', False)
        except Exception as e:
            check(f'{s.name}: switched off by the firmware', 'supply off' in str(e) and bool(s.called(POWER_OFF)), str(e)[:80])
        check(f'{s.name}: no command to the firmware blocks', not s.called(*FIRMWARE))
        out = kept.take(c)
        if s.card: print(s.name, 'power chip', bytes(out['chip'][0x50:0x60]).hex()); out['chip'][HEAD_CHECK] = s.chip
        return out

def commands(c):
    """Every finished erase and program command: {address of the 4 KB piece: number}."""
    out = {}
    for r in json.loads(c.b.device_records()):
        if 'flash erase' in r['name'] or 'flash program' in r['name']:
            key = ('erase ' if 'erase' in r['name'] else 'program ') + hex(r['offset'] & ~0xfff); out[key] = out.get(key, 0) + 1
    return out

def path(name): return os.path.join(camera.OUT, f'store-{"card-" * CARD}{name}.pickle')
def save(name, x):
    with open(path(name), 'wb') as f: pickle.dump(x, f)
def load(name):
    with open(path(name), 'rb') as f: return pickle.load(f)

def body():
    """A flash like the one of a used camera: configuration in its place, own C1 to C7, one known lens, a network name, an entry in the error log."""
    s = Run('body', False); c, flash = s.c, {}
    data = bytearray(c.read(c.word(CONFIGURATION), 0x200000)); data[0x1f0000:0x1f0010] = b'own calibration!'
    records.write(flash, 0x3840000, data)
    page = bytearray(c.read(CUSTOM_PAGE, 0x1000)); number = int.from_bytes(page[:2], 'little')
    page[4:0x36] = (b'BIRDS\0\0' * 8)[:0x32]
    for k in range(7): page[0x104 + 0x100 * k + 0xf0] ^= k + 1
    page[:2] = (number + 1).to_bytes(2, 'little')
    print('custom record in the emulator: number', number, 'check values right', records.good(c.read(CUSTOM_PAGE, 0x1000)))
    records.write(flash, 0x3e20000 + (number + 1) % 16 * 0x1000, records.seal(page))
    records.write(flash, 0x3820000, bytes([0, 0, 1, 0]) + (0xabc123f9).to_bytes(4, 'little') + b'LENS OF ITS OWN!' * 8)
    records.write(flash, 0x3320000, b'data of one lens' * 0x100)
    records.write(flash, 0x3f20000, (5).to_bytes(4, 'little') + b'\0' * 0x43c + b'MY PC'.ljust(0x3c0, b'\0'))
    return {'flash': flash, 'chip': kept.take(c)['chip']}

def compare(what, old, new, may):
    """Every 4 KB piece of the flash: only those in `may` may be different."""
    changed = {k for k in old['flash'].keys() | new['flash'].keys() if old['flash'].get(k, b'\xff' * 0x1000) != new['flash'].get(k, b'\xff' * 0x1000)}
    check(f'{what}: the rest of the flash is unchanged', all(any(a <= k * 0x1000 < b for a, b in may) for k in changed), f'changed {[hex(k * 0x1000) for k in sorted(changed)]} of {len(new["flash"])} pieces')
MAY = [(0x3da0000, 0x3e20000)]          # counters and settings
if CARD: MAY += [(0x3d60000, 0x3da0000)]        # a start like this puts one line into the error log, 0x50f01c, Fuji's own firmware the same one: control()

def saved(what, s, flash):
    a, r, number = records.newest(flash['flash'], 'settings')
    check(f'{what}: settings record {number} at {a:#x}, check values right', records.good(r))
    check(f'{what}: it holds the settings as they were', bool(s.saved) and records.settings(r) == s.saved['settings'][0x10:])
    return r

def choose(s, patched):
    """Other settings, ALL in S, then WIDE/TRACKING in C (stored as 1 by ours), ALL with the original."""
    s.keys('menu'); s.keys('right down menu down ' * 6)
    long = patched and CARD and os.environ['ALL_BUILT'].rstrip('/').endswith('-long')       # ULTRATRACK (AF-S) is in front of ALL there
    s.keys('left down right down menu'); s.keys('down down down' + ' down' * long); s.c.screenshot(f'store-{s.name}-S-list'); s.keys('menu back back')
    s.turn('C')
    s.keys('menu menu'); s.keys('down down' if patched else 'up'); s.c.screenshot(f'store-{s.name}-C-list'); s.keys('menu back back')

def make():
    first = body(); save('body', first)
    for name, patched in (('ours', True), ('original', STOCK)):
        s = Run(name, patched, flash=first); at_start = s.state()
        print(name, 'mode', s.mode(), 'ours', s.ours(), 'C1 to C7', at_start['custom'][0xf0::0x100].hex())
        check(f'{name}: a normal start, nothing written', not s.log, s.log)
        choose(s, patched is True); print(name, 'mode in C', s.mode(), 'ours', s.ours())
        flash = s.off()
        n = sum(a != b for a, b in zip(s.saved['settings'], at_start['settings'])); check(f'{name}: other settings are no longer the ones of a new camera', n >= 6, f'{n} bytes changed')
        print(name, 'commands', commands(s.c), 'chip', bytes(flash['chip'][0x50:0x60]).hex())
        saved(name, s, flash); compare(name, first, flash, MAY); save(name, (flash, s.saved, s.mode()))
    a, b = (records.newest(load(n)[0]['flash'], 'settings')[1] for n in ('original', 'ours'))
    print('original and ours differ at', records.differences(a, b))

def same_start(what, s, before):
    now = s.state()
    diff = [(hex(o), x, y) for o, (x, y) in enumerate(zip(before['settings'], now['settings'])) if x != y]
    check(f'{what}: a normal start, no reset, nothing written', not s.log, s.log)
    check(f'{what}: settings, C1 to C7 and the head as before', not diff and before['custom'] == now['custom'] and before['head'] == now['head'], (diff, before['head'].hex(), now['head'].hex()) if diff or before['head'] != now['head'] else '')

def starts():
    flash, before, mode = load('ours')
    s = Run('ours-again', True, 'C', flash); same_start('our version', s, before)
    check('our version: AF mode in C kept', s.mode() == mode == 5 and s.ours()[1] == [1, 0], (s.mode(), s.ours()))
    s.keys('menu menu'); s.c.screenshot('store-ours-again-list'); s.keys('back back back')
    for at, m in (('S', 2), ('M', 0), ('C', 5)): s.turn(at); check(f'our version: {at}', s.mode() == m, s.mode())
    second = s.off(); r = saved('our version, switched off again', s, second); compare('our version', flash, second, MAY)
    print('settings changed by a start and nothing chosen', records.differences(records.newest(flash['flash'], 'settings')[1], r))
    s = Run('original-after', STOCK, 'C', flash); same_start('original firmware', s, before)
    print('original firmware: mode in C', s.mode(), 'bytes of ours', s.ours())
    choose(s, False); s.c.screenshot('store-original-after')
    third = s.off(); after_original = s.saved; r = saved('original firmware, after a change', s, third); compare('original firmware', flash, third, MAY)
    old = records.newest(flash['flash'], 'settings')[1]
    print('original firmware changed', records.differences(old, r))
    check('original firmware: our bytes still there, unread', all(old[records.MAIN + o] == r[records.MAIN + o] for g in records.OURS.values() for o in g))
    s = Run('ours-after-original', True, 'C', third); same_start('our version after the original', s, after_original)
    check('our version after the original: our choices kept', s.mode() == 5 and s.ours()[1] == [1, 0], (s.mode(), s.ours()))

def damaged():
    # A bad head in the power chip can't be tried: the emulator always hands the firmware a good one (0x7f644), whatever the registers hold.
    flash, before, _ = load('ours')
    def two_bits(at):
        def do(f): b = records.read(f['flash'], at + 0x500, 1)[0]; records.write(f['flash'], at + 0x500, [b ^ 3])
        return do
    def every(f):
        for k in range(0x3de0, 0x3e20): f['flash'][k] = b'\x5a' * 0x1000 if k % 16 == 0 else b'\xff' * 0x1000
    def one_bit(f): b = records.read(f['flash'], at + 0x500, 1)[0]; records.write(f['flash'], at + 0x500, [b ^ 1])
    def custom(f):
        for k in range(0x3e20, 0x3e60): f['flash'][k] = b'\x5a' * 0x1000 if k % 16 == 0 else b'\xff' * 0x1000
    at = records.newest(flash['flash'], 'settings')[0]
    for what, do in {'one bit wrong in the newest record': one_bit, 'newest record damaged': two_bits(at), 'all settings records damaged': every, 'C1 to C7 damaged': custom}.items():
        ends = []
        for patched in (True, STOCK):
            f = {'flash': dict(flash['flash']), 'chip': list(flash['chip'])}; do(f)
            s = Run('damaged-' + '-'.join(what.split()[:3]) + ('' if patched is True else '-original'), patched, 'C', f)
            now, after = s.state(), kept.take(s.c)
            same = now['settings'] == before['settings'], now['custom'] == before['custom']
            stores = {n: (lambda x: x and (x[0], x[2]))(records.newest(after['flash'], n)) for n in records.STORES}
            ends.append((now['settings'], now['custom'], [x[1:] for x in s.log], after['flash']))
            print(f'{what}, {"ours" if patched is True else "original"}: settings as before {same[0]}, C1 to C7 {same[1]}, resets {len(s.called(RESET))}, mode {s.mode()}, ours {s.ours()}, commands {commands(s.c)}', flush=True)
            compare('  ' + what, f, after, [(0x3da0000, 0x3f40000)] if s.called(RESET) else [])
        check(f'{what}: the same with and without our patches', ends[0] == ends[1], [x == y for x, y in zip(*ends)])

def control():
    """Fuji's own first 64 KB started in the same way as our file: what a start like this does by itself. Then the same as in make."""
    first = load('body')
    s = Run('stock', 'stock', flash=first); print('at the start', s.log)
    choose(s, False); flash = s.off(); saved('stock', s, flash); compare('stock', first, flash, MAY)
    ours = load('ours')[0]
    check('the error log is the same with our version', all(flash['flash'].get(k) == ours['flash'].get(k) for k in range(0x3d60, 0x3da0)))
    for n in ('errors', 'counters'):
        a, b = (records.newest(f['flash'], n) for f in (flash, ours)); print(n, *(x and (hex(x[0]), x[2], [bytes(x[1][k:k + 16]).hex() for k in range(0, len(x[1]), 16) if any(x[1][k:k + 16])][:4]) for x in (a, b)))

def shooting():
    """No playback first: how one often switches off."""
    first = load('body')
    for name, patched in (('view-ours', True), ('view-original', STOCK)):
        s = Run(name, patched, 'C', first); s.keys('menu'); s.keys('right down menu down ' * 3); s.keys('back back back'); s.c.run(3000, s.stops)
        flash = s.off(view=True); print(name, 'calls', [x[:2] for x in s.log][:12], 'commands', commands(s.c))
        if s.saved: saved(name, s, flash); compare(name, first, flash, MAY)

IN_S, RESULT, FOLLOWS = 0xd02, 0x1769a44, 0x1cfb398
def single():
    """The byte of ULTRATRACK (AF-S): 1 is ours, anything else plain single point."""
    first = load('body')
    def byte(s): return s.c.read(KEPT + IN_S, 1)[0], s.c.read(0x119287c + IN_S, 1)[0], s.c.read(0x1194ca2, 1)[0]
    def stored(f): return records.newest(f['flash'], 'settings')[1][records.MAIN + IN_S]
    def follows(s):
        """A half press whose focus is found (made up): does ours start?"""
        c, had = s.c, s.stops.get(RESULT)
        s.stops[RESULT] = lambda core: c.write(c.reg(core, 'r0'), bytes((1, 1, 0, 0, 0xf4, 1, 0xf4, 1, 0, 0, 1)))
        c.half_press(); c.run(900, s.stops); on = c.word(FOLLOWS, 'B'); c.half_press(False); c.run(1500, s.stops)
        del s.stops[RESULT]
        check(f'{s.name}: the camera goes on, the follower ended', c.b.failure() in (None, 'null') and not c.word(FOLLOWS, 'B'))
        return on
    def is_(s, chosen, value=None):
        check(f'{s.name}: {"ULTRATRACK (AF-S)" if chosen else "plain single point"}', s.mode() == 2 and byte(s)[1] == (chosen if value is None else value) and follows(s) == chosen, (s.mode(), byte(s)))
    def pick(s, moves): s.keys('menu left down right down right'); s.keys(moves); s.c.screenshot(f'store-{s.name}-S-list'); s.keys('menu back back'); s.c.run(1500, s.stops)
    def off(s, old, chosen, may=MAY, was=None):
        f = s.off()
        if s.saved: saved(s.name, s, f)
        else: check(f'{s.name}: nothing chosen, so no new record', bool(was) and records.newest(old['flash'], 'settings') == records.newest(f['flash'], 'settings'))
        compare(s.name, old, f, may); check(f'{s.name}: stored', stored(f) == chosen, stored(f)); return f, s.saved or was
    s = Run('single', True, 'S', first); is_(s, 0); pick(s, 'down down down'); is_(s, 1); a, was = off(s, first, 1)
    s = Run('single-again', True, 'S', a); same_start(s.name, s, was); is_(s, 1)
    s.turn('C'); check(f'{s.name}: C has its own mode', s.mode() != 2, (s.mode(), s.ours())); s.turn('S'); is_(s, 1); b, was = off(s, a, 1, was=was)
    s = Run('single-original', STOCK, 'S', b); same_start(s.name, s, was)
    check(f'{s.name}: single point, nothing of ours', s.mode() == 2 and not follows(s), s.mode())
    s.keys('menu'); s.keys('right down menu down ' * 3); s.keys('back back'); c, was = off(s, b, 1)
    s = Run('single-after-original', True, 'S', c); same_start(s.name, s, was); is_(s, 1); pick(s, 'up up up'); is_(s, 0); d, was = off(s, c, 0)
    s = Run('single-off', True, 'S', d); same_start(s.name, s, was); is_(s, 0)

    s = Run('single-custom', True, 'S', a); before = s.state()['custom']; film = s.c.read(KEPT, LENGTH)
    s.keys('menu down down down right down menu'); s.keys('down ' * 14 + 'right right menu'); s.c.run(4000, s.stops)          # another film simulation, to EDIT/SAVE CUSTOM SETTING, C1, SAVE CURRENT SETTINGS
    s.keys('back'); s.c.run(3000, s.stops); s.keys('down'); s.c.screenshot('store-single-custom-ask'); s.keys('menu'); s.c.run(3000, s.stops)
    now = s.state()['custom']; changed = [i for i, (x, y) in enumerate(zip(before, now)) if x != y]
    check(f'{s.name}: C1 saved, at once, and nothing in C2 to C7', bool(changed) and changed[-1] < 0x100 and bool(s.called(PROGRAM)), changed)
    s.keys('back back back'); s.c.run(1500, s.stops); is_(s, 1)
    for n in 2, 1:
        old = s.c.read(0x119287c, LENGTH); s.keys('menu'); s.c.screenshot(f'store-single-custom-{n}-menu'); s.keys(('up ' if n == 2 else '') + 'right' + (' down' if n == 2 else ' up')); s.c.screenshot(f'store-single-custom-{n}'); s.keys('menu back back'); s.c.run(1500, s.stops)
        check(f'{s.name}: C{n} called', s.c.read(0x119287c, LENGTH) != old, [hex(i) for i, (x, y) in enumerate(zip(old, s.c.read(0x119287c, LENGTH))) if x != y][:12]); is_(s, 1)
    e, was = off(s, a, 1, MAY + [(0x3e20000, 0x3e60000)]); check(f'{s.name}: the record of C1 to C7 is right', records.good(records.newest(e['flash'], 'custom')[1]))
    s = Run('single-custom-again', True, 'S', e); same_start(s.name, s, was); is_(s, 1)

    for value in 2, 0x80, 0xff:
        f = {'flash': dict(a['flash']), 'chip': list(a['chip'])}; at, r, _ = records.newest(f['flash'], 'settings')
        r = bytearray(r); r[records.MAIN + IN_S] = value; records.write(f['flash'], at, records.seal(r))
        s = Run(f'single-{value:02x}', True, 'S', f); check(f'{s.name}: a normal start, no reset, nothing written', not s.log and byte(s)[0] == value, (s.log, byte(s))); is_(s, 0, value)
        if value == 0xff: pick(s, 'down down down'); is_(s, 1); off(s, f, 1)

RELEASE = 0xd03
def release():
    """The byte of AF-S ON RELEASE (menu/page.S): 0 as the factory leaves it, 2 and 4 from the page ULTRATRACK; anything else is stored as it is and means the same as 0."""
    first = load('body')
    new = files.symbols('page')['HIGHEST']; there, back = 'down ' * (new // 2), 'up ' * (new // 2)                # the last of the list
    def now(s): return [s.c.word(a + RELEASE, 'B') for a in (KEPT, 0x119287c, 0x1193fa0)]
    def is_(s, value): check(f'{s.name}: {value}', now(s) == [value] * 3, now(s))
    def pick(s, moves): s.keys('menu left down right ' + 'down ' * 16 + 'right right'); s.keys(moves); s.c.screenshot(f'store-{s.name}-list'); s.keys('menu back back back'); s.c.run(1500, s.stops)
    def off(s, old, value, may=MAY, was=None):
        f = s.off()
        if s.saved: saved(s.name, s, f)
        else: check(f'{s.name}: nothing chosen, so no new record', bool(was) and records.newest(old['flash'], 'settings') == records.newest(f['flash'], 'settings'))
        compare(s.name, old, f, may); there = records.newest(f['flash'], 'settings')[1][records.MAIN + RELEASE]; check(f'{s.name}: stored', there == value, there); return f, s.saved or was
    s = Run('release', True, 'S', first); at_start = s.state(); is_(s, 0); pick(s, there); is_(s, new); a, was = off(s, first, new)
    print('settings changed', [(hex(o), x, y) for o, (x, y) in enumerate(zip(at_start['settings'], was['settings'])) if x != y])
    s = Run('release-again', True, 'S', a); same_start(s.name, s, was); is_(s, new); b, was = off(s, a, new, was=was)
    s = Run('release-original', STOCK, 'S', b); same_start(s.name, s, was); is_(s, new); s.keys('menu'); s.keys('right down menu down ' * 3); s.keys('back back'); c, was = off(s, b, new)
    s = Run('release-after-original', True, 'S', c); same_start(s.name, s, was); is_(s, new); pick(s, back); is_(s, 0); d, was = off(s, c, 0)
    s = Run('release-off', True, 'S', d); same_start(s.name, s, was); is_(s, 0)

    s = Run('release-custom', True, 'S', a); before = s.state()['custom']
    s.keys('menu down down down right down menu'); s.keys('down ' * 14 + 'right right menu'); s.c.run(4000, s.stops)          # as in single()
    s.keys('back'); s.c.run(3000, s.stops); s.keys('down menu'); s.c.run(3000, s.stops)
    changed = [i for i, (x, y) in enumerate(zip(before, s.state()['custom'])) if x != y]
    check(f'{s.name}: C1 saved, at once, and nothing in C2 to C7', bool(changed) and changed[-1] < 0x100 and bool(s.called(PROGRAM)), changed)
    s.keys('back back back'); s.c.run(1500, s.stops); is_(s, new)
    for n in 2, 1:
        old = s.c.read(0x119287c, LENGTH); s.keys('menu'); s.keys(('up ' if n == 2 else '') + 'right' + (' down' if n == 2 else ' up')); s.keys('menu back back'); s.c.run(3000, s.stops)
        check(f'{s.name}: C{n} called', s.c.read(0x119287c, LENGTH) != old); is_(s, new)
    off(s, a, new, MAY + [(0x3e20000, 0x3e60000)])

    for value in 1, 3, 0x80, 0xff:
        f = {'flash': dict(a['flash']), 'chip': list(a['chip'])}; at, r, _ = records.newest(f['flash'], 'settings')
        r = bytearray(r); r[records.MAIN + RELEASE] = value; records.write(f['flash'], at, records.seal(r))
        s = Run(f'release-{value:02x}', True, 'S', f); check(f'{s.name}: a normal start, no reset, nothing written', not s.log and now(s)[0] == value, (s.log, now(s)))
        if value == 0xff: pick(s, 'down'); is_(s, 2); off(s, f, 2)              # the cursor began at MOVE POINT

LOG = 0x191
def log():
    """The byte of SAVE LOG TO CARD (docs/card-log.md): 0 is ticked, 1 the factory's."""
    first = load('body'); sym = files.symbols('mod-log')
    def stored(f): return records.newest(f['flash'], 'settings')[1][records.MAIN + LOG]
    def is_(s, value, ours=True):
        n = []; s.stops[sym['run']] = lambda core: n.append(1); s.c.run(1000, s.stops); del s.stops[sym['run']]
        now = [s.c.word(a + LOG, 'B') for a in (KEPT, 0x119287c, 0x1193fa0)]; check(f'{s.name}: {"off" if value else "on"}', now == [value] * 3 and bool(n) == (ours and not value), (now, len(n)))
    def box(s):
        s.keys('menu left down down down down down right down down right' + ' down' * 13 + ' right' + ' down' * 28 + ' menu'); s.c.screenshot(f'store-{s.name}-box'); s.keys('back back back'); s.c.half_press(); s.c.run(400, s.stops); s.c.half_press(False); s.c.run(9000, s.stops)
    def off(s, old, value, was=None):
        f = s.off()
        if s.saved: saved(s.name, s, f)
        else: check(f'{s.name}: nothing chosen, so no new record', bool(was) and records.newest(old['flash'], 'settings') == records.newest(f['flash'], 'settings'))
        compare(s.name, old, f, MAY); check(f'{s.name}: stored', stored(f) == value, stored(f)); return f, s.saved or was
    s = Run('log', True, 'S', first); at_start = s.state(); is_(s, 1); box(s); is_(s, 0); a, was = off(s, first, 0)
    print('settings changed', [(hex(o), x, y) for o, (x, y) in enumerate(zip(at_start['settings'], was['settings'])) if x != y])
    s = Run('log-again', True, 'S', a); same_start(s.name, s, was); is_(s, 0); b, was = off(s, a, 0, was)
    s = Run('log-original', STOCK, 'S', b); same_start(s.name, s, was); is_(s, 0, False); s.keys('menu'); s.keys('right down menu down ' * 3); s.keys('back back'); c, was = off(s, b, 0)
    s = Run('log-after-original', True, 'S', c); same_start(s.name, s, was); is_(s, 0); box(s); is_(s, 1); d, was = off(s, c, 1)
    s = Run('log-off', True, 'S', d); same_start(s.name, s, was); is_(s, 1)

if __name__ == '__main__':
    {'release': release, 'log': log, 'single': single, 'his': his, 'make': make, 'starts': starts, 'damaged': damaged, 'shooting': shooting, 'control': control}[sys.argv[1]]()
    print('failed checks:', failed); sys.exit(bool(failed))
