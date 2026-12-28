#!/usr/bin/env python3
"""The firmware map: what the documents, mods/, the linker scripts and our code say about an address or a word (docs/tool-map.md). Nothing is kept by hand: all is read from the files.

  tools/map 0x10cd5e0            an address (also inside something: 0x10cd692)
  tools/map "raw recording"      words
  tools/map --near 0x189d91c     the known addresses around it
  tools/map --code 0x189d91c     also who calls it, what it calls, and its first lines (tools/fn.py)
  tools/map --room [BUILD]       code and memory of each part, and the changed words, from the built files (work/.../ffboot.bin beside them)
More: --all (no limit), -n 20, --also BRANCH (its docs and code too, by git)
"""
import ast, bisect, glob, hashlib, io, json, os, pickle, re, struct, subprocess, sys, tarfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(ROOT, 'work', 'tool-map', 'cache')
SEGMENTS = (0x40000, 113382, 'first part'), (0xb51000, 4584284, 'main part'), (0x13d4000, 7168000, 'second segment'), (0x24b7000, 8007636, 'menus and ui')
HEX = re.compile(r'(?<![\w+])0x([0-9a-fA-F]{3,8})\b')
MARK = re.compile(r'\[([A-Z]{1,2}\d?(?:, ?[A-Z]{1,2}\d?)*|seen on the camera|assumed)\]')
USUAL = {'R': 'read in the code', 'E': 'seen in the emulator', 'U': 'run in Unicorn', 'I': 'inferred', 'A': 'assumed', 'S': 'suspected', 'assumed': 'assumed', 'seen on the camera': 'seen on the camera'}
SOURCES = '.c', '.h', '.S', '.ld', '.py', '.json'

# ---- what is in the files

class Fact:
    """One address (or number) in one place. name: '' if the place gives none; mark: how sure, in the words of that page; kind: only where the place says so."""
    __slots__ = 'at', 'name', 'text', 'where', 'mark', 'kind', 'section'
    def __init__(s, at, text, where, name='', mark='', kind='', section=''):
        s.at, s.name, s.text, s.where, s.mark, s.kind, s.section = at, name, text, where, mark, kind, section
    def __getstate__(s): return tuple(getattr(s, k) for k in s.__slots__)
    def __setstate__(s, t):
        for k, v in zip(s.__slots__, t): setattr(s, k, v)

def blocks(text):
    """(line number, section, text): a paragraph, a point of a list, a row of a table or a line of code each."""
    out, section, fence, open_ = [], '', False, False
    for n, line in enumerate(text.split('\n'), 1):
        s = line.strip()
        if s.startswith('```'):
            fence, open_ = not fence, False
        elif fence:
            out.append([n, section, line])
        elif not s:
            open_ = False
        elif s.startswith('#'):
            section, open_ = s.lstrip('# '), False
            out.append([n, section, s])
        elif open_ and not re.match(r'[-*+|>] |\||\d+\. |\*\*', s):
            out[-1][2] += '\n' + s
        else:
            out.append([n, section, s])
            open_ = s[0] != '|'
    return [tuple(b) for b in out]

def legend(text):
    """What the marks of a page mean, by the page itself."""
    out = {}
    for _, _, t in blocks(text)[:30]:
        found = re.findall(r'\*{0,2}\[([A-Z]{1,2}\d?)\]\*{0,2}:? ([a-z][^.;,\[(*]{2,60})', t.replace('\n', ' '))
        if len(found) > 1 and re.search('assumed|read|confirmed', t):
            for k, v in found:
                out.setdefault(k, v.strip())
    return out

def sentence(text, a, b):
    """The part of the text around a to b that belongs together: (start, end)."""
    if text.startswith('|'):
        return 0, len(text)
    cuts = [0, *(m.end() for m in re.finditer(r'[.;](?:\*\*)?(?: \[[A-Z, ]+\]\.?)?\s+(?=[A-Z*`\[(])', text)), len(text)]
    k = bisect.bisect_right(cuts, a) - 1
    return cuts[min(k, len(cuts) - 2)], next(c for c in cuts if c >= b)

