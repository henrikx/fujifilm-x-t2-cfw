/* How large the subject is against the press, frame by frame, from the picture alone: class Size in ultratrack/sim/rebuild/grown.py, with its reasons there. The one source of
   size for the square, the looks and the focus. */
#include "ultra.h"

enum { GAIN = 6, TIMES = 3, MOVING = 24, UNLIKE = 100, CLEARLY = 40, CONTRAST = 4, SHOWS = 3, PATIENCE = 5, LEAST = AS_PRESSED / 8, MOST = 12 * AS_PRESSED, FASTEST = 512, FINER = 500, REACH = 2, SIZES = 6,
    SOFT = 5, CLEAR = 7, OFF = 5, ALIKE = 80, LONG = 240, ACROSS = 7, APART = 5, SEARCH = 3 * ACROSS };
static const int8_t tried[SIZES] = { -24, -12, 0, 12, 24, 48 };         /* / 256 larger than expected */
static uint8_t kept[STRIP];                     /* the look, with REACH samples on each side of it that do not count */
#define s (&tracker.size)
#if AFTER_BLUR
struct blurred blurred;
#endif

void begin_size(void)
{
    *s = (struct grown){ .total = AS_PRESSED, .time = tracker.time };
    if (AFTER_BLUR)
        blurred = (struct blurred){ 0 };
}

/* A sample of the look in the picture of now if the subject were so large, 1/256 pixel. */
static int spacing(int size) { return s->base * size / s->taken; }

/* The picture around (x, y) as if it were so large: its rows, how much they differ from their mean. */
static uint8_t *window(int x, int y, int size, int *mean, int *detail)
{
    const int wide = spacing(size);
    int k = 0;
    while (k < 3 && max(wide, s->base) > FINER << k)          /* never finer than the look was: that alone made any smaller size unlike it */
        k++;
    if (AFTER_BLUR && k && 8 * wide <= 5 * s->base)           /* but if so much smaller, only after a blur, the next finer one is what the look was */
        k--;
    const int across = min(wide >> (k + 1), 440);
    uint8_t *const rows = read_as(k, x, y, across, across);
    *detail = detail_in(rows, mean);
    return rows;
}

static void look(int x, int y)
{
    int mean, detail;
    s->base = clamp(s->total / (AS_PRESSED / 512), 384, 2048);
    s->taken = s->total;
    const int clear = AFTER_BLUR && (!blurred.soft || s->missed >= LONG);
    s->detail = s->missed = s->off[0] = s->off[1] = 0;
    if (AFTER_BLUR) {
        blurred.behind = blurred.near = 0;
        blurred.heard = shared.read_count;
    }
    const uint8_t *const rows = window(x, y, s->total, &mean, &detail);
    if (detail < CONTRAST * STRIP)
        return;
    for (int i = STRIP; i--;)
        kept[i] = rows[i];
    s->mean = mean;
    s->detail = detail;
    if (clear) {                                /* else the detail there is without a blur is not known better than before */
        blurred.full = detail;
        blurred.full_mean = mean;
    }
}

/* Is the lens known to be so far from the subject that it is blurred? Else a picture with less detail has less by itself: another side of it, or other light. Only by a reading
   since the look: one from an earlier press says nothing. */
static int lens_off(void)
{
    const uint32_t k = (shared.read_count - 1) % READS;
    return blurred.near && away_from_zero(shared.read[k].distance - LENS_NOW) > OFF * shared.read[k].depth;
}

/* 32 times how unlike the look it is at this size, + where it is less so. */
static uint32_t unlike(int x, int y, int size)
{
    int mean, detail;
    uint8_t *const rows = window(x, y, size, &mean, &detail);
    if (AFTER_BLUR) {                           /* 2: behind a blur, for the light there is; 1: a little */
        const int here = 8 * detail * blurred.full_mean, there = blurred.full * mean;
        blurred.soft = lens_off() ? (here <= SOFT * there) + (here <= CLEAR * there) : 0;
    }
    if (detail < SHOWS * STRIP)                 /* plain or black: with its contrast taken down to that any look fits */
        return 255 << 5 | ((2 * REACH + 1) * REACH + REACH);
    return unlike_rows(rows, mean, detail, kept, s->mean, s->detail);
}

/* How near it is by the last reading, larger is nearer, 0 at infinity. */
static int distance(void) { return max(shared.read[(shared.read_count - 1) % READS].distance - AT_INFINITY(ZOOM, 0), 0); }

