#!/usr/bin/env python3
"""XT2STATE.TXT, what SAVE LOG TO CARD writes (mods/log/, docs/card-log.md), as a few lines for each record: first of all whether there were stripes, and if not, why.

  python3 -I log/read_state.py FILE [all]        all: the history, too

A record is made for each photo, and when the menu was opened in the shooting view; it then says what was so just before that."""
import re, sys

BEGIN = b'XT2 STATE '
LOOK = 'ms why darker ago photo_iso photo_time photo_aperture live_iso live_time live_aperture mode live flags'.split()
REASONS = ['', 'live view was brighter than the photo to come, and has full points: they say nothing about the photo then', 'our limit in the statistics unit has no effect, or too late', 'the camera chooses the dynamic range itself (DR AUTO)',
           'the aperture of the photo can\'t be compared with live view\'s', 'something was not as it has to be: the counts stay away for a while', 'live view was more than 5 stops darker than the photo', 'an ISO at which we don\'t know how the raw file is exposed',
           'no count for 2 s: light that changes all the time, or no exposure for the photo', 'too dark to try our limit']      # mods/highlight/highlight.h
SHORT = ['could say', 'live view brighter', 'no effect', 'DR AUTO', 'aperture', 'fault', 'live view darker', 'ISO', 'no count', 'dark']
RANGES = {0: 'AUTO', 1: '100', 2: '200', 3: '400'}
AREAS = {0: 'MF'} | dict.fromkeys((1, 2, 3, 4, 9), 'AF-S') | dict.fromkeys((5, 6, 7, 8), 'AF-C')
FILES = {1: 'JPEG', 2: 'RAW', 4: 'other', 16: 'JPEG on card 2', 32: 'RAW on card 2', 64: 'other on card 2'}

def total(data):
    n = 0
    for x in data: n = n * 31 + x & 0xffffffff
    return n

def parts(data): return [BEGIN + x for x in data.split(BEGIN)[1:]]
def number(x): return None if x == '-' else int(x)
def look(words): return dict(zip(LOOK, map(number, words), strict=True))

def record(data):
    """One record as a dictionary; ValueError says what is wrong with it."""
    m = re.search(rb'END (\d+)\r\n', data)
    if not m: raise ValueError('it breaks off, the end is missing')
    if data[m.end():].strip(): raise ValueError('there is something else behind it')
    if int(m[1]) != total(data[:m.start()]): raise ValueError('its sum is wrong, something in it has changed')
    lines = data[:m.start()].decode('ascii', 'replace').split('\r\n'); head = lines[0].split()
    out = dict(number=int(head[2]), ms=int(head[4]), build=int(head[6]), share={}, rest=[], other=[], span=[], event=[], more=0); ring, k = None, 1
    while k < len(lines):
        w = lines[k].split(); k += 1
        if not w or w[0] == 'COLUMNS': continue
        if len(w) > 1 and '=' in w[1]: out[w[0].lower()] = {n: number(v) for n, v in (x.split('=') for x in w[1:])}
        elif w[0] in ('SHARE', 'LAST', 'MEAN'):
            z = [0] * 64
            if w[-1] != '0': z = [int(x) for row in lines[k:k + 8] for x in row.split()]; k += 8
            if len(z) != 64: raise ValueError(f'{" ".join(w[:2])} has not 64 zones')
            (out['share'] if w[0] == 'SHARE' else out)[w[1] if w[0] == 'SHARE' else w[0].lower()] = z
        elif w[0] in ('REST', 'OTHER'): ring = out[w[0].lower()]
        elif w[0] in ('TABLE', 'EFFECT'): out[w[0].lower()] = [int(x) for x in w[1:]]
        elif w[0] == 'L': ring.append(look(w[1:]))
        elif w[0] == 'SPAN': n = [number(x) for x in w[1:] if re.fullmatch(r'-?\d+|-', x)]; out['span'].append(dict(since=n[0], looks=n[1], why=n[2:12], darker=n[12:14], changes=n[14:16], modes=w[w.index('MODES') + 1:]))
        elif w[0] in ('PHOTO', 'ASKED'): out['event'].append(dict(kind=w[0], folder=int(w[1]), file=int(w[2]), files=int(w[3]), ms=int(w[4]), look=look(w[6:])))
        elif w[0] == 'MORE': out['more'] = int(w[1]); out['made'] = int(w[3]) if len(w) > 3 else None
        else: raise ValueError(f'a line that is not known: {lines[k - 1][:40]}')
    if out.get('made') is None: out['made'] = out['event'][0]['ms'] if out['event'] else 0         # a file from before the build that says it
    if any(n not in out for n in ('clock', 'set', 'ultra', 'count', 'zebra', 'last', 'mean')): raise ValueError('lines are missing')
    return out

