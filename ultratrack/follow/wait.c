/* Which focus points the original may choose from: class Wait of ultratrack/sim/guard.py, with its reasons there. In the AF task, once per record; nothing of the
   follower's own memory may be used here. Only while ours follows in this press: otherwise the original is untouched. See docs/port.md.
   Distances are the camera's position units, larger is nearer; their unit of trust is the depth of field in the record. Times in ms. */
#include "follow.h"

enum { NEAR = 3, MOST = 4,              /* depths of field that fit; the subject's own speed adds at most so many */
       NEARER = 100, FARTHER = 160,     /* ms that must speak for another distance */
       SETTLE = 200, SOME = 3,          /* ms and readings at the start */
       SILENT = 200,                    /* ms without a reading of the follower's point after which the points beside it tell the distance */
       NONE = 100,                      /* ms without any reading near the follower's point after which any point will do */
       AHEAD = 300, LONGEST = 200,      /* ms: how long the speed is carried on, how much one record can count */
       HELD = 1000,                     /* ms for which a refusal keeps the original from its contrast scan */
       STALE = 3000,                    /* ms the follower goes on without a record of ours: no request is ours any more */
       GONE = 1000,                     /* ms without a result of the follower: it is not running. But with the subject held at the side: */
       QUIET = 2 * HELD,                /* ms of requests at half press without one. While pictures are taken the follower gets none */
       POINTS = 25, SIDE = 5, COLUMNS = 13, LAST_ROW = 6,
       BAD = 2,                         /* quality of a point without a reading */
       AF_C = 6, BURST = 2,             /* a record of continuous AF at half press; any record while the camera is in a burst */
       AREA_WIDE = 5,                   /* area mode for Wide/Tracking */
       PHASE_FIRST = 3, PHASE_LAST = 9, /* columns with phase detection */
       IN_FOCUS = 1, NOT_IN_FOCUS = 2, PICKED = 4,      /* PICKED too: our distance has taken the place of the sensor stage's pick */
       REST = 500, ASIDE = 10,          /* ms and depths of field: so long at rest so near to the goal, the lens is there */
       NOWHERE = 1 << 20,
       STEPS = 3, AWAY = 12, LEAVES = 500,       /* readings, each farther than the one before; depths of field, all three times one, of four two times; ms for which the lens goes after them */
       GREW = 8, BEFORE = 1000,         /* by an eighth against the mean of so many ms: the subject has come nearer */
       /* the short search */
       REACH = 10, STEP = 250,          /* depths of field: how far at most; a hundred times that from picture to picture at most, if the lens can go so slowly */
       PAUSE = 3000,                    /* ms from one to the next */
       NEW = 0, ONE_WAY = 9, NO_MORE = 3,   /* kinds of a scan's plan: that of the running one at a new request; from here one way; there is none */
       HALF_PRESS = 8, BETWEEN = 9,     /* a request of continuous AF at half press or AF-ON, not its first one; one between the pictures of a quick burst, whose record has kind 0 */
       STAY = 2, SEARCH = 3,            /* what the running scan is, if it is ours; also for w.says: not in focus */
#if BOTH_SIDES
       LOOK = 10,                       /* the same: to both sides, before the search */
#if STRAIGHT
       DIRECT = 11,                     /* the same: where the size says, before the look */
       PAST = 5, TRIES = 3,             /* depths of field farther than it says: three it may be wrong, and the peak has to be passed; searches without a result until the size is taken anew */
#endif
#endif
};

struct point { uint8_t quality, a; int16_t distance; uint8_t rest[0x64]; };
struct record {
    uint32_t a;
    uint8_t request, b[4], area, points, d, count, e[5];            /* +4, above 6 by contrast; +9, +0xa; +0xc: records before this one */
    uint16_t center;                    /* +0x12: of the window, row * 13 + column */
    uint8_t f[0xc], aperture, f2;       /* +0x20 */
    int16_t focal;                      /* +0x22 */
    uint8_t f3[0xc];
    uint16_t depth;                     /* +0x30 */
    uint8_t g[6];
    uint32_t clock;                     /* +0x38: when it was made */
    int16_t lens;                       /* +0x3c: position */
    uint8_t g2[0x6a];
    uint16_t x, y;                      /* +0xa8: the follower's place, 640 wide, */
    uint32_t frame;                     /* +0xac: the time of its frame */
    uint8_t status, h[7];               /* +0xb0: 0 found */
    uint32_t time;                      /* +0xb8: of the measurement */
    uint8_t i[8];
    struct point point[POINTS];         /* +0xc4. By contrast there are none; the peak in the record's units is at PEAK */
};
_Static_assert(__builtin_offsetof(struct record, area) == 9 && __builtin_offsetof(struct record, count) == 0xc && __builtin_offsetof(struct record, center) == 0x12 && __builtin_offsetof(struct record, depth) == 0x30
               && __builtin_offsetof(struct record, lens) == 0x3c && __builtin_offsetof(struct record, x) == 0xa8 && __builtin_offsetof(struct record, frame) == 0xac && __builtin_offsetof(struct record, time) == 0xb8
               && __builtin_offsetof(struct record, point) == 0xc4 && sizeof(struct point) == 0x68, "record");
#define PEAK 0x4b2
struct outcome {                        /* of a record, at its +0x1560 */
    uint8_t a[0x11], has_focus;               /* 1: there is a distance, the request's result is "in focus" */
    int16_t output;                     /* the distance the lens is sent to */
    uint8_t b[0x17], once;              /* +0x158b. 0 in a burst: the original measures again before the picture */
    uint8_t uses_phase;                 /* 0: the AF task goes over to a contrast scan */
};
_Static_assert(__builtin_offsetof(struct outcome, once) == 0x2b && __builtin_offsetof(struct outcome, uses_phase) == 0x2c, "outcome");
/* What the sensor stage picked by itself. Its task writes it and then tells the AF task (0x1770040), which reads it in the function that has called the tracker (0x177081c), and starts
   the next measurement only after that. Records of kind 0 send the lens there, not to `output`. */
struct pick { uint32_t quality; int16_t place; };       /* 0, 1; 2 none; in the lens's own units */
#define PICK ((volatile struct pick *)0x1d150c0)
#define UNITS (*(const volatile uint8_t *)0x1d02f69)            /* what 0x1770dc8 gives for the other kinds */
#define FLAGS ((volatile uint32_t *)0x1b56748)                  /* what holds for each point in this record */
#define INDEX (*(const volatile uint16_t *)0x1b569aa)           /* of the present record */
struct record *record_at(int32_t index);

