"""Turns card files into recipes that hold none of Fujifilm's bytes (used by make_helper.py only; not in the zip).
No run of LEAST or more bytes that also stands anywhere in the update, unpacked or not, stays in a recipe: such a run becomes a `copy`. 8 bytes are two instructions."""
import os
from xt2helper import recipe
LEAST = 8
KEEP = 40                       # places looked at for the longest copy
SOURCES = ('flash', 'main', 'second')
LARGE = 1 << 24                  # the rescue card's file: whole parts of the update, with a few words of ours

def places(files, sources):
    """{8 bytes: [(source, offset)]} for every window of the files that also stands in a source."""
    want = {}
    for data in files:
        for i in range(len(data) - LEAST + 1): want[data[i:i + LEAST]] = None
    for b in range(256): want.pop(bytes([b]) * LEAST, None)     # runs of one byte are filled, not copied
    for name in SOURCES:
        data = sources[name]
        for i in range(len(data) - LEAST + 1):
            w = data[i:i + LEAST]
            if w in want:
                have = want[w]
                if have is None: want[w] = [(name, i)]
                elif len(have) < KEEP: have.append((name, i))
    return {w: p for w, p in want.items() if p}

def same(a, i, b, j):
    """How many bytes are the same from a[i] and b[j] on."""
    n, step = 0, 16
    while a[i + n:i + n + step] == b[j + n:j + n + step] and i + n + step <= len(a) and j + n + step <= len(b):
        n += step; step = min(step * 2, 1 << 20)
    while step:
        if i + n + step <= len(a) and j + n + step <= len(b) and a[i + n:i + n + step] == b[j + n:j + n + step]: n += step
        else: step >>= 1
    return n

def run(data, at):
    n = 1
    while at + n < len(data) and data[at + n] == data[at]: n += 1
    return n

def steps(data, found, sources):
    out, own, i = [], bytearray(), 0
    def flush():
        if own: out.append(['o', own.hex()]); own.clear()
    while i < len(data):
        n = run(data, i)
        if n >= LEAST: flush(); out.append(['f', data[i], n]); i += n; continue
        there = found.get(data[i:i + LEAST])
        if there:
            n, name, at = max((same(data, i, sources[name], at), name, at) for name, at in there)
            flush(); out.append(['c', name, at, n]); i += n; continue
        own.append(data[i]); i += 1
    flush()
    return out

def pieces(data, parts, sources):
    """[(at, end, step or None)] of a large file whose make-up is known: what is simply a part of the update or a run of one byte, and the rest, None. parts: [(at, source, offset, length)] in order."""
    out, at = [], 0
    for to, name, off, n in list(parts) + [(len(data), None, 0, 0)]:
        while at < to:
            k = len(data[at:to]) - len(data[at:to].lstrip(data[at:at + 1]))
            out.append((at, at + k, ['f', data[at], k]) if k >= LEAST else (at, to, None)); at = out[-1][1]
        while at < to + n:
            k = min(same(data, at, sources[name], off + at - to), to + n - at)
            if k < LEAST:                                       # a changed word: go on behind it
                k = 1
                while at + k < to + n and same(data, at + k, sources[name], off + at + k - to) < LEAST: k += 1
                out.append((at, at + k, None))
            else: out.append((at, at + k, ['c', name, off + at - to, k]))
            at += k
    return out

def recipes(files, sources, say=print, parts=()):
    """{sha256: recipe} for the files. parts: what the large one is made of. Each recipe is tried, and our own bytes are looked for in the update once more, whatever `steps` believes."""
    distinct = {recipe.sha(d): d for d in files}
    say('Looking for what also stands in the update: about a minute ...')
    big = {k: pieces(d, parts, sources) for k, d in distinct.items() if len(d) >= LARGE}
    found = places([d for k, d in distinct.items() if k not in big] + [distinct[k][a:b] for k in big for a, b, one in big[k] if one is None], sources)
    made = {}
    for k, d in distinct.items():
        made[k] = {'size': len(d), 'sha256': k, 'steps': [s for a, b, one in big[k] for s in ([one] if one else steps(d[a:b], found, sources))] if k in big else steps(d, found, sources)}
        if recipe.build(made[k], sources) != d: raise recipe.Bad('a recipe does not give its file')
    own = {bytes.fromhex(s[1]) for r in made.values() for s in r['steps'] if s[0] == 'o'}
    if any(run(o, i) >= LEAST for o in own for i in range(len(o))) or places(own, sources): raise recipe.Bad("bytes of Fujifilm's are left in a recipe")
    say(f'Our own bytes: {sum(map(len, own))}, the longest run {max(map(len, own), default=0)}. None of {LEAST} in a row also stands in the update.')
    return made

def read(folder, names=recipe.NAMES):
    """These files of a built card folder, checked against its SHA256SUMS."""
    files = {}
    for name in names:
        with open(os.path.join(folder, name), 'rb') as f: files[name] = f.read()
    sums = dict(reversed(line.split()) for line in files['SHA256SUMS'].decode().splitlines())
    if sums != {n: recipe.sha(files[n]) for n in names if n != 'SHA256SUMS'}: raise recipe.Bad(f'{folder}: the files do not fit SHA256SUMS')
    if sums['ffsys.bin'] != recipe.FFSYS_SHA: raise recipe.Bad('ffsys.bin is not the one of the X-T2')
    return files
