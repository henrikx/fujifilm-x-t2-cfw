/* The layer for our own build (docs/mods.md): from the statistics unit to highlight.c, and from there to whoever wants the shares, mods/zebra/ (docs/zebra.md). facts.h and the hooks are made from
   xt2-441.json. on_result runs in the interrupt at the end of a frame, on_reading in task 3 (about 14 times a second), both on core 0: the interrupt can come in between any two instructions of the
   other. Each variable has one writer. Nothing is drawn here.
   It writes one register, the limit, and no other value there than the camera's own or one not above 4032; the numbers made with ours never reach the camera's readers: docs/highlight-warning.md. */
#include "highlight.h"
#include "facts.h"

#define AT(type, at) (*(const volatile type *)(at))
#define BARRIER() __asm__ volatile("dmb sy" : : : "memory")
#define CALL(at, back, ...) ((back (*)(__VA_ARGS__))(at))
enum { COLOURS = FM_Highlight_COLOURS, ZONES = FM_Highlight_ZONES, WORDS = COLOURS * ZONES, PLAN_OLD = 1000, QUARTER = 4,
       A_PLACE = 60,                                                                             /* 1/100 stop: no lens has more from one aperture to the next; a third as a rule, 45 at the first ones */
       A_PLACE_LEAST = 10,                                                                       /* ... nor less: a table ten times too small would hide what clips. What a wide aperture loses leaves 20 at least */
       STEPS = 14, ISO_200 = 595, ISO_12800 = 1205 };                                            /* 1/100 stop: one step of live view's own exposure, which is 13 or 14; more between the limit and the result, and it is not used */

/* For others in our file. The first thing in our memory: all/build.sh tells mods/zebra/ where. on_reading writes it. While nobody wishes the count it is left to grow old, and so it is when something
   can't be said just now, such as with a half press or while an exposure changes; what stays as it is until the photographer changes it is said at once, with ms = 0. */
static struct FM_Highlight_Given given __attribute__((section(".bss.0first")));

struct numbers { uint32_t sum[WORDS], count[WORDS]; };          /* as they lie in a result */

static struct FM_Highlight_Turns turns;                         /* this and the next lines, to odds, are written by on_result only */
static struct numbers kept;
static uint32_t kept_points;                                    /* of a zone then */
static uint32_t rest_kept[REST / 4];                            /* of the last test: what the limit is not for */
static int32_t live_then, live_steady;
static int brighter_then;
static uint32_t steady, aperture_steady;
static struct FM_Highlight_Log odds;                            /* for mods/log/ */

static struct {                                                 /* on_reading writes it, on_result reads it */
    volatile uint32_t good;
    uint32_t own, aperture, ms;
    int32_t photo;                                              /* the exposure of the raw file, 1/100 stop; more is brighter */
    int32_t sensitivity, shutter;                               /* these three for mods/log/ only: the last reading as it came. Where the firmware has it there are other messages most of the time */
    uint32_t place;
} plan;

static struct {                                                 /* full = 0: on_result may write; 1: on_reading may read */
    volatile uint32_t full;
    uint32_t count[COLOURS][ZONES], all[COLOURS], ms;
    int brighter;
} fresh;

static struct FM_Highlight_Marks marks;                         /* on_reading's */

static uint32_t clock_ms(void) { return CALL(CLOCK_MS, uint32_t, void)(); }
static int idle(void) { const uint32_t mode = AT(uint8_t, MODE); return mode >= IDLE_FIRST && mode <= IDLE_LAST; }
static int wished(void) { return AT(uint8_t, ALERT) == 1 && !AT(uint8_t, MENU_OPEN) && idle(); }

/* ---- the interrupt */

static void copy(volatile uint32_t *to, const volatile uint32_t *from, uint32_t n)
{
    while (n--)
        *to++ = *from++;
}

