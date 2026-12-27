/* What to do with every picture: class Guard in ultratrack/sim/guard.py, all parts but `wait` (which points may be used: wait.c). See docs/port.md. */
#include "follow.h"

enum { NO_MATCH = 10000000, TAKEN = 50000,      /* scores; the second one, for a place the original did not find, is about that of a frame with some blur */
       HALF = 8, SCALE = 2,                     /* of the template, working pixels; 640 wide pixels in one */
       LIMIT = SHARE(.68),      /* largest difference of a match from the first look, relative to the look's contrast */
       LEARNT = SHARE(.62),     /* the same for a match from which the renewed look learns */
       FOUND = SHARE(.5),       /* the limit while the subject is lost, or when no match was under it for STALE ms */
       CLEAR = SHARE(.25),      /* this is the subject for sure */
       ALIKE = SHARE(.12),      /* looks as usual up to this, and up to twice the usual */
       SAME = SHARE(.1),        /* a place looks better than the expected one only by more than this */
       BETTER = SHARE(.1),      /* in doubt a place elsewhere must look this much better than the present match */
       SMEARED = SHARE(.8),     /* in a fast turn the expected place may differ as much */
       MOST_OUT = SHARE(.8), STANDS = SHARE(.55), AROUND = 12,  /* stands out: up to this, and up to this share of the places so many pixels beside it */
       DEAREST = SHARE(.2),     /* the most a place can cost; so much 100 pixels cost */
       UNKNOWN = 1 << 24,       /* a difference */
       DOUBT = 200,             /* ms without a match under FOUND after which the subject is also looked for elsewhere */
       STALE = 1000,
       USUAL = 250,             /* ms in which the differences count as usual */
       SHARPEN = 400,           /* ms after a press in which a sharper first look is learnt */
       BRIEF = 100,             /* ms without a match after which the subject counts as lost; ms after a fast turn that still belong to it */
       RENEW = 180,             /* the renewed look moves by 1/180 per ms towards each match, at most by half */
       SLOW = 4, AHEAD = 800,   /* how slowly the own speed follows the last matches; ms for which it is carried on */
       FAST = 2,                /* pixels per ms: a fast turn */
       CLOSE = 48,              /* the subject is looked for so far around when the last match was none or a poor one, in a fast turn */
       RUN = 120, MOVES = 8,    /* and so far when it was good, if the picture moves by so much from frame to frame */
       APART = 48, SPOT = 24,   /* what looks like the subject at least so far from it is something else, and nothing this near to that is the subject */
       WATCH = 250, REMEMBERED = 2000,          /* ms between two looks around for such things; for which they are remembered */
       RIVALS = 5,
       FAR = 32, NEAR = 16,     /* how far the original may search, working pixels (it does 60): alone in a frame, and in one in which our wide search ran.
                                   So no frame has two full searches: ultratrack/sim/follow_cost.py */
       CLOSER = 20, LEAP = 4,   /* the looks are taken anew when the distance has changed by 1/20; depths of field that count as a jump of it */
       MEMORY = 1000,           /* ms for which a reading counts */
       LITTLE = 20,             /* a frame in which it searches less has time for a look around */
       DIFFERENCES = 32, LONG = 1 << 20,
       SPEED = 1 << 20 };       /* a speed of 1 pixel per ms */

static struct {
    uint32_t rescan_seen, pressed, matched, good, now;     /* times in ms */
    int32_t place[2], total[2], speed[2];       /* last match; movement of the picture since, whole pixels; the subject's own */
    int32_t near[2];                    /* where the subject should be in this frame */
    int32_t sighted[2], has_sighted;    /* where the look sees it */
    uint32_t lost, missed, jumped, doubted, scans, scanned, running, radius;
    uint32_t reach;                     /* how far the original may search in this frame, working pixels */
    uint32_t here;                      /* difference of the last match from the first look */
    uint32_t seen, fast, swinging, swung;       /* there was a frame; the picture moves fast; it did, and when */
    uint32_t shaken;                    /* the movement since the last match may be measured wrongly */
    uint32_t watched, rivals;           /* when things that look like the subject were looked for, and how many there are */
    int32_t rival[RIVALS][2];
    uint32_t alike_count;
    struct { uint32_t time, difference; } alike[DIFFERENCES];           /* of the good matches of the last 250 ms */
    uint32_t heard;                     /* readings of the subject's distance used so far, of shared.read_count */
    struct vote distance, odd;          /* its last ones; those that do not fit */
    uint32_t leapt, sized;              /* it is another distance at once; there is a `size` */
    int32_t size, depth;                /* 4 x the distance at which the looks were taken; depth of field */
} s;
struct { struct first_look first; struct look recent; } looks;

