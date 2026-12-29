/* The layer for our own build (docs/mods.md): zebra stripes on the camera's layer of texts and icons (docs/zebra.md). facts.h and the hooks are made from xt2-441.json.
   Three tasks come here. The histogram's, 0x86, core 1, behind all that matters there: on_receive looks at the picture and lays the stripes, a slice of the screen at a time. vglib, 0x58, core 0,
   priority 7: on_layer, when the layer was drawn anew; paf_sub0 (0x81) has the same core and priority and waits for it, so it has to be short. Live view's, core 0: on_blink, a few reads.
   It writes only to its own memory and to empty points of the layer; no register, no picture. Each variable has one writer, but for have[], which belongs to whom `inside` and `front` say. */
#include "zebra.h"
#include "../highlight/highlight.h"
#include "facts.h"

#define AT(type, at) (*(const volatile type *)(at))
#define BARRIER() __asm__ volatile("dmb sy" : : : "memory")
#define CALL(at, back, ...) ((back (*)(__VA_ARGS__))(at))
#define SHARED(x) (*(volatile uint32_t *)&(x))
enum { INK = 0x01020180,        /* half covering, 0x80 of 0xff, and nearly black: what is blown is nearly white, so dark shows best. The odd colour tells our points from the camera's own see-through black */
       FAINT = 0x01020140,      /* the same for what is white in the JPEG while nobody knows of the raw file: its strength is the last byte, 0x40 of 0xff */
       STEP = 10, REST = 20, ASLEEP = 250,      /* ms between two slices of a look; behind the last one; and while there is nothing to do */
       SLICE = 128,             /* what a slice may cost: a pair of rows that is looked at is 1; 2 slices for the screen, 3 for the viewfinder. By the counts, */
       A_ZONE = 8, A_COLOUR = 20, BLOCKS = 36, PAIRS = 4,      /* a zone is this and 1 for so many blocks that were looked at, A_COLOUR at most for each colour, and so many pairs of rows that are only laid are 1 */
       MOST = 400,              /* stripes, each in a pair of rows, laid or taken away in a slice, */
       MOST_AT_ONCE = 1100,     /* and when the layer was drawn anew. A larger white area gets fewer stripes, so that none of them goes out then. docs/zebra.md has the reckoning */
       AT_LAST = 1800,          /* a viewfinder that is all white has 1,364 of them, each 16th stripe; and one more for each pair of rows in the faint ink */
       ALIVE = 500, LINE = 64,  /* ms: if the looks stay away so long, or live view is not back after a press or a photo, the camera's own alert is; bytes of a line of the cache */
       ELSEWHERE = 2000 };      /* ms: so long after a layer for HDMI was shown the one of the screen is left alone; both come one after the other then */

struct bits { uint32_t pair[FM_Zebra_PAIRS][FM_Zebra_WORDS]; };

/* By what the stripes go. JPEG, only that is recorded: where the shown picture is white. RAW, such a file is recorded: where it will be full, by the counts of mods/highlight/. SOFT, a RAW file, but it can't
   be judged, as a press is held or live view is the brighter one: where the shown picture is white, in the faint ink. UNKNOWN: a RAW file, and no count for another reason; then no stripes, and the
   camera's own alert blinks, so that no stripe never looks like "safe".
   Not a rule, but why there is none just now: live view goes from one state to another, as when a button is pressed or let go (CHANGING), or is away for a photo (AWAY). The two lowest bits are 0. */
enum { UNKNOWN, JPEG, RAW, SOFT, CHANGING, AWAY = 8 };
static const uint32_t inks[2] = { INK, FAINT };
#ifdef COUNTS                                   /* all/build.sh: the first thing in the memory of mods/highlight/, if that is in the file */
static const struct FM_Highlight_Given *const given = (const struct FM_Highlight_Given *)COUNTS;
#endif