/* After a blur nothing fits: it has become larger or smaller behind it, where any size fits, and the place has slipped. Its distance is known again. */
static int search(int x, int y, int seen)
{
    s->missed++;
    const int k = blurred.tried++ - 1, size = clamp(distance() * AS_PRESSED / blurred.near, LEAST, MOST) * (60 + 4 * (k / ACROSS)) >> 6, wide = spacing(size);
    for (int i = 0; i < ACROSS; i++) {
        const int a = (i - ACROSS / 2) * APART * wide >> 4, b = (k % ACROSS - ACROSS / 2) * APART * wide >> 4;
        const uint32_t now = unlike(x + a, y + b, size), place = now & 31;
        if ((int)(now >> 5) < blurred.found[0]) {
            blurred.found[0] = now >> 5;
            blurred.found[1] = size;
            blurred.found[2] = a + ((int)(place % 5 - REACH) * wide >> 4);
            blurred.found[3] = b + ((int)(place / 5 - REACH) * wide >> 4);
        }
    }
    if (k < SEARCH - 1)
        return 0;
    blurred.tried = 0;
    if (blurred.found[0] <= UNLIKE) {                /* from here on this one, if it could be the subject */
        s->total = blurred.found[1];
        s->off[0] = blurred.found[2];
        s->off[1] = blurred.found[3];
        s->missed = s->rate = s->wants = 0;
        blurred.again = 1;
    } else if (seen && s->missed >= (blurred.soft ? LONG : PATIENCE)) {
        look(x, y);
    }
    return 0;
}

int size_known(int x, int y, int seen, int small)
{
    const int dt = clamp(tracker.time - s->time, 0, 100), u = x + s->off[0], v = y + s->off[1];         /* the look has its own middle, which the place may wander about */
    s->time = tracker.time;
    s->fits = 0;
    if (!s->detail) {
        if (seen)
            look(x, y);
        return 0;
    }
    if (AFTER_BLUR && blurred.tried)
        return search(x, y, seen);
    const int middle = s->total + (s->total * (s->rate * dt >> 4) >> 12);
    int32_t costs[SIZES];
    uint32_t found[SIZES];
    int best = 2;
    for (int i = 0; i < SIZES; i++) {
        found[i] = unlike(u, v, middle + (middle * tried[i] >> 8));
        costs[i] = found[i] >> 5;
    }
    for (int i = 0; i < SIZES; i++)
        if (costs[i] < costs[best] || (costs[i] == costs[best] && away_from_zero(i - 2) < away_from_zero(best - 2)))
            best = i;
    uint32_t shift = found[best];
    const uint32_t same = unlike(u, v, s->total);
    s->cost = costs[best];
    if (AFTER_BLUR)
        blurred.behind |= blurred.soft > 0;
    if (AFTER_BLUR && !blurred.near && blurred.soft < 2 && shared.read_count != (uint32_t)blurred.heard)
        blurred.near = distance() * AS_PRESSED / s->total;
    if (s->cost > (small ? CLEARLY : UNLIKE)) {
        s->rate = s->rate * 3 >> 2;
        s->steady = 0;
        s->missed++;
        if (AFTER_BLUR)
            blurred.again = 0;
        if (AFTER_BLUR && blurred.behind && blurred.soft < 2 && blurred.near && distance()) {
            blurred.tried = 1;                       /* from the next frame on */
            blurred.found[0] = 255;
        } else if (s->missed >= (AFTER_BLUR && blurred.soft ? LONG : PATIENCE) && seen) {
            look(x, y);
        }
        return 0;
    }
    s->missed = 0;
    s->wants = (int)(same >> 5) - s->cost >= GAIN + s->cost / 8 ? s->wants + 1 : 0;
    int new = s->total, size = new;
    if (s->rate < MOVING && (s->rate > -MOVING || best > 2) && s->wants < TIMES) {          /* at rest one that is clear, and three times; so also a larger one while it becomes smaller */
        s->cost = same >> 5;
        shift = same;
    } else {
        size = middle + (middle * tried[best] >> 8);
        new = clamp(size + (middle * 12 * (best && best < 4 ? vertex(&costs[best - 1]) : 0) >> 12), LEAST, MOST);
    }
    const int wide = spacing(size), place = shift & 31;
    s->off[0] += (place % 5 - REACH) * wide >> 5;           /* half of the way */
    s->off[1] += (place / 5 - REACH) * wide >> 5;
    if (AFTER_BLUR && blurred.behind && !blurred.soft && s->steady >= PATIENCE && s->cost <= ALIKE) {
        blurred.again = 1;
        blurred.behind = 0;
    }
    if (AFTER_BLUR && blurred.soft > 1) {
        for (int i = 0; i < 2; i++)
            s->off[i] = clamp(s->off[i], -(wide >> 1), wide >> 1);
    } else if ((!AFTER_BLUR || seen) && large(s->off) > wide >> 1) {         /* the place is somewhere else by now */
        s->detail = s->steady = 0;
        return 0;
    }
    if (dt)
        s->rate = clamp(s->rate + ((floor_div(floor_div((new - s->total) * AS_PRESSED, s->total) * 16, dt) - s->rate) >> 1), -FASTEST, FASTEST);
    s->total = new;
    s->fits = 1;
    s->steady++;
    if (seen && !(AFTER_BLUR && blurred.soft > 1) && (2 * s->taken >= 3 * new || 3 * new >= 9 * s->taken / 2))
        look(x, y);
    return 1;
}