/* ---- comparing: the same places are asked for several times in a frame, so what was found is kept */

enum { ASKED = 32 };
static struct { const struct look *look; int32_t x, y, reach; struct place found; } asked[ASKED];
static uint32_t asked_count;

static void forget_answers(void) { asked_count = 0; }          /* another picture, or a look has changed */

static struct place seek(const struct look *l, int x, int y, int reach)
{
    const uint32_t n = asked_count < ASKED ? asked_count : ASKED;
    for (uint32_t i = 0; i < n; i++)
        if (asked[i].look == l && asked[i].x == x && asked[i].y == y && asked[i].reach == reach)
            return asked[i].found;
    struct place p;
    best(l, x, y, reach, &p);
    const uint32_t at = asked_count++ % ASKED;
    asked[at].look = l;
    asked[at].x = x;
    asked[at].y = y;
    asked[at].reach = reach;
    asked[at].found = p;
    return p;
}

#define FIRST   (&looks.first.look)
#define RECENT  (&looks.recent)

/* It differs from the look much less than what is around it. */
static int stands_out(const struct look *l, int x, int y)
{
    const struct place p = seek(l, x, y, 4);
    if (p.difference > MOST_OUT)
        return 0;
    uint32_t around = 0;
    for (int k = 0; k < 4; k++)
        around += seek(l, p.x + (k == 0 ? AROUND : k == 1 ? -AROUND : 0) * PIXEL, p.y + (k == 2 ? AROUND : k == 3 ? -AROUND : 0) * PIXEL, 0).difference;
    return (uint64_t)p.difference * 4 * ONE <= (uint64_t)around * STANDS;
}

/* ---- distance from the expected place */

static uint32_t length(int x, int y) { return root((uint64_t)((int64_t)x * x) + (uint64_t)((int64_t)y * y)); }

static void inside(int32_t v[2])
{
    v[0] = clamp(v[0], (picture.side + 16) * PIXEL, (640 - picture.side - 16) * PIXEL);
    v[1] = clamp(v[1], (picture.band + 16) * PIXEL, (480 - picture.band - 16) * PIXEL);
}

/* Where the subject should be: the last match, moved with the picture and by its own speed. */
static void expected(int32_t to[2])
{
    const uint32_t since = s.now - s.matched;
    const int32_t ms = since < AHEAD ? since : AHEAD;
    for (int i = 0; i < 2; i++)
        to[i] = s.place[i] + s.total[i] * PIXEL + (int32_t)(((int64_t)s.speed[i] * ms + SPEED / PIXEL / 2) >> (20 - PIXEL_BITS));
    inside(to);
}

/* What still counts as near: 16 pixels, 1 per 16 ms since the last match, 1/8 of the movement and of its change. */
static uint32_t allowance(void)
{
    const uint32_t ms = s.now - (s.doubted ? s.good : s.matched);
    const int x = light.shift[0], y = light.shift[1];
    return 16 * PIXEL + (ms < LONG ? ms : LONG) * PIXEL / 16 + (length(x * PIXEL, y * PIXEL) + length((x - light.before[0]) * PIXEL, (y - light.before[1]) * PIXEL)) / 8;
}

/* What it costs that (x, y) is not where the subject should be. */
static uint32_t away(int x, int y)
{
    int32_t e[2];
    expected(e);
    const uint32_t off = length(x - e[0], y - e[1]), near = allowance();
    const uint32_t cost = off > near ? (uint64_t)(off - near) * (uint32_t)(DEAREST * 65536.0 / (100 * PIXEL)) >> 16 : 0;
    return cost < DEAREST ? cost : DEAREST;
}

/* ---- what may be used */

