#!/usr/bin/env python3
"""What a frame of UltraTrack costs on the camera, estimated: the ARM code (ultratrack/follow/build.sh) in Unicorn beside a rough Cortex-A7 (speed.c): instructions with their usual
cycles, wrongly guessed jumps, first-level caches, emptied before each frame as the firmware does, and the prefetcher. There is no second-level cache for this memory (docs/room.md).

  nice work/venv/bin/python -I ultratrack/sim/rebuild/speed.py [cases ...] [--seeds 1] [--frames 40] [--kind neon] [--mhz 600] [--wait 150] [--ahead 40] [--functions 25] [--jobs 3] [--press]

ms = cycles / mhz + lines waited for * wait ns + lines begun ahead * ahead ns (code lines like the first). mhz and the waits are assumptions until measured (docs/port.md).
"""
import argparse, ctypes, os, re, subprocess, sys
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import unicorn.unicorn_py3.unicorn as u
import chase, follow_arm, tracker, ultra_arm
from unicorn import UC_HOOK_CODE, arm_const as A

KINDS = 'count', 'cycles', 'picture', 'other', 'ahead', 'soft', 'written', 'fetched', 'data', 'calls'
FUNCTIONS, DEEP = 1200, 64
PARTS = {}

class Insn(ctypes.Structure):
    _fields_ = [('function', ctypes.c_uint16), ('tenths', ctypes.c_uint8), ('branch', ctypes.c_uint8), ('base', ctypes.c_uint8), ('index', ctypes.c_uint8), ('shift', ctypes.c_uint8), ('bytes', ctypes.c_uint8), ('store', ctypes.c_uint8), ('offset', ctypes.c_int16)]

COUNTS = ctypes.c_uint64 * len(KINDS)

class Entry(ctypes.Structure):
    _fields_ = [('function', ctypes.c_uint16), ('back', ctypes.c_uint32), ('at', COUNTS)]

class Model(ctypes.Structure):
    _fields_ = [('code', ctypes.c_uint32), ('words', ctypes.c_uint32), ('insn', ctypes.POINTER(Insn)), ('read', ctypes.c_void_p), ('of', COUNTS * FUNCTIONS), ('whole', COUNTS * FUNCTIONS), ('total', COUNTS),
                ('line', ctypes.c_uint32 * 512), ('fetched', ctypes.c_uint32 * 1024), ('dirty', ctypes.c_uint8 * 512), ('begun', ctypes.c_uint8 * 512), ('miss', ctypes.c_int32 * 3),
                ('stack', Entry * DEEP), ('deep', ctypes.c_int32), ('now', ctypes.c_uint32), ('random', ctypes.c_uint32), ('before', ctypes.c_uint32), ('last', ctypes.c_uint32),
                ('pictures', ctypes.c_uint32), ('pictures_end', ctypes.c_uint32), ('was_branch', ctypes.c_uint8), ('guess', ctypes.c_uint8 * 4096)]

def library():
    source, built = os.path.join(HERE, 'speed.c'), os.path.join(tracker.W, 'speed.so')
    if not os.path.exists(built) or os.path.getmtime(built) < os.path.getmtime(source):
        new = f'{built}.{os.getpid()}'
        subprocess.run(['gcc', '-O2', '-shared', '-fPIC', source, '-o', new], check=True)
        os.replace(new, built)
    return ctypes.CDLL(built)

def tenths(name, rest):
    """Tenths of a cycle: the usual ones of this core. Some pairs are done at once, some have to wait for a result; both only on average. Its vector unit does 64 bits at a time."""
    n = name.split('.')[0]
    count = registers(rest)
    if n[0] == 'v':
        wide = re.search(r'\bq\d', rest) is not None
        if n[:3] in ('vld', 'vst', 'vpu', 'vpo'):
            return 10 * max(count, 1)
        if n == 'vmov' and re.match(r'(r|ip|lr|sl|fp|s[bl])', rest.strip()):
            return 30
        if n.startswith(('vmul', 'vmla', 'vqdmul', 'vqrdmul')):
            return 40 if wide and name.endswith('32') and not n.endswith('l') else 20
        return 20 if wide else 10
    if n.startswith(('ldm', 'stm', 'push', 'pop')):
        return min(10 + 5 * count, 250)
    if n.startswith(('sdiv', 'udiv')):
        return 100
    if n.startswith(('umull', 'smull', 'umlal', 'smlal')):
        return 20
    if n.startswith(('mul', 'mla', 'mls', 'smul', 'smla')):
        return 15
    if n.startswith('ldr'):
        return 15
    if n.startswith('it'):
        return 5
    return 10 if n.startswith(('str', 'b', 'cb')) and not n.startswith('bic') else 8