static struct bits want;                        /* this and the next lines, to last[]: the looks' */
static uint32_t want_wide, thin, looked, awake, able_then, seen[2];            /* want_wide, 0: want[] is not to be used; looked: when stripes were looked for last, awake: when a look began, whatever it found; able_then: what able() gave then, 0 as long as nothing was found since it had no answer; seen: the count of `anew` they know */
static struct FM_Zebra_Screen now;              /* what want[] was made for */
static uint32_t inside;                         /* 1, 2: the buffer they work on; 0: none */
static uint32_t want_by;                        /* JPEG, RAW or SOFT */
static uint32_t faint;                          /* FM_Zebra_FAINT or 0: on_layer's ink. Faint also until the first look after SOFT is done, for want[] has some of its stripes till then */
static uint32_t held_ms;                        /* when a press was held last, 0: long ago */
static uint32_t turned;                         /* want[] may have something of the other rule still, until this look is done */
static uint32_t at, stripes, due;               /* the next pair of rows, what was found since the first, and when to go on */
static uint32_t zone, ready;                    /* RAW: the next zone to look at, and up to which pair of rows want[] is that of this look */
static uint8_t level[FM_Highlight_ZONES][2];
static struct FM_Zebra_Counts counts;           /* of this look */
static struct FM_Zebra_Work work;
static uint32_t row[FM_Zebra_TALL][FM_Zebra_WORDS];                     /* the row of zones that is being looked at: what is half done must not be in want[], on_layer takes it from there at any time */
static uint32_t last[2];                        /* the pair of rows that a look was at last in each buffer */

static uint32_t front, wide, high, anew[2];     /* on_layer's: the buffer that is shown, 1 or 2, 0 none; its size; how often it was drawn anew while a look was still inside */
static uint32_t ours;                           /* on_layer's: the layer is that of the rear screen or the viewfinder, not of HDMI */
static uint32_t elsewhere, elsewhere_ms;        /* on_layer's: a layer for HDMI came, and when */
static struct bits have[2];                     /* what of ours is in each buffer */

static uint32_t clock_ms(void) { return CALL(CLOCK_MS, uint32_t, void)(); }

/* Half press or AF-ON, in AF-C (5, 6) and AF-S (7, 8). Live view has zones of 8 x 8 points then, and nothing is counted. */
static uint32_t held(uint32_t live) { return live >= LIVE_HELD && live <= LIVE_LAST; }

static __attribute__((noinline)) uint32_t young(uint32_t ms) { return ms && clock_ms() - ms + FM_Highlight_AHEAD <= FM_Highlight_OLD + FM_Highlight_AHEAD; }

static uint32_t rule(uint32_t live)
{
    const uint32_t which = AT(uint32_t, SETTINGS_WHICH), raw = which > 1 ? 2 : AT(uint8_t, SETTINGS + which * SETTINGS_COPY + RAW_RECORDED);
#ifdef COUNTS
    if (raw == 1) {
        const uint32_t ms = SHARED(given->ms), brighter = SHARED(given->brighter), last = SHARED(held_ms);
        BARRIER();
        if (held(live) || ((ms | brighter) && (int32_t)(ms - last) <= 0 && young(last)))  /* let go: until something is counted after it, or, if both are 0, known that nothing can be */
            return SOFT;
        return young(ms) ? RAW : young(brighter) ? SOFT : UNKNOWN;                        /* the last count first, until it is old: so the two don't take turns at the limit */
    }
#endif
    return raw ? UNKNOWN : JPEG;
}

/* When a press was held last. Live view goes away for a photo or a series; that time doesn't count. The looks' only: called each time they wake up. */
static void remember(void)
{
    const uint32_t live = AT(uint8_t, STATE_LIVE);
    if ((live >= LIVE_FIRST && live <= LIVE_LAST && !AT(uint8_t, ALERT_WISH)) || AT(uint8_t, MENU_OPEN) || AT(uint8_t, FILM))
        SHARED(held_ms) = 0;
    else if (held(live) || ((live < LIVE_FIRST || live > LIVE_LAST) && young(held_ms)))
        SHARED(held_ms) = clock_ms() | 1;
}