/* Near the expected place it stands out in one of the looks: enough to stay on it, not to learn from it (taken). */
static int out(int x, int y)
{
    return !s.lost && !away(x, y) && (stands_out(FIRST, x, y) || stands_out(RECENT, x, y));
}

/* May (x, y) be used? */
static int passes(int x, int y)
{
    const int stale = s.now - s.good > STALE;
    return seek(FIRST, x, y, 4).difference + away(x, y) <= (s.lost || stale ? FOUND : LIMIT) || (!stale && out(x, y));
}

/* A fast turn has blurred the subject for a frame or two, but nothing speaks against it at the expected place: that very one is used. */
static int smeared(void)
{
    return !s.lost && s.fast && seek(FIRST, s.near[0], s.near[1], 4).difference <= SMEARED;
}

/* The usual difference of the last good matches: their median. */
static uint32_t usual(uint32_t unknown)
{
    const int n = s.alike_count;
    if (!n)
        return unknown;
    uint32_t sorted[DIFFERENCES];
    for (int i = 0; i < n; i++) {
        int k = i;
        for (; k && sorted[k - 1] > s.alike[i].difference; k--)
            sorted[k] = sorted[k - 1];
        sorted[k] = s.alike[i].difference;
    }
    return (sorted[n / 2] + sorted[(n - 1) / 2]) / 2;
}

/* ---- searching */

/* The subject is at (x, y): whatever else looks like it now is not it. */
static void watch(int x, int y)
{
    struct place seen[RIVALS];
    s.scans++;
    const int n = scan(&looks.first, x, y, 640, s.scans & 1, seen, RIVALS);
    s.rivals = 0;
    for (int i = 0; i < n; i++) {
        const struct place p = seek(FIRST, seen[i].x, seen[i].y, 4);
        if (p.difference <= FOUND && length(p.x - x, p.y - y) >= APART * PIXEL) {
            s.rival[s.rivals][0] = p.x;
            s.rival[s.rivals++][1] = p.y;
        }
    }
    s.watched = s.now;
}

/* One of those things is at (x, y), or may have walked there since. */
static int is_rival(int x, int y)
{
    const uint32_t ms = s.now - s.watched, walked = SPOT * PIXEL + ms * PIXEL / 8;
    for (uint32_t i = 0; ms <= REMEMBERED && i < s.rivals; i++)
        if (length(s.rival[i][0] - x, s.rival[i][1] - y) < (walked < APART * PIXEL ? walked : APART * PIXEL))
            return 1;
    return 0;
}

/* The best place in reach that passes the first look. Reach (0: by itself) and cost go by the time since the last good match. */
static int wide(int32_t to[2], int reach)
{
    enum { PLACES = 3 };
    const uint32_t ms = s.now - (s.doubted ? s.good : s.matched);
    if (!reach)
        reach = ms >= 500 ? 800 : ms >= 250 ? 360 : ms >= 100 ? 240 : 160;
    int32_t e[2];
    expected(e);
    s.scans++;
    struct place seen[PLACES];
    int other[PLACES];
    const int n = scan(&looks.first, e[0], e[1], reach, s.scans & 1, seen, PLACES);
    for (int i = 0; i < n; i++) {
        seen[i] = seek(FIRST, seen[i].x, seen[i].y, 4);
        other[i] = is_rival(seen[i].x, seen[i].y);
    }
    for (uint32_t k = 0; k < s.rivals; k++)             /* it may walk: its place is where it was seen last */
        for (int i = 0; i < n; i++)
            if (other[i] && seen[i].difference <= FOUND && length(s.rival[k][0] - seen[i].x, s.rival[k][1] - seen[i].y) < APART * PIXEL) {
                s.rival[k][0] = seen[i].x;
                s.rival[k][1] = seen[i].y;
                break;
            }
    uint32_t least = 0xffffffff;
    for (int i = 0; i < n; i++) {
        const uint32_t d = seen[i].difference + away(seen[i].x, seen[i].y);
        if (!other[i] && d < least)
            least = d, to[0] = seen[i].x, to[1] = seen[i].y;
    }
    return s.doubted ? least <= FOUND && least + BETTER <= s.here : least <= FOUND;
}

