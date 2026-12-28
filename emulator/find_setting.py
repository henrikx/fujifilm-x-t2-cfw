#!/usr/bin/env python3
"""Where does the firmware keep a setting, and which code reads it? In the emulated camera, original 4.41 (docs/tool-map.md). Started by tools/find-setting.

  --open "menu left right down right"     the keys from the shooting view to the list of values; its rows are taken one by one
  --value S=switch:S --value C=switch:C   or: what has to be done for each value, in the words below
  --rows 0,2,4    only these rows    --names FINE,NORMAL,...    names for the rows taken, in order    --rounds 3    how often each value at least
  --first "switch:C wait:1000"            before everything else
  --when half | photo        the pictures of the memory while the shutter is half pressed, or after a photo
  --readers half,photo,view,change        who reads and writes the bytes found, during these; SLOW with bytes in a busy place
  --decides photo     which of the bytes found does the firmware obey: each alone gets the byte of another value, a photo is taken, and the files on the card are compared
  --last      the last result again, with --all, or --has ADDRESS: only the kinds with this byte (in one second)
  --at 0x10cd692,...         no search: only the readers of these bytes, with the last value set   --range 0-0x4000000   the memory that is searched   --all
Words: a key (q up down left right menu back play, down:200 for its time in ms), wait:MS, switch:S|C|M, pin:BANK.PIN (a button pressed), half, photo
"""
import collections, json, os, random, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'tools')]

KEYS = 'q', 'up', 'down', 'left', 'right', 'menu', 'back', 'play'
LIST, OPEN = 0x11802c0, 0x1180b20           # the list on screen: node, +8 the row of the cursor, +0x18 how many; 1 while one is open (menu/try_together.py)
LAST = os.path.join(HERE, '..', 'work', 'emu-out', 'last.json')         # work/tool-map/find/ outside: tools/find-setting
COPIES = (0x593e0, 0x594e0), (0xcf2bbc, 0xcf2da0)       # the firmware's own two that copy memory, (to, from, length): first instruction and end. Who called them, and where to, is asked for by itself

# ---- the filter: only numbers, tested with invented pictures

