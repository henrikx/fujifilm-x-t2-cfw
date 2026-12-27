/* Only in the test build that measures (all/build.sh measure): how long the follower takes for a frame, how many frames it does not get, what a press costs,
   whether the choice of the focus points ever refused or held anything, whether all changes are in and our memory is still ours. Read in the AF MODE list of the MENU button, measure/README.md. Nothing is stored. */
#include "ultra.h"

/* The kernel's own timer for short waits, never stopped: counts down from 479,999 to 0 at 48 MHz, 10 ms (started at 0x596a4, read at 0x59dd8) */
#define COUNTER     (*(const volatile uint32_t *)0xfff1a1f0)
#define TICKS       (*(const volatile uint32_t *)0x1182aec)         /* 2.5 ms each */
#define FRAME_STATE (*(const volatile uint8_t *)0x1cfb321)          /* frame task: 2, a start is not done yet; 4, the follower is busy */
#define LIST        (*(const volatile uint32_t *)0x11802c0)         /* the list on screen */
enum { ROUND = 480000, PER_TICK = 120000, MARK = 0x5afe5afe, NOT_USED = 0x1875c5c, PICTURE = 1, STARTING = 2, BUSY = 4, MOST_SHOWN = 9999, LENGTH = 28, TIMES = 4, PAGES = 6,
       LINE = 64, LINES = 512, FIRST_PROBE = 3, LOOPS = 8, TURNS = 16, ROUNDS = 520, CYCLES = 61 };

struct change { uint32_t at, old, new; };
extern const struct { uint32_t end[3]; struct change change[]; } TABLE;     /* all/files.py */
extern const uint32_t ALL_CODE[], ALL_CODE_END[];                           /* the sum of its words is 0, all/files.py */
extern const uint32_t SQUARE_WORD[];                                        /* in it, but not in the sum: UltraTrack writes the size of its square there, follow.ld */
extern uint32_t UNDONE;                                                     /* all/patch.c */
extern uint32_t MARK_1, MARK_2, MARK_3, MARK_4;                             /* last word of each part of the memory, follow.ld */
static uint32_t *const marks[] = { &MARK_1, &MARK_2, &MARK_3, &MARK_4 };

static struct {
    uint32_t marked, count, ticks, is_frame, is_start;  /* follower's task: the handler at work */
    uint32_t press, frames, most, sum, ours;            /* since the last press that had a frame; times in microseconds */
    uint32_t began, start;                              /* the press whose first start was measured; how long that took */
    uint32_t dropped_before;
    volatile uint32_t dropped, missed;                  /* frame task: pictures while the follower was busy; while it started, since the last press */
    uint32_t half, records, first, last;                /* AF task: the press, its records at half press, times of the first and the last */
    uint32_t refused, held;                             /* since the start of the camera: records with readings of which none was allowed; that kept from a scan */
    uint16_t text[4][LENGTH + 1];                       /* menu */
    uint32_t page, left;                                /* which one is shown; something else was, or there was a press */
    uint32_t part, before, time[PARTS], all[PARTS], largest[PARTS];     /* follower's task: the part of a frame at work, since when; this frame's; since the press */
    uint32_t loops, least, probed[PROBES];              /* the fixed loop, 1/48 us: all, the shortest; MHz, then the memory, ns per line */
} m;
static volatile uint32_t none;                          /* 0, which the compiler does not know */

/* 1/48 us since the timer was at `from`, less than 10 ms ago. */
static uint32_t steps_from(uint32_t from)
{
    const uint32_t count = COUNTER;
    return from >= count ? from - count : from + ROUND - count;
}

/* The same since the handler began, however long that is: whole rounds by the ticks. */
static uint32_t steps(void)
{
    const uint32_t took = steps_from(m.count), ticks = (TICKS - m.ticks) * PER_TICK;
    return ticks > took + ROUND / 2 ? took + (ticks - took + ROUND / 2) / ROUND * ROUND : took;
}

