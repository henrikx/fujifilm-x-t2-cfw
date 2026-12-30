#!/usr/bin/env python3
"""work/all/ffboot.bin and ffsys.bin: the files of card/ with all our patches in them (docs/port.md). all/build.sh runs this.

parts()    {name: (address, bytes)} of our own code
regions()  [(start, end, name)] where they are
changes()  [{address: (old word, new word)}] for the main part, the second code segment and the menus, every old word read from the official firmware
"""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('card', 'menu', 'afmode', 'mods')]
BUILT = os.environ.get('ALL_BUILT') or os.path.join(ROOT, 'work', 'all')       # or another build of all/build.sh
os.environ['LONG_FILE'] = str(int(BUILT.rstrip('/').endswith('-long')))         # for card/make.py: the size of the file
import af_mode, hooks as mod_hooks, make as card, patches as menu
PARTS = 'early', 'menu', 'af_mode', 'follower', 'square', *(n for n in ('page', 'pixels') if os.path.exists(os.path.join(BUILT, n + '.sym')))       # page: menu/page.S, with the long file; pixels: all/build.sh, PIXELS
STACKS_END = 0x210a0            # of the loader (its list at 0x378)
SEGMENTS = {0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
BRIDGE = 0x13d4f00              # two words in the empty end of the header page of the second segment: from the menus and the ui our code is too far for a jump
MOV_SB_R0 = 0xe1a09000
SQUARE = 0x24f8df0, (0xe3050928, 0xeb9fa910)       # where the ui draws a box: two words, for the same reason
MOVING = 0x24f772c, 0xeb002571                    # where the ui asks whether the boxes move: over the bridge to hook_moving (ultratrack/follow/hooks.S)
CODE_LOADED, UI_LOADED = 0xcf7514, 0xcf75bc
FOLLOWER = {0x189d91c: (0xe5d58000, 'hook_search', 0xea), 0x189e1e0: (0xe59b9008, 'hook_searched', 0xea), 0x1894648: (0xebd16cb0, 'hook_result', 0xeb),
            0x18936b8: (0xebfffc7c, 'on_start', 0xeb), 0x1885260: (0xebffbff0, 'on_press', 0xeb), 0x18853bc: (0xebffbf99, 'hook_rescan', 0xeb),
            0x18b14d4: (0xe92d4ff0, 'hook_choose', 0xea), 0x18ae18c: (0xeb0029e1, 'on_track', 0xeb), 0x17aee20: (0xeb003e86, 'on_window', 0xeb), 0x17728a4: (0xebffdc66, 'on_result', 0xeb),
            0x176db0c: (0xebffefcc, 'on_result', 0xeb), 0x17b72f0: (0xeb014718, 'on_plan', 0xeb),
            0x1769eb8: (0xebd5e5c9, 'hook_one_box', 0xeb), 0x1787bb8: (0xebd56e89, 'hook_one_box', 0xeb), 0x17af4dc: (0xebd4d040, 'hook_one_box', 0xeb),
            0x17af558: (0xebd4d021, 'hook_one_box', 0xeb), 0x17af59c: (0xebd4d010, 'hook_one_box', 0xeb)}

SINGLE = {0x176e144: (0xebffee3e, 'on_single_result', 0xeb), 0x1771c00: (0xebffdf8f, 'on_single_result', 0xeb),
          0x1754364: (0xeb01708c, 'on_end', 0xeb), 0x178dfb0: (0xeb008979, 'on_end', 0xeb), 0x144de5c: (0xebdc0c95, 'on_lever', 0xeb), 0x154f9d8: (0xebdb37b4, 'on_place', 0xeb),
          0x163fe00: (0xebfecaab, 'on_ask', 0xeb), 0x1640004: (0xebffd0a1, 'on_no_focus', 0xeb), 0x1730030: (0xeb00047f, 'on_send', 0xeb),
          0x14e2d24: (0xeb038f2a, 'on_half', 0xeb), 0x14fca00: (0xeb032a0d, 'on_button', 0xeb), 0x1410008: (0xeb04667a, 'on_event', 0xeb),
          0xd322c0: (0xeb002034, 'on_shutter_af', 0xeb)}       # UltraTrack in AF-S, only with the long file (ultratrack/follow/single.c)
PIXELS = {0x15a94c0: (0xebfff000, 'on_list', 0xeb), 0x1677204: (0xeb002ac9, 'on_frame', 0xeb)}       # the bad pixels of PIXEL MAPPING in film (pixels/pixels.c)
FRAME = 0x24f8f90, (0xe3050928, 0xeb9fa8a8)       # where the ui draws the focus point's frame: as SQUARE
MEASURED = {0x1893230: (0xe12fff33, 'hook_handler', 0xeb), 0x188422c: (0xe12fff33, 'hook_event', 0xeb),
            0x1770444: (0xebffe0c0, 'on_request', 0xeb)}       # only in the build that measures
LOCKED = {0xce3da4: 0xe92d48f0, 0xce3f28: 0xe92d4818, 0xce3d40: 0xe92d4878, 0xce457c: 0xe92d4818}       # only in the locked builds: all erasing and writing of flash
# 4K without the battery grip up to 15 minutes, as Full HD, in place of 10: numbers of adjustments in two tables (docs/recording-limit.md, section 5). Not 29:59: a user's camera overheated after about 20
MOVIE = {0x199f570: (0x8e6a, 0x8e86), 0x199f598: (0x8e6c, 0x8e88), 0x199f5c0: (0x8e6e, 0x8e88), 0x199f5e8: (0x8e70, 0x8e86),
         0x1a9c4e4: (0x8e6a, 0x8e86), 0x1a9c51c: (0x8e6c, 0x8e88), 0x1a9c554: (0x8e6e, 0x8e88), 0x1a9c58c: (0x8e6e, 0x8e88)}

SCREEN = 0x24c0378, (0xe12fff30, 0xe3500001)       # where the ui draws a screen: hook_screen of ultratrack/follow/

MODS = [n for n in ('formatguard', 'wifi', 'startwarn', 'log', 'zebra', 'highlight', 'iso') if os.path.exists(os.path.join(BUILT, f'mod-{n}.bin'))]       # docs/mods.md; only in the long file, all/build.sh

WORDS_ONLY = [n for n in ('wifispeed',) if os.path.exists(os.path.join(BUILT, f'mod-{n}.json'))]       # mods without code of their own

IN_THE_FILE = 'log', 'startwarn', 'formatguard', 'wifi'          # mods with their memory in their own part of the file

def read(name):
    with open(os.path.join(BUILT, name), 'rb') as f:
        return f.read()

def symbols(name):
    return {n: int(a, 16) for a, _, n in map(str.split, read(name + '.sym').decode().splitlines())}

def jump(at, to, kind=0xea):
    if not -0x2000000 <= to - at - 8 < 0x2000000:
        raise ValueError(f'{at:#x} to {to:#x} is too far for a jump')
    if to & 1:                                                                      # Thumb code: only a call can change the instruction set
        if kind != 0xeb:
            raise ValueError(f'a jump without return into Thumb code at {to:#x}')
        return 0xfa << 24 | (to - at - 8 & 2) << 23 | (to - at - 8) // 4 & 0xffffff
    return kind << 24 | (to - at - 8) // 4 & 0xffffff

def parts():
    out = {name: (symbols(name)['CODE'], read(name + '.bin')) for name in PARTS}
    at, code = out['follower']                                                      # hook_bridge goes on to the texts of the menus, which are linked later
    k = symbols('follower')['text_hook'] - at
    texts = symbols('mod-startwarn')['hook_warn'] if 'startwarn' in MODS else symbols('mod-log')['hook_log'] if 'log' in MODS else symbols('menu')['hook_text']      # that one goes on there
    out['follower'] = at, code[:k] + struct.pack('<I', texts) + code[k + 4:]
    if 'page' in PARTS:
        out['page'] = out['page'][0], menu.page(symbols('page'), out['page'][1])
    out |= {f'mod-{n}': (symbols(f'mod-{n}')['CODE'], read(f'mod-{n}.bin')) for n in MODS}
    return out

def facts(mod):
    return mod_hooks.load(os.path.join(ROOT, 'mods', mod, 'xt2-441.json'))

def regions():
    """Every place in our part of the file and who has it, from the scripts of the linker, in the order of the addresses: none may touch another."""
    follower, early = symbols('follower'), symbols('early')
    out = [(symbols(n)['CODE'], symbols(n)['CODE_END'], n) for n in (*PARTS, *(f'mod-{n}' for n in MODS)) if n != 'follower']
    mods = [a for a, _, n in out if n.startswith('mod-') and a > follower['CODE']]          # at the end of the follower's place, which ends in front of them then; nothing else gives way
    out += [(follower['CODE'], min([follower['CODE_END'], *mods]), 'follower')]
    out += [(early['TABLE'], early['TABLE_END'], 'table'), (card.CODE, card.CODE_END, 'starter'), (follower['BUILD_SUM'], card.SIZE, 'sums')]
    return sorted(out)

def changes():
    segments = menu.segments()
    main = card.unpack(card.flash(), card.MAIN)                                     # the unpacked files in work/ belong to the official file?
    if card.total(main) != card.symbols()['MAIN_SUM'] or segments[card.MAIN_AT][:len(main)] != main:
        raise SystemExit('the main part is not 4.41')
    word = lambda at: struct.unpack('<I', menu.original(segments, at, 4))[0]
    new = {}
    def put(at, data):
        for k, (w,) in enumerate(struct.iter_unpack('<I', data)):
            if at + 4 * k in new:
                raise ValueError(f'two changes at {at + 4 * k:#x}')
            new[at + 4 * k] = w
    before, af_mode.BUILD = af_mode.BUILD, BUILT                                    # its patches for the code built here
    try:
        af_mode_patches = af_mode.patches()
    finally:
        af_mode.BUILD = before
    for at, data in af_mode_patches[1:]:                                            # the first one is the code
        put(at, data)
    sym = symbols('menu')
    for at, data in menu.changes(sym | {'hook_text': BRIDGE}, segments).items():
        put(at, data)
    for at, data in menu.page_changes(symbols('page'), segments).items() if 'page' in PARTS else ():
        put(at, data)
    put(BRIDGE, struct.pack('<2I', 0xe51ff004, symbols('follower')['hook_bridge']))     # ldr pc, [pc, #-4]
    follower = symbols('follower')
    left_out = mod_hooks.instead({n: facts(n) for n in MODS})                       # where a mod stands in for another one
    for n in (*MODS, *WORDS_ONLY):
        for at, (old, w) in mod_hooks.changes(facts(n), symbols(f'mod-{n}') if n in MODS else {}, jump).items():
            if word(at) != old:
                raise ValueError(f'unexpected word at {at:#x} for {n}')
            if (n, at) not in left_out:
                put(at, struct.pack('<I', w))
        if n not in (*IN_THE_FILE, *WORDS_ONLY) and not follower['ULTRA_LAST'] <= symbols(f'mod-{n}')['STATE'] < symbols(f'mod-{n}')['STATE_END'] <= follower['MARK_3']:
            raise ValueError(f'the memory of {n} is not free')
    for n in (n for n in MODS if n in IN_THE_FILE):
        s = symbols(f'mod-{n}')
        if not s['CODE'] + len(read(f'mod-{n}.bin')) <= s['STATE'] < s['STATE_END'] <= s['CODE_END']:
            raise ValueError(f'the memory of {n} is not in its part of the file')
    if 'log' in MODS and 'zebra' not in MODS:                                       # mods/zebra/ waits through it
        raise ValueError('the log without the mods it reads')
    memory = sorted((symbols(f'mod-{n}')['STATE'], symbols(f'mod-{n}')['STATE_END'], n) for n in MODS)
    if any(a[1] > b[0] for a, b in zip(memory, memory[1:])):
        raise ValueError(f'the memory of a mod is not free: {memory}')
    for at, (old, name, kind) in (FOLLOWER | (MEASURED if 'hook_handler' in follower else {}) | (SINGLE if 'on_place' in follower else {})).items():
        if word(at) != old:
            raise ValueError(f'unexpected instruction at {at:#x}')
        put(at, struct.pack('<I', jump(at, follower[name], kind)))
    for at, (old, name, kind) in PIXELS.items() if 'pixels' in PARTS else ():
        if word(at) != old:
            raise ValueError(f'unexpected instruction at {at:#x}')
        put(at, struct.pack('<I', jump(at, symbols('pixels')[name], kind)))
    for (at, old), name, part in ((SQUARE, 'hook_square', 'square'), (FRAME, 'hook_frame', 'square'), (SCREEN, 'hook_screen', 'follower')):
        if name in symbols(part):
            if tuple(word(at + k) for k in (0, 4)) != old:
                raise ValueError(f'unexpected instruction at {at:#x}')
            put(at, struct.pack('<2I', 0xe51ff004, symbols(part)[name]))
    if word(MOVING[0]) != MOVING[1]:
        raise ValueError(f'unexpected instruction at {MOVING[0]:#x}')
    put(MOVING[0], struct.pack('<I', jump(MOVING[0], BRIDGE, 0xeb)))
    for at, name in (CODE_LOADED, 'code_loaded'), (UI_LOADED, 'ui_loaded'):
        if word(at) != MOV_SB_R0:
            raise ValueError(f'unexpected instruction at {at:#x}')
        put(at, struct.pack('<I', jump(at, symbols('early')[name])))
    for at, (old, w) in MOVIE.items():
        if word(at) != old:
            raise ValueError(f'unexpected word at {at:#x}')
        put(at, struct.pack('<I', w))
    for at, old in LOCKED.items() if 'locked' in symbols('early') else ():
        if word(at) != old:
            raise ValueError(f'unexpected instruction at {at:#x}')
        put(at, struct.pack('<I', jump(at, symbols('early')['locked'])))
    out = [{}, {}, {}]
    for at in sorted(new):
        if new[at] != word(at):
            out[max(k for k, base in enumerate(SEGMENTS) if base <= at)][at] = word(at), new[at]
    return out

def table():
    lists, end = changes(), []
    for c in lists:
        end.append(len(c) + (end[-1] if end else 0))
    return struct.pack('<3I', *end) + b''.join(struct.pack('<3I', at, *words) for c in lists for at, words in c.items())

def build():
    boot, ffsys = card.build()
    out, sym = bytearray(boot), symbols('early')
    own = parts() | {'table': (sym['TABLE'], table())}
    places = regions()
    if places[0][0] < STACKS_END or any(a[1] > b[0] for a, b in zip(places, places[1:])):
        raise ValueError('two in one place: ' + ', '.join(f'{name} {a:#x}-{b:#x}' for a, b, name in places))
    for name, (at, data) in own.items():
        if not any(a == at and at + len(data) <= b for a, b, n in places if n == name) or any(out[at:at + len(data)]):
            raise ValueError(f'no place for {name}')
        out[at:at + len(data)] = data
        print(f'  {name}: {len(data)} bytes at {at:#x}')
    out[card.CALL:card.CALL + 4] = struct.pack('<I', jump(card.CALL, sym['early'], 0xeb))
    if 'measured_text' in symbols('follower'):                      # it adds them up
        first, end = (symbols('follower')[n] for n in ('ALL_CODE', 'ALL_CODE_END'))
        if any(out[end - 4:end]):
            raise ValueError('no room for the sum of our code')
        running, start = bytearray(out[first:end]), card.symbols()      # as it is when the camera runs, but for the square's word, which changes and is not in the sum: the starter has set its mark
        for at, w in (symbols('follower')['SQUARE_WORD'], 0), (start['started'], start['STARTED']):
            running[at - first:at - first + 4] = struct.pack('<I', w)
        out[end - 4:end] = struct.pack('<I', -sum(w for w, in struct.iter_unpack('<I', running)) & 0xffffffff)
    out[-4:] = struct.pack('<I', card.total(out[:-4]))
    return bytes(out), ffsys

if __name__ == '__main__':
    card.save(BUILT, *build())