def order(n, rounds, seed=1):
    """The values in mixed order: each at least `rounds` times, twice the same in a row now and then."""
    r = random.Random(seed)
    for _ in range(10000):
        o = [k for _ in range(rounds) for k in r.sample(range(n), n)]
        for _ in range(max(1, len(o) // 5)):
            k = r.randrange(len(o)); o.insert(k, o[k])
        pairs = {(a, b) for a, b in zip(o, o[1:]) if a != b}
        if len(pairs) >= min(n * (n - 1), 2 * n - 2) and not any(o == (o[:p] * len(o))[:len(o)] for p in range(1, len(o) // 2 + 1)):
            return o
    raise ValueError('no order found')

class Found:
    """A byte that follows the value. codes: value -> byte; stale: at which pictures it still had the byte of a value before; late: how many of them."""
    def __init__(s, at, codes, stale):
        s.at, s.codes, s.stale, s.late = at, codes, stale, sum(stale)

def follow(a, values, base):
    """a: pictures x bytes. Each time a byte changes it must get the byte that belongs to the value of that picture; it may miss a change (records that are written by turns)."""
    a, v = np.asarray(a), np.asarray(values)
    places = np.nonzero((a != a[0]).any(0))[0]
    out = []
    for some in np.array_split(places, max(1, len(places) // 200000)):
        b = a[:, some]
        event = np.zeros(b.shape, bool); event[1:] = b[1:] != b[:-1]
        good, codes, seen, stale = np.ones(len(some), bool), {}, np.zeros(len(some), int), np.zeros(b.shape, bool)
        for x in sorted(set(values)):
            here = v == x
            e = event[here]
            any_ = e.any(0)
            low, high = np.where(e, b[here], 255).min(0), np.where(e, b[here], 0).max(0)
            good &= ~any_ | (low == high)
            most = (b[here][:, None] == b[here][None]).sum(1).argmax(0)         # never changed at this value: the byte it had most often there; others count as late
            low = np.where(any_, low, b[here][most, np.arange(len(some))])
            seen += any_
            codes[x] = low
            stale[here] = b[here] != low
        g = np.array([codes[x] for x in codes])
        late, events = stale.sum(0), event.sum(0)
        good &= (g != g[0]).any(0) & (late <= len(v) * 0.6)
        good &= (late == 0) | (seen >= 2) & (events - seen >= 2)
        for k in np.nonzero(good)[0]:
            out.append(Found(base + int(some[k]), {x: int(codes[x][k]) for x in codes}, tuple(map(bool, stale[:, k]))))
    return out

def groups(found):
    """Bytes with the same code for each value together; first small numbers, that tell most values apart, are never late and are kept in most places."""
    by = collections.defaultdict(list)
    for c in found:
        by[tuple(sorted(c.codes.items()))].append(c)
    def rank(g):
        codes = g[0].codes.values()
        return max(codes) > 2 * len(codes) + 2, -len(set(codes)), min(c.late for c in g) > 0, -len(g), g[0].at       # small numbers first: pictures and texts on the screen follow the value, too
    return sorted(by.values(), key=rank)

def turns(group):
    """Pairs of bytes of which one or the other is always right: two records that are written by turns."""
    late, out = [c for c in group if c.late], []
    for c in late:
        other = next((d for d in late if d.at > c.at and not any(x and y for x, y in zip(c.stale, d.stale))), None)
        if other and not any(c.at in p for p in out):
            out.append((c.at, other.at))
    return out

# ---- what is done to the camera

def steps(text):
    out = []
    for w in text.split():
        k, _, x = w.partition(':')
        if k in KEYS:
            out.append(('key', k, int(x)) if x else ('key', k))
        elif k == 'wait' and x:
            out.append(('wait', int(x)))
        elif k == 'switch' and x in ('S', 'C', 'M') and x:
            out.append(('switch', x))
        elif k == 'pin' and x:
            out.append(('pin', *map(int, x.split('.'))))
        elif w in ('half', 'photo'):
            out.append((w,))
        else:
            raise ValueError(f'unknown step {w!r}')
    return out

def ways(keys):
    """The keys, and the same with fewer up and down: the menu keeps the place of its cursor."""
    words = keys.split()
    moves = [k for k, w in enumerate(words) if w.split(':')[0] in ('up', 'down')]
    out = [words]
    for n in range(1, 1 << min(len(moves), 6)):
        out.append([w for k, w in enumerate(words) if not (k in moves and n >> (len(moves) - 1 - moves.index(k)) & 1)])
    return list(dict.fromkeys(' '.join(w) for w in out))

class Finder:
    def __init__(s, focus='S'):
        import camera
        s.busy, s.camera, s.c = False, camera, camera.Camera(focus)
        s.c.run(16000)

    def do(s, words):
        c = s.c
        for what, *x in steps(words):
            if what == 'key':
                c.key(x[0]); c.run(x[1] if len(x) > 1 else 150); c.key(x[0], False); c.run(900)
            elif what == 'wait':
                c.run(x[0])
            elif what == 'switch':
                for pin, high in zip((9, 10), s.camera.FOCUS[x[0]]):
                    c.pin((10, pin), bool(high))
                c.run(1500)
            elif what == 'pin':
                c.pin(tuple(x), False); c.run(150); c.pin(tuple(x), True); c.run(1300)
            elif what == 'half':
                c.half_press(); c.run(900); c.half_press(False); c.run(600)
            elif what == 'photo':
                c.half_press(); c.run(700); c.pin(s.camera.S2, False); c.run(300); c.pin(s.camera.S2, True); c.half_press(False); c.run(6000)

    def rows(s):
        """(node, the cursor's row, {row: value}) of the list on screen."""
        c = s.c
        if not c.word(OPEN, 'B'):
            return None, 0, {}
        node, n = c.word(LIST), c.word(LIST + 0x18)
        state = c.read(LIST + 0x20, min(n, 64))
        return node, c.word(LIST + 8), {k: c.word(c.word(node + 0x10) + 8 * k) for k in range(min(n, 64)) if state[k] != 3}

    def close(s):
        for _ in range(8):
            if not s.c.word(OPEN, 'B'):
                return
            s.do('back')
        raise SystemExit('the menu does not close')

    def prepare(s, keys):
        """Opens the list for the first time: its node and rows."""
        s.do(keys)
        s.keys, (s.node, _, found) = ways(keys), s.rows()
        if not found:
            s.c.screenshot('find-setting'); raise SystemExit('no list of values on the screen after these keys: work/tool-map/find/find-setting.png')
        s.close()
        return found

    def choose(s, row):
        """The value in that row, chosen in the menu as by hand."""
        start = None if s.c.b.memory_watch_enabled() or s.busy else s.c.b.checkpoint()          # not possible during a watch: then the way that worked last
        for keys in list(s.keys):
            s.do(keys)
            node, at, found = s.rows()
            if node == s.node and row in found:
                s.keys.remove(keys); s.keys.insert(0, keys)                 # so it is the first try the next time
                break
            if not start:
                raise SystemExit('the list did not open again')
            s.c.b.restore_checkpoint(start)
        else:
            raise SystemExit(f'the list did not open again; tried {s.keys}. Say --value NAME="..." for each')
        order_, n = sorted(found), 0
        while s.rows()[1] != row:
            down = (order_.index(row) - order_.index(s.rows()[1])) % len(order_)
            s.do('down' if down <= len(order_) // 2 else 'up'); n += 1
            if n > 2 * len(order_):
                raise SystemExit(f'row {row} can not be reached')
        s.do('menu'); s.close()

    def picture(s, low, high, when):
        if when == 'half':
            s.c.half_press(); s.c.run(900)
        elif when == 'photo':
            s.do('photo')
        out = np.frombuffer(s.c.read(low, high - low), np.uint8)
        if when == 'half':
            s.c.half_press(False); s.c.run(600)
        return out

    def files(s):
        out = []
        def walk(entries):
            for e in entries:
                if e['kind'] == 'file':
                    out.append(e['path'].split('/')[-1])
                walk(e['children'])
        walk(json.loads(s.c.b.card_tree('sd', None))['entries'])
        return sorted(out)

    def new_files(s, start, change=()):
        """The files of a photo taken from there, with these (address, byte) changed before the half press."""
        s.c.b.restore_checkpoint(start)
        before = s.files()
        for at, x in change:
            s.c.write(at, [x])
        s.do('photo')
        return [x for x in s.files() if x not in before]

    def watch(s, at, action):
        """[(count, pc, 'read' or 'write', address)] while action() runs."""
        s.c.b.memory_watch_begin([(a, a + 1) for a in sorted(at)], 200000)
        try:
            action()
            state = s.c.b.memory_watch_state()
        finally:
            s.c.b.memory_watch_end()
        seen = collections.Counter()
        for r in state['records']:
            if r['source'] != 'host-read':
                hit = [a for a in at if r['address'] <= a < r['address'] + r['size']]
                seen[r.get('pc') or 0, r['source'], r['core'], *hit[:1]] += 1
        return [(n, *k) for k, n in seen.most_common()], state['violation']

    def copies(s, at, action, entries):
        """Who has the firmware copy these bytes, and where to: [(caller, from, to, length)]."""
        out = collections.Counter()
        def look(core):
            to, start, n = (s.c.reg(core, r) for r in ('r0', 'r1', 'r2'))
            if any(start <= a < start + n for a in at):
                out[s.c.reg(core, 'lr') & ~1, start, to, n] += 1
        run, s.busy = s.c.run, True
        s.c.run = lambda ms, stops=None: run(ms, dict.fromkeys(entries, look) | (stops or {}))
        try:
            action()
        finally:
            s.c.run, s.busy = run, False
        return out

# ---- the report

def spans(at, gap=16):
    """Addresses close together as one piece: [(first, how many)]."""
    out = []
    for a in sorted(at):
        if out and a - out[-1][2] <= gap:
            out[-1][1] += 1; out[-1][2] = a
        else:
            out.append([a, 1, a])
    return [(a, n) for a, n, _ in out]

def describe(m, a):
    base = a if m.facts.get(a) else m.base(a, 0x2000)
    import fwmap
    return '' if base is None else fwmap.label(m, base)[:60] if a == base else f'({a - base:#x} behind {base:#x}, {fwmap.label(m, base)[:40]})'

def code(m, pc):
    f = m.function(pc)
    import fwmap
    known = f and fwmap.label(m, f)
    return (f'{f:#x}' + (f' ({known[:60]})' if known else '')) if f else 'not in the decompiled code'

def report(found, values, names, m, limit, has=()):
    g = groups(found)
    if has:
        g = [x for x in g if any(c.at in has for c in x)]
    print(f'{len(found)} bytes follow the value, {len(g)} kinds. "late": sometimes still the value before')
    for one in g[:limit]:
        print('\n' + '  '.join(f'{names[v]}={b}' for v, b in one[0].codes.items()) + f'   ({len(one)} bytes)')
        pairs, shown = turns(one), 0
        for a, b in pairs[:limit]:
            print(f'  {a:#x} and {b:#x} (+{b - a:#x}), written by turns: one of them is always right   {describe(m, a)}')
        rest = [c for c in one if not any(c.at in p for p in pairs)]
        for a, n in spans([c.at for c in rest])[:limit]:
            c = next(c for c in rest if c.at == a)
            print(f'  {a:#x}' + (f' and {n - 1} more close by' if n > 1 else '') + (f', late {c.late} of {len(values)}' if c.late else '') + f'   {describe(m, a)}')
        left = len(spans([c.at for c in rest])) - limit
        if left > 0:
            print(f'  {left} places more: --all')
    if len(g) > limit:
        print(f'\n{len(g) - limit} kinds more: --all')
    return g

def decides(s, group, put, names):
    """For two values with another byte and other files: the files with each place changed alone."""
    codes, plain = group[0].codes, {}
    for v in codes:
        put(v); start = s.c.b.checkpoint(); plain[v] = start, s.new_files(start)
        print(f'{names[v]} ({codes[v]}): {plain[v][1]}', flush=True)
    v, other = next(((v, w) for v in reversed(codes) for w in codes if codes[v] != codes[w] and plain[v][1] != plain[w][1]), (None, None))
    if v is None:
        return print('no two values with other files: nothing to compare')
    print(f'with {names[v]}, each place alone changed to {codes[other]} ({names[other]}):')
    for c in group:
        got = s.new_files(plain[v][0], [(c.at, codes[other])])
        print(f'  {c.at:#x}: {got}' + ('' if got == plain[v][1] else f'   <- the photo obeys it; {s.c.b.failure()[:80]}'), flush=True)

def readers(s, m, at, action, name, start, deep=3):
    """Who touches these bytes; where they are copied to, and who reads the copy, up to `deep` times."""
    at, known = list(at), set(at)
    for step in range(deep):
        s.c.b.restore_checkpoint(start)
        began = time.time()
        seen, violation = s.watch(at, action)
        print(f'\n{name}{", the copies" if step else ""}: {len(seen)} places in the code touch ' + ', '.join(map(hex, at)) + f' ({time.time() - began:.0f} s)' + (f', NOT COMPLETE: {violation}' if violation else ''), flush=True)
        for n, pc, how, core, *a in seen[:25]:
            print(f'  {how[4:] if how.startswith("cpu-") else how:5} {hex(a[0]) if a else "?"} at {pc:#x} in {code(m, pc)}, core {core}, {n} times')
        if len(seen) > 25:
            print(f'  {len(seen) - 25} places more')
        if not seen:
            print('  nobody: read before (a copy that was not found), by another way (DMA), or not in this action')
        used = [first for first, end in COPIES if any(first <= pc < end and how == 'cpu-read' for _, pc, how, *_ in seen)]
        at = []
        if used:
            s.c.b.restore_checkpoint(start)
            for (lr, a, to, n), k in s.copies(known, action, used).most_common(12):
                there = [x - a + to for x in sorted(known) if a <= x < a + n]
                print(f'  copied: {n:#x} bytes from {a:#x} to {to:#x}, called at {lr - 4:#x} in {code(m, lr - 4)}, {k} times; then at ' + ', '.join(map(hex, there)))
                at += [x for x in there if x not in known]
            known |= set(at)
        if not at:
            return
        if len(set(at)) > 8 or step == deep - 1:
            print(f'  NOT FOLLOWED further: {", ".join(map(hex, sorted(set(at))[0 if step == deep - 1 else 8:]))}')
        at = sorted(set(at))[:8]

def main(a):
    def value(flag, default=None):
        return a[a.index(flag) + 1] if flag in a else default
    import fwmap
    started, limit = time.time(), 10 ** 6 if '--all' in a else 8
    m, has = fwmap.load(), [int(x, 16) for x in value('--has', '').split(',') if x]
    if '--last' in a:
        with open(LAST) as f:
            names, values, found = json.load(f)
        return report([Found(at, dict(codes), stale) for at, codes, stale in found], values, names, m, limit, has) and None
    s = Finder()
    if value('--first'):
        s.do(value('--first'))
    by_hand = [a[k + 1].partition('=')[::2] for k, x in enumerate(a) if x == '--value']
    if by_hand:
        names, put = [n for n, _ in by_hand], lambda k: s.do(by_hand[k][1])
    elif value('--open'):
        rows = s.prepare(value('--open'))
        use = [int(x) for x in value('--rows').split(',')] if value('--rows') else list(rows)
        given = value('--names', '').split(',')
        names, put = [given[k] if k < len(given) and given[k] else f'row{r}({rows[r]:#x})' for k, r in enumerate(use)], lambda k: s.choose(use[k])
    else:
        names, put = [], None
    at = [int(x, 16) for x in value('--at', '').split(',') if x]
    if not at:
        if not names:
            return print(__doc__.strip())
        low, high = (int(x, 0) for x in value('--range', '0-0x4000000').split('-'))
        values, shots, r = order(len(names), int(value('--rounds', 3))), [], random.Random(2)
        print(f'{len(names)} values: {", ".join(names)}; {len(values)} pictures of the memory {low:#x}-{high:#x}', flush=True)
        for v in values:
            put(v); s.c.run(r.randrange(300, 1200))
            shots.append(s.picture(low, high, value('--when')))
        changed = np.zeros(high - low, bool)
        for x in shots[1:]:
            changed |= x != shots[0]
        places = np.nonzero(changed)[0]
        found = follow(np.stack([x[places] for x in shots]), values, 0)
        for c in found:
            c.at = low + int(places[c.at])
        print(f'{time.time() - started:.0f} s; {len(places)} bytes changed at all; failure {s.c.b.failure()[:100]}')
        with open(LAST, 'w') as f:
            json.dump([names, values, [(c.at, list(c.codes.items()), c.stale) for c in found]], f)
        g = report(found, values, names, m, limit, has)
        at = [c.at for c in g[0][:6]] if g else []
        if value('--decides') and g:
            decides(s, g[0], put, names)
    if value('--readers') and at:
        if put:
            put(len(names) - 1 if '--at' in a else 0); print(f'value now: {names[len(names) - 1 if "--at" in a else 0]}')
        if value('--before'):
            s.do(value('--before'))
        start = s.c.b.checkpoint()
        actions = {'view': lambda: s.c.run(300), 'half': lambda: s.do('half'), 'photo': lambda: s.do('photo'), 'change': lambda: put(1 if '--at' not in a else 0)}
        for name in value('--readers').split(','):
            readers(s, m, at, actions[name], name, start)
    print(f'{time.time() - started:.0f} s in all. Original firmware in the emulator, not a camera')

if __name__ == '__main__':
    main(sys.argv[1:])