/* A contrast scan as the original has planned it (0x1808f58). Positions are the lens's own, larger is nearer. */
struct plan {
    uint8_t a, kind, farther, farther_too;
    int16_t backlash, start, from, to, pictures, step;              /* +4; +0xe signed, from picture to picture */
    uint32_t speed;                     /* +0x10: units per s */
    uint16_t step_10, step_depths;      /* +0x14: ten times the step; the step in 1/100 depth of field */
    uint32_t b, speeds[3];              /* +0x1c */
    uint8_t c[0x32], goes_on, d[0x31];  /* +0x5a: past the end */
    uint8_t result, e;                  /* +0x8c: 0 there is a peak. From here on what comes out of it */
    uint8_t f[0xd2], inside, g[0xf];    /* +0x160: lower on both sides of it */
    uint8_t not_before;                 /* +0x170: only after another place */
};
_Static_assert(__builtin_offsetof(struct record, clock) == 0x38 && __builtin_offsetof(struct plan, step) == 0xe && __builtin_offsetof(struct plan, speeds) == 0x1c && __builtin_offsetof(struct plan, goes_on) == 0x5a
               && __builtin_offsetof(struct plan, result) == 0x8c && __builtin_offsetof(struct plan, inside) == 0x160 && __builtin_offsetof(struct plan, not_before) == 0x170, "plan");
#define SCAN (*(const struct plan *const volatile *)0x1c27840)      /* the running one. 0 in a request without a scan: the picture is as sharp as before. To read there stops the camera */
#define TOLD_FOCUS (*(const volatile uint8_t *)0x10c7600)           /* what the shutter goes by: 2 in focus, 1 not. Stays until the next result */
#define FOCAL (*(const volatile int16_t *)0x1b47b9e)                /* of a scan: the zoom's step */
#define PHASE_NEXT (*(volatile uint8_t *)0x1c27830)                 /* 1 at the end of a contrast request: the next one asks for phase detection first */
uint32_t request_kind(void);            /* of the present one */
int32_t in_lens_units(int32_t distance, int32_t focal, uint32_t to, uint32_t from, uint32_t a, uint32_t units, uint32_t b);     /* the best focus moves with the aperture */
void make_plan(const struct plan *before, struct plan *plan);
int32_t lens_now(void);
uint32_t slowest(void);                 /* units per s that the lens can go */
void keep_in_range(int32_t focal, int16_t *from, int16_t *to);
void plan_movement(struct plan *plan, uint32_t speed, uint32_t *more);
void give_result(uint8_t *result);
void clamp_window(uint32_t request, int32_t center[2]);
uint32_t track(uint32_t a, uint32_t b, uint32_t c, uint32_t d);

#if BOTH_SIDES
#define SEARCHED(scan) ((scan) > STAY)          /* its record ends a search */
#define SCANNED(scan) (SEARCHED(scan) && SCAN)  /* and the scan was run, else the record has an earlier one's points, and the lens has not moved */
/* What a scan says of each point, by rows of the window, SIDE a row: cleared when a request begins, written after each of its scans if there is a peak (0x176b530). */
struct candidate { uint8_t kind, a; int16_t place; uint8_t b[0x10]; };     /* 0: none; in the record's units */
#define CANDIDATES(r) ((struct candidate *)((uint8_t *)(r) + 0xdc))
/* Where the original's evaluation keeps the contrast, HISTORY words for each of 7 x 7 blocks, of which the points use the first SIDE of a row, and in them a word for each picture of the running scan. */
#define CONTRAST ((const uint32_t *)(*(const uint32_t *)0x1c2794c + 4))
#define NO_LOG(c) (!((uint32_t)(c) >> 17))      /* the firmware's address was 0, or made (+ 0x11ad8) from a memory at 0: 48 blocks from there are below 0x20000. To read at 0 stops the camera */
enum { BLOCKS = 7, HISTORY = 252, PLAN_BYTES = 0x1ac };
#define LENS_AT ((const int16_t *)0x1cf5b5c)       /* where the lens was in each picture, as the motor driver notes it (0x183ebf8), in its own units */
void count_pictures(uint16_t *count);   /* of the running scan so far */
void copy_bytes(void *to, const void *from, uint32_t bytes);
#else
#define SEARCHED(scan) ((scan) == SEARCH)
#define SCANNED SEARCHED
#endif

static struct {
    uint32_t press;                     /* value of shared.pressed this belongs to */
    uint32_t asked;                     /* the time of the last record */
    uint32_t used, since;               /* a reading was used; when the last one was */
    uint32_t has_own, own;              /* the follower's point had a reading; when the last one was */
    uint32_t has_refused, refused;      /* when there were readings and none was allowed */
    int32_t spoken;                     /* 1/8 ms that speak for the readings in `odd` */
    uint32_t has_beside, beside;        /* the subject was held outside of the columns with phase detection; when it last was */
    uint32_t has_goal;                  /* the subject's own distance is known: */
    int32_t goal;                       /* the last reading of the follower's point that was used while the follower was sure */
    int32_t first, first_size;          /* its distance at the press, and its size then; or a reading that was believed against the size */
    int32_t size, usual, goal_size;     /* the subject's against the press, 1/4096, told by the follower; its mean over the last BEFORE ms; what it was when `goal` was read */
    int32_t infinity;                   /* the lens's place for it */
    int32_t recent, top;                 /* the last reading; where those began */
    uint32_t steps;                     /* of which so many in a row went farther, step by step */
    uint32_t left;                      /* when it last went away so */
    uint32_t going;                     /* the lens goes after a subject that goes away */
    uint32_t real, heard;               /* this record's choice is from readings at the subject; the goal was read in it */
    uint32_t record;                    /* the last one that was ours, also one without any reading: the follower's clock then, */
    uint32_t last_time;                 /* and its time */
    uint32_t quiet;                     /* ms of requests at half press since the follower's last result */
    uint32_t known;                     /* when the follower last was sure, by its clock; with a goal it was */
    uint32_t is_off, off;               /* the lens is not at the goal; since when; */
    int32_t rest;                       /* where it is then, */
    uint32_t still;                     /* and since when it stands there with the goal as its target */
    uint32_t says;                      /* of the last record's result, if not as the original has it: */
    int32_t wish;                       /* a short search is to begin: so far the lens is to go */
    int32_t place;                      /* where the last result sent it, in its own units */
    uint32_t last;                      /* when a search was decided the last time */
    uint32_t asks;                      /* value of shared.asked_count that has been dealt with */
    uint32_t away;                      /* a search is over, and the lens is on its way from there */
    uint32_t scan;                      /* the running scan is ours: SEARCH, STAY. It stays until phase detection is back or the hold has ended: requests by contrast don't scan */
#if BOTH_SIDES
    int32_t reach;                      /* of a look: how far the search is to go, 0: the range did not let it look to both sides */
    int32_t column, row;                /* the follower's own point in the window of the search, 0 to SIDE - 1 */
    uint16_t pictures;                  /* of the last scan */
#if STRAIGHT
    int32_t straight;                   /* of a search: how far to go at once, larger is nearer; 0: the size does not say which way */
    int32_t depth, focal;               /* of the last record: when a scan ends the present one doesn't have them yet */
    uint32_t tries, needless;           /* searches in a row that found nothing; the last look says that the subject is where it was, or near: it is not worth another one */
    int32_t went;                       /* rises() of the scan where the size says */
#endif
#endif
    uint32_t mine;                      /* the last record was one of these, or of a request in a quick burst at which the focus was held */
#if SINGLE
    uint32_t planned;                   /* the press in which the present request made a plan by contrast, 0: it is one by phase detection */
#endif
    uint32_t started, start;            /* there was a record with the follower on the subject; the time of the first */
    uint32_t settling;                  /* when the subject's distance was begun with */
    uint32_t nearer;                    /* these are nearer than the subject was */
    uint32_t early_count;
    uint32_t read;                      /* time of the last reading told to the follower */
    struct vote seen, odd;              /* readings of the subject; those that do not fit. The long ones at the end: the code is shorter so */
    int32_t early[MEDIAN];
#if BOTH_SIDES
    uint32_t look[PLAN_BYTES / 4];      /* its plan: the original leaves one that says "no more" empty, or with the last scan's results in it */
#endif
} w;