def read(data):
    """([records], [what is wrong]) of the whole file. The camera's own numbers begin again at each start."""
    good, bad = [], []
    if data[:len(BEGIN)] != BEGIN: bad.append('it does not begin with a record')
    all_ = parts(data)
    for k, p in enumerate(all_, 1):
        if k > 1 and p == all_[k - 2]: continue                 # closing the file failed, so it was written again
        try: good.append(record(p))
        except (ValueError, IndexError, KeyError, TypeError) as e: bad.append(f'record {k} in the file: {e}')
    return good, bad

def stops(hundredths): return f'{hundredths / 100:+.2f}'
def zones(z): return ' '.join(f'{k % 8 + 1}.{k // 8 + 1}' for k, x in enumerate(z) if x)
def exposure(iso, time):
    if iso is None or not -600 < iso < 2500 or time is None or not -1200 < time < 2000: return 'not known'
    s = 2 ** (-time / 100); return f'ISO {200 * 2 ** ((iso - 600) / 100):.0f}, ' + (f'{s:.1f} s' if s > .5 else f'1/{1 / s:.0f} s')

def lens(r):
    n = r['lens']; f = lambda p: f'f/{2 ** (r["table"][p] / 2000):.1f}' if p < len(r['table']) else 'not in the list'; d = n['AVPHOTO'] - n['AVLIVE']; places = n['PHOTO'] - n['LIVE']
    fits = not places or (0 < d <= 60 * places if places > 0 else 60 * places <= d < 0)               # as look() in mods/highlight/ours.c
    return f'  lens: {n["PLACES"]} apertures from {f(0)} to {f(n["PLACES"] - 1)}, zoom {n["ZOOM"] + 1} of {n["ZOOMS"]}; photo {f(n["PHOTO"])}, live view {f(n["LIVE"])}: the photo gets {-d / 100:+.2f} stops from it{"" if fits else ", WHICH CAN NOT BE"}'

def why(r):
    """Were there stripes at that moment, and if not, why? From the look at rest that belongs to it."""
    k = r['event'][0]['look'] if r['event'] else (r['rest'] or [None])[-1]
    if not k or not k['ms'] and not k['mode']: return 'NOT KNOWN: the log had not seen live view at rest before it'
    by = k['flags'] >> 1 & 3
    if not k['flags'] & 16: return 'NO STRIPES: LIVE VIEW HIGHLIGHT ALERT is OFF, or live view was not told to show it'
    if not r['set']['RAW']: return 'stripes by what is white in the JPEG: only a JPEG was recorded'
    if by == 3: return f'faint stripes by what is white in the JPEG: {REASONS[k["why"]] if 0 < k["why"] < len(REASONS) else "a button was held, or just let go"}'
    if k['why']:
        d = f' (live view against the photo: {stops(k["darker"])} stops, + is darker)' if k['darker'] is not None else ''
        return f'NO STRIPES: {REASONS[k["why"]] if k["why"] < len(REASONS) else "reason " + str(k["why"])}{d}'
    if k['ago'] is None: return 'NO STRIPES: nothing has been counted since the camera was started'
    if k['ago'] > 2000: return f'NO STRIPES: the last count was {k["ago"] / 1000:.1f} s old'
    if by == 1: return 'stripes by what is white in the JPEG, as while a button is held and just after'
    if r['zebra'].get('ON') == 0: return 'NO STRIPES: mods/highlight/ did not count, for it the alert is off (0x119f7d0)'
    old = r['count']['GIVEN'] if r['count']['GIVEN'] is None else r['count']['GIVEN'] - r['made'] + k['ms']           # what the stripes go by; below 0: from after that look
    if not by and old is None: return 'NO STRIPES: it was counted, but there were none of the shares that the stripes go by'
    if not by and old > 2000: return f'NO STRIPES: the shares that the stripes go by were {old / 1000:.1f} s old, though the last count was younger'
    if not by and old < 0: return 'NO STRIPES: ours could not be shown just then; the shares of that moment are not kept'
    if old is None or old < 0: return 'stripes by the counts; the zones of that moment are not kept'
    if not by: return 'NO STRIPES: ours could not be shown just then (see INFO, VIEW and MODE), though the counts were good'
    n = [sum(1 for x in z if x) for z in r['share'].values()]
    if not any(n): return f'NO STRIPES: the counts were good and said that nothing will be full (most in green: {max(r["last"]) / 100:.2f} %)'
    return f'stripes by the counts, full points in {max(n)} of 64 zones, up to {max(max(z) for z in r["share"].values()) / 655.35:.0f} %'