/* From here on the time is that of `part`. */
void part_measured(uint32_t part)
{
    const uint32_t now = steps();
    m.time[m.part] += now - m.before;
    m.before = now;
    m.part = part;
}

/* The follower's task has a message and goes to its handler, and is back. */
void handler_begins(void)
{
    if (!m.marked)
        for (int i = 0; i < 4; i++)
            *marks[i] = MARK;
    m.marked = 1;
    m.is_frame = m.is_start = m.part = m.before = 0;
    for (int i = 0; i < PARTS; i++)
        m.time[i] = 0;
    m.ticks = TICKS;
    m.count = COUNTER;
}

/* From choose.c, at the end of the search. ours: 0 the original alone. */
void frame_measured(uint32_t ours)
{
    m.is_frame = 1;
    m.ours = ours;
}

/* From choose.c: a start is done; the frame task has a new press. */
void start_measured(void) { m.is_start = 1; }
void press_measured(void) { m.missed = m.page = 0; }

/* From wait.c. */
void refusal_measured(void) { m.refused++; }
void hold_measured(void) { m.held++; }
void record_measured(uint32_t time)
{
    if (!m.records || m.half != shared.pressed) {
        m.half = shared.pressed;
        m.records = 0;
        m.first = time;
    }
    m.records++;
    m.last = time;
}

/* A loop that needs nothing but the processor: ROUNDS times CYCLES, 50 us or so. Each addition waits for the one before it. */
__attribute__((noinline)) static uint32_t loop_probe(void)
{
    uint32_t v = 1, n = ROUNDS;
    const uint32_t from = COUNTER;
    __asm__ volatile(".syntax unified\n1: .rept 60\n adds %0, %0, %0\n .endr\n subs %1, #1\n bne 1b" : "+l" (v), "+l" (n) : : "cc");
    return steps_from(from);
}

/* ns for one word in each of so many cache lines of 64 bytes, `step` words apart, each asked for when the last one is there; or written, if `add` is not 0. The best of four times. */
__attribute__((noinline)) static uint32_t memory_probe(volatile uint32_t *p, uint32_t lines, uint32_t step, int empty, int writes)
{
    uint32_t least = ROUND;
    for (int again = 0; again < 4; again++) {
        if (empty)
            flush_cache((const void *)p, lines * LINE);
        uint32_t at = 0;
        const uint32_t from = COUNTER;
        for (uint32_t n = lines; n; n--) {
            if (writes)
                p[at] = 0;
            else
                at += p[at] & none;
            at = (at + step) & (lines * (LINE / 4) - 1);
        }
        const uint32_t took = steps_from(from);
        least = took < least ? took : least;
    }
    return least * 1000 / 48 / lines;
}

/* Between two frames, one little thing each time. The working memory has no meaning now. */
static void probe(uint32_t k)
{
    volatile uint32_t *const p = (volatile uint32_t *)&scratch;
    if (k < LOOPS) {
        if (!k)
            m.loops = 0, m.least = ROUND;
        for (int i = 0; i < TURNS; i++) {
            const uint32_t took = loop_probe();
            m.loops += took;
            m.least = took < m.least ? took : m.least;
        }
        m.probed[PROBE_CLOCK] = ROUNDS * CYCLES * 48 / max(m.least, 1);
    } else if (k < LOOPS + PROBES - 1) {
        const int i = k - LOOPS + 1;
        m.probed[i] = memory_probe(i == PROBE_PICTURE ? (volatile uint32_t *)MESSAGE->wide : p, i == PROBE_L1 ? 128 : LINES, i == PROBE_WAIT ? 17 * (LINE / 4) : LINE / 4,
                                   i != PROBE_L1, i == PROBE_WRITE);
    }
}

