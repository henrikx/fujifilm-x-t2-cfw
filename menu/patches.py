#!/usr/bin/env python3
"""The changes to firmware 4.41 for a second tracking in the AF MODE lists, in memory only: {address: bytes}. menu/build.sh runs this."""
import json, os, struct
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BUILT = os.environ.get('MENU_BUILT') or os.path.join(ROOT, 'work', 'menu')
SEGMENTS = {0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
SLOT, SLOT_LEN, CHOICE = 0x119287c, 0x1724, 0xd00       # settings: in use, and as confirmed right behind it; the choice in both
DEFAULTS, STORED = 0xf98000, 0x10                       # what a reset copies to +0x10 of the settings
HOOKS = {0x154b700: ('hook_choose', 0xe92d4ff0), 0xbbc924: ('hook_leave', 0xe92d4818), 0x15579ec: ('hook_available', 0xe92d4ff0), 0x1551584: ('hook_effect', 0xe92d4830),
         0x15568d8: ('hook_current', 0xe92d4870), 0x2759098: ('hook_text', 0xe92d4818)}
OWN_TEXT = 0xc61
# The AF MODE lists, {node: (values, rows, the new row)}; node +0x10 values, +0x14 rows of 12 words. MENU button (two), function button, Q menu.
LISTS = {0xea72c4: (0xec94e0, 0xebdcb4, (0, 0xff0006f8, OWN_TEXT)), 0xea7884: (0xec94e0, 0xebdcb4, (0, 0xff0006f8, OWN_TEXT)),
         0xee5a10: (0xeb38b8, 0xe8dac8, (0x4c3, 0, OWN_TEXT, 0, 0xff0005be)), 0xeb1844: (0xea8754, 0xec286c, (0xff000630,))}
ROW, WIDE_ROW, ALL_ROW, END_ROW = 48, 2, 3, 4           # the row of 0xffffffff at the end is never read (the values have their own end): ALL moves there
TAB, TAB_VALUES, TAB_ROWS, TAB_LEN = 0xecdd44, 0xea098c, 0xe93460, 16                  # AF/MF SETTING, whose rows get ours behind them (page.S)
LIST_OF = 0xbf6014, 0xe52db004
SHOWN = 0x13dd5ec, 0xeb05d45c                     # the value beside a row
FROM = 0x1534050, 0xebd87826                      # every change of what is shown: from which list
STOCK_VALUES = struct.pack('<10I', 2, 0, 3, 0, 0, 0, 7, 0, 0x7ffffffe, 0)

def symbols(name='menu'):
    with open(os.path.join(BUILT, name + '.sym')) as f:
        return {name: int(a, 16) for a, _, name in map(str.split, f)}

def segments():
    out = {}
    for base, name in SEGMENTS.items():
        with open(os.path.join(ROOT, 'work', name), 'rb') as f:
            out[base] = f.read()
    return out

def original(d, address, n):
    base = max(b for b in d if b <= address)
    return d[base][address - base:address - base + n]

def page(sym, code):
    """The code of page.S with the firmware's own rows of AF/MF SETTING in its places."""
    d, out = segments(), bytearray(code)
    for name, at, n in ('tab_values', TAB_VALUES, 8), ('tab_rows', TAB_ROWS, ROW):
        k = sym[name] - sym['CODE']
        if any(out[k:k + n * TAB_LEN]):
            raise ValueError(f'{name} is not empty')
        out[k:k + n * TAB_LEN] = original(d, at, n * TAB_LEN)
    return bytes(out)

def page_changes(sym, d):
    """AF/MF SETTING gets our tables, and the list of a number, the value beside a row and what is left our hooks."""
    if original(d, TAB + 0x10, 8) != struct.pack('<II', TAB_VALUES, TAB_ROWS) or original(d, TAB_VALUES + 8 * TAB_LEN, 4) != struct.pack('<I', 0x7ffffffe) or any(original(d, at, 4) != struct.pack('<I', was) for at, was in (LIST_OF, SHOWN, FROM)):
        raise ValueError('unexpected AF/MF SETTING')
    jump = lambda at, to, how: struct.pack('<I', how << 24 | (sym[to] - at - 8) // 4 & 0xffffff)
    return {TAB + 0x10: struct.pack('<II', sym['tab_values'], sym['tab_rows']), LIST_OF[0]: jump(LIST_OF[0], 'hook_list', 0xea), SHOWN[0]: jump(SHOWN[0], 'hook_shown', 0xeb), FROM[0]: jump(FROM[0], 'hook_from', 0xeb)}

def patches():
    sym, d = symbols(), segments()
    with open(os.path.join(BUILT, 'menu.bin'), 'rb') as f:
        out = {sym['CODE']: f.read()}
    if any(original(d, sym['CODE'], len(out[sym['CODE']]))):
        raise ValueError('the place for the code is not empty in the image')
    if os.path.exists(os.path.join(BUILT, 'page.bin')):
        own = symbols('page')
        with open(os.path.join(BUILT, 'page.bin'), 'rb') as f:
            out |= {own['CODE']: page(own, f.read())} | page_changes(own, d)
    return out | changes(sym, d)

def changes(sym, d):
    """Without the code itself, which can also be elsewhere (all/)."""
    out = {}
    for at, (name, old) in HOOKS.items():
        if original(d, at, 4) != struct.pack('<I', old):
            raise ValueError(f'unexpected instruction at {at:#x}')
        out[at] = struct.pack('<I', 0xea << 24 | (sym[name] - at - 8) // 4 & 0xffffff)
    for node, (values, rows, own) in LISTS.items():
        every_row = original(d, rows, 5 * ROW)
        if original(d, node + 0x10, 8) != struct.pack('<II', values, rows) or original(d, values, 40) != STOCK_VALUES or every_row[END_ROW * ROW:] != b'\xff' * ROW:
            raise ValueError(f'unexpected list at {node:#x}')
        out[node + 0x10] = struct.pack('<I', sym['values'])
        out[rows + ALL_ROW * ROW] = struct.pack('<12I', *own, *[0] * (12 - len(own))) + every_row[ALL_ROW * ROW:END_ROW * ROW]
    return out

if __name__ == '__main__':
    with open(os.path.join(BUILT, 'patch.json'), 'w') as f:
        json.dump({'symbols': symbols(), 'patch': {hex(a): b.hex() for a, b in patches().items()}}, f)