/* Words in the ring that can be read: the count is written after the word. */
static uint32_t told(void)
{
    const uint32_t count = shared.told_count;
    __asm__ volatile("dmb ish" ::: "memory");
    return count;
}

/* ms from then until the follower's last result. */
static __attribute__((noinline)) int32_t since(uint32_t time) { return (int32_t)(shared.told[(told() - 1) % TOLD] - (time << 1)) >> 1; }

/* Ours follows in the press that is on, and nobody has let go: with AF-ON let go during a half press there are still requests, one after a picture, but no new press. */
static __attribute__((noinline)) int follows(void) { return shared.active && shared.followed == shared.pressed && follower_runs() == 1 && !movie() && !single(); }

static int column_of(const struct record *r) { return (10 * r->x - 288 + 448 * 100) / 448 - 100; }

/* The follower sees the subject where nothing can be measured. */
static __attribute__((noinline)) int outside(const struct record *r) { return !r->status && (uint32_t)column_of(r) - PHASE_FIRST > PHASE_LAST - PHASE_FIRST; }

/* There, and its distance is known, and the follower was sure not long ago: the focus is held. */
static __attribute__((noinline)) int at_side(const struct record *r, int sure) { return w.has_goal && outside(r) && (sure || shared.clock - w.known <= 2 * HELD); }

/* The readings are the subject's, or may not be used, only while ours follows in the press that is on. In a burst only after a reading at half press.
   A follower that tells nothing has stopped, or the camera takes pictures: with the subject held at the side it is waited for. */
static int ours(const struct record *r, uint32_t time, int contrast)
{
    return (contrast || ((r->request == AF_C || (r->request == BURST && w.press == shared.pressed && w.used)) && r->area == AREA_WIDE && r->points == POINTS))
           && follows() && told() && ((uint32_t)since(time) + GONE <= 2 * GONE || (w.press == shared.pressed && w.quiet <= QUIET && at_side(r, 0)));
}

static int is_our_kind(uint32_t kind) { return kind == AF_C || kind == BURST; }

/* Is the subject found, and the follower sure of the frame its result in this record is from? */
static int is_sure(const struct record *r)
{
    const uint32_t count = told();
    for (uint32_t i = 1; !r->status && i <= TOLD; i++) {        /* the newest first */
        const uint32_t v = shared.told[(count - i) % TOLD];
        if (v && v >> 1 == r->frame << 1 >> 1)
            return v & 1;
    }
    return 0;
}

static int64_t size(int64_t v) { return v < 0 ? -v : v; }

static void forget(void) { w.odd.count = 0, w.spoken = 0; }

static uint32_t use(uint32_t time, int32_t twice, int point)
{
    w.used = 1;
    w.since = time;
    add_reading(&w.seen, time, twice);
    return 1u << point;
}

/* One more reading for another distance. True: from here on it is the subject's. ms in 1/8. */
static int speaks(uint32_t time, int32_t distance, uint32_t nearer, int32_t ms)
{
    if (nearer != w.nearer)
        forget();
    w.nearer = nearer;
    append_reading(&w.odd, time, 2 * distance);
    w.spoken += ms;
    if (w.spoken < 8 * (nearer ? NEARER : FARTHER) || w.odd.count < (nearer ? 2 : 4))
        return 0;
#if MEASURE
    focus_logged('D', nearer);
#endif
    w.seen = w.odd;
    w.seen.count--;
    forget();
    return 1;
}

/* The subject has become larger lately, or since its distance was read: it has come nearer. */
static __attribute__((noinline)) int grew(void)
{
    const int32_t was = w.usual < w.goal_size ? w.usual : w.goal_size;
    return w.has_goal && GREW * (w.size - was) > was;
}

/* Where it is if the size tells the distance since it was last read: as far from infinity as it is large. */
static __attribute__((noinline)) int32_t by_size(void)
{
    const int32_t way = w.goal > w.infinity ? w.goal - w.infinity : 0;
    return clamp(w.infinity + (int32_t)divide((uint64_t)way * w.size, w.goal_size), INT16_MIN, INT16_MAX);
}

/* It has come nearer, and this distance, times 4, is no nearer than it has become larger, about. */
static __attribute__((noinline)) int as_large(int32_t four, int32_t depth)
{
    if (!grew())
        return 0;
    const int32_t at = by_size();
    return four <= 4 * (at + ((at - w.goal) >> 2) + NEAR * depth);
}

/* It has become smaller since its distance was read: it has gone away. */
static __attribute__((noinline)) int shrank(void) { return w.has_goal && (GREW + 1) * w.size < GREW * w.goal_size; }

/* This distance, times 4, is no farther than the size says, about: it lags a little behind. */
static __attribute__((noinline)) int no_farther(int32_t four, int32_t at, int32_t near)
{
    const int32_t most = (at - w.infinity) >> 3;
    return four >= 4 * (at - (most > near ? most : near));
}

/* Its readings went away step by step until a moment ago. */
static __attribute__((noinline)) int leaves(void) { return w.asked - w.left <= LEAVES; }

/* It has become smaller lately, and what its own point read is, or was once when the lens was sent there since then, no farther than it is smaller than at the press, about. */
static int goes(int32_t near)
{
    const int32_t way = w.first > w.infinity ? w.first - w.infinity : 0;
    const int lately = (GREW + 1) * w.size < GREW * w.usual;
    w.going &= lately;
    return leaves() || w.going || (lately && no_farther(4 * w.goal, w.infinity + (int32_t)divide((uint64_t)way * w.size, w.first_size), near));
}

/* It has grown since the press, and this is much farther than it can be then: the point is on its edge, and reads something of what is behind it. */
static int is_short(int32_t distance)
{
    const int32_t way = w.first > w.infinity ? w.first - w.infinity : 0;
    return GREW * (w.size - w.first_size) > w.first_size && 8 * (int64_t)w.first_size * (distance - w.infinity) < 6 * (int64_t)way * w.size;
}