/* The numbers of one mode for the zones of another: the same light, more or fewer points. */
static void hand_on(volatile uint32_t *to, uint32_t points)
{
    if (points == kept_points) {
        copy(to, (const uint32_t *)&kept, 2 * WORDS);
        return;
    }
    const uint32_t ratio = kept_points ? (points << 8) / kept_points : 0, more = kept_points ? ((points << 8) % kept_points << 8) / kept_points : 0;
    for (uint32_t k = 0; k < 2 * WORDS; k++)
        to[k] = (uint32_t)(((uint64_t)((const uint32_t *)&kept)[k] * (ratio << 8 | more) + 0x8000) >> 16);
}

/* The only place that writes to the unit; a function of its own so that a test can stand there. */
__attribute__((noinline)) void set_limit(uint32_t limit)
{
    if (limit <= FM_Highlight_SCALE)
        *(volatile uint32_t *)LIMIT_REGISTER = limit;
}

/* Did the limit of a test change something it is not for? Then that is put right in this result. */
static int only_the_counts(volatile uint32_t *result)
{
    static const uint16_t part[] = { 0, 0x360, 0x1360, REST };
    for (uint32_t k = 0; k < 3; k++) {
        uint64_t was = 0, is = 0;
        for (uint32_t i = part[k] / 4; i < part[k + 1] / 4u; i++) {
            was += rest_kept[i];
            is += result[i];
        }
        if (is * QUARTER < was) {
            copy(result, rest_kept, REST / 4);
            return 0;
        }
    }
    return 1;
}

/* What was not as it has to be, for mods/log/: seldom, so it may take its time. fault: a new one */
static __attribute__((noinline)) void note(uint32_t todo, uint32_t fault, const struct FM_Highlight_Result *r, uint32_t gap, const uint32_t *count, const uint32_t *all)
{
    struct FM_Highlight_Odd *const o = todo & FM_Highlight_ODD ? &odds.odd : &odds.fault;
    o->ms = r->ms, o->form = r->form, o->limit = r->limit, o->calm = turns.calm, o->gap = gap;
    for (uint32_t c = 0; c < COLOURS; c++) {
        o->missing[c] = 0;
        for (uint32_t z = 0; z < ZONES; z++)
            o->missing[c] += count[c * ZONES + z] < all[c];
    }
    odds.odds += (todo & FM_Highlight_ODD) != 0;
    if (!fault)
        return;
    odds.fault = *o;
    if (!odds.faults++)
        odds.first = *o;
}

