/* Only in the test build that measures: why the focus left the subject (ultratrack/docs/study/focus-jump.md). Kept are, for the last press, the changes between phase detection and
   contrast scan in continuous AF, and every other distance that the choice of the points took for the subject's; and, over all presses, what each single focus point said in the
   last three contrast scans. In the AF task; the menu only reads. Nothing is stored. */
#include "follow.h"

enum { EVENTS = 8, FIELDS = 5, LENGTH = 24, ASKED = 100, SCANS = 3, GRID = 5, CANDIDATE = 20, LINES = 8, LONG = 4 };
struct event { int32_t what, field[FIELDS]; };      /* a letter; code, ms since the press, and of the last record: the follower's x, lens, off */
static struct {
    uint32_t press, count;              /* the press these belong to */
    uint32_t size;                      /* of the subject, when it last had grown by a half */
    uint32_t last;                      /* the last request: 0 phase detection, else the reason against it */
    uint32_t after;                     /* the same since the last short search; ASKED: there was none */
    struct event now, events[EVENTS];
    uint16_t text[LENGTH + 1];          /* menu */
    uint32_t scans;                     /* by contrast, since the start of the camera; the last ones: */
    struct scan {
        int32_t field[SCAN_FIELDS];
        uint32_t has;                   /* a bit for each point with a peak, */
        int16_t place[GRID * GRID];     /* and where */
    } scan[SCANS];
} l;
uint32_t may_use_phase(void);

/* What: C over to contrast, P back to phase detection, D another distance; S a short search begins, 0 farther, 1 nearer; E it has ended, 1 found, and in place of
   `off` how many depths of field nearer that is; N the subject has come nearer and grown by a half since the press or the last N, tenths of its size then; R the first request after it, 0 by phase detection, else why not. */
void focus_logged(int what, int32_t code)
{
    if (what == 'S')
        l.after = ASKED;
    l.now.what = what;
    l.now.field[0] = code;
    l.now.field[1] = clock_ms() - (l.press >> 1);
    l.events[l.count++ % EVENTS] = l.now;
}

/* A record of continuous AF. off: the follower's own point against the subject's distance so far, in depths of field, or NO_READING. */
void record_logged(int32_t x, int32_t lens, int32_t off)
{
    if (l.press != shared.pressed)
        l.press = shared.pressed, l.count = l.last = 0, l.size = AS_PRESSED;
    l.now.field[2] = x, l.now.field[3] = lens, l.now.field[4] = off;
    const uint32_t size = shared.size;
    if (2 * size >= 3 * l.size)
        l.size = size, focus_logged('N', clamp(10 * size / AS_PRESSED, 0, 99));
}

/* 0 phase detection goes on; else why not. */
void phase_logged(uint32_t code)
{
    if (l.press != shared.pressed)
        record_logged(0, 0, NO_READING);
    if (!code != !l.last)
        focus_logged(code ? 'C' : 'P', code);
    l.last = code;
}

/* After a short search: the first request, and the first one by phase detection if that is a later one. */
void after_logged(uint32_t code)
{
    if (code != l.after && (l.after == ASKED || !code))
        focus_logged('R', code);
    l.after = code;
}

/* 0x1770444: "bl on_request" instead of "bl 0x176874c", before a request at half press: may it use phase detection? 0, 10 and 11: yes. 1: not with this window,
   4: too dark. It is not asked if the record before says that nothing could be measured: on_track() tells that, as 99. */
uint32_t on_request(void)
{
    const uint32_t code = may_use_phase();
    phase_logged(code == 10 || code == 11 ? 0 : code);
    return code;
}

/* The original has made the record of a contrast scan and its tracker has had it: every point's peak is in it since the scan's end (0x176b530), cleared at the request's start (0x176b84c).
   candidates: 20 bytes each, +0 the kind of the peak, 0 there is none, +2 its place in the record's units. In the emulator the kind is 1, or LONG for some in a scan of the original's own.
   A point whose contrast only rises or falls has its "peak" at that end of the scan. */