def mark_for(text, a, b, means):
    lo, hi = sentence(text, a, b)
    found = [m for m in MARK.finditer(text) if m[1].split(',')[0].strip() in means]
    inside = [m for m in found if lo <= m.start() < hi]
    best = next((m for m in inside if m.start() >= b), inside[-1] if inside else None)
    own = best is not None
    if not own and found and not re.search(r'\w', text[found[-1].end():]):        # a mark that ends the point or paragraph may be meant for all of it
        best = found[-1]
    if best:
        return '; '.join(f'[{k}] {means[k]}' for k in map(str.strip, best[1].split(',')) if k in means) + ('' if own else ' (mark of the paragraph, not of this sentence)')
    return ''

def short(text, a=0, b=0, width=260):
    """A piece of the text with a to b in it, in one line."""
    lo, hi = sentence(text, a, b) if b else (0, len(text))
    if hi - lo > width:
        lo2 = max(lo, a - width // 2); hi2 = min(hi, lo2 + width); lo2 = max(lo, hi2 - width)
        return ('...' if lo2 > lo else '') + ' '.join(text[lo2:hi2].split()) + ('...' if hi2 < hi else '')
    return ' '.join(text[lo:hi].split())

def from_doc(path, text):
    """(facts, lines, ranges): lines for the search by words, (where, section, text); ranges: (from, to, where, text)."""
    means, facts, lines, ranges = USUAL | legend(text), [], [], []
    for n, section, t in blocks(text):
        lines.append((f'{path}:{n}', section, t))
        seen = set()
        for m in HEX.finditer(t):
            at = int(m[1], 16)
            to = re.match(r'`? ?(?:-|to) ?`?0x([0-9a-f]{5,8})\b', t[m.end():m.end() + 20])
            if to and at < int(to[1], 16):
                ranges.append((at, int(to[1], 16), f'{path}:{n}', short(t, m.start(), m.end())))
            if at in seen or at in (0xffff, 0xffffff, 0xffffffff):
                continue
            seen.add(at)
            before = t[max(0, m.start() - 30):m.start()]
            kind = 'flash' if re.search(r'\bflash(?: at| address| offset|,)? \(?`?$', before) else ''
            named = re.search(r'`([A-Za-z_]\w{3,})`? \(`?$', before)
            mark = mark_for(t, m.start(), m.end(), means)
            facts.append(Fact(at, short(t, m.start(), m.end()), f'{path}:{n + t[:m.start()].count(chr(10))}', named[1] if named else '', mark, kind, section))
    return facts, lines, ranges

def is_word(v):
    """An instruction, not an address."""
    return 0x10000000 <= v < 0xf0000000

def from_mod(path, text):
    try:
        d = json.loads(text)
    except ValueError:
        return []
    out = []
    for kind in 'hooks', 'functions', 'values':
        for name, v in d.get(kind, {}).items():
            at = v.get('at', v.get('is'))
            line = text[:text.find(f'"{name}"')].count('\n') + 1
            out.append(Fact(at if isinstance(at, int) else int(at, 16), v.get('what', '') + (f' (calls {v["to"]})' if 'to' in v else ''), f'{path}:{line}', name, '', {'hooks': 'hook', 'functions': 'function', 'values': 'value'}[kind]))
    return out

def from_code(path, text):
    """Facts of C, assembler, linker scripts and Python: each line with an address, and the name it gets there."""
    out = []
    for n, line in enumerate(text.split('\n'), 1):
        if '0x' not in line:
            continue
        s = line.strip()
        comment = re.search(r'(?:/\*+|//|(?<!["\'&])#(?!define))\s*(.*?)\s*(?:\*/|$)', s)
        names = {}
        m = re.match(r'#\s*define\s+(\w+)', s)
        if m:
            found = HEX.findall(s.split('/*')[0])
            names = {int(found[0], 16): m[1]} if found else {}
        elif path.endswith('.ld'):
            names = {int(v, 16): k for k, v in re.findall(r'(\w+) = 0x([0-9a-f]+)', s)}
        elif path.endswith('.py'):
            m = re.match(r'([A-Za-z_][\w, ]*?) = (.+)', s)
            if m:
                left, right = [x.strip() for x in m[1].split(',')], [x.strip() for x in m[2].split('#')[0].split(',')]
                names = {int(v, 16): k for k, v in zip(left, right) if re.fullmatch(r'0x[0-9a-f]+', v)}
            for at, name in re.findall(r"0x([0-9a-f]+): \((?:0x[0-9a-f]+, )?'(\w+)'", s):
                names[int(at, 16)] = 'hook ' + name
            if m and len(HEX.findall(s)) and not names and "'hook_" in s:           # SQUARE = 0x24f8df0, (words)
                names = {int(HEX.search(s)[1], 16): 'hook ' + m[1]}
            m = m or re.match(r'()', s)
        for at in dict.fromkeys(int(x, 16) for x in HEX.findall(s)):
            if at < 0x10000 and at not in names or is_word(at):
                continue
            name, kind = names.get(at, ''), ''
            if name.startswith('hook '):
                name, kind = name[5:], 'hook'
            k = s.lower().find(f'{at:x}')
            what = comment[1] if comment and name and len(comment[1]) > 3 else short(s, k, k + 1, 200) if len(s) > 200 else s
            out.append(Fact(at, what, f'{path}:{n}', name, '', kind))
    return out

def read(path, text):
    name = path.split(':')[-1]
    if name == 'docs/tool-map.md':                                    # its addresses are examples
        return [], [], []
    if name.endswith('.md'):
        return from_doc(path, text)
    if re.fullmatch(r'mods/\w+/[\w-]+\.json', name):
        return from_mod(path, text), [], []
    if name.endswith('.json') or name.startswith('mods/') and name.endswith('test.c') or name in ('tools/fwmap.py', 'emulator/find_setting.py', 'tests/test_fwmap.py', 'tests/test_find_setting.py'):
        return [], [], []
    return from_code(path, text), [], []

# ---- the index, made anew when a file has changed

def files():
    out = {}
    for folder, folders, names in os.walk(ROOT):
        rel = os.path.relpath(folder, ROOT)
        folders[:] = sorted(d for d in folders if not d.startswith('.') and d not in ('work', 'ref', 'firmware', '__pycache__', 'ghidra', 'helper'))          # helper/ knows nothing of the firmware's inside
        for n in sorted(names):
            if n.endswith((*SOURCES, '.md')):
                with open(os.path.join(folder, n), errors='replace') as f:
                    out[os.path.normpath(os.path.join(rel, n))] = f.read()
    return out

def branch(ref):
    """The files of a branch that are not the same here."""
    data = subprocess.run(['git', '-C', ROOT, 'archive', ref], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        return {m.name: t.extractfile(m).read().decode(errors='replace') for m in t if m.isfile() and m.name.endswith((*SOURCES, '.md')) and not m.name.startswith('helper/')}

def functions():
    """Where the decompiled functions begin: tools/cq.py."""
    try:
        sys.path.insert(0, HERE)
        import cq
        return sorted(cq.F)
    except OSError:
        return []

class Map:
    def __init__(s, texts, starts=()):
        s.facts, s.lines, s.ranges, s.starts = {}, [], [], list(starts)
        for path, text in texts.items():
            facts, lines, ranges = read(path, text)
            s.lines += lines; s.ranges += ranges
            for f in facts:
                s.facts.setdefault(f.at, []).append(f)
        s.known = sorted(a for a in s.facts if a >= 0x10000)

    def function(s, at):
        """The start of the decompiled function around an address, or None."""
        k = bisect.bisect_right(s.starts, at) - 1
        return s.starts[k] if k >= 0 and at - s.starts[k] < 0x8000 and any(a <= at < a + n and a <= s.starts[k] for a, n, _ in SEGMENTS) else None

    def kind(s, at):
        facts = s.facts.get(at, [])
        said = {f.kind for f in facts} - {''}
        out = ['hook'] if 'hook' in said else []
        if at < 0x10000:
            return ', '.join(out + sorted(said - {'hook', 'function', 'flash'})) or 'number or offset, not an address of the memory'
        part = next((name for a, n, name in SEGMENTS if a <= at < a + n), None)
        start = s.function(at)
        if start == at:
            out.append(f'function in the {part}')
        elif at < 0x40000:
            out.append('our file ffboot.bin')
        elif 0x170000 <= at < 0x1e0000:
            out.append('our working memory')
        elif part:
            out.append(f'in the {part}' + (f', by its place in or behind function {start:#x}' if start and at % 4 == 0 else ''))
        elif at >= 0xf0000000:
            out.append('register')
        else:
            out.append('data in memory')
        return ', '.join(out + sorted(said & {'flash', 'value'}))

    def users(s, at):
        return sorted({owner(f.where) for f in s.facts.get(at, [])} - {'', 'tests', 'emulator', 'sim', 'tools'})

    def near(s, at, n=12):
        return sorted(sorted((a for a in s.known if a != at), key=lambda a: abs(a - at))[:n])

    def base(s, at, reach=0x4000):
        """The nearest known data in front of an address that has a name: what it may be a part of."""
        k = bisect.bisect_right(s.known, at)
        return next((a for a in reversed(s.known[max(0, k - 40):k]) if a < at and at - a < reach and any(f.name for f in s.facts[a])), None)

    def words(s, terms):
        """The lines with these words, the best first: (points, how many words, where, section, text, place). Names count, too."""
        terms = [t.lower() for t in terms.split()]
        pat = [re.compile(r'(?<![a-z])' + re.escape(t)) for t in terms]
        phrase, found = ' '.join(terms), []
        for where, section, text in s.lines:
            low = text.lower()
            k = [p.search(low) for p in pat]
            if not any(k):
                continue
            head = sum(bool(p.search(section.lower())) for p in pat)
            have = sum(bool(a) or bool(p.search(section.lower())) for a, p in zip(k, pat))
            points = 10 * have + 6 * (phrase in low) + 2 * head + 2 * bool(HEX.search(text)) + bool(MARK.search(text)) - 3 * bool(re.search('/ideas', where))
            found.append((points, have, where, section, text, next(m for m in k if m).start()))
        for facts in s.facts.values():
            for f in facts:
                if f.where.split(':')[-2].endswith('.md') or not f.name:
                    continue
                low = (f.name + ' ' + f.text).lower().replace('_', ' ')
                have = sum(bool(p.search(low)) for p in pat)
                if have:
                    found.append((10 * have + 6 * (phrase in low) + 1 - 8 * (owner(f.where) == 'tests'), have, f.where, '', f'{f.name} {f.at:#x}: {f.text}', 0))
        most = max((x[1] for x in found), default=0)
        return sorted((x for x in found if x[1] == most), key=lambda x: (-x[0], x[2])), most, len(terms)

def owner(where):
    """The part of our code a place belongs to; '' for a document."""
    p = where.split(':')[-2].split('/')
    return '' if p[-1].endswith('.md') else p[1] if p[0] in ('mods', 'ultratrack') and len(p) > 2 else p[0]

def load(also=None):
    texts = files()
    if also:
        texts |= {f'{also}:{k}': v for k, v in branch(also).items() if texts.get(k) != v}
    with open(os.path.abspath(__file__), 'rb') as f:
        h = hashlib.sha1(f.read())
    for k, v in sorted(texts.items()):
        h.update(k.encode() + b'\0' + v.encode(errors='replace') + b'\0')
    c = os.path.join(ROOT, 'work', 'c')
    h.update(repr([(n, os.stat(os.path.join(c, n)).st_mtime_ns) for n in sorted(os.listdir(c))] if os.path.isdir(c) else 0).encode())
    file = os.path.join(CACHE, h.hexdigest()[:20] + '.pickle')
    try:
        with open(file, 'rb') as f:
            return pickle.load(f)
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError):
        pass
    m = Map(texts, functions())
    try:                                                    # in the emulator's container work/ can only be read
        os.makedirs(CACHE, exist_ok=True)
        for old in glob.glob(os.path.join(CACHE, '*.pickle')):
            if time.time() - os.path.getmtime(old) > 86400:
                os.remove(old)
        with open(f'{file}.{os.getpid()}', 'wb') as f:
            pickle.dump(m, f, 5)
        os.replace(f'{file}.{os.getpid()}', file)
    except OSError:
        pass
    return m

# ---- what is shown

def rank(f):
    doc = f.where.split(':')[-2].endswith('.md')
    sure = next((k for k, w in enumerate(('camera', 'emulator', 'run', 'read', 'confirmed')) if w in f.mark), 6)
    return (not f.name if not doc else 2, (owner(f.where) in ('tests', 'sim', 'emulator')) + 2 * bool(re.search('/ideas', f.where)), sure, f.where)

def line(f, name=True):
    return f'- {f.where}' + (f' {f.name}:' if f.name and name else '') + (f' ({f.section[:50]})' if f.section else '') + f' {f.text}' + (f'  <{f.mark}>' if f.mark else '  <not marked how sure>' if '.md:' in f.where else '')

def names(m, at):
    """'NAME' or, if places disagree, all names with their place."""
    out = {}
    for f in sorted(m.facts.get(at, []), key=rank):
        if f.name:
            out.setdefault(f.name, []).append(f.where)
    return out

def label(m, at):
    """One short line about an address, for lists and for tools/find-setting."""
    n = names(m, at)
    if n:
        return next(iter(n))
    facts = sorted(m.facts.get(at, []), key=rank)
    return facts[0].text[:100] if facts else ''

def show(m, at, limit):
    print(f'{at:#x}  {m.kind(at)}')
    n = names(m, at)
    if n:
        print('names: ' + ', '.join(f'{k} ({v[0]}{f" and {len(v) - 1} more" if len(v) > 1 else ""})' for k, v in list(n.items())[:6]) + ('   <- different names' if len({k.lower().replace('_', '') for k in n}) > 1 else ''))
    for name in n:
        others = [a for a in m.known if a != at and any(f.name == name and owner(f.where) in {owner(w) for w in n[name]} - {'tests'} for f in m.facts[a])]
        if others and len(name) > 6:
            print(f'  {name} is also the name of', ', '.join(map(hex, others[:4])))
    if m.users(at):
        print('in the code of: ' + ', '.join(m.users(at)))
    facts, seen = [], set()
    for f in sorted(m.facts.get(at, []), key=rank):
        if (f.name, f.text) not in seen:
            seen.add((f.name, f.text)); facts.append(f)
    docs = [f for f in facts if '.md:' in f.where]
    code = [f for f in facts if '.md:' not in f.where]
    k = max(limit - len(docs), min(3, limit))
    for f in code[:k] + docs[:limit - min(k, len(code))]:
        print(line(f))
    left = len(facts) - min(len(facts), limit)
    if left > 0:
        print(f'  {left} places more: --all')
    if len(facts) < 3 and at >= 0x10000:
        base = m.base(at)
        if base:
            off = f'+{at - base:#x}'
            print(f'may be {off} of {label(m, base)} ({base:#x})')
            hits = [x for x in m.lines if re.search(re.escape(off) + r'\b', x[2]) and (f'{base:#x}' in x[2] or f'{base:#x}' in x[1])] or [x for x in m.lines if re.search(re.escape(off) + r'\b', x[2])][:3]
            for where, section, text in hits[:4]:
                k = re.search(re.escape(off) + r'\b', text)
                print(f'- {where} ' + short(text, k.start(), k.end()))
        inside = sorted((b - a, a, b, *x) for a, b, *x in m.ranges if a < at < b and b - a <= 0x200000)
        for _, a, b, where, text in inside[:2]:
            print(f'inside {a:#x}-{b:#x}: {where} {text}')
        if not facts:
            print('nothing known at just this address; the nearest:'); near(m, at, 6)

def near(m, at, n):
    for a in m.near(at, n):
        f = sorted(m.facts[a], key=rank)[0]
        print(f'  {a:#x} ({a - at:+#x}) {f.name + ": " if f.name else ""}{f.text[:120]}  {f.where}')

def search(m, words, limit):
    found, most, asked = m.words(words)
    if most < asked and found:
        print(f'no line has all {asked} words; with {most} of them:')
    if not found:
        print('nothing found')
    for points, have, where, section, text, k in found[:limit]:
        print(f'- {where}' + (f' ({section[:60]})' if section and not text.startswith('#') else '') + ' ' + short(text, k, k + 1))
    if len(found) > limit:
        print(f'  {len(found) - limit} places more: --all, or more words')

# ---- the room

def elf(data):
    """{name: (address, size, takes place in the file)} of an ELF file's sections that are in memory."""
    off, size, n, names_at = struct.unpack_from('<I', data, 32)[0], *struct.unpack_from('<3H', data, 46)
    s = [struct.unpack_from('<10I', data, off + k * size) for k in range(n)]
    text = data[s[names_at][4]:]
    return {text[x[0]:text.index(b'\0', x[0])].decode(): (x[3], x[5], x[1] != 8) for x in s if x[2] & 2 and x[5]}

def target(at, word, following=None):
    """Where a changed word jumps to, or None."""
    if word == 0xe51ff004:
        return following
    if word >> 24 in (0xea, 0xeb, 0xfa, 0xfb):
        return at + 8 + ((word & 0xffffff ^ 0x800000) - 0x800000) * 4 + (2 if word >> 24 == 0xfb else 0) & 0xffffffff

def rows(data):
    """The table of changes in our file: [(address, old word, new word)]."""
    n = struct.unpack_from('<3I', data)[2]
    return [struct.unpack_from('<3I', data, 12 + 12 * k) for k in range(n)]

def builds():
    found = [os.path.dirname(p) for pattern in ('all*', 'card-*/all*') for p in glob.glob(os.path.join(ROOT, 'work', pattern, 'follower.elf'))]
    mods = [os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, 'mods', '*', 'ours.ld'))]
    have = lambda b: sum(os.path.exists(os.path.join(b, f'mod-{x}.bin')) for x in mods) - sum(1 for p in glob.glob(os.path.join(b, 'mod-*.bin')) if os.path.basename(p)[4:-4] not in mods)
    return sorted(found, key=lambda b: (have(b), b.endswith('-long'), os.path.getmtime(os.path.join(b, 'follower.elf'))))