def registers(rest):
    lists = re.search(r'\{(.*)\}', rest)
    n = 0
    for part in lists[1].split(',') if lists else ():
        ends = re.findall(r'\d+', part.split('[')[0])
        n += int(ends[1]) - int(ends[0]) + 1 if '-' in part and len(ends) > 1 else 1
    return n

def place(name, rest):
    """(base, index, shift, offset, bytes) of a load, a store or a PLD. bytes 0: a PLD."""
    n, number = name.split('.')[0], lambda r: getattr(A, 'UC_ARM_REG_' + r.upper())
    wide = 8 if n[0] == 'v' and '[' not in rest.split('}')[0] else 4
    if n in ('push', 'vpush') or n.startswith('stmdb'):
        bytes_ = registers(rest) * wide
        return number('sp' if n in ('push', 'vpush') else re.match(r'\w+', rest)[0]), 0, 0, -bytes_, bytes_
    if n.startswith(('stm', 'ldm', 'pop', 'vpop')):
        if n in ('pop', 'vpop'):
            return number('sp'), 0, 0, 0, registers(rest) * wide
        return number(re.match(r'\w+', rest)[0]), 0, 0, 0, registers(rest) * 4
    m = re.search(r'\[(\w+)(?: :\d+)?(?:, #(-?\d+)|, (\w+)(?:, lsl #(\d+))?)?\]', rest[rest.index('}') if '}' in rest else 0:])
    if n == 'pld':
        bytes_ = 0
    elif n[0] == 'v':
        bytes_ = 8 if n in ('vstr', 'vldr') else registers(rest) * wide if wide == 8 else int(name.split('.')[1]) // 8
    else:
        bytes_ = 8 if n[3:4] == 'd' else 1 if re.match('..rs?b', n) else 2 if re.match('..rs?h', n) else 4
    return number(m[1]), number(m[3]) if m[3] else 0, int(m[4] or 0), int(m[2] or 0), bytes_