/* What is followed looked right, but not at the expected place any more: it moves, and only the original's search follows it. */
static int ran_on(void)
{
    return s.here <= FOUND && seek(RECENT, s.near[0], s.near[1], 8).difference > FOUND;
}

static void move_near(const struct place *p)
{
    s.near[0] = p->x;
    s.near[1] = p->y;
}

/* The subject is not seen at the expected place, because the movement of the picture was measured badly: it is looked for around there. */
static int beside(void)
{
    const int32_t *near = s.near;
    int found = 0;
    if (s.swinging && s.now - s.swung <= BRIEF && (s.missed || s.here > FOUND)) {
        const struct place p = seek(FIRST, near[0], near[1], 8);
        if (p.difference > FOUND) {
            found = wide(s.sighted, CLOSE);
            s.scanned = 1;
        } else {
            move_near(&p);
        }
    }
    if (!found && !s.scanned && s.here <= LIMIT && !s.missed && seek(RECENT, near[0], near[1], 8).difference > FOUND && seek(FIRST, near[0], near[1], 8).difference > FOUND) {
        int32_t v[2];                                   /* as if it had moved on as before */
        for (int i = 0; i < 2; i++)
            v[i] = near[i] + (light.before[i] - light.shift[i]) * PIXEL;
        inside(v);
        const struct place p = seek(FIRST, v[0], v[1], 8);
        if (p.difference <= FOUND) {
            s.sighted[0] = p.x;
            s.sighted[1] = p.y;
            found = 1;
        } else if (length(light.shift[0], light.shift[1]) >= MOVES) {   /* in a still picture it would find what looks alike before what runs */
            found = wide(s.sighted, RUN);
        }
    }
    if (found) {
        s.near[0] = s.sighted[0];
        s.near[1] = s.sighted[1];
    }
    return found;
}

/* Start the original search exactly at (x, y): its rings step by two working pixels. seen: it is there, so search only near it. */
static void start_at(struct follower *f, const struct areas *a, uint8_t *parameters, int x, int y, int seen)
{
    const int at[2] = { (x + PIXEL) >> (PIXEL_BITS + 1), (y + PIXEL) >> (PIXEL_BITS + 1) };
    for (int i = 0; i < 2; i++) {
        const int last = a->last[i];
        int shift = at[i] - HALF - last;
        shift = shift < 2 - last ? 2 - last : shift;
        f->shift[i] = shift > f->size[i] - 20 - last ? f->size[i] - 20 - last : shift;
    }
    s.radius = parameters[1];
    const uint32_t most = s.scanned ? NEAR : FAR, r = seen ? allowance() / PIXEL / SCALE : most;
    s.reach = r < most ? r : most;
    s.reach = s.reach < s.radius ? s.reach : s.radius;
    parameters[1] = s.reach;
}

static void gains(struct look *l)
{
    const uint32_t level = clamp(light.level, SHARE(.4), SHARE(2.5)), k = (level << 13) / l->level;
    l->least = k < PLAIN ? k : PLAIN;
    l->most = k > PLAIN ? k < 32767 ? k : 32767 : PLAIN;
}

/* The picture of the message: movement since the last one, light. */
static int see(void)
{
    const uint8_t *wide = MESSAGE->wide, *small = MESSAGE->small;
    if (!wide || !small)
        return 0;
    wake_vectors();
    const uint32_t then = s.now;
    open_picture(wide, small, picture_shape());
    s.now = MESSAGE->time;
    new_light(s.now);
    forget_answers();
    const uint32_t ms = s.now - then;
    s.fast = s.seen && length(light.shift[0] * PIXEL, light.shift[1] * PIXEL) >= (uint64_t)FAST * PIXEL * (ms ? ms : 1);
    s.seen = 1;
    if (s.fast)
        s.swinging = 1, s.swung = s.now;
    s.shaken |= light.unsure || light.back[0] || light.back[1];
    for (int i = 0; i < 2; i++) {
        const int32_t moved = light.shift[i] + light.back[i];
        s.total[i] = clamp(s.total[i] + moved, -LONG, LONG);
        for (uint32_t k = 0; k < s.rivals; k++)
            s.rival[k][i] = clamp(s.rival[k][i] + moved * PIXEL, -LONG * PIXEL, LONG * PIXEL);
    }
    return 1;
}