static void begin_with(int32_t distance) { w.first = distance, w.first_size = w.size; }

/* How far a reading is from the expected distance, or, if it has come nearer or gone away, from anywhere between that and the recent one: it may have stopped any time since. In misfit()'s units. */
static int64_t beside_the_way(const struct expected *e, int32_t twice)
{
    const int64_t m = misfit(e, twice), here = m + (int64_t)e->way * e->ms;
    if (!grew() && !shrank() && !leaves())
        return size(m);
    if ((m > 0) != (here > 0))
        return 0;
    return size(m) < size(here) ? size(m) : size(here);
}

/* Bits of the points that may be chosen. has: those with a reading; near: those of them within 1 of the follower's; follower: its own, or -1. */
static uint32_t allowed(const struct record *r, uint32_t has, uint32_t near, int follower, const uint8_t *away, int sure)
{
    const uint32_t time = r->time;
    const int32_t depth = r->depth;
    const uint32_t between = time - w.asked;
    int32_t passed = between < LONGEST ? between : LONGEST;     /* only used after the first record */
    if (w.asked)
        w.usual += (w.size - w.usual) * passed / BEFORE;
    w.asked = time;
    if (r->status) {                                    /* lost: the focus stays, whatever is measured */
        forget();
        return 0;
    }
    if (!w.started)
        w.start = time;
    w.started = 1;
    const struct point *p = r->point;
    int own = follower >= 0;
    if (!w.used || (!w.has_own && own)) {               /* a new press, or the first reading of the follower's own point */
        if (!w.used && !near && time - w.start >= NONE)
            near = has;
        if (!near)
            return 0;
        int first = follower;
        if (!own)
            for (int k = 0; k < POINTS; k++)
                if (near >> k & 1 && (first < 0 || away[k] < away[first] || (away[k] == away[first] && p[k].distance > p[first].distance)))
                    first = k;
        w.settling = time;
        begin_with(w.early[0] = w.recent = w.top = p[first].distance);
        w.steps = 0;
        w.early_count = 1;
        forget();
        w.seen.count = 0;
        w.has_own = own;
        w.own = time;
        return use(time, 2 * w.early[0], first);
    }
    uint32_t large_enough = 0;
    for (int k = POINTS; k--;)
        large_enough |= near >> k & 1 && !is_short(p[k].distance);
    if (own && large_enough && is_short(p[follower].distance)) {            /* and a point beside it reads what can be */
        if (speaks(time, p[follower].distance, 0, passed)) {
            begin_with(p[follower].distance);
            return use(time, 2 * p[follower].distance, follower);
        }
        near &= ~(1u << follower);
        own = 0;
    }
    /* The size is late when it goes away from very near: the picture becomes blurred first. But then the readings go away step by step, which nothing behind a subject at rest does. See Wait.allowed(). */
    int best = -1;
    int32_t most = INT32_MIN;
    for (int k = 0; k < POINTS; k++)
        if (near >> k & 1) {
            const int32_t d = p[k].distance;
            if (d > most)
                most = d, best = k;
        }
    if (own)
        best = follower;
    const int going = w.steps >= STEPS;
    if (near && (own || going)) {                       /* only its own point can begin it: beside something at rest a wall may slope away */
        const int32_t d = p[best].distance, step = w.recent - d;
        if ((sure || going) && step >= depth && step <= (w.recent - w.infinity) >> (going ? 1 : 2) && most <= (w.steps ? w.top - (int32_t)w.steps * depth : w.recent))
            w.steps++;
        else
            w.steps = 0, w.top = d;
        w.recent = d;
        if (w.steps >= STEPS && (int32_t)(w.steps - 2) * (w.top - d) >= AWAY * depth) {
            w.left = time;
            forget();
            w.own = own ? time : w.own;
            return use(time, 2 * d, best);
        }
    }
    if (own) {
        const uint32_t ms = time - w.own;
        passed = ms < LONGEST ? ms : LONGEST;           /* the records between without a reading count for this one */
        w.own = time;
        if (sure && (time - w.settling < SETTLE || (w.early_count < SOME && time - w.settling < 3 * SETTLE))) {
            if (w.early_count < MEDIAN)
                w.early[w.early_count++] = p[follower].distance;
            w.seen.count = 0;
            const int32_t twice = twice_median(w.early, w.early_count);
            use(time, twice, 0);
            begin_with(twice / 2);
            return away_from_zero(2 * p[follower].distance - twice) <= 2 * NEAR * depth ? 1u << follower : 0;
        }
    }
    const uint32_t last = w.since + AHEAD;
    struct expected e;
    expect(&e, &w.seen, (int32_t)(time - last) < 0 ? time : last, depth, 2);
    const int64_t unit = 4 * (int64_t)depth * e.per, moved = e.moved < (MOST - 1) * unit ? e.moved : (MOST - 1) * unit;
    uint32_t fits = 0;
    for (int k = POINTS; k--;) {
        const int32_t four = 4 * p[k].distance;
        if (near >> k & 1 && (beside_the_way(&e, four / 2) <= NEAR * unit + moved
            || ((!own || k == follower) && four > e.at && as_large(four, depth))))              /* or nearer, and as much larger */
            fits |= 1u << k;
    }
    if (own && 4 * p[follower].distance < e.at && shrank() && no_farther(4 * p[follower].distance, by_size(), NEAR * depth))        /* farther, and as much smaller; only its own point: those beside it see what is behind something small */
        if (!(fits >> follower & 1))
            w.seen.count = 0, fits |= 1u << follower;                   /* from here on it is there, not on its way between the two */
    if (own) {
        const int32_t d = p[follower].distance;
        if (fits >> follower & 1) {
            w.spoken -= 4 * passed;
            if (!w.nearer || w.spoken <= 0)
                forget();
            return use(time, 2 * d, follower);
        }
        const uint32_t nearer = misfit(&e, 2 * d) > 0;
        if (nearer && w.has_goal && GREW * (w.size - w.goal_size) > w.goal_size)
            passed *= 2;                                /* it has grown since its distance was read last, so a nearer one is no surprise */
        if (speaks(time, d, nearer, sure || nearer ? 8 * passed : passed))
            return use(time, 2 * d, follower);
    } else if (near && (!w.has_own || time - w.own > SILENT)) {
        const uint32_t from = fits ? fits : near;
        best = -1;
        for (int k = 0; k < POINTS; k++)
            if (from >> k & 1 && (best < 0 || size(misfit(&e, 2 * p[k].distance)) < size(misfit(&e, 2 * p[best].distance))))
                best = k;
        const int32_t d = p[best].distance;
        if (fits) {
            forget();
            use(time, 2 * d, best);
        } else if (!sure && speaks(time, d, misfit(&e, 2 * d) > 0, passed)) {
            return use(time, 2 * d, best);
        }
    }
    return fits;
}

