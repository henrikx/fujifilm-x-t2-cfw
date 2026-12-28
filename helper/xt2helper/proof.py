"""What a machine can check by itself on the way to the automatic start: the two copies of the camera's flash, and RESULT.TXT of the check card. Reads only."""
import hashlib, re, struct
from .recipe import Bad

# --- the copy of the flash: the checks of sdstart/backup.py; the tests hold the two against each other
SIZE, PART, FIRMWARE = 64 << 20, 0x80000, 0x3310000
ADJUSTMENTS, ADJUSTMENTS_END, DEFAULTS, MARK = 0x3840000, 0x3a40000, 0x0c0000, 0x331001e
EMPTY_LIMIT = 0x10000           # from here on sdstart/backup.py says GOOD BUT ASK FIRST

def empty(one, least=0x10000):
    """[(from, to)] among the adjustments, all ff or all 00."""
    out, start = [], None
    for at in range(ADJUSTMENTS, ADJUSTMENTS_END + 1, 0x1000):
        part = one[at:at + 0x1000]
        if at < ADJUSTMENTS_END and (not part.strip(b'\xff') or not part.strip(b'\0')): start = at if start is None else start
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

def verdict(one, two, stock):
    """('GOOD' | 'ASK' | 'CHANGED' | 'NOT GOOD', KB of the adjustments that are empty). CHANGED: a good copy, but the firmware is not as from Fujifilm: something is installed already."""
    result = backup(one, two, stock)
    if not all(result.values()): return 'CHANGED' if [k for k, good in result.items() if not good] == ['firmware'] else 'NOT GOOD', 0
    blank = sum(b - a for a, b in empty(one))
    return ('ASK' if blank >= EMPTY_LIMIT else 'GOOD'), blank >> 10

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