static int before(struct follower *f, struct areas *a, uint8_t *parameters)
{
    s.running = 0;
    if (f->size[0] != 640 / SCALE || !see())
        return 0;                                                       /* the original alone */
    s.running = 1;
    gains(FIRST);
    gains(RECENT);
    const uint32_t lost = s.missed && s.now - s.matched > BRIEF;
    expected(s.near);
    s.lost = lost;
    s.doubted = !lost && s.now - s.good > DOUBT;
    s.scanned = lost || (s.doubted && !s.scanned && !ran_on());         /* in doubt by turns with the original's search */
    s.has_sighted = s.scanned && wide(s.sighted, 0);
    s.doubted = 0;
    if (s.has_sighted && !lost) {                                       /* what was followed was not it */
        s.near[0] = s.sighted[0];
        s.near[1] = s.sighted[1];
        s.lost = 1;
        looks.recent = looks.first.look;
        forget_answers();
    }
    if (!s.scanned && !lost)
        s.has_sighted = beside();
    if (s.has_sighted) {
        start_at(f, a, parameters, s.sighted[0], s.sighted[1], 1);
        return 0;
    }
    if (lost) {                                                         /* its search is the dearest of all and finds nothing that would be used */
        f->score = NO_MATCH;
        s.radius = parameters[1];
        return 1;
    }
    int32_t e[2];
    expected(e);
    const struct place p = seek(RECENT, e[0], e[1], 8);
    if (p.difference <= FOUND || out(p.x, p.y)) {
        const uint32_t twice = 2 * usual(FOUND / 2);
        start_at(f, a, parameters, p.x, p.y, p.difference <= (s.jumped ? CLEAR : twice > ALIKE ? twice : ALIKE));
    } else {
        start_at(f, a, parameters, e[0], e[1], 0);
    }
    return 0;
}

/* The subject is seen at the expected place, and what was found does not look better by what it costs. */
static int stays(int x, int y)
{
    const uint32_t cost = away(x, y);
    const int reach = cost ? 4 : 0;
    const int32_t *near = s.near;
    const uint32_t here = seek(FIRST, near[0], near[1], reach).difference + seek(RECENT, near[0], near[1], reach).difference;
    const uint32_t there = seek(FIRST, x, y, reach).difference + seek(RECENT, x, y, reach).difference;
    return here <= there + 2 * (SAME + cost) && (here <= 2 * FOUND || out(near[0], near[1])) && passes(near[0], near[1]);
}

/* The original takes the new template there. */
static void use(const struct follower *f, struct areas *a, const int32_t v[2])
{
    for (int i = 0; i < 2; i++) {
        const int at = (v[i] + PIXEL) >> (PIXEL_BITS + 1);              /* the nearest; a half to the even one */
        a->last[i] = clamp(at - ((v[i] & (2 * PIXEL - 1)) == PIXEL && (at & 1)) - HALF, 2, f->size[i] - 18);
    }
}

/* May what it found be used, or must another place be? */
static void after(struct follower *f, struct areas *a, uint8_t *parameters)
{
    if (!s.running)
        return;
    parameters[1] = s.radius;
    if (f->score < NO_MATCH && (!s.lost || s.has_sighted)) {
        const int x = SCALE * PIXEL * (a->last[0] + HALF), y = SCALE * PIXEL * (a->last[1] + HALF);
        const int expected_place = stays(x, y);
        if (!expected_place && passes(x, y))
            return;
        if (expected_place || smeared()) {
            use(f, a, s.near);
            return;
        }
    }
    f->score = TAKEN;
    if (s.lost) {                                                       /* the place where the look sees the subject */
        if (s.has_sighted) {
            use(f, a, s.sighted);
            return;
        }
    } else {
        const struct place p = seek(RECENT, s.near[0], s.near[1], 8);
        const int32_t at[2] = { p.x, p.y };
        const int seen = passes(p.x, p.y);
        if (seen || smeared()) {
            use(f, a, seen ? at : s.near);
            return;
        }
    }
    f->score = NO_MATCH;
}