/* Never 0 while ours follows. */
static __attribute__((noinline)) void hear_size(void) { w.size = shared.size, w.size += !w.size; }

/* A new press starts anew. */
static void begin(void)
{
    const uint32_t press = shared.pressed;
    if (w.press == press)               /* never 0 */
        return;
    for (uint32_t *p = (uint32_t *)&w, n = sizeof w / 4; n; n--)
        *p++ = 0;
    w.press = press;
    w.usual = w.goal_size = AS_PRESSED;
}

/* Before the original chooses a point (0x18b14d4). To refuse a point is to make it one that could not be measured. In a burst never all of them:
   with 2 s of that the original would do a contrast scan between two pictures. But with the subject at the side: there on_track() holds. */
void on_choose(struct record *r)
{
    w.real = w.heard = 0;
    if (!ours(r, r->time, 0))
        return;
    begin();
    hear_size();
    w.infinity = AT_INFINITY(r->focal, 0);
    const int burst = r->request == BURST;
    const int left = r->center % COLUMNS - SIDE / 2, top = r->center / COLUMNS - SIDE / 2;
    const int column = clamp(column_of(r), 0, COLUMNS - 1), row = clamp((10 * r->y - 832 + 448 * 100) / 448 - 100, 0, LAST_ROW);
    uint32_t has = 0, near = 0;
    int follower = -1;
    uint8_t away[POINTS];
    for (int k = 0; k < POINTS; k++) {
        const int x = away_from_zero(left + k % SIDE - column), y = away_from_zero(top + k / SIDE - row);
        away[k] = x > y ? x : y;
        if (r->point[k].quality >= BAD)
            continue;
        has |= 1u << k;
        near |= (away[k] <= 1) << k;
        if (!away[k])
            follower = k;
    }
    if (!burst && !r->status && follower >= 0 && (r->time != w.read || !shared.read_count)) {         /* for the follower: how large the subject is now */
        const uint32_t n = shared.read_count;
        shared.read[n % READS].time = w.read = r->time;
        shared.read[n % READS].distance = r->point[follower].distance;
        shared.read[n % READS].depth = r->depth;
        __asm__ volatile("dmb ish" ::: "memory");
        shared.read_count = n + 1;
    }
#if MEASURE
    if (!burst) {
        const int32_t four = follower >= 0 && w.seen.count ? 4 * r->point[follower].distance - recent_distance(&w.seen) : 0;
        const uint32_t depths = divide(away_from_zero(four), 4 * r->depth + 1);
        const int32_t most = depths < 99 ? depths : 99;
        record_logged(r->x, r->lens, follower < 0 || !w.seen.count ? NO_READING : four < 0 ? -most : most);
    }
#endif
    const int sure = is_sure(r);
    const uint32_t may = allowed(r, has, near, follower, away, sure);
    w.real = may && !(may & ~near);
    const int own = follower >= 0 && may >> follower & 1;
    const int stepped = w.left == r->time;
    if (stepped || (own && (sure || leaves()))) {
        w.heard = w.has_goal = 1;
        w.goal = stepped ? w.recent : r->point[follower].distance;
        w.goal_size = w.size;
    } else if (w.real && (own || !outside(r))) {
        const int32_t now = own ? 4 * r->point[follower].distance : recent_distance(&w.seen);
        if (away_from_zero(now - 4 * w.goal) > 4 * NEAR * r->depth) {
            if (!as_large(now, r->depth) && !(shrank() && no_farther(now, by_size(), NEAR * r->depth)))
                w.has_goal = 0;         /* the focus goes somewhere else, and nobody is sure that this is the subject */
            else if (sure && GREW * (w.size - w.usual) <= w.usual) {            /* it stands again */
                const int32_t last = w.seen.seen[w.seen.count - 1].distance / 2, at = by_size();
                if (last > w.goal && last >= at - ((at - w.goal) >> 2))
                    w.goal = last, w.goal_size = w.size;        /* it has come as much nearer as it has grown: known again, and nothing much nearer is right from here on */
            }
        }
    }
    if (burst && !may && !at_side(r, sure))
        return;
    if (!burst && (w.has_goal ? has : near) && !may && w.used && !outside(r)) {     /* its distance not known, and nothing near it: only a scan finds it again */
        w.has_refused = 1;
        w.refused = r->time;
#if MEASURE
        refusal_measured();
#endif
    }
    for (int k = POINTS; k--;)
        if (!(may >> k & 1)) {
            FLAGS[k] = 0;
            r->point[k].quality = BAD;
        }
}

/* The subject's distance is known in the press that is on, and there was a record of it not long ago, by the follower's clock. */
static __attribute__((noinline)) int knows(void) { return follows() && w.press == shared.pressed && w.has_goal && shared.clock - w.record <= STALE; }

/* The present request is not the original's alone. A search, or what is left of it, is only for those of continuous AF: another way to focus is no new press for the follower. */
static __attribute__((noinline)) int searches(void) { return knows() && request_kind() == HALF_PRESS; }

/* The original keeps the window's centre 2 points from the edge (0x17aee20), but allows phase detection only with a centre in the columns that have it, else it
   runs the lens through its range by contrast. While the subject's distance is known the centre stays in those columns. That holds
   for the request of kind 9 in a quick burst too, else that would scan.
   Only for a short search, which the very next request begins, the window is let go, and not for a picture. */
void on_window(uint32_t request, int32_t center[2])
{
#if BOTH_SIDES
    const int32_t x = center[0], y = center[1];
#endif
    clamp_window(request, center);
    if (!searches())
        w.wish = w.scan = 0;
#if BOTH_SIDES
    if (w.wish)
        w.column = clamp(x - center[0] + SIDE / 2, 0, SIDE - 1), w.row = clamp(y - center[1] + SIDE / 2, 0, SIDE - 1);      /* in 1:1 the centre stays in columns 4 to 8, and the point may be beside the window */
#endif
    if (!w.wish && knows())
        center[0] = clamp(center[0], PHASE_FIRST, PHASE_LAST);
}

#if BOTH_SIDES
/* Of the block, by picture. */
static __attribute__((noinline)) const uint32_t *contrast(int block) { return CONTRAST + HISTORY * block; }

/* The look is over: is the follower's own point sharper by a tenth on one side than where the lens was, and than on the other side? 1 nearer, -1 farther, 0 no. */
static int sharper_side(void)
{
    const uint32_t *const c = contrast(BLOCKS * w.row + w.column);
    if (w.pictures < 3 || NO_LOG(c))
        return 0;
    uint32_t other = c[0], best = c[2];
    int side = 1;
    if (other > best)
        best = other, other = c[2], side = -1;
    if (other < c[1])
        other = c[1];
    return best > other && best - other > other / 10 ? side : 0;
}

