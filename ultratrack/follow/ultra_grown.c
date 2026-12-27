/* How large the subject is against the press, frame by frame, from the picture alone: class Size in ultratrack/sim/rebuild/grown.py, with its reasons there. The one source of
   size for the square, the looks and the focus. */
#include "ultra.h"

enum { GAIN = 6, TIMES = 3, MOVING = 24, UNLIKE = 100, CLEARLY = 40, CONTRAST = 4, SHOWS = 3, PATIENCE = 5, LEAST = AS_PRESSED / 8, MOST = 12 * AS_PRESSED, FASTEST = 512, FINER = 500, REACH = 2, SIZES = 6 };
static const int8_t tried[SIZES] = { -24, -12, 0, 12, 24, 48 };         /* / 256 larger than expected */
static uint8_t kept[STRIP];                     /* the look, with REACH samples on each side of it that do not count */
#define s (&tracker.size)

void begin_size(void)
{
    *s = (struct grown){ .total = AS_PRESSED, .time = tracker.time };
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
    s->detail = s->missed = s->off[0] = s->off[1] = 0;
    const uint8_t *const rows = window(x, y, s->total, &mean, &detail);
    if (detail < CONTRAST * STRIP)
        return;
    for (int i = STRIP; i--;)
        kept[i] = rows[i];
    s->mean = mean;
    s->detail = detail;
}

/* 32 times how unlike the look it is at this size, + where it is less so. */
static uint32_t unlike(int x, int y, int size)
{
    int mean, detail;
    uint8_t *const rows = window(x, y, size, &mean, &detail);
    if (detail < SHOWS * STRIP)                 /* plain or black: with its contrast taken down to that any look fits */
        return 255 << 5 | ((2 * REACH + 1) * REACH + REACH);
    return unlike_rows(rows, mean, detail, kept, s->mean, s->detail);
}

int size_known(int x, int y, int seen, int small)
{
    const int dt = min(tracker.time - s->time, 100), u = x + s->off[0], v = y + s->off[1];         /* the look has its own middle, which the place may wander about */
    s->time = tracker.time;
    s->fits = 0;
    if (!s->detail) {
        if (seen)
            look(x, y);
        return 0;
    }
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
    if (s->cost > (small ? CLEARLY : UNLIKE)) {
        s->rate = s->rate * 3 >> 2;
        s->steady = 0;
        if (++s->missed >= PATIENCE && seen)
            look(x, y);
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
    if (large(s->off) > wide >> 1) {                        /* the place is somewhere else by now */
        s->detail = s->steady = 0;
        return 0;
    }
    if (dt)
        s->rate = clamp(s->rate + ((floor_div(floor_div((new - s->total) * AS_PRESSED, s->total) * 16, dt) - s->rate) >> 1), -FASTEST, FASTEST);
    s->total = new;
    s->fits = 1;
    s->steady++;
    if (seen && (2 * s->taken >= 3 * new || 3 * new >= 9 * s->taken / 2))
        look(x, y);
    return 1;
}