/* Does the camera's own alert have a place now, do we know where the picture is and what to go by? Gives rule(). Otherwise all is as without us: UNKNOWN, at once; CHANGING and AWAY, after ALIVE. */
static uint32_t able(struct FM_Zebra_Screen *s, const uint8_t **picture, uint32_t *pitch)
{
    static const uint32_t painted[3] = { PAINTED_00, PAINTED_20, PAINTED_40 };
    const uint32_t live = AT(uint8_t, STATE_LIVE), mode = AT(uint8_t, MODE);
    if (AT(uint8_t, MENU_OPEN) || AT(uint8_t, FILM) || AT(uint8_t, INFORMATION) || AT(uint8_t, OTHER_VIEW))
        return 0;
    if (live == LIVE_CHANGES)
        return CHANGING;
    if (live < 32 && LIVE_AWAY >> live & 1)                             /* ALERT_WISH may be 0 then, and is 1 again when live view is back */
        return AWAY;
    if (!AT(uint8_t, ALERT_WISH) || live < LIVE_FIRST || live > LIVE_LAST || mode >= 96 || !(painted[mode / 32] >> mode % 32 & 1))
        return 0;
    const int32_t left = AT(uint16_t, SHOWN + SHOWN_LEFT), top = AT(uint16_t, SHOWN + SHOWN_LEFT + 2), w = AT(uint16_t, SHOWN + SHOWN_LEFT + 4), h = AT(uint16_t, SHOWN + SHOWN_LEFT + 6);
    const int32_t x = left - AT(uint16_t, SHOWN + SHOWN_AT), y = top - AT(uint16_t, SHOWN + SHOWN_AT + 2), pitch_points = AT(uint16_t, SHOWN + SHOWN_PITCH);
    const uint32_t at = AT(uint32_t, SHOWN + SHOWN_PICTURE);
    s->wide = (int32_t)SHARED(wide), s->high = (int32_t)SHARED(high);
    s->left = left, s->top = top, s->right = left + w, s->bottom = top + h;
    if (w < 64 || h < 64 || s->right > s->wide || s->bottom > s->high || x < 0 || y < 0 || x & 1 || x + w > pitch_points || pitch_points > s->wide || at & 3 || at < PICTURES || at >= PICTURES_END)
        return CHANGING;
    const uint32_t from = at + (uint32_t)(y * pitch_points + x) * 2;
    if (from + (uint32_t)(h * pitch_points) * 2 > PICTURES_END)
        return CHANGING;
    *picture = (const uint8_t *)from;
    *pitch = (uint32_t)pitch_points * 2;
    return rule(live);
}

/* The unit writes the picture past the cache: what is in there is old, and must not stay there for the camera's own readers either. Nothing in these lines is ever written by a processor. */
static void forget(const uint8_t *from, uint32_t bytes)
{
    for (uint32_t at = (uint32_t)from & ~(LINE - 1u), end = (uint32_t)from + bytes; at < end; at += LINE)
        __asm__ volatile("mcr p15, 0, %0, c7, c14, 1" : : "r"(at) : "memory");          /* write back and forget; there is nothing to write back */
    __asm__ volatile("dsb sy" : : : "memory");
}

static __attribute__((noinline)) void none(uint32_t *words, uint32_t n)
{
    while (n--)
        *(volatile uint32_t *)words++ = 0;
}

/* A pair of rows of want[], to or from it; no `from`: empty. */
static __attribute__((noinline)) void take(uint32_t *to, const uint32_t *from)
{
    for (uint32_t n = 0; n < FM_Zebra_WORDS; n++)
        SHARED(to[n]) = from ? from[n] : 0;
}

/* The layer as a whole, wherever the picture is. */
static __attribute__((noinline)) void all_of_it(struct FM_Zebra_Screen *s)
{
    s->left = s->top = 0;
    s->wide = s->right = (int32_t)SHARED(wide), s->high = s->bottom = (int32_t)SHARED(high);
}

static uint32_t *layer_of(uint32_t buffer) { return (uint32_t *)(buffer == 1 ? LAYER_1 : LAYER_2); }

static __attribute__((noinline)) int same(const struct FM_Zebra_Screen *a, const struct FM_Zebra_Screen *b)
{
    const int32_t *const x = &a->wide, *const y = &b->wide;             /* all it has are such numbers */
    uint32_t n = 0;
    while (n < sizeof *a / sizeof *x && x[n] == y[n])
        n++;
    return n == sizeof *a / sizeof *x;
}