def git(*a): return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout

def elsewhere(scripts, here):
    """Places that mods have on other branches and not here: [(from, to, mod, 'CODE' or 'STATE', [branch])]. scripts: {(branch, mod): text of its ours.ld}; here: {mod: text}."""
    found = {}
    for (b, name), text in sorted(scripts.items()):
        at = lambda t: dict(re.findall(r'(\w+) = (0x[0-9a-f]+)', t))
        v, ours = at(text), at(here.get(name, ''))
        for k in 'CODE', 'STATE':
            if k in v and k + '_END' in v and (v[k], v[k + '_END']) != (ours.get(k), ours.get(k + '_END')):
                found.setdefault((int(v[k], 16), int(v[k + '_END'], 16), name, k), []).append(b)
    return sorted((*k, b) for k, b in found.items())

def of_branches():
    """Of the branches with something that is not on this one."""
    out, have = {}, git('rev-parse', '--abbrev-ref', 'HEAD').strip()
    for b in git('for-each-ref', '--no-merged', 'HEAD', '--format=%(refname:short)', 'refs/heads').split():
        for p in git('ls-tree', '-r', '--name-only', b, '--', 'mods').split('\n') if b != have else ():
            if p.endswith('/ours.ld'):
                out[b, p.split('/')[-2]] = git('show', f'{b}:{p}')
    return out