int on_result(uint32_t status, volatile uint32_t *result, const uint32_t *settings)
{
    const uint32_t at = (uint32_t)result, own = (uint32_t)settings;
    if (status || (at != RESULTS && at != RESULTS + RESULT_BYTES) || !own || own & 3)
        return 0;
    const uint32_t high = AT(uint32_t, own + COUNT_HEIGHT), wide = AT(uint32_t, own + COUNT_HEIGHT + 4), points = high * wide;
    volatile uint32_t *const limited = result + LIMITED / 4, *const count = limited + WORDS;
    const uint32_t all[COLOURS] = { points * 8 / 36, points * 20 / 36, points * 8 / 36 };       /* of the sensor's pattern of 6 x 6 */
    struct FM_Highlight_Result r;
    r.form = r.own = r.wanted = r.missing = r.dark = 0;
    r.ms = clock_ms();

    if (idle() && high > DUMMY && wide > DUMMY && high < 0x1000 && wide < 0x1000 && high % 3 == 0 && wide % 3 == 0)     /* 3 x 3 points hold 5 green, 2 red, 2 blue: else we would not know how many there are */
        r.form = (uint32_t)AT(uint8_t, MODE) << 24 | wide << 12 | high;
    if ((!r.form || !wished()) && !turns.open && !turns.late) {
        steady = turns.calm = 0;                                /* what comes after it begins anew */
        return 0;                                               /* nothing of ours is under way */
    }
    r.limit = AT(uint32_t, LIMIT_REGISTER) & 0xfff;
    r.read = AT(uint32_t, PARTS_ASKED) & LIMITED_ASKED;
    if (turns.open && !r.form)
        r.missing = 1;                                          /* we can't tell */
    else if (turns.open || turns.delay)
        for (uint32_t k = 0; k < WORDS && !r.missing; k++)
            r.missing = count[k] < all[k / ZONES];

    const int32_t live = AT(int16_t, LIVE_SENSITIVITY) - AT(int16_t, LIVE_SHUTTER), apart = live - live_steady;
    const uint32_t aperture = AT(uint8_t, LIVE_APERTURE);
    if (apart > STEPS || apart < -STEPS || aperture != aperture_steady) {
        live_steady = live;
        aperture_steady = aperture;
        steady = 0;
    } else
        steady++;
    if (plan.good && r.ms - plan.ms < PLAN_OLD && wished()) {
        r.own = plan.own;
        if (aperture == plan.aperture)
            r.wanted = FM_Highlight_limit(plan.photo - live);
    }

    if (r.wanted && r.own && FM_Highlight_asks_light(&turns, r.ms))
        r.dark = (uint32_t)FM_Highlight_dark((const uint32_t *)count, (const uint32_t *)limited);

    const uint32_t gap = r.ms - turns.last, fault = turns.fault;
    uint32_t todo = FM_Highlight_turn(&turns, &r);
    if (todo & (FM_Highlight_JUDGE | FM_Highlight_TAKE)) {
        static uint32_t now[WORDS];
        copy(now, count, WORDS);
        if (todo & FM_Highlight_JUDGE) {
            const int said = FM_Highlight_judge(kept.count, kept.sum, now);
            if (FM_Highlight_tested(&turns, said)) {
                todo |= FM_Highlight_REPLACE;
                if (!only_the_counts(result))
                    turns.fault = 1;
            }
        } else if (!fresh.full && steady >= FM_Highlight_STEADY && live - live_then <= STEPS && live_then - live <= STEPS) {
            copy(&fresh.count[0][0], now, WORDS);
            copy(fresh.all, all, COLOURS);
            fresh.ms = r.ms;
            fresh.brighter = brighter_then;
            BARRIER();
            fresh.full = 1;
        }
    }
    if ((todo & FM_Highlight_ODD) || turns.fault > fault)
        note(todo, turns.fault > fault, &r, gap, (const uint32_t *)count, all);
    if (todo & FM_Highlight_REPLACE)
        hand_on(limited, points);
    if (todo & FM_Highlight_KEEP) {
        kept_points = points;
        copy((uint32_t *)&kept, limited, 2 * WORDS);
        if (turns.test)
            copy(rest_kept, result, REST / 4);
        live_then = live;
        brighter_then = plan.photo - live < -FM_Highlight_EARLY;
    }
    if (todo & (FM_Highlight_SET | FM_Highlight_BACK))
        set_limit(todo & FM_Highlight_SET ? turns.ours : turns.own);
    BARRIER();
    return 0;                                                   /* the original goes on: only now it tells anyone about the result */
}

/* ---- task 3 */

/* Why nothing can be said; FM_Highlight_SAID with a new plan for the interrupt */
static uint32_t look(uint32_t ms)
{
    const int32_t sensitivity = plan.sensitivity, shutter = plan.shutter;
    const uint32_t range = AT(uint8_t, RANGE), other = AT(uint8_t, RANGE_OTHER), which = AT(uint32_t, SETTINGS_WHICH), aperture = plan.place, live = AT(uint8_t, LIVE_APERTURE);
    int32_t closed = 0;

    plan.good = 0;
    BARRIER();
    if (sensitivity < 300 || sensitivity > 1500 || shutter < -1500 || shutter > 1700)
        return FM_Highlight_NO_COUNT;                           /* no exposure for the photo yet */
    if (sensitivity < ISO_200 || sensitivity > ISO_12800)
        return FM_Highlight_SENSITIVITY;
    if (which > 1 || AT(uint8_t, SETTINGS + which * SETTINGS_COPY + RANGE_CHOSEN) - 1u > 2 || other == 1)     /* AUTO is 0; live view is told DR100 then */
        return FM_Highlight_RANGE;
    if (aperture != live) {                                     /* else nothing to work out: the most usual case needs no table */
        /* What the automatic exposure goes by: the lens's table with what a wide aperture loses. A place that the lens doesn't have counts as the first one, so it is found by the sign */
        const uint32_t zoom = CALL(ZOOM, uint32_t, void)();
        const int32_t places = (int32_t)(aperture - live);
        closed = CALL(APERTURE, int, uint32_t, uint32_t)(aperture, zoom) - CALL(APERTURE, int, uint32_t, uint32_t)(live, zoom);
        if (places > 0 ? closed < places * A_PLACE_LEAST || closed > places * A_PLACE : closed > places * A_PLACE_LEAST || closed < places * A_PLACE)
            return FM_Highlight_APERTURE;
    }
    plan.own = CALL(LIMIT, uint32_t, uint32_t, uint32_t, uint32_t, int32_t)(AT(uint8_t, MODE), range, other, sensitivity) & 0xffff;
    plan.photo = sensitivity - shutter - closed - (range == 2 ? 100 : range == 3 ? 200 : 0);        /* the raw file of DR200 and DR400 gets 1 and 2 stops less than the ISO says */
    if (plan.photo - (AT(int16_t, LIVE_SENSITIVITY) - AT(int16_t, LIVE_SHUTTER)) > FM_Highlight_DARKEST)
        return FM_Highlight_DARKER;
    plan.aperture = live;
    plan.ms = ms;
    BARRIER();
    plan.good = 1;
    return FM_Highlight_SAID;
}