#if STRAIGHT
/* Sharper by a tenth? */
static int clearly(uint32_t a, uint32_t b) { return a > b && a - b > b / 10; }

/* The scan went where the size says. As after a look: was the own point clearly sharper in the second picture than in the first, a step before it (1), or clearly less so (-1)? */
static int rises(void)
{
    const uint32_t *const c = contrast(BLOCKS * w.row + w.column);
    return w.pictures > 2 && !NO_LOG(c) ? clearly(c[1], c[0]) - clearly(c[0], c[1]) : 0;
}
#endif

/* Block k of the scan had its best picture between worse ones: not the first, nor the last or one taken where the lens stood then, as it stands still for some at the end of its way. A contrast
   that only rises has its place at that end, by the original's reckoning, and nothing in the record tells it from a peak. */
static int falls(int k, int depth)
{
    const uint32_t *const c = contrast(k);              /* not 0: sharper_side() or rises() has just let this search go on */
    const int last = w.pictures - 1;
    int best = last;
    for (int i = last; --i >= 0;)
        if (c[i] >= c[best])
            best = i;
    return best && c[last] < c[best] && away_from_zero(LENS_AT[best] - LENS_AT[last]) >= depth;
}

/* Rule `front` of ultratrack/sim/points/rules.py, chosen there and not to be tuned: the nearest place that two of the 3 x 3 points about the follower's own agree on is the subject, as what is behind it can't
   be in front of it. Not if half of the points that show no subject 32 cm wide say the same, nor if the points whose place it is, one or two, were not seen to fall. */
static int find_front(const struct record *r)
{
    const struct candidate *c = CANDIDATES(r);
#if STRAIGHT
    const int depth = w.depth, focal = w.focal;
#else
    const int depth = r->depth, focal = r->focal;
#endif
    struct lens lens;
    const int32_t way = way_in_picture(&lens, w.goal, focal);       /* 1/100 um. Half of its width in points: way / (100 focal length in 1/10 mm). Not known, 0: no point shows it alone */
    int32_t about[9], beside[POINTS], group[9], best = INT32_MIN;
    uint8_t block[9];
    int n = 0, others = 0, b = 0;
    for (int y = -w.row, i = SIDE; i; i--, y++, b += BLOCKS - SIDE)
        for (int x = -w.column, k = SIDE; k; k--, x++, c++, b++) {
            if (!c->kind)
                continue;
            if ((uint32_t)(x + 1) <= 2 && (uint32_t)(y + 1) <= 2)
                block[n] = b, about[n++] = c->place;
            if (x && (100 * away_from_zero(x) - 50) * lens.focal >= way)
                beside[others++] = c->place;
        }
    for (int i = n; i--;) {
        int m = 0;
        for (int k = n; k--;)
            if (2 * away_from_zero(about[i] - about[k]) <= 3 * depth)
                group[m++] = about[k];
        const int32_t twice = twice_median(group, m);
        if (m > 1 && twice > best)
            best = twice;
    }
    if (best == INT32_MIN)
        return 0;
    int speaks = others;                /* less two for each that says the same */
    for (int i = others; i--;)
        if (away_from_zero(best - 2 * beside[i]) < 4 * depth)
            speaks -= 2;
    if (others >= 3 && speaks <= 0)
        return 0;
    int nearest = INT32_MAX;            /* odd: all of the nearest were seen to fall */
    for (int i = n; i--;) {
        const int away = 2 * away_from_zero(2 * about[i] - best) + falls(block[i], depth);
        if (away < nearest)
            nearest = away;
    }
    if (!(nearest & 1))
        return 0;
    w.goal = best >> 1;
    return 1;
}
#endif

/* The original has made the plan of a scan and has not used it yet (0x17b72f0, in place of 0x1808f58); it is cleared and made anew each time. A search goes at most
   REACH nearer (never farther, see there) and nothing follows it. `after` it a request by contrast doesn't search: the lens goes back to the subject's distance and stays. Never
   NO_MORE for the first plan of a request, nor a plan without a way: the AF task would wait for a lens that was never sent off. See class Search of ultratrack/sim/short_search.py.
   With BOTH_SIDES the first plan is a look, with a picture a step farther, one where the lens is and one a step nearer; when it is over the same request goes on from where the lens was
   with a search to the sharper side, or not at all. See class BothSides. */