void handler_ended(void)
{
    if (!m.is_frame && !m.is_start)
        return;
    part_measured(0);
    const uint32_t took = m.before / 48;
    if (m.is_start) {                                   /* one after a focus scan does not count */
        if (!m.start || m.began != shared.pressed)
            m.start = took;
        m.began = shared.pressed;
        return;
    }
    const int first = !m.frames || m.press != shared.pressed;
    if (first) {
        m.press = shared.pressed;
        m.frames = m.sum = m.most = 0;
        m.dropped_before = m.dropped;
    }
    m.frames++;
    m.sum += took;
    m.most = took > m.most ? took : m.most;
    for (int i = 0; i < PARTS; i++) {
        const uint32_t us = m.time[i] / 48;
        m.all[i] = first ? us : m.all[i] + us;
        m.largest[i] = first || us > m.largest[i] ? us : m.largest[i];
    }
    probe(m.frames - FIRST_PROBE);
}

/* The frame task has an event and goes to its handler. */
void event_comes(uint32_t event, uint32_t b, uint32_t c, uint32_t handler)
{
    (void)b, (void)c;
    if (event != PICTURE || handler != NOT_USED)
        return;
    if (FRAME_STATE == BUSY)
        m.dropped++;
    else if (FRAME_STATE == STARTING)
        m.missed++;
}

/* `s` with the values in the place of its signs: # a number, % microseconds as ms with one digit. */
static uint16_t *write(uint16_t *to, const char *s, const uint32_t *v)
{
    for (; *s; s++) {
        if (*s != '#' && *s != '%') {
            *to++ = *s;
            continue;
        }
        const int tenths = *s == '%';
        uint32_t n = *v++;
        if (tenths)
            n = (min(n, 999900) + 50) / 100;
        int digits = 1 + tenths;
        for (uint32_t k = n / (tenths ? 100 : 10); k; k /= 10)
            digits++;
        for (int i = digits - 1; i >= 0; n /= 10) {
            to[i + (tenths && i == digits - 1)] = '0' + n % 10;
            i--;
        }
        to += digits;
        if (tenths)
            to[-1] = '.', to++;
    }
    *to = 0;
    return to;
}

/* The text of one row, 0 to 3, of page 1, 2, .. */
static uint16_t *row_text(uint16_t *to, uint32_t page, uint32_t row)
{
    static const char pages[TIMES][4][18] = { { "AV % MAX %", "PRESS % MISS #", "WT # DROP # ", "OK #/S R# H#" },
                                              { "BEFORE % MAX %", "SCENE % MAX %", "SPOT % MAX %", "LOOKS % MAX %" },
                                              { "REST % OTHERS %", "MHZ # L1 # NS", "WAIT # AHEAD # NS", "PIC # WRITE # NS" },
                                              { "NEARER #", "FOUND #", "SIZE #", "SEARCHED #" } };
    if (page > TIMES) {
        static const uint16_t nothing[] = { '-', 0 };
        const uint16_t *s = page > PAGES ? scan_text(4 * (page - PAGES - 1) + row) : focus_text(4 * (page - TIMES - 1) + row);
        s = s ? s : nothing;
        while ((*to = *s++))
            to++;
        return to;
    }
    const uint32_t n = max(m.frames, 1);
    uint32_t v[3];
    const char *more = 0;
    if (page == 2) {
        v[0] = m.all[row] / n;
        v[1] = m.largest[row];
    } else if (page == 3) {
        const uint32_t free = m.least * LOOPS * TURNS;
        v[0] = row ? m.probed[2 * row - 2] : m.all[PART_REST] / n;
        v[1] = row ? m.probed[2 * row - 1] : m.loops > free ? (m.loops - free) / (m.loops / 1000) * 100 : 0;
    } else if (page == TIMES) {             /* the size signal and its searches, since the camera was switched on */
        const uint32_t all[4] = { size_seen.nearer, size_seen.found, size_seen.percent, shared.searched };
        v[0] = all[row];
    } else if (row == 0) {
        v[0] = m.sum / n;
        v[1] = m.most;
    } else if (row == 1) {
        const uint32_t missed = m.missed;       /* read once: a press may clear it in between */
        v[0] = m.start;
        v[1] = missed ? missed - 1 : 0;         /* the first is the one that the start itself looks at */
    } else if (row == 2) {
        v[0] = m.frames;
        v[1] = m.dropped - m.dropped_before;
        more = m.ours ? "OURS" : "FUJI";
    } else {
        uint32_t in = 0, sum = 0, good = 0;
        for (uint32_t i = 0; i < TABLE.end[2]; i++)
            in += *(volatile uint32_t *)TABLE.change[i].at == TABLE.change[i].new;
        for (const uint32_t *q = ALL_CODE; q != ALL_CODE_END; q++)
            sum += q == SQUARE_WORD ? 0 : *q;
        for (int i = 0; i < 4; i++)
            good += *marks[i] == MARK;
        v[0] = in;
        v[1] = TABLE.end[2];
        more = in != TABLE.end[2] ? "CHANGED" : 0;
        more = !m.marked ? "NOT RUN" : good < 4 ? "MEM BAD" : more;
        more = UNDONE ? "UNDONE" : sum ? "CODE BAD" : more;
        if (more)
            return write(write(to, "UT #/# ", v), more, 0);
        const uint32_t time = m.last - m.first;
        v[0] = m.records > 1 && time ? ((m.records - 1) * 1000 + time / 2) / time : 0;
        v[1] = min(m.refused, MOST_SHOWN);
        v[2] = min(m.held, MOST_SHOWN);
    }
    to = write(to, pages[page - 1][row], v);
    return more ? write(to, more, 0) : to;
}