def whose(r):
    """The numbers of the zones and of the counts are read once in a record, at `made`: they belong to a photo of that moment, not to one before or behind it."""
    photos = [x for x in r['event'] if x['kind'] == 'PHOTO']; name = lambda x: f'{x["folder"]}-{x["file"]:04}'
    late = [x for x in photos if x['ms'] > r['made']]; early = [x for x in photos if r['made'] - x['ms'] > 100]; right = [x for x in photos if x not in late and x not in early]
    if early and not right: return [f'  zone numbers: from {(r["made"] - early[-1]["ms"]) / 1000:.1f} s after photo {name(early[-1])}' + (f', and before {name(late[0])}' if late else '')]
    if not late and not early: return []
    return [f'  zone numbers: only of photo {", ".join(map(name, right))}' if right else f'  zone numbers: from before photo {name(late[0])}']

def failed(r):
    """What was not as it has to be in the statistics unit's results, if anything was. Not in a file from before 2026-12-29: there a fault stayed until the camera was started anew."""
    f = r.get('failed')
    if not f: return ['  a build of before 2026-12-29: that fault stays until the camera is started anew'] if r['count']['FAULT'] else []
    f = {k: f.get(k) or 0 for k in ('FAULTS', 'ODD', 'FAILS', 'AWAY')}
    def one(name, o):
        o = {k: '?' if o.get(k) is None else o[k] for k in ('R', 'G', 'B', 'MS', 'LIMIT', 'MODE', 'WIDE', 'HIGH', 'CALM', 'GAP')}
        where = ', '.join(f'{o[c]} of 64 zones in {n}' for c, n in zip('RGB', ('red', 'green', 'blue')) if o[c])
        return f'  {name} {"?" if o["MS"] == "?" else format(-o["MS"] / 1000, ".1f")} s before the end of the record: points missing in {where or "no zone"} at limit {o["LIMIT"]}; sensor mode {o["MODE"]}, zones {o["WIDE"]} x {o["HIGH"]}; all was well for {o["CALM"]} results before it; {o["GAP"]} ms after the last one'
    if not f['FAULTS'] and not f['ODD'] and not f['FAILS']: return ['  no result of the unit was odd since the start']
    out = [f'  since the start: {f["ODD"]} odd results (points missing at the camera\'s own limit), {f["FAULTS"]} faults; failures in a row {f["FAILS"]}, the counts {"stay away just now" if f["AWAY"] else "are on"}']
    names = [('first', 'the first fault'), ('fault', 'the last fault'), ('odd', 'the last odd result')]
    return out + [one(name, r[k]) for k, name in names if k in r and not (k == 'fault' and f['FAULTS'] == 1)]