void on_plan(const struct plan *before, struct plan *p)
{
    make_plan(before, p);
#if BOTH_SIDES
    int step, from, to;
    if (before->kind != NEW) {
        const int scan = w.scan;
        if (!scan)
            return;
        count_pictures(&w.pictures);
#if STRAIGHT
        if (scan == DIRECT) {
            const int32_t goal = w.goal;
            w.went = rises();
            const int found = w.went > 0 && find_front(record_at(INDEX));
            w.goal = goal;              /* on_track() takes it, with the record */
            if (found) {
                w.scan = SEARCH;
                p->kind = NO_MORE;
                return;
            }
            copy_bytes(p, w.look, PLAN_BYTES);
            w.scan = LOOK;
            from = p->start;
            goto look;
        }
        int side = 0, before = 0;
        if (scan == LOOK && w.reach) {
            const uint32_t *const c = contrast(BLOCKS * w.row + w.column);
            side = sharper_side();
            if (side * w.straight > 0) {
                if (w.went > 0)
                    side = 0;           /* there it has been */
                else
                    before = side, w.needless = 1;      /* near: that scan began beyond it. Again, from a step before the old place, for a picture on both sides of it */
            } else if (!side && w.pictures > 2 && !NO_LOG(c))
                w.needless = clearly(c[1], c[0]) + clearly(c[1], c[2]) > (w.went >= 0);     /* noise is not enough. Against one side if that way it only got less sharp: it is between */
        }
#else
        const int side = scan == LOOK && w.reach ? sharper_side() : 0;
#endif
        if (!side) {
            p->kind = NO_MORE;
            return;
        }
        copy_bytes(p, w.look, PLAN_BYTES);
        struct candidate *c = CANDIDATES(record_at(INDEX));
        for (int k = POINTS; k--; c++)
            c->kind = 0;
        w.scan = SEARCH;
        step = p->step;
        from = p->start;
        to = from + side * w.reach;
#if STRAIGHT
        from -= before * step;
#endif
#if MEASURE
        focus_logged('S', side > 0);
#endif
        goto go;
    }
#else
    if (before->kind != NEW) {
        if (w.scan)
            p->kind = NO_MORE;
        return;
    }
#endif
    const int32_t way = w.wish, after = w.scan;
#if SINGLE
    w.planned = shared.pressed;
    if (way || TOLD_FOCUS != 2)         /* the original scans again and again, and the shutter has "in focus" all along: that is not shown */
        colour_measured(0, 0, 1);
#endif
    w.wish = w.scan = 0;
#if STRAIGHT
    w.needless = w.went = 0;
#endif
    if (!(way | after) || !searches() || p->kind == NO_MORE)
        return;
    uint32_t slower = (p->step_depths + STEP - 1) / STEP;
    const uint32_t most = p->speed / slowest();
    if (slower > most)
        slower = most;
#if !BOTH_SIDES
    int
#endif
    step = away_from_zero(p->step);
    if (slower > 1) {
        p->speed = p->speeds[0] = p->speeds[1] = p->speeds[2] = p->speed / slower;
        p->step_10 /= slower;
        p->step_depths /= slower;
        step = (uint32_t)step / slower;
    }
#if BOTH_SIDES
    from = lens_now();
    to = w.place;
    w.scan = STAY;
    if (way) {
        w.scan = LOOK;
        p->start = from;                /* kept with it: where the lens was */
        w.reach = way;
#if STRAIGHT
        p->step = step;
        copy_bytes(w.look, p, PLAN_BYTES);
        if (w.straight) {
            w.scan = DIRECT;
            to = from + w.straight;
#if MEASURE
            focus_logged('S', w.straight > 0);
#endif
            goto go;
        }
    look:
        step = p->step;
#endif
        to = from + 3 * step / 2;       /* a picture is taken half a step on */
        from -= 3 * step / 2;
#if !STRAIGHT
        p->step = step;
        copy_bytes(w.look, p, PLAN_BYTES);
#endif
    }
go:
    p->from = from;
    p->to = clamp(to, INT16_MIN, INT16_MAX);
    keep_in_range(FOCAL, &p->from, &p->to);
    if (w.scan == LOOK && (p->from != from || p->to != to))
        w.reach = 0;
#else
    p->from = lens_now();
    p->to = way ? clamp(p->from + way, INT16_MIN, INT16_MAX) : w.place;
    keep_in_range(FOCAL, &p->from, &p->to);
#endif
    if (p->to == p->from)
        p->to--;                        /* there, or at the end of its range */
    p->start = p->from;
    p->kind = ONE_WAY;
    p->farther = p->farther_too = p->to < p->from;
    p->step = p->farther ? -step : step;
    if (p->a != 1)                      /* how the lens is driven: only then the number of pictures counts */
        p->pictures = (uint32_t)(away_from_zero(p->to - p->from) + step - 1) / step;
    p->backlash = p->not_before = 0;
    plan_movement(p, p->speed, 0);
#if !BOTH_SIDES
    w.scan = way ? SEARCH : STAY;
#endif
#if MEASURE
#if BOTH_SIDES
    if (w.scan == STAY)
#else
    if (way)
        focus_logged('S', 1);
    else
#endif
        after_logged(*(const volatile uint8_t *)0x1be11a1);     /* why not by phase detection */
#endif
}

/* A request's result goes to the camera (0x17728a4, and 0x176db0c by contrast, in place of 0x1769a44). +2: 0 in focus, 2 not; with AF-C priority FOCUS no picture is taken with 2, and a record
   without a distance gives that. +3: the same for the display, where the original lets a good one last for some records. At the side it is in focus when the
   lens is at the subject's distance. After a short search the next request goes back to phase detection, which the original would do only when several scans in a row
   had found a peak at the same place (0x1767f9c). If it is not allowed there, that request scans by contrast after all, and on_plan() has it. */
void on_result(uint8_t *result)
{
    if (w.says)                         /* on_track() has just had this record */
        result[2] = result[3] = w.says & 2;
    if (w.says & PICKED)
        result[0x1ac] = 0;              /* the lens's offset, which a pick doesn't have in it, is to be added: ours has */
    if (w.scan)
        PHASE_NEXT = 1;
    w.place = *(const int16_t *)(result + 4);
    give_result(result);
#if SINGLE
    if (w.planned == shared.pressed)    /* never a word from the press before */
        colour_measured(0, 0, result[2] > 1);
    single_result(result);
#endif
}

#if MEASURE
/* A record by contrast that is complete: what every point said, for the menu. Not a scan of ours that only keeps the lens where it is. */
static __attribute__((noinline)) void log_scan(const struct record *r, const struct outcome *o)
{
    if (r->request <= AF_C || r->area != AREA_WIDE || r->points != POINTS || w.scan == STAY)
        return;
    const int x = column_of(r) - r->center % COLUMNS + SIDE / 2, y = (10 * r->y - 832 + 448 * 100) / 448 - 100 - r->center / COLUMNS + SIDE / 2;
    const uint8_t pick = *((const uint8_t *)r + 0xe);
    const struct plan *const s = SCAN;
    if (!s)
        return;
    const int32_t field[SCAN_FIELDS] = {
        [SCAN_FLAGS] = (!s->result && s->inside == 1) + 2 * SEARCHED(w.scan), [SCAN_OUTPUT] = o->output, [SCAN_PICK] = pick < POINTS ? pick : NOT_KNOWN,
        [SCAN_OWN] = !r->status && (uint32_t)x < SIDE && (uint32_t)y < SIDE ? SIDE * y + x : NOT_KNOWN, [SCAN_START] = s->from, [SCAN_END] = r->lens,
        [SCAN_PEAK] = *(const int16_t *)((const uint8_t *)r + PEAK), [SCAN_GOAL] = w.press == shared.pressed && w.has_goal ? w.goal : NOT_KNOWN, [SCAN_DEPTH] = r->depth,
        [SCAN_CENTER] = r->center };
    scan_logged((const uint8_t *)r + 0xdc, field);
}
#endif

/* The original's tracker with its choice (0x18ae18c). While readings were refused, and a while longer, the focus stays: no contrast scan. With the subject at the side
   it stays at the subject's own distance, and the lens is sent back there if the original measured something else in between. In a quick burst that distance takes the place of
   the sensor stage's pick, but only right after a record of ours: a request in single AF is none, and what the burst found in the middle may be the subject. See Wait.holds(). */
