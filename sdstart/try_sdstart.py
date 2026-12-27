#!/usr/bin/env python3
"""The programs check, install and remove, and our daily card, in the emulated camera: emulator/python.sh sdstart/try_sdstart.py [part of a case's name]
Every case starts on a flash of its own and lists all commands that change flash (docs/sd-start.md). About 5 s a case. Prints "bad: n" last.
The emulated X-T2 has no boot ROM, so what the ROM or the starter would load is put into memory; that way itself is in start.py."""
import json, os, random, struct, sys
wanted, sys.argv = sys.argv[1:], ['x', 'none']
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sdstart', 'card', 'emulator', 'store')]
import kept, try_card as T
import cards as K
from kept import FLASH, Map
PIECE, PAGE, END = 0x1000, 0x100, 0x40000                               # up to END: block 0, the loader, our starter
BIT_PAGE = 0
STATES, RESULTS = ('stock', 'installed', 'removed', 'half', 'unknown', 'unreadable', 'other rom'), ('', 'good', 'refused', 'battery', 'failed')
SET_PIN, GREEN, RED, BATTERY_PLACE, SEND, READ, LEVEL, T_S2 = 0xc57580, 0xa000c, 0xa000b, 0x122e8cd, 0xc59ee4, 0xc5aea8, 0xc83dcc, (0, 1)          # LEVEL: asks how full the battery is. T_S2: the shutter button pressed fully
STARTER = K.read(K.BUILD, 'stub.bin')
PAGES = [K.STUB + at for at in range(0, len(STARTER), PAGE)]
STOCK = K.card.flash()[:END]
BIT = struct.pack('<I', K.NEW)
WRITES = PAGES + [BIT_PAGE]                                             # what `install` sends, in this order

def with_(block, at, data):
    return block[:at] + data + block[at + len(data):]
BEFORE_BIT = with_(STOCK, K.STUB, STARTER)
INSTALLED = with_(BEFORE_BIT, K.REDIRECT, BIT)
OFF = struct.pack('<I', 0xea000000)
REMOVED = with_(INSTALLED, K.STUB, OFF)

def steps():
    """Flash after each page that `install` writes."""
    out = [STOCK]
    for at in PAGES: out.append(with_(out[-1], at, STARTER[at - K.STUB:][:PAGE]))
    return out + [INSTALLED]

def torn(before, after, seed):
    """The supply went in the middle of a page: any part of the bits that should become 0 did."""
    r = random.Random(seed)
    return bytes(b if a == b else a & (b | r.getrandbits(8)) for a, b in zip(before, after))

def allowed(at):
    return K.STUB <= at < K.STUB + len(STARTER) or K.REDIRECT <= at < K.REDIRECT + 4

