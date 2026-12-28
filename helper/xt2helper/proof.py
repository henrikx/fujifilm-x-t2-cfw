"""What a machine can check by itself on the way to the automatic start: the two copies of the camera's flash, and RESULT.TXT of the check card. Reads only."""
import hashlib, re, struct
from .recipe import Bad

# --- the copy of the flash: the checks of sdstart/backup.py; the tests hold the two against each other
SIZE, PART, FIRMWARE = 64 << 20, 0x80000, 0x3310000
ADJUSTMENTS, ADJUSTMENTS_END, DEFAULTS, MARK = 0x3840000, 0x3a40000, 0x0c0000, 0x331001e
def empty(one, least=0x10000, both=True):
    """[(from, to)] among the adjustments, all ff or all 00. both=False: only all 00."""
    out, start = [], None
    for at in range(ADJUSTMENTS, ADJUSTMENTS_END + 1, 0x1000):
        part = one[at:at + 0x1000]
        if at < ADJUSTMENTS_END and (both and not part.strip(b'\xff') or not part.strip(b'\0')): start = at if start is None else start
        elif start is not None:
            if at - start >= least: out.append((start, at))
            start = None
    return out

def backup(one, two, stock):
    """{name: good}"""
    half = lambda at: struct.unpack_from('<H', one, at)[0]
    if len(one) != SIZE or len(two) != SIZE: return {'size': False}
    seen, twice = set(), False
    for at in range(0, SIZE, PART):
        part = one[at:at + PART]
        if part.strip(b'\xff') and part.strip(b'\0'):
            digest = hashlib.sha256(part).digest(); twice |= digest in seen; seen.add(digest)
    end = min(FIRMWARE, len(stock)); end += -end % 0x1000
    return {'same': one == two, 'once': not twice, 'firmware': one[:end] == stock[:end], 'whole': half(MARK) == 0xaaaa,
            'adjusted': half(ADJUSTMENTS + 0x202) == 0xaa55, 'own': one[ADJUSTMENTS:ADJUSTMENTS + 0x20000] != one[DEFAULTS:DEFAULTS + 0x20000]}

def verdict(pairs, stock):
    """pairs: one or two runs of the copy card, each its two files. The answer is about all of them:
    NOT GOOD, and CHANGED: a good copy, but the firmware is not as from Fujifilm: something is installed already.
    ASK: 64 KB or more in a row are 00, which is not what erased flash looks like.
    SECOND: 64 KB or more in a row are empty. That may be right, or a reading that failed the same way twice; no amount says which. So the card has to run once more, with the battery out in between.
    DIFFER: the adjustments of the second run are not those of the first. GOOD."""
    results = [backup(one, two, stock) for one, two in pairs]
    wrong = {k for r in results for k, good in r.items() if not good}
    if not results or wrong: return 'CHANGED' if wrong == {'firmware'} else 'NOT GOOD'
    if any(empty(one, both=False) for one, _ in pairs): return 'ASK'
    if len({one[ADJUSTMENTS:ADJUSTMENTS_END] for one, _ in pairs}) != 1: return 'DIFFER'
    return 'SECOND' if len(pairs) < 2 and empty(pairs[0][0]) else 'GOOD'

def blank(one): return sum(b - a for a, b in empty(one)) >> 10

# --- RESULT.TXT, as write_report in sdstart/program.c writes it
ROM = '9AA8EACF'
FORM = re.compile(rb'FLASH: (STOCK|SD-ON|SDOFF|HALF |OTHER|READ\?|ROM\? )\r\nBOOT ROM: (KNOWN, |NOT KNOWN, STOP, )([0-9A-F]{8}) ([0-9A-F]{8}) ([0-9A-F]{8})\r\n'
                  rb'CARD: FILE (NOT )?ACCEPTED, (\d{4}) MS\r\nFLASH CHIP, MAKER: ([0-9A-F]{8})\r\n')

def report(data):
    """{flash, rom, accepted}. Anything that is not exactly the form of the check card is Bad."""
    form = FORM.fullmatch(data)
    if not form: raise Bad('RESULT.TXT does not have the form of the check card')
    flash, known, one, two, control = (form.group(k).decode() for k in range(1, 6))
    said = known.startswith('KNOWN')
    if said and not (one == two == ROM and not int(control, 16) & 5): raise Bad('RESULT.TXT contradicts itself')
    if said == (flash == 'ROM? '): raise Bad('RESULT.TXT contradicts itself')
    return {'flash': flash.strip(), 'rom': said, 'accepted': form.group(6) is None}