uint32_t on_track(uint32_t a, uint32_t b, uint32_t c, uint32_t d)
{
    typeof(w) *v = &w;
    __asm__("" : "+r" (v));
    const uint32_t result = track(a, b, c, d);
    struct record *r = record_at(INDEX);
    struct outcome *o = (struct outcome *)((uint8_t *)r + 0x1560);
    __asm__("" : "+r" (o));             /* kept in a register: the code is shorter so */
#if MEASURE
    if (r->request == AF_C && r->area == AREA_WIDE)
        record_measured(r->time);
    if (v->scan && r->request == AF_C)
        after_logged(0);
    log_scan(r, o);
#endif
    const uint32_t by_subject = v->real, heard = v->heard, scan = r->request > AF_C ? v->scan : 0;
    const int sure = is_sure(r);
    const uint32_t time = scan ? r->clock : r->time, asked = shared.asked_count;
#if SINGLE
    if (r->request <= AF_C)
        v->planned = 0;
#endif
    int side = at_side(r, sure);
    const int between = side && !r->request && v->mine && request_kind() == BETWEEN;
    int32_t wish = 0;
    uint32_t held = 0;
    v->mine = 0;
    v->real = v->heard = 0;               /* the choice is not asked when nothing at all was measured */
    v->says = v->scan = scan;             /* the lens is still on its way */
    if (v->press == shared.pressed && ours(r, time, scan | between)) {
        v->mine = 1;
        hear_size();
        const int32_t depth = r->depth, near = NEAR * depth;
#if STRAIGHT
        v->depth = depth, v->focal = r->focal;
#endif
        const int burst = r->request < AF_C;
        const uint32_t clock = shared.clock, passed = time - v->last_time;
        v->last_time = time;
        v->quiet += passed < LONGEST ? passed : LONGEST;
        if (burst || clock != v->record)
            v->quiet = 0;
        v->record = clock;
        if (sure)
            v->known = clock;
        if (SCANNED(scan)) {
#if !STRAIGHT
            v->away = 1;
#endif
#if !BOTH_SIDES
            const struct plan *const s = SCAN;
            const int found = sure && s && !s->result && s->inside == 1;
#endif
#if MEASURE
            const int32_t old = v->goal;
#endif
#if BOTH_SIDES
            const int found = sure && scan == SEARCH && find_front(r);
#endif
#if STRAIGHT
            if (found || v->needless || ++v->tries >= TRIES)
                v->away = 1, v->tries = 0;       /* else the follower keeps the size from before, and asks again */
#endif
            if (found) {
#if !BOTH_SIDES
                v->goal = *(int16_t *)((uint8_t *)r + PEAK);
#endif
                v->goal_size = v->size;
                v->has_own = 0;                  /* the next reading of the follower's point begins its distance anew */
            }
#if MEASURE
            record_logged(r->x, r->lens, (v->goal - old) / (depth + !depth));
            focus_logged('E', found);
            size_seen.found += found;
#endif
        }
        if (scan)
            o->output = v->goal;         /* also if the subject is lost: without a peak the original sends the lens to its place for "nothing found" */
        if (v->has_goal) {
            if (side && (!v->has_beside || time - v->beside > HELD) && grew()) {
                v->goal = by_size(), v->goal_size = v->size;    /* it has grown since it was read, and out here nothing will be */
#if STRAIGHT
                v->away = 1, v->tries = 0;       /* the change is in the goal now, also after a slow search without a result: it is not to be asked for again, */
                shared.held = 0;                 /* and the follower looks at the size anew, but only once the lens is there */
#endif
            }
            const int32_t away = away_from_zero(r->lens - v->goal);
            int there = away <= near;
            const int real = by_subject && o->has_focus == 1 && away_from_zero(o->output - v->goal) <= near;
            if (there || real || heard) {
                v->is_off = 0;
            } else if (side || v->is_off) {
                if (!v->is_off)
                    v->is_off = 1, v->off = time, v->rest = NOWHERE;
                if (away_from_zero(r->lens - v->rest) > depth || (!side && o->output != v->goal))
                    v->rest = r->lens, v->still = time;
                there = time - v->still >= REST && away <= ASIDE * depth;
                if (there)
                    v->off = time;
                else if (side && time - v->off > HELD)
                    v->has_goal = side = 0;                      /* it does not get there */
            }
            const int32_t output = o->output;
            if (!side && r->request == AF_C && sure && !r->status && grew()) {              /* it comes nearer: the original takes that for an outlier, or nothing can be read so far out of focus */
                const int32_t to = by_subject && !heard ? recent_distance(&v->seen) / 4 : by_size();
                if (to - o->output > near)
                    o->output = to;
            }
            if (goes(near) && !side && r->request == AF_C && (sure || leaves()) && !r->status && (heard || !by_subject) && output - v->goal > near)
                o->output = v->goal, v->going = 1;      /* the same when it goes away, but only to what its own point has read; also if nothing can be read while the lens is on its way there */
            if (side) {
                held = there ? v->press : shared.held;           /* once the lens has been there, not before: the size would be taken out of focus */
                if (v->away && !SEARCHED(scan) && (away <= depth || time - v->last > HELD)) {
                    v->away = 0;
                    shared.searched++;                          /* the picture is sharp again: the follower takes a new look at how large the subject is */
                }
                if (there && sure && !burst && asked != v->asks && time - v->last >= PAUSE) {
                    __asm__ volatile("dmb ish" ::: "memory");
                    if (shared.asked == v->press) {
                        wish = REACH * depth;
#if STRAIGHT
                        const int32_t from_infinity = v->goal > v->infinity ? v->goal - v->infinity : 0;
                        const int32_t moved = shared.changed * 3 * from_infinity / 512, far = away_from_zero(moved);
                        const int32_t reach = clamp(far + PAST * depth, wish, 2 * wish);
                        v->straight = far < near ? 0 : moved > 0 ? reach : -reach;
#endif
                        v->last = time;
                    }
                }
                v->has_beside = v->has_refused = 1, v->beside = v->refused = time;
                if (!real) {
                    v->says = there && clock - v->known <= HELD ? IN_FOCUS : NOT_IN_FOCUS;
                    o->output = v->goal;
                    if (between) {
                        v->says += PICKED;
                        PICK->place = in_lens_units(v->goal, r->focal, 0, r->aperture, 0, UNITS, 1);
                        PICK->quality = 0;
                    }
                }
            }
        }
        const uint32_t *const holds = burst ? &v->has_beside : &v->has_refused;       /* and the time behind it */
        if (holds[0] && time - holds[1] <= HELD) {
#if MEASURE
            if (!o->uses_phase)
                hold_measured();
#endif
            o->uses_phase = 1;
            if (burst)
                o->once = 1;
        } else {
            v->scan = 0;
            if (!o->uses_phase && !r->status && !outside(r))
                v->has_goal = 0;         /* the scan finds the subject, or whatever is there */
        }
#if SINGLE
        colour_measured(r->status ? NOT_KNOWN : side && v->says ? (int32_t)(v->says & 2) << 20 : o->has_focus == 1 ? o->output - r->lens : v->has_goal ? v->goal - r->lens : NOT_KNOWN,
                        depth, !o->uses_phase && o->has_focus != 1);
#endif
    } else {
        v->scan = 0;
        if (is_our_kind(r->request))
            v->has_goal = 0;             /* the follower has stopped, or another area */
        else
            v->rest = NOWHERE;           /* another request moves the lens */
    }
    shared.held = held;
#if STRAIGHT
    if (!held)
        v->tries = 0;                    /* the follower's look at the size is gone, and what is asked for next is another change */
#endif
    v->wish = wish;                      /* only the very next request begins it */
    v->asks = asked;                     /* taken now or never */
#if MEASURE
    if (r->request == AF_C && r->area == AREA_WIDE && !o->uses_phase)
        phase_logged(99);
#endif
    return result;
}