/* For card_log.c: `s` as write() makes it, in ASCII and with the end of a line. */
char *line_text(char *to, const char *s, const uint32_t *v)
{
    uint16_t line[2 * LENGTH], *p = line;
    for (write(line, s, v); *p; p++)
        *to++ = *p;
    *to++ = '\r', *to++ = '\n';
    return to;
}

/* For card_log.c: all pages as they are shown, each behind its name: 1 to 6, then a scan's first row, as in the test guide. */
char *pages_text(char *to)
{
    const uint32_t last = PAGES + scan_pages();
    for (uint32_t page = 1; page <= last; page++) {
        uint16_t line[LENGTH + 1];
        if (page <= PAGES)
            to = line_text(to, "PAGE #", &page);
        else {
            const uint32_t k = page - PAGES - 1, row = 1 + 4 * (k & 1);
            to = line_text(to, k < 2 ? "PAGE A#" : k < 4 ? "PAGE B#" : "PAGE C#", &row);
        }
        for (uint32_t row = 0; row < 4; row++) {
            row_text(line, page, row);
            for (const uint16_t *p = line; *p; p++)
                *to++ = *p;
            *to++ = '\r', *to++ = '\n';
        }
    }
    return to;
}

/* The menu wants the text of a message: ours for the first four rows of the MENU button's AF MODE lists, 0 for all others. Each time such a list is opened it is the next of six
   pages, the last two the changes of the focus, and then two for each of the last three contrast scans (focus_log.c); after a press the first. */
const uint16_t *measured_text(uint32_t message)
{
    static const uint16_t rows[4] = { 0x748, 0x749, 0x74a, 0xc61 };
    int row = 0;
    while (row < 4 && rows[row] != message)
        row++;
    if (LIST != 0xea72c4 && LIST != 0xea7884) {         /* the menu around them is drawn when one is left, before the next can be opened; not when the cursor moves in it */
        m.left = 1;
        return 0;
    }
    if (row == 4)
        return 0;
    if (!m.page || (row == 0 && m.left)) {
        m.left = 0, m.page = m.page % (PAGES + scan_pages()) + 1;
        if (to_card())
            m.page = 1;                                 /* at the second try, too: it says so */
    }
    const uint32_t page = m.page ? m.page : 1;          /* a press in another task can set it to 0 meanwhile */
    uint16_t *const to = m.text[row], *const end = row_text(to, page, row);
    const uint32_t file = card_file();
    if (page == 1 && row == 0 && file)
        write(end, file == NO_FILE ? " NO FILE" : " FILE #", &file);
    return to;
}