static void give(void)
{
    volatile uint32_t *const number = &given.number;
    *number = *number + 1;
    BARRIER();
    FM_Highlight_shares(given.share, &marks.now, (const uint32_t (*)[ZONES])fresh.count, fresh.all);
    *(volatile uint32_t *)&given.ms = fresh.ms | 1;
    BARRIER();
    *number = *number + 1;
}

int on_reading(const uint8_t *reading)
{
    const uint32_t ms = clock_ms();
    const int real = reading && !((uint32_t)reading & 1) && reading[READING_HELD] <= 1;

    if (real) {
        const int16_t *const parts = (const int16_t *)(reading + READING_SENSITIVITY);          /* 0x1dadf28, what live view is told, is only the set one: 0 all the time with AUTO ISO */
        plan.sensitivity = parts[0] + parts[1] + parts[2] + parts[3];
        plan.shutter = *(const int16_t *)(reading + READING_SHUTTER);
        plan.place = reading[READING_APERTURE];
    }
    if (!wished()) {
        plan.good = 0;
        fresh.full = 0;
        FM_Highlight_nothing(&marks, FM_Highlight_SAID, ms);
    } else {
        uint32_t why = FM_Highlight_NO_COUNT;
        if (real)
            why = look(ms);
        else
            plan.good = 0;
        const uint32_t failed = FM_Highlight_failed(&turns);
        if (!why && failed)
            why = failed;
        else if (!why && turns.dark)
            why = FM_Highlight_DARK;
        if (why == FM_Highlight_NO_COUNT)
            fresh.full = 0;
        if (why && why != FM_Highlight_NO_COUNT) {
            fresh.full = 0;
            FM_Highlight_nothing(&marks, why, ms);
            if (why == FM_Highlight_APERTURE || why == failed)  /* a real exposure, but not how it compares with live view's, or no word from the unit for a while */
                *(volatile uint32_t *)&given.brighter = ms | 1;
            else if (why == FM_Highlight_RANGE || why == FM_Highlight_SENSITIVITY)
                *(volatile uint32_t *)&given.brighter = 0;
            BARRIER();                                          /* never both 0 on the way */
            if (why == FM_Highlight_RANGE || why == FM_Highlight_SENSITIVITY || why == failed)
                *(volatile uint32_t *)&given.ms = 0;
        } else if (fresh.full) {
            BARRIER();
            FM_Highlight_count(&marks, (const uint32_t (*)[ZONES])fresh.count, fresh.all, fresh.brighter, fresh.ms);
            if (marks.now.why == FM_Highlight_SAID)
                give();
            else
                *(volatile uint32_t *)&given.brighter = fresh.ms | 1;
            BARRIER();
            fresh.full = 0;
        } else if (marks.now.why == FM_Highlight_NO_COUNT || FM_Highlight_old(&marks, ms))       /* a half press or a menu has just made it young: it takes a while to be said */
            FM_Highlight_nothing(&marks, FM_Highlight_NO_COUNT, ms);
    }
    return 0;
}