class Speed(ultra_arm.Ultra):
    def __init__(s, kind='neon'):
        super().__init__(kind)
        s.lib = library()
        s.names, by = [], {}
        code, end = s.sym['CODE'], s.sym['CODE'] + len(follow_arm.read(kind + '.bin'))
        starts = {a & ~1: n for n, a in s.sym.items() if code <= a < end}
        table = (Insn * ((end - code) // 2))()
        thumb = [n for n in starts if s.sym[starts[n]] & 1]
        function = 0
        for l in follow_arm.read(kind + '.asm').decode().splitlines():
            m = re.match(r'\s*([0-9a-f]+):\t([0-9a-f ]+?)\s*\t(\S+)\s*([^@]*)', l)
            if not m or not code <= int(m[1], 16) < end:
                continue
            at, name, rest = int(m[1], 16), m[3], m[4]
            i = table[(at - code) // 2]
            if at in starts and not starts[at].startswith('$'):
                if starts[at] not in by:
                    by[starts[at]] = len(s.names)
                    s.names.append(starts[at])
                function = by[starts[at]]
                i.function = function | 0x8000
            else:
                i.function = function
            if not name[0].isalpha():            # a jump to Thumb code, which the disassembler doesn't know, or data
                i.tenths = 10
                continue
            i.tenths = tenths(name, rest)
            n = name.split('.')[0]
            if n in ('b', 'bx', 'bl', 'blx') or (n.startswith('pop') and 'pc' in rest) or (n.startswith('ldm') and 'pc' in rest):
                i.branch = 2
            elif n in ('cbz', 'cbnz') or re.fullmatch(r'b(eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)', n):
                i.branch = 1
            if n == 'pld' or n.startswith(('st', 'push', 'vst', 'vpush', 'ld', 'pop', 'vld', 'vpop')):
                i.base, i.index, i.shift, i.offset, i.bytes = place(name, rest)
                i.store = n[:3] in ('str', 'stm', 'pus', 'vst', 'vpu')
        s.model = m = Model(code=code, words=len(table), insn=table, random=12345, pictures=chase.IMAGES, pictures_end=chase.IMAGES + 5 * chase.IMAGE_LEN)
        s.keep = table
        uc, m.read = s.uc._uch, ctypes.cast(u.uclib.uc_reg_read, ctypes.c_void_p).value
        s.hooks = []
        for kind_, name in ((UC_HOOK_CODE, 'on_code'),):
            h = ctypes.c_size_t()
            e = u.uclib.uc_hook_add(uc, ctypes.byref(h), kind_, ctypes.cast(getattr(s.lib, name), ctypes.c_void_p), ctypes.c_void_p(ctypes.addressof(m)), ctypes.c_uint64(1), ctypes.c_uint64(0))
            assert e == 0
            s.hooks.append(h)

    def measured(s, name, *args, cold=True):
        """{function: counts with all it calls}, the same without, and in all."""
        m = s.model
        if cold:
            s.lib.empty(ctypes.byref(m))
        for a in m.of, m.whole, m.total:
            ctypes.memset(a, 0, ctypes.sizeof(a))
        m.deep = m.was_branch = 0
        s.run(name, *args)
        n, k = len(s.names), len(KINDS)
        return np.array(m.of, np.int64)[:n], np.array(m.whole, np.int64)[:n], np.array(m.total, np.int64)

def job(a):
    case, number, frames, kind = a
    pyramids, times, start, band = ultra_arm.scene(case, number)
    s = Speed(kind)
    out = []
    for k, (p, time) in enumerate(zip(pyramids, times)):
        if k >= frames:
            break
        s.open(p)
        if not k:
            s.run('begin_tracker', *(16 * v for v in start))
        out.append(s.measured('step_tracker', time))
    return a, s.names, [np.array(v) for v in zip(*out)]

def ms(v, a):
    """Of counts, last axis KINDS."""
    v = np.asarray(v, float)
    c = {n: v[..., i] for i, n in enumerate(KINDS)}
    return c['cycles'] / 10 / a.mhz / 1000 + ((c['picture'] + c['other'] + c['fetched']) * a.wait + (c['ahead'] + c['soft']) * a.ahead) / 1e6

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cases', nargs='*'); ap.add_argument('--first', type=int, default=0); ap.add_argument('--seeds', type=int, default=1); ap.add_argument('--frames', type=int, default=40)
    ap.add_argument('--kind', default='neon'); ap.add_argument('--mhz', type=float, default=600); ap.add_argument('--wait', type=float, default=150); ap.add_argument('--ahead', type=float, default=40)
    ap.add_argument('--functions', type=int, default=25); ap.add_argument('--jobs', type=int, default=3); ap.add_argument('--save'); ap.add_argument('--press', action='store_true', help='the table of the presses, not of the later frames')
    a = ap.parse_args()
    library()
    of, whole, total, press, by_case = [], [], [], [], {}
    with Pool(a.jobs) as pool:
        for (case, n, *_), names, (o, w, t) in pool.imap(job, [(c, n, a.frames, a.kind) for c in a.cases or ultra_arm.CASES for n in range(a.first, a.first + a.seeds)]):
            press.append(t[0]); k = slice(1) if a.press else slice(1, None); of.append(o[k]); whole.append(w[k]); total.append(t[k]); by_case[case, n] = t
            e = ms(t, a)
            print(f'{case:42} {n}: later {e[1:].mean():5.1f} ms, most {e[1:].max():5.1f}; press {e[0]:5.1f}; million instructions {t[1:, 0].mean() / 1e6:.1f}, {t[1:, 0].max() / 1e6:.1f}', flush=True)
    of, whole, total = map(np.concatenate, (of, whole, total))
    if a.save:
        np.savez(a.save, names=names, of=of, whole=whole, total=total, press=press)
    e = ms(total, a)
    dear = e >= np.quantile(e, .95)
    print(f'\n{"presses" if a.press else "later frames"} {len(e)}: {e.mean():.2f} ms, half {np.median(e):.2f}, 95 of 100 below {np.quantile(e, .95):.1f}, most {e.max():.1f}; presses {ms(press, a).mean():.1f}, most {ms(press, a).max():.1f}')
    head = '1000 instr  Mcycle  picture  other  ahead   soft  written  code   data k  calls     ms | dear ms'
    def row(name, v, d):
        print(f'{name:22} {v[0] / 1e3:10.1f} {v[1] / 1e7:7.3f} {v[2]:8.0f} {v[3]:6.0f} {v[4]:6.0f} {v[5]:6.0f} {v[6]:8.0f} {v[7]:5.0f} {v[8] / 1e3:8.1f} {v[9]:6.0f} {ms(v, a):6.2f} | {ms(d, a):6.2f}')
    for title, x in ('with all they call', whole), ('alone', of):
        mean, high = x.mean(0), x[dear].mean(0)
        print(f'\n{title:22} {head}')
        row('all', total.mean(0), total[dear].mean(0))
        for i in np.argsort(-ms(mean, a))[:a.functions]:
            row(names[i], mean[i], high[i])

if __name__ == '__main__':
    main()