def show(r, whole=False):
    c, s, n, u = r['clock'], r['set'], r['count'], r['ultra']; e = r['event'][0] if r['event'] else None
    at = f'20{c["Y"]:02}-{c["M"]:02}-{c["D"]:02} {c["H"]:02}:{c["MIN"]:02}:{c["S"]:02}'
    what = [f'photo {x["folder"]}-{x["file"]:04} (as DSCF{x["file"]:04}; {", ".join(v for b, v in FILES.items() if x["files"] & b)})' if x['kind'] == 'PHOTO' else 'menu opened' for x in r['event']]
    out = [f'Record {r["number"]}, {at}, {"; ".join(what[:4])}{f" and {len(what) - 4 + r["more"]} more" if len(what) + r["more"] > 4 else ""}', '  ' + why(r)]
    out += whose(r)
    k = e['look'] if e else (r['rest'] or [None])[-1]
    if k:
        out.append(f'  photo to come: {exposure(k["photo_iso"], k["photo_time"])}; live view: {exposure(k["live_iso"], k["live_time"])}; aperture places {k["photo_aperture"]} and {k["live_aperture"]}; seen {-k["ms"] / 1000:.1f} s before the end of the record')
    if 'lens' in r: out.append(lens(r))
    out.append(f'  settings: DR {RANGES.get(s["DR"], s["DR"])}, {"RAW recorded" if s["RAW"] else "JPEG only"}, {AREAS.get(s["AFMODE"], "?")} (AF mode {s["AFMODE"]}); codes: mode {s["EXPMODE"]}, ISO {s["ISO"]}, AUTO ISO {s["AUTOISO"]}, compensation {s["COMP"]}, quality {s["QUALITY"]}')
    ago = lambda x: 'never' if x is None else f'{x} ms ago'
    out.append(f'  limit: the camera\'s {n["OWN"]}, ours {n["OURS"]}; last count {ago(n["COUNTED"])}, last shares {ago(n["GIVEN"])}; tests without effect {n["TRIES"]}, fault {n["FAULT"]}; stripes: rule {r["zebra"]["BY"]}, INFO {r["zebra"]["INFO"]}, VIEW {r["zebra"]["VIEW"]}')
    if any(r['last']): out.append(f'  last count, green, zones (column.row) with full points: {zones(r["last"])}, up to {max(r["last"]) / 100:.1f} %')
    out.append(f'  live view\'s brightest zone: mean {max(r["mean"])} of 4095')
    out += failed(r)
    looks = sum(x['looks'] for x in r['span'])
    if looks:
        of = [sum(x['why'][w] for x in r['span']) for w in range(10)]; d = [y for x in r['span'] for y in x['darker'] if y is not None]
        out.append(f'  the last {-r["span"][0]["since"] / 1000:.0f} s at rest, {looks} looks: ' + ', '.join(f'{SHORT[w]} {100 * v / looks:.0f} %' for w, v in enumerate(of) if v) + (f'; live view {stops(min(d))} to {stops(max(d))} stops, + is darker' if d else ''))
        out.append(f'  live view\'s exposure changed in {sum(x["changes"][0] for x in r["span"])} of them, the photo\'s in {sum(x["changes"][1] for x in r["span"])}; sensor modes {", ".join(sorted({m.split(":")[0] for x in r["span"] for m in x["modes"]}))}')
    out.append(f'  UltraTrack: chosen AF-C {u["CHOICEC"]}, AF-S {u["CHOICES"]}; active {u["ACTIVE"]}, sure {u["SURE"]}, missed {u["MISSED"]}; last focus result {u["RESULT"]}; build {r["build"]}')
    if whole:
        for name in 'rest', 'other':
            out += [f'  {name}: {" ".join(LOOK)}'] + ['    ' + ' '.join('-' if v is None else str(v) for v in x.values()) for x in r[name]]
    return '\n'.join(out)

if __name__ == '__main__':
    with open(sys.argv[1], 'rb') as f: good, bad = read(f.read())
    for r in good: print(show(r, 'all' in sys.argv[2:]), end='\n\n')
    for x in bad: print('WRONG:', x)
    sys.exit(bool(bad))