static int anything(uint32_t buffer)
{
    const uint32_t *const words = &have[buffer - 1].pair[0][0];
    uint32_t any = 0;
    for (uint32_t n = 0; n < sizeof have[0] / 4; n++)
        any |= words[n];
    return any != 0;
}

/* The counts for the next look; 0: they are being written, on the other core or by a task that this one holds up. */
static int counted(void)
{
#ifdef COUNTS
    const uint32_t number = SHARED(given->number);
    if (number & 1)
        return 0;
    BARRIER();
    FM_Zebra_counts(&counts, given->share);
    BARRIER();
    return SHARED(given->number) == number;
#else
    return 0;
#endif
}

/* The next zone, by the counts. Behind the last of a row all of the row goes into want[]. Gives what it cost. */
static uint32_t look_at_zone(const uint8_t *picture, uint32_t pitch, const struct FM_Zebra_Screen *s)
{
    int32_t begin, end = FM_Zebra_zone_rows(s, zone / 8, &begin), left;
    const int32_t right = FM_Zebra_zone_columns(s, zone % 8, &left);
    uint32_t looked = 0;
    end = end < begin + FM_Zebra_TALL ? end : begin + FM_Zebra_TALL;
    if (zone % 8 == 0)
        for (int32_t pair = begin; pair < end; pair++)
            take(row[pair - begin], turned ? 0 : want.pair[pair]);
    if (counts.green[zone] >= FM_Zebra_LEAST || counts.second[zone] >= FM_Zebra_LEAST || level[zone][0] != FM_Zebra_NONE || level[zone][1] != FM_Zebra_NONE) {          /* else nothing is striped there, nor was */
        for (int32_t again = 0; again < 2; again++) {
            for (int32_t pair = begin; pair < end && right > left; pair++)
                forget(picture + (uint32_t)(2 * pair < s->top ? 0 : 2 * pair - s->top) * pitch + (left >> 1) * 4, (uint32_t)(((right - 1) >> 1) - (left >> 1) + 1) * 4);
            if (!again)
                looked = FM_Zebra_full((uint32_t (*)[FM_Zebra_WORDS])((uint32_t)row - (uint32_t)begin * sizeof row[0]), level[zone], &work, picture, pitch, s, &counts, zone);
        }
    }
    if (++zone % 8 == 0) {
        const int32_t from = (int32_t)ready;                            /* no zone reaches the first and the last rows: nothing is striped there */
        ready = zone < FM_Highlight_ZONES ? (uint32_t)end : FM_Zebra_PAIRS;
        for (int32_t pair = from; pair < (int32_t)ready; pair++)
            take(want.pair[pair], pair >= begin && pair < end ? row[pair - begin] : 0);
    }
    return A_ZONE + looked / BLOCKS;
}