/* ---- learning */

static void new_first(uint32_t level)
{
    make_look(&looks.first.look);
    make_small(&looks.first);
    looks.first.look.level = level;
    looks.recent = looks.first.look;
}

/* Renew the second look from a match, if it still resembles the first. ms: since the match before. */
static void learn(const struct place *seen, uint32_t first, uint32_t ms)
{
    static int16_t patch[3][256];
    const uint32_t level = clamp(light.level, SHARE(.4), SHARE(2.5));
    take_patch(patch, seen->x, seen->y);
    if (s.now - s.pressed < SHARPEN && first <= FOUND && 100 * contrast_of(patch) > 105 * looks.first.look.contrast) {    /* sharper; a turn only smears it. What is just beside the
                                                                                                           subject passes LIMIT, but not FOUND */
        __builtin_memcpy(looks.first.look.patch, patch, sizeof patch);
        new_first(level);
        return;
    }
    if (first > LEARNT)
        return;
    struct look *l = &looks.recent;
    const int32_t share = ms < RENEW / 2 ? ms * ONE / RENEW : ONE / 2;
    for (int c = 0; c < 3; c++)
        for (int i = 0; i < 256; i++)
            l->patch[c][i] += ((patch[c][i] - l->patch[c][i]) * (share / 2) + 0x4000) >> 15;    /* the product stays below 2^30 */
    const uint32_t least = l->least, most = l->most;
    make_look(l);
    l->least = least;
    l->most = most;
    l->level += ((int64_t)(int32_t)(level - l->level) * share + 0x8000) >> 16;
}

/* The readings of the follower's point at matches (from wait.c, some frames later). One that does not fit counts only when three in a row do not. */
static void hear(void)
{
    const uint32_t count = shared.read_count;
    __asm__ volatile("dmb ish" ::: "memory");
    if (count - s.heard > READS / 2)
        s.heard = count - READS / 2;
    for (; s.heard != count; s.heard++) {
        const uint32_t time = shared.read[s.heard % READS].time;
        const int32_t twice = 2 * shared.read[s.heard % READS].distance, depth = s.depth = shared.read[s.heard % READS].depth;
        if ((int32_t)(time - s.pressed) < 0)
            continue;
        struct vote *v = &s.distance;
        uint32_t n = 0;
        for (uint32_t i = 0; i < v->count; i++)
            if ((int32_t)(time - v->seen[i].time) <= MEMORY)
                v->seen[n++] = v->seen[i];
        v->count = n;
        int64_t far = 0;
        struct expected e = { .per = 1 };
        if (n) {
            expect(&e, v, time, depth, 4);
            far = misfit(&e, twice);
        }
        if ((far < 0 ? -far : far) <= LEAP * 4 * (int64_t)depth * e.per + e.moved) {
            s.odd.count = 0;
            add_reading(v, time, twice);
            continue;
        }
        append_reading(&s.odd, time, twice);
        if (s.odd.count == 3) {
            const int32_t a = s.odd.seen[1].distance - s.odd.seen[0].distance, b = s.odd.seen[2].distance - s.odd.seen[1].distance, step = 8 * depth;
            s.leapt = !((5 * a > step && 5 * b > step) || (5 * a < -step && 5 * b < -step));      /* else it goes on moving: .8 depths of field each */
            *v = s.odd;
            s.odd.count = 0;
        }
    }
}

/* Take the looks again, at the size the subject has now, when it came closer or went away. Only what moves gradually does. */
static void size_again(int x, int y)
{
    if (!s.distance.count || s.jumped)
        return;
    const int32_t now = recent_distance(&s.distance), change = away_from_zero(now - s.size);
    if (!s.sized || s.leapt || s.matched - s.pressed < SHARPEN) {       /* early readings are not sure yet */
        s.leapt = 0;
        s.sized = 1;
        s.size = now;
    } else if (CLOSER * change > away_from_zero(s.size) && change > 3 * 4 * s.depth && shared.sure) {
        take_patch(looks.first.look.patch, x, y);
        new_first(clamp(light.level, SHARE(.4), SHARE(2.5)));
        s.size = now;
        forget_answers();
    }
}