def taken(others, a, b):
    """What to say behind a free place."""
    hit = [f'{name} {max(a, lo):#x}-{min(b, hi):#x} (branch {on[0]}' + (f' and {len(on) - 1} more' if len(on) > 1 else '') + ')' for lo, hi, name, _, on in others if lo < b and a < hi]
    return ' TAKEN elsewhere: ' + ', '.join(hit) if hit else ''

def room(m, build=None, limit=40):
    if not build:
        all_ = builds()
        if not all_:
            sys.exit('no build found in work/: all/build.sh')
        build = all_[-1]
    if not (os.path.isfile(os.path.join(build, 'ffboot.bin')) and glob.glob(os.path.join(build, '*.elf'))):
        sys.exit(f'{build}: no build (ffboot.bin with the .elf files beside it)')
    data = lambda n: open(os.path.join(build, n), 'rb').read()
    here = {os.path.basename(os.path.dirname(p)): open(p).read() for p in glob.glob(os.path.join(ROOT, 'mods', '*', 'ours.ld'))}
    others = [o for o in elsewhere(of_branches(), here) if not os.path.exists(os.path.join(build, f'mod-{o[2]}.bin'))]
    print(f'built {time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(os.path.join(build, "ffboot.bin"))))}: {os.path.relpath(build, ROOT)}')
    places, syms, code, memory = {}, [], [], []
    for file in sorted(glob.glob(os.path.join(build, '*.elf'))):
        name = os.path.basename(file)[:-4]
        sections = elf(data(name + '.elf'))
        sym = {n: int(a, 16) for a, _, n in map(str.split, data(name + '.sym').decode().splitlines())}
        places[name] = sym
        for n, (at, size, filled) in sections.items():
            end = next((sym[k + '_END'] for k, v in sym.items() if v == at and k + '_END' in sym), None)
            (code if filled else memory).append((at, size, end, name if n in ('.text', '.state') else f'{name} {n[1:]}'))
            if filled:
                syms.append((at, at + size, name, sorted((v, k) for k, v in sym.items() if at <= v < at + size and k not in ('CODE', 'STATE'))))
    boot = data('ffboot.bin')
    if 'early' in places:
        t = places['early']['TABLE']
        size = 12 + 12 * len(rows(boot[t:]))
        code.append((t, size, places['early']['TABLE_END'], 'table of changes'))
    for title, what in ('code', code), ('memory', memory):
        what.sort()
        print(f'{title:14} from      to         given   used   free')
        for k, (at, size, end, name) in enumerate(what):
            following = what[k + 1][0] if k + 1 < len(what) else None
            if end and following and following < end and at < following:              # the follower's place ends where the first mod begins
                end = following
            print(f'  {name:17} {at:#9x} {(end or at + size):#9x} {(end or at + size) - at:7} {size:6} ' + (f'{end - at - size:6}' + taken(others, at + size, end) if end else '     ?'))
    work = places.get('early', {})
    if 'WORK' in work:
        inside = sorted((a, a + s) for a, s, _, _ in memory if work['WORK'] <= a < work['WORK_END'])
        gaps, at = [], work['WORK']
        for a, b in [*inside, (work['WORK_END'],) * 2]:
            gaps += [(a - at, at)] if a - at >= 1024 else []
            at = max(at, b)
        print('  unused pieces of the working memory (some belong to a part above, and the last word of a part is its mark): ' + ', '.join(f'{n} at {a:#x}{taken(others, a, a + n)}' for n, a in sorted(gaps, reverse=True)[:5]))
    if others:
        print('  mods of other branches, not in this build: ' + '; '.join(f'{name} {what.lower()} {lo:#x}-{hi:#x} ({", ".join(on)})' for lo, hi, name, what, on in others))
    print('  other work that is not in a mod or not committed is not seen here: ask before taking free room')
    for p in sorted(glob.glob(os.path.join(ROOT, 'mods', '*', 'ours.ld'))):
        name = os.path.basename(os.path.dirname(p))
        with open(p) as f:
            v = dict(re.findall(r'(\w+) = (0x[0-9a-f]+)', f.read()))
        if f'mod-{name}' not in places:
            print(f'  mods/{name} is not in this build: code ' + '-'.join(v.get(k, '?') for k in ('CODE', 'CODE_END')) + ', memory ' + '-'.join(v.get(k, '?') for k in ('STATE', 'STATE_END')))
        elif any(int(v[k], 16) != places[f'mod-{name}'].get(k, int(v[k], 16)) for k in v):
            print(f'  mods/{name}: ours.ld has other places than this build')
    if 'early' in places:
        by, all_rows = {}, rows(boot[t:])
        new = {a: w for a, _, w in all_rows}
        for at, _, word in all_rows:
            to = target(at, word, new.get(at + 4))
            hit = next((x for x in syms if to is not None and x[0] <= (to & ~1) < x[1]), None)
            if hit:
                sym = [k for v, k in hit[3] if v & ~1 <= to & ~1]
                by.setdefault(hit[2], []).append(f'{at:#x} {sym[-1] if sym else ""}')
            elif not (new.get(at - 4) == 0xe51ff004):
                who = [o for o in m.users(at) if o != 'store'] or m.users(m.base(at, 0x400) or 0)
                by.setdefault(('/'.join(who) or 'others') + ', words', []).append(f'{at:#x}')
        print('changed places in the firmware:')
        for name, what in sorted(by.items(), key=lambda x: x[0]):
            k = 6 if limit < 1000 else 1000
            print(f'  {name} ({len(what)}): ' + ', '.join(what[:k]) + (f', {len(what) - k} more (--all)' if len(what) > k else ''))

