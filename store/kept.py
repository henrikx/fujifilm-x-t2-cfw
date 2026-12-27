#!/usr/bin/env python3
"""Power off and on again in the emulator with the same flash and the same power chip registers.

The emulator starts every X-T2 with a new flash. Here the state of a fresh board is taken before the first instruction (a CBOR file), the parts
that keep their content without power are replaced by the ones of the board that was switched off, and the state is put back. Nothing else
is carried over, no memory. Runs in the container, like emulator/camera.py."""
import collections, hashlib, struct

def decode(b):
    """CBOR, as much of it as the emulator writes: numbers, bytes, text, lists, maps, simple values."""
    def item(i):
        kind, small = b[i] >> 5, b[i] & 31; i += 1
        if small < 24: n = small
        elif small <= 27: w = 1 << small - 24; n = int.from_bytes(b[i:i + w], 'big'); head = b[i:i + w]; i += w
        elif small == 31: n = None
        else: raise ValueError(f'byte {b[i - 1]:#x} at {i - 1}')
        if kind == 0: return n, i
        if kind == 1: return -1 - n, i
        if kind in (2, 3):
            if n is None: raise ValueError('pieces of text')
            return (bytes(b[i:i + n]) if kind == 2 else str(b[i:i + n], 'utf-8')), i + n
        if kind in (4, 5):
            out = []
            while n is None or len(out) < n * (kind - 3):
                if n is None and b[i] == 0xff: i += 1; break
                x, i = item(i); out.append(x)
            return (out if kind == 4 else Map(zip(out[::2], out[1::2]))), i
        if kind == 7 and small in (20, 21, 22): return {20: False, 21: True, 22: None}[small], i
        if kind == 7 and small == 27: return struct.unpack('>d', head)[0], i
        if kind == 7 and small == 26: return struct.unpack('>f', head)[0], i
        if kind == 7 and small == 25: return struct.unpack('>e', head)[0], i
        raise ValueError(f'kind {kind} {small} at {i}')
    x, end = item(0)
    if end != len(b): raise ValueError(f'{len(b) - end} bytes left')
    return x

class Map(dict): pass

def encode(x):
    out = []
    def head(kind, n):
        if n < 24: out.append(bytes([kind << 5 | n]))
        else:
            k = next(k for k in range(4) if n < 1 << (8 << k)); out.append(bytes([kind << 5 | 24 + k]) + n.to_bytes(1 << k, 'big'))
    def item(x):
        if x is None or x is True or x is False: out.append({None: b'\xf6', True: b'\xf5', False: b'\xf4'}[x])
        elif isinstance(x, int): head(0, x) if x >= 0 else head(1, -1 - x)
        elif isinstance(x, (bytes, bytearray)): head(2, len(x)); out.append(bytes(x))
        elif isinstance(x, str): t = x.encode(); head(3, len(t)); out.append(t)
        elif isinstance(x, float): out.append(b'\xfb' + struct.pack('>d', x))
        elif isinstance(x, dict):
            head(5, len(x))
            for k, v in x.items(): item(k); item(v)
        else:
            head(4, len(x))
            for v in x: item(v)
    item(x)
    return b''.join(out)

FLASH, SERIAL = 'xpp-flash', 'xpp-serial'
SWITCH = 0x60                           # register of the power chip: bit 0 is 1 with the power switch OFF, 0x10 with it ON
HEADER = 0x50                           # the 16 bytes in front of the settings live in this chip, not in flash
SWITCH_LINE = (0, 2)                    # the chip pulls it low when something changed

def edit(c, change, only_look=False):
    """change({kind: [states of its devices]}) in place, before the first instruction or later. State of a device: a map as the emulator saves it."""
    d = decode(c.b.checkpoint().to_bytes())
    blobs, found = d['blobs'], {}
    used = collections.Counter()        # devices with the same state share one; the archive may hold none that nobody uses
    def walk(node):
        used.update([node['state'], *node['blobs']])
        if node['kind'] in (FLASH, SERIAL):
            blob = blobs[node['state']]; state = decode(blob['data'])
            found.setdefault(node['kind'], []).append(state); nodes.append((node, state))
        for child in node.get('children', ()): walk(child)
    nodes = []; walk(d['root']); before = [encode(s) for _, s in nodes]
    change(found)
    if only_look: return
    for (node, state), old in zip(nodes, before):
        new = encode(state)
        if new != old:
            if used[node['state']] > 1:
                used[node['state']] -= 1; blobs.append(None); node['state'] = len(blobs) - 1
            blobs[node['state']] = Map(sha256=list(hashlib.sha256(new).digest()), data=new)
    c.b.restore_checkpoint(c.b.checkpoint().from_bytes(encode(d)))

def chip(states):
    return next(s for s in states[SERIAL] if s['peer'] is not None)

def take(c):
    """What stays without power: the changed 4 KB pieces of the flash {number: bytes} and the registers of the power chip."""
    out = {}
    def look(states):
        out['flash'] = {k: bytes(v) for k, v in states[FLASH][0]['aperture_contents']['overlay'].items()}
        out['chip'] = list(chip(states)['peer'])
    for core in (0, 1): c.b.instruction_points(core, [])        # a run that ended with the supply off leaves them
    edit(c, look, only_look=True)
    return out

def put(c, kept):
    """Into a board that has not run yet. The start is one by the power switch, like the emulator's own."""
    def change(states):
        states[FLASH][0]['aperture_contents']['overlay'] = Map(kept['flash'])
        new, old = chip(states), kept['chip']
        new['peer'][:SWITCH] = old[:SWITCH]
    edit(c, change)

def switch(c, on):
    """The power switch turned while the camera is on."""
    def change(states): chip(states)['peer'][SWITCH] = 0x10 if on else 0x11
    edit(c, change); c.pin(SWITCH_LINE, False)