static void taken(int x, int y)
{
    const uint32_t ms = s.now - s.matched;
    const int32_t at[2] = { x, y };
    const int jumped = away(x, y) > 0;
    const uint32_t first = seek(FIRST, x, y, 4).difference;
    const struct place recent = seek(RECENT, x, y, 4);
    s.jumped = (s.jumped || jumped || s.shaken) && first > CLEAR;
    s.shaken = 0;
    for (int i = 0; i < 2; i++) {
        const int32_t step = at[i] - s.place[i] - s.total[i] * PIXEL;
        if (ms < 100 && !s.jumped && !s.lost && first <= LIMIT && !s.fast)
            s.speed[i] += (step * (SPEED / PIXEL) / (int32_t)(ms ? ms : 1) - s.speed[i]) / SLOW;
        s.place[i] = at[i];
        s.total[i] = 0;
    }
    s.matched = s.now;
    trust_light();
    s.here = first;
    const uint32_t twice = 2 * usual(0);
    const int as_usual = recent.difference <= (twice > ALIKE ? twice : ALIKE);
    if (first <= FOUND && !s.jumped) {                  /* after a jump the subject is looked for elsewhere until a match is CLEAR */
        uint32_t n = 0;
        for (uint32_t i = s.alike_count == DIFFERENCES; i < s.alike_count; i++)         /* full: without the oldest */
            if (s.now - s.alike[i].time < USUAL)
                s.alike[n++] = s.alike[i];
        s.good = s.alike[n].time = s.now;
        s.alike[n++].difference = recent.difference;
        s.alike_count = n;
    }
    shared.sure = as_usual && first <= LIMIT && !s.jumped && s.now - s.good <= DOUBT;
    if (!s.jumped && first <= LIMIT) {
        learn(&recent, first, ms);
        forget_answers();
    }
    hear();
    size_again(x, y);
    if (shared.sure && first <= CLEAR && !s.scanned && s.reach < LITTLE && s.now - s.watched >= WATCH)
        watch(x, y);
}

static void result(uint8_t *code)
{
    if (!s.running)
        return;
    s.running = 0;
    struct follower *f = FOLLOWER;
    struct areas *a = AREAS;
    s.missed = f->lost || f->score >= NO_MATCH;
    if (!s.missed) {
        taken(((a->shown[0] + a->shown[2] + 1) >> 1) * PIXEL, ((a->shown[1] + a->shown[3] + 1) >> 1) * PIXEL);
    } else {                                    /* show the box where the subject should be; the original's last match stays */
        int32_t e[2];
        expected(e);
        for (int i = 0; i < 8; i++)
            a->shown[i] = (e[i & 1] >> PIXEL_BITS) + (i & 2 ? 15 : -15);
        shared.sure = 0;
        keep_following(code);
    }
    shared.missed = s.missed;
}

/* ---- starts */

/* A new press takes a new look. All other starts keep it; the one after a focus scan also begins where the subject is now, not at the point. */
static int start(int new, int32_t at[2])
{
    const uint32_t rescan = shared.rescanned;
    if (new)
        forget_picture();
    s.running = 0;
    if (!see())
        return 0;
    if (new) {
        take_patch(looks.first.look.patch, at[0] * PIXEL, at[1] * PIXEL);
        new_first(ONE);
        s.pressed = s.good = s.now;
        s.here = UNKNOWN;
        s.heard = shared.read_count;
        watch(at[0] * PIXEL, at[1] * PIXEL);
    } else {
        gains(&looks.first.look);
        gains(&looks.recent);
        if (rescan != s.rescan_seen) {
            s.doubted = 0;
            int32_t to[2];
            if (!wide(to, 0))
                expected(to);
            at[0] = to[0] >> PIXEL_BITS;
            at[1] = to[1] >> PIXEL_BITS;
        }
    }
    s.rescan_seen = rescan;
    s.matched = s.now;
    s.place[0] = at[0] * PIXEL;
    s.place[1] = at[1] * PIXEL;
    trust_light();
    s.total[0] = s.total[1] = 0;
    s.missed = shared.missed = 0;
    shared.sure = 1;
    return 1;
}

const struct tracking improved = { start, before, after, result, &s, sizeof s };