void scan_logged(const uint8_t *candidates, const int32_t *field)
{
    struct scan *const s = &l.scan[l.scans % SCANS];
    uint32_t has = 0, kinds = 0;
    for (int k = 0; k < GRID * GRID; k++) {
        const uint8_t *const c = candidates + CANDIDATE * k;
        has |= (uint32_t)(*c != 0) << k;
        kinds |= (uint32_t)(*c == LONG) << k;
        s->place[k] = *(const int16_t *)(c + 2);
    }
    s->has = has;
    for (int k = 0; k < SCAN_FIELDS; k++)
        s->field[k] = field[k];
    s->field[SCAN_TIME] = clamp((clock_ms() - (shared.pressed >> 1)) / 10, 0, 999);
    s->field[SCAN_COUNT] = ++l.scans % 100;
    s->field[SCAN_LONG] = kinds & 0x1fff;
    s->field[SCAN_LONG_2] = kinds >> 13;
}

/* Right-aligned. NOT_KNOWN: a line. */
static uint16_t *number(uint16_t *p, int32_t v, int places)
{
    uint32_t u = away_from_zero(v);
    for (int i = places - 1; i >= 0; i--, u /= 10) {
        p[i] = v == NOT_KNOWN ? i == places - 1 ? '-' : ' ' : u || i == places - 1 ? '0' + u % 10 : v < 0 ? '-' : ' ';
        v = u || v == NOT_KNOWN ? v : 0;
    }
    return p + places;
}

/* For the menu: the pages of the scans, 4 rows each. */
uint32_t scan_pages(void) { return LINES / 4 * (l.scans < SCANS ? l.scans : SCANS); }

/* `value` against the original's pick, in tenths of a depth of field. */
static int32_t in_depths(const struct scan *s, int32_t value)
{
    const int32_t depth = s->field[SCAN_DEPTH] + !s->field[SCAN_DEPTH], twenty = 20 * (value - s->field[SCAN_PEAK]);
    return clamp((twenty + (twenty < 0 ? -depth : depth)) / (2 * depth), -999, 999);
}

/* Row 0 to 7 of the last scan, 8 to 15 of the one before, .. as "A1  -12   -  30-125   0": the scan, A the last; the row; then a row of points, each the place of its peak against the
   original's pick in tenths of a depth of field, larger is nearer. Rows 6 to 8: SCAN_..., places also in this way. 23 characters, or 0. */
const uint16_t *scan_text(uint32_t row)
{
    static const uint8_t places[SCAN_FIELDS] = { 2, 4, 3, 3, 4, 4, 7, 7, 6, 4, 3, 3, 5, 5 }, first[LINES - GRID + 1] = { SCAN_FLAGS, SCAN_PEAK, SCAN_TIME, SCAN_FIELDS };
    const uint32_t back = row / LINES, line = row % LINES;
    if (back >= SCANS || back >= l.scans)
        return 0;
    const struct scan *const s = &l.scan[(l.scans - 1 - back) % SCANS];
    uint16_t *p = l.text;
    *p++ = 'A' + back;
    *p++ = '1' + line;
    *p++ = ' ';
    if (line < GRID)
        for (uint32_t k = GRID * line; k < GRID * (line + 1); k++)
            p = number(p, s->has >> k & 1 ? in_depths(s, s->place[k]) : NOT_KNOWN, 4);
    else
        for (uint32_t k = first[line - GRID]; k < first[line - GRID + 1]; k++) {
            const int32_t v = s->field[k];
            p = number(p, k == SCAN_OUTPUT || k == SCAN_START || k == SCAN_END ? in_depths(s, v) : v, places[k]);
        }
    *p = 0;
    return l.text;
}

/* For the menu: the change this many before the last one, 0 to 7, 23 characters: what, code, ms, x, lens, off, as "C 1  1234 158 -1234 -12"; off 100: no reading. 0: there is none. */
const uint16_t *focus_text(uint32_t back)
{
    static const uint8_t places[FIELDS] = { 2, 6, 4, 6, 4 };
    if (back >= EVENTS || back >= l.count)
        return 0;
    const struct event *const e = &l.events[(l.count - 1 - back) % EVENTS];
    uint16_t *p = l.text;
    *p++ = e->what;
    for (int k = 0; k < FIELDS; k++)
        p = number(p, e->field[k], places[k]);
    *p = 0;
    return l.text;
}