/* A slice of a look: which blocks, and lay them on the buffer that is shown. Gives how long to wait for the next one. */
static uint32_t look(void)
{
    struct FM_Zebra_Screen s;
    const uint8_t *picture = 0;
    uint32_t pitch = 0, room = MOST, wait = STEP, spent = 0, lay[FM_Zebra_WORDS];
    const uint32_t buffer = SHARED(front);
    remember();
    SHARED(awake) = clock_ms();
    if (!buffer)
        return SHARED(ours) ? STEP : ASLEEP;
    SHARED(inside) = buffer;
    BARRIER();
    if (SHARED(front) != buffer)                                        /* on_layer came in between; its buffer is not to be touched */
        return SHARED(inside) = 0, (uint32_t)STEP;
    struct bits *const mine = &have[buffer - 1];
    const uint32_t count = SHARED(anew[buffer - 1]);
    if (count != seen[buffer - 1]) {
        seen[buffer - 1] = count;
        none(&mine->pair[0][0], sizeof *mine / 4);                      /* it was emptied while a look was held up; that one may have gone on to the end of its pair of rows, no farther */
        all_of_it(&s);
        uint32_t *const half = mine->pair[last[buffer - 1]];
        take(lay, 0);
        for (uint32_t ink = 0; ink < 2; ink++) {                        /* it may have been at either strength */
            for (uint32_t n = 0; n < FM_Zebra_WORDS; n++)
                half[n] = ~0u;
            half[FM_Zebra_WORDS - 1] >>= !ink;
            FM_Zebra_paint(layer_of(buffer), &s, (int32_t)last[buffer - 1], lay, half, inks);
        }
    }
    const uint32_t how = able(&s, &picture, &pitch);
    if (how == CHANGING && able_then && awake - looked < ALIVE) {       /* the stripes stay as they are, else they would flicker with each press */
        BARRIER();
        SHARED(inside) = 0;
        return STEP;
    }
    uint32_t by = how <= SOFT ? how : UNKNOWN, busy = 0;
    if (!by || want_wide != (uint32_t)s.wide || !same(&s, &now)) {      /* first all of the old is taken away, wherever it is */
        busy = (uint32_t)anything(buffer);
        if (want_wide) {
            SHARED(want_wide) = 0;
            BARRIER();
            none(&want.pair[0][0], sizeof want / 4);
        }
        if (busy || !by) {
            by = UNKNOWN;
            all_of_it(&s);
        } else {
            now = s;
            thin = want_by = 0;
            BARRIER();
            SHARED(want_wide) = (uint32_t)s.wide;
        }
    }
    if (by && by != want_by) {                                          /* from one rule to the other: the new stripes take the place of the old ones row by row, so that there always are some */
        want_by = by;
        if (by == SOFT)
            SHARED(faint) = FM_Zebra_FAINT;                             /* before want[] has any of it */
        turned = 1;
        at = stripes = zone = ready = 0;
        for (uint32_t k = 0; k < FM_Highlight_ZONES; k++)
            level[k][0] = level[k][1] = FM_Zebra_NONE;
    }
    while ((by || busy) && spent < SLICE * PAIRS && room >= FM_Zebra_ROW && SHARED(front) == buffer && SHARED(anew[buffer - 1]) == count) {
        const int32_t pair = (int32_t)at;
        if (by == RAW && at >= ready) {
            if (!zone && !counted())
                break;                                                  /* the next slice tries again */
            if (spent + ((counts.green[zone] >= FM_Zebra_LEAST) + (counts.second[zone] >= FM_Zebra_LEAST)) * A_COLOUR * PAIRS > SLICE * PAIRS)
                break;                                                  /* never more than a slice, however the full points lie */
            spent += look_at_zone(picture, pitch, &s) * PAIRS;
            continue;
        }
        spent += by == RAW ? 1 : PAIRS;
        if (by && 2 * pair + 1 >= s.top && 2 * pair < s.bottom) {
            if (by != RAW) {
                const uint8_t *const from = picture + (uint32_t)(2 * pair < s.top ? 0 : 2 * pair - s.top) * pitch;
                const uint32_t bytes = (uint32_t)(s.right - s.left) * 2;
                forget(from, bytes);
                take(lay, turned ? 0 : want.pair[pair]);
                FM_Zebra_look(lay, from, &s, pair);
                forget(from, bytes);
                take(want.pair[pair], lay);
            }
            stripes += FM_Zebra_stripes(want.pair[pair]);
            if (stripes >> thin > MOST_AT_ONCE)                         /* fewer at once, more only after a whole look */
                SHARED(thin) = FM_Zebra_thin(thin, stripes, MOST_AT_ONCE);
        }
        FM_Zebra_thinned(lay, want.pair[pair], &s, pair, thin);
        if (by == SOFT)
            lay[FM_Zebra_WORDS - 1] |= FM_Zebra_FAINT;
        last[buffer - 1] = (uint32_t)pair;
        room -= FM_Zebra_paint(layer_of(buffer), &s, pair, lay, mine->pair[pair], inks);
        if (2 * (int32_t)++at >= s.high) {
            if (by)
                SHARED(thin) = FM_Zebra_thin(thin, stripes, MOST_AT_ONCE);
            if (by != SOFT)
                SHARED(faint) = 0;
            at = stripes = zone = ready = turned = 0;
            wait = REST;
            break;
        }
    }
    BARRIER();
    SHARED(inside) = 0;
    if (by || (how == AWAY && able_then))                               /* an exposure may take any time, and a series too: what comes after it has all of ALIVE */
        SHARED(looked) = clock_ms();
    if (by || able_then)                                                /* also while old stripes are taken away: then new ones come */
        SHARED(able_then) = how;
    return by || busy ? wait : (able_then && awake - looked < ALIVE) || young(held_ms) ? STEP : ASLEEP;          /* a photo is taken: soon there is live view again */
}