class Run:
    def __init__(s, boot, block=STOCK, ms=17000, battery=True, skip=(), store=None, off=False, unsure=None, use=False, seen=None):
        """store: {4 KB piece: bytes} elsewhere in flash, e.g. in the settings. off: the power switch at the end.
        unsure: (at, bit), read as 1 every other time until its page is written again. use: menu, a picture and playback before the end.
        seen: (program, what its `first_look` saw): there is no ROM here, and that function itself runs in the ROM model (tests/test_sdstart.py, FirstLook).
        skip: {function of the firmware: what it answers instead of doing its work}, a fault of the flash itself."""
        s.t, s.pins = T.Start(boot), []
        c, start = s.t.c, {k: block[k * PIECE:(k + 1) * PIECE] for k in range(END // PIECE) if block[k * PIECE:(k + 1) * PIECE] != STOCK[k * PIECE:(k + 1) * PIECE]} | (store or {})
        kept.edit(c, lambda st: st[FLASH][0]['aperture_contents'].update(overlay=Map(start)))
        s.t.stops[SET_PIN] = lambda core: s.pins.append((c.ms, c.reg(core, 'r0'), int(c.reg(core, 'r1') == 1)))
        for at, answer in dict(skip).items(): s.t.stops[at] = lambda core, answer=answer: (c.b.reg_write(core, '{"Arm32":{"R":0}}', answer), c.b.reg_write(core, '"Pc"', c.reg(core, 'lr')))
        if seen:
            at = K.symbols(seen[0]); s.t.stops[at['first_look']] = lambda core: (c.write(at['seen'], struct.pack('<6I', *seen[1])), c.b.reg_write(core, '"Pc"', c.reg(core, 'lr')))
        if battery: s.t.stops[LEVEL] = lambda core: c.write(BATTERY_PLACE, b'\0')     # the emulated power chip says that there is no battery at all: 0 is the one in the body
        if unsure:
            reads, sent = [0], []
            def read(core):
                to, at, n, back = c.reg(core, 'r0'), c.reg(core, 'r1') - 0xf0000000, c.reg(core, 'r2'), c.reg(core, 'lr')
                if sent or not 0x24000 <= back < 0x28000: return
                data = bytearray(block[at:at + n]); reads[0] += 1
                if at <= unsure[0] < at + n and reads[0] % 2: data[unsure[0] - at] |= 1 << unsure[1]
                c.write(to, bytes(data)); c.b.reg_write(core, '{"Arm32":{"R":0}}', 0); c.b.reg_write(core, '"Pc"', back)          # 0: read
            s.t.stops[READ], s.t.stops[SEND] = read, lambda core: sent.append(1)
        while c.ms < ms:
            s.t.run(250)
        if use:
            s.t.key('menu', 'back'); c.half_press(); s.t.run(800); c.pin(T_S2, False); s.t.run(1200); c.pin(T_S2, True); c.half_press(False); s.t.run(4000); s.t.key('play'); s.t.run(3000)
        if off:
            kept.switch(c, False); s.t.run(4000)
        def look(st):
            d = st[FLASH][0]
            s.after, s.read = {k: bytes(v) for k, v in d['aperture_contents']['overlay'].items()}, d['aperture_reads']['ranges']
        kept.edit(c, look, only_look=True)
        s.commands = [r for r in json.loads(c.b.device_records()) if 'flash' in r['name']]
        s.block = b''.join(s.after.get(k, STOCK[k * PIECE:(k + 1) * PIECE]) for k in range(END // PIECE))
        s.elsewhere = {k: v for k, v in s.after.items() if k >= END // PIECE} == (store or {})
        s.only = all(a == b or allowed(at) for at, (a, b) in enumerate(zip(block, s.block)))
        s.failure = c.b.failure()
        try: s.report = bytes(c.b.card_read('sd', '/RESULT.TXT')).decode()
        except Exception: s.report = None
        s.written = [(r['name'].split('flash ')[1].split()[0], r['offset'], r['size']) for r in s.commands]
        s.sums = [s.count(at) for at in (K.REDIRECT, K.STUB)]
    def count(s, at): return struct.unpack_from('<I', s.block, at)[0]
    def state(s, name):
        at = K.symbols(name)['told']; since, block, result, wrote, done, waiting, busy = (s.t.c.word(at + 4 * k) for k in range(7))
        return (STATES[block], RESULTS[result], wrote) if done else ('not done', '', wrote)
    def lamp(s):
        """The last four seconds in quarters: g, r, o or -."""
        end, out = int(s.t.c.ms) // 250, ''
        for q in range(end - 17, end - 1):
            level = {pin: next((v for ms, p, v in reversed(s.pins) if p == pin and ms < q * 250 + 200), 0) for pin in (GREEN, RED)}
            out += '-gro'[level[GREEN] + 2 * level[RED]]
        return out
    def text(s): return s.t.c.read(0x64fbd4, 14).decode('utf-16le', 'replace').strip()

def program(name):
    return K.read(K.OUT, K.PROGRAMS[name], 'ffboot.bin')

KNOWN = K.RAN, 0, K.ROM_SUM, K.ROM_SUM, 1, 250 * 476190

def cases():
    """name: (program, arguments, (block before, result), pages written, block after or None for unchanged)"""
    every, out = steps(), {}
    other, word = with_(STOCK, 0x1000, STARTER), lambda w: struct.pack('<I', w)                   # `other`: a starter in another place
    strange = {'one other bit in block 0': with_(STOCK, 0x300, bytes([STOCK[0x300] ^ 1])), 'something behind the starter': with_(STOCK, 0x35000, b'\0'), 'something behind block 0': with_(STOCK, 0x5000, b'\0'),
               'another change of the same word': with_(STOCK, K.REDIRECT, word(0xe380e000)), 'the way by 0x1d8': with_(STOCK, 0x1d8, word(0x1a7ffffb)),
               'the way by 0x1c0 and 0x210': with_(with_(other, 0x210, word(0xe59ffdec)), 0x1c0, word(0xe59f0040)),
               'the way by 0x1c0, without its last bit': with_(other, 0x210, word(0xe59ffdec)), 'ours and another way': with_(INSTALLED, 0x1d8, word(0x1a7ffffb)),
               'another starter': with_(with_(STOCK, K.STUB, bytes(range(200)) * 10), K.REDIRECT, BIT), 'end of the empty part': with_(STOCK, END - 1, b'\x7f')}
    known = {'stock': STOCK, 'installed': INSTALLED, 'removed': REMOVED, 'half': every[5]}
    for k, b in known.items(): out[f'check on {k}'] = 'check', dict(block=b), (k, ''), [], None
    for k, b in strange.items():
        for p in ('check', 'install', 'remove'): out[f'{p} on {k}'] = p, dict(block=b), ('unknown', '' if p == 'check' else 'refused'), [], None
    out['install on stock'] = 'install', {}, ('installed', 'good'), WRITES, INSTALLED
    out['install on installed'] = 'install', dict(block=INSTALLED), ('installed', 'good'), [], None
    out['install on removed'] = 'install', dict(block=REMOVED), ('removed', 'refused'), [], None
    out['remove on installed'] = 'remove', dict(block=INSTALLED), ('removed', 'good'), [K.STUB], REMOVED
    out['remove on stock'] = 'remove', {}, ('stock', 'good'), [], None
    out['remove on removed'] = 'remove', dict(block=REMOVED), ('removed', 'good'), [], None
    for k, b in {'half': every[5], 'half, nothing but a torn first page': torn(every[0], every[1], 9), 'half, the last bit without the first page': with_(INSTALLED, K.STUB, torn(STOCK[K.STUB:][:PAGE], STARTER[:PAGE], 8)),
                 'half, the last page torn': with_(INSTALLED, PAGES[-1], torn(every[-3][PAGES[-1]:][:PAGE], every[-2][PAGES[-1]:][:PAGE], 7))}.items():
        first = bytes(x if n < 4 else x & y if n < 16 else y for n, (x, y) in enumerate(zip(OFF + STARTER[4:16], b[K.STUB:][:16])))
        out[f'remove on {k}'] = 'remove', dict(block=b), ('removed', 'good'), [K.STUB], with_(b, K.STUB, first)
        out[f'check after remove on {k}'] = 'check', dict(block=with_(b, K.STUB, first)), ('removed', ''), [], None
        out[f'install after remove on {k}'] = 'install', dict(block=with_(b, K.STUB, first)), ('removed', 'refused'), [], None
    name = {len(PAGES) + 1: 'the last bit'}
    for n in range(1, len(every)):
        what = name.get(n, f'page {n}')
        if n < len(every) - 1: out[f'install after power cut behind {what}'] = 'install', dict(block=every[n]), ('installed', 'good'), WRITES[n:], INSTALLED
        if n < len(every) - 1: out[f'install after power cut within {what}'] = 'install', dict(block=torn(every[n - 1], every[n], n)), ('installed', 'good'), WRITES[n - 1:], INSTALLED
    for n in (1, 7, len(PAGES)): out[f'check after power cut within step {n}'] = 'check', dict(block=torn(every[n - 1], every[n], n)), ('half', ''), [], None
    for what, block, at, page in ('the last bit', INSTALLED, (K.REDIRECT + 3, 1), BIT_PAGE), ('the starter', BEFORE_BIT, (K.STUB + 8, 0), K.STUB):
        out[f'check, {what} read differently each time'] = 'check', dict(block=block, unsure=at), ('half', ''), [], None
        out[f'remove, {what} read differently each time'] = 'remove', dict(block=block, unsure=at), ('removed', 'good'), [K.STUB], with_(block, K.STUB, OFF)
        out[f'install, {what} read differently each time'] = 'install', dict(block=block, unsure=at), ('installed', 'good'), [page] + [BIT_PAGE] * (page != BIT_PAGE), INSTALLED
    out['check, a byte of Fujifilm read differently each time'] = 'check', dict(unsure=(0x300, next(b for b in range(8) if not STOCK[0x300] >> b & 1))), ('unreadable', ''), [], None
    out['install, a byte of Fujifilm read differently each time'] = 'install', dict(unsure=(0x300, next(b for b in range(8) if not STOCK[0x300] >> b & 1))), ('unreadable', 'refused'), [], None
    out['install without battery level'] = 'install', dict(battery=False, ms=30000), ('stock', 'battery'), [], None
    out['remove without battery level'] = 'remove', dict(block=INSTALLED, battery=False, ms=30000), ('installed', 'battery'), [], None
    out['install, writing says it failed'] = 'install', dict(skip={SEND: 1}), ('stock', 'failed'), [], None
    out['install, writing does nothing and says good'] = 'install', dict(skip={SEND: 0}), ('stock', 'failed'), [], None
    out['install, flash cannot be read'] = 'install', dict(skip={READ: 0}), ('unreadable', 'refused'), [], None
    roms = {'another ROM': (*KNOWN[:2], 1, 1, *KNOWN[4:]), 'ROM read as right only the first time': (*KNOWN[:3], 1, *KNOWN[4:]), 'ROM read as right only the second time': (*KNOWN[:2], 1, *KNOWN[3:]),
            'MMU was on at the ROM': (K.RAN, 1, *KNOWN[2:]), 'ROM never looked at': (0,) * 6, 'ROM, look not finished': (0, *KNOWN[1:])}
    for what, seen in roms.items():
        for k in ('stock', 'installed', 'half'):
            for p in ('check', 'install'):
                if k == 'stock' or what == 'another ROM': out[f'{p} on {k}, {what}'] = p, dict(block=known[k], seen=seen), ('other rom', '' if p == 'check' else 'refused'), [], None
    out['remove on installed, whatever ROM'] = 'remove', dict(block=INSTALLED), ('removed', 'good'), [K.STUB], REMOVED
    out['check, card file not accepted'] = 'check', dict(seen=(*KNOWN[:4], 0, 4100 * 476190)), ('stock', ''), [], None
    settings = {k: random.Random(k).randbytes(PIECE) for k in (0x3e00000 >> 12, 0x3f00000 >> 12, 0x3fff000 >> 12)}
    out['install, power switch off after'] = 'install', dict(off=True), ('installed', 'good'), WRITES, INSTALLED
    for p in 'install', 'remove': out[f'{p}, other parts of flash filled'] = p, dict(store=settings, block=STOCK if p == 'install' else INSTALLED), ('installed', 'good') if p == 'install' else ('removed', 'good'), WRITES if p == 'install' else [K.STUB], INSTALLED if p == 'install' else REMOVED
    for k, b in known.items():                                                                  # the camera's own firmware and our daily file, with block 0 in every state
        out[f'own start, block 0 {k}'] = None, dict(block=b, ms=16500), None, [], None
    out['own firmware used, then switched off'] = None, dict(block=INSTALLED, ms=16500, use=True, off=True), None, [], None
    out['daily card, power switch off after'] = 'daily', dict(block=INSTALLED, off=True, ms=16500), None, [], None
    return out

def run(name, case):
    p, more, state, pages, after = case
    boot = T.loader_from_flash() if p is None else K.read(K.OUT, '6-daily', 'ffboot.bin') if p == 'daily' else program(p)
    if p in ('check', 'install'): more = more | {'seen': (p, more.get('seen', KNOWN))}
    r = Run(boot, **more)
    before = more.get('block', STOCK)
    got = r.state(p) if state else None
    lamp = r.lamp() if state else ''
    wrong = [w for w, bad in {
        'state': state and got[:2] != state, 'commands': r.written != [('program', at, PAGE) for at in pages], 'block 0': r.block != (after or before), 'other bytes': not r.only, 'elsewhere in flash': not r.elsewhere,
        'report': r.report != (report(got[0], more['seen'][1]) if p == 'check' else None),
        'failure': r.failure != 'null', 'not started': not any(a == hex(T.APPLICATION) for _, _, a, _ in r.t.log), 'somebody reads what we change': p in (None, 'daily') and any(a < 0x20000 and b > K.USED or a < END and b > K.STUB or a < K.REDIRECT + 4 and b > K.REDIRECT for a, b in r.read),
        'lamp': state and not more.get('off') and not right_lamp(p, got, lamp)}.items() if bad]
    print(f'{"BAD " + ", ".join(wrong) if wrong else "good":6s} {name:52s} {" ".join(map(str, got)) if got else "started":28s} {r.text() if state else "":8s} {lamp} {len(r.written)} pages', flush=True)
    return dict(name=name, bad=wrong)

def report(state, seen):
    text = dict(zip(STATES, ('STOCK', 'SD-ON', 'SDOFF', 'HALF ', 'OTHER', 'READ?', 'ROM? ')))[state]
    rom = seen[0] == K.RAN and not seen[1] & 5 and seen[2] == seen[3] == K.ROM_SUM
    return f'FLASH: {text}\r\nBOOT ROM: {"KNOWN, " if rom else "NOT KNOWN, STOP, "}{seen[2]:08X} {seen[3]:08X} {seen[1]:08X}\r\nCARD: FILE {"" if seen[4] else "NOT "}ACCEPTED, {seen[5] // 476190:04} MS\r\nFLASH CHIP, MAKER: 00000020\r\n'

def right_lamp(p, got, lamp):
    if p == 'check' and got[0] == 'other rom': return lamp in {('rrrr----' * 3)[k:k + 16] for k in range(8)}
    if p == 'check':
        n = STATES.index(got[0]) + 1
        return lamp.count('g') == n and lamp.count('r') == 0 if n < 5 else lamp in ('r-' * 8, '-r' * 8)
    if got[1] == 'good': return lamp == 'g' * 16 if p == 'install' else lamp.count('-') == 2 and lamp.count('g') == 14
    return lamp == {'refused': 'r' * 16}.get(got[1]) or got[1] == 'battery' and lamp in {('ggggrrrr' * 3)[k:k + 16] for k in range(8)} or got[1] == 'failed' and lamp in ('r-' * 8, '-r' * 8)

if __name__ == '__main__':
    done = [run(n, c) for n, c in cases().items() if all(w in n for w in wanted)]
    print('bad:', sum(bool(d['bad']) for d in done))