def main(a):
    def value(flag, default=None):
        if flag not in a:
            return default
        k = a.index(flag); v = a[k + 1] if k + 1 < len(a) else sys.exit(f'{flag} what?'); del a[k:k + 2]
        return v
    if not a or '-h' in a or '--help' in a:
        return print(__doc__.strip())
    limit, m = int(value('-n', 8)), load(value('--also'))
    if '--all' in a:
        a.remove('--all'); limit = 10 ** 9
    if '--room' in a:
        a.remove('--room')
        return room(m, a[0] if a else None, limit)
    flags = [x for x in a if x in ('--near', '--code')]
    rest = [x for x in a if x not in flags]
    if [x for x in rest if x.startswith('--')] or not rest:
        sys.exit('unknown: ' + ' '.join(a) + ', see tools/map --help')
    text = ' '.join(rest)
    if not re.fullmatch(r'0x[0-9a-fA-F]+|[0-9a-fA-F]{6,8}', text):
        return search(m, text, limit)
    at = int(text, 16)
    if '--near' in flags:
        print(f'{at:#x}  {m.kind(at)}'); return near(m, at, 12 if limit == 8 else min(limit, 200))
    show(m, at, limit)
    start = m.function(at)
    if start:
        fn = lambda *x: subprocess.run([sys.executable, os.path.join(HERE, 'fn.py'), *x], capture_output=True, text=True).stdout
        if '--code' in flags:
            print(fn('-c', hex(start)).strip()[:900]); print('\n'.join(x[:200] for x in fn(hex(start)).split('\n')[:20]))
        else:
            print(f'its code: tools/map --code {at:#x}')

if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except BrokenPipeError:
        os._exit(0)