/* The task sleeps as before, but wakes up now and then for us. A message of the camera's own goes on at once, and comes five times a second while the RGB histogram is shown: what is due is due
   from one message to the next. */
int on_receive(uint32_t task, void *message, uint32_t ms)
{
    (void)ms;                                                           /* for ever */
    for (;;) {
        const uint32_t left = due - clock_ms();
        const int got = CALL(RECEIVE, int, uint32_t, void *, uint32_t)(task, message, left - 1 < ASLEEP ? left : 1);
        if (got != TIMED_OUT)
            return got;
        const uint32_t wait = look();
        due = clock_ms() + wait;
    }
}

/* The other buffer of the layer is there, drawn anew, and is shown next. The stripes that are known are laid on it before that, so that they don't go out at each change of a number; but only as
   long as the looks go on. */
int on_layer(uint32_t which, const uint16_t *size, uint32_t buffer)
{
    const uint32_t w = size[0], h = size[1], number = buffer == LAYER_1 ? 1 : buffer == LAYER_2 ? 2 : 0, ms = clock_ms();
    const uint32_t known = number && ((which == SCREEN && w == 720 && h == 480) || (which == FINDER && w == 1024 && h == 768));
    if (which != SCREEN && which != FINDER)
        elsewhere = 1, elsewhere_ms = ms;
    else if (elsewhere && ms - elsewhere_ms >= ELSEWHERE)
        elsewhere = 0;
    SHARED(ours) = known && !elsewhere;
    SHARED(front) = 0;
    BARRIER();
    if (!known || elsewhere)
        return 0;
    SHARED(wide) = w;
    SHARED(high) = h;
    if (SHARED(inside) == number)                                       /* a look has been held up since this buffer was shown last; it stops by itself, and begins anew */
        SHARED(anew[number - 1]) = anew[number - 1] + 1;
    else {
        struct FM_Zebra_Screen s;
        const uint8_t *picture;
        uint32_t pitch, done = 0, lay[FM_Zebra_WORDS];
        const uint32_t less = SHARED(thin), ink = SHARED(faint);
        none(&have[number - 1].pair[0][0], sizeof have[0] / 4);
        uint32_t how = SHARED(want_wide) == w && SHARED(able_then) && ms - SHARED(looked) < ALIVE ? able(&s, &picture, &pitch) : UNKNOWN;
        if (how == CHANGING)
            s = now;                                                    /* where they were */
        if (how && how != AWAY && same(&s, &now))
            for (int32_t pair = s.top / 2; 2 * pair < s.bottom && done < AT_LAST; pair++) {
                const uint32_t *const known_row = want.pair[pair];
                if (!(known_row[0] | known_row[1] | known_row[2] | known_row[3] | known_row[4]))
                    continue;
                FM_Zebra_thinned(lay, known_row, &s, pair, less);
                lay[FM_Zebra_WORDS - 1] |= ink;
                done += FM_Zebra_paint(layer_of(number), &s, pair, lay, have[number - 1].pair[pair], inks);
            }
    }
    BARRIER();
    SHARED(front) = number;
    return 0;
}

/* Our stripes in place of the camera's paint, never both; without us, or if our looks stay away, it blinks as ever. While live view changes, or is away for a photo, there is nothing to look at: the paint
   stays off then, but not longer than ALIVE after the last look at a picture or, as long as the looks go on, after the photo. */
static uint32_t blink(uint32_t wish)
{
    const uint32_t paint = CALL(BLINK, uint32_t, uint32_t)(wish);
    struct FM_Zebra_Screen s;
    const uint8_t *picture;
    uint32_t pitch;
    if (!paint || !SHARED(ours) || !SHARED(able_then))
        return paint;
    const uint32_t how = able(&s, &picture, &pitch);
    return how && clock_ms() - (how <= SOFT ? SHARED(awake) : SHARED(looked)) < ALIVE ? 0 : paint;
}

uint32_t on_blink(uint32_t wish) { return blink(wish); }
uint32_t on_blink_again(uint32_t wish) { return blink(wish); }
