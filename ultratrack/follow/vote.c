/* The subject's distance by its last readings: class Vote of ultratrack/sim/guard.py. The follower's task and the AF task (wait.c) each have their own struct vote;
   nothing here is kept in between. Distances come as twice the reading, since the median of two has a half. */
#include "follow.h"

enum { APART = 25,                      /* ms between two readings that are kept: 7 of them cover 200 ms at any rate */
       LAST = 7 };

int32_t twice_median(const int32_t *v, int n)
{
    int32_t sorted[MEDIAN];
    sorted[0] = 0;
    for (int i = 0; i < n; i++) {
        int k = i;
        for (; k && sorted[k - 1] > v[i]; k--)
            sorted[k] = sorted[k - 1];
        sorted[k] = v[i];
    }
    return sorted[n / 2] + sorted[(n - 1) / 2];
}

static int32_t twice_time(const struct reading *r, int n, uint32_t from)
{
    int32_t v[READINGS];
    v[0] = 0;
    for (int i = 0; i < n; i++)
        v[i] = r[i].time - from;
    return twice_median(v, n);
}

static int32_t twice_distance(const struct reading *r, int n)
{
    int32_t v[READINGS];
    v[0] = 0;
    for (int i = 0; i < n; i++)
        v[i] = r[i].distance;
    return twice_median(v, n);
}

/* Four times the usual distance of the last three. */
int32_t recent_distance(const struct vote *v)
{
    const int n = v->count < 3 ? v->count : 3;
    return twice_distance(v->seen + v->count - n, n);
}

/* Where the subject should be at that time, by its own speed if `enough` readings tell one. */
void expect(struct expected *e, const struct vote *v, uint32_t time, int32_t depth, uint32_t enough)
{
    const int all = v->count < LAST ? v->count : LAST, half = all / 2, last = all < 3 ? all : 3;
    const struct reading *end = v->seen + v->count, *r = end - all;
    e->at = recent_distance(v);
    e->way = 0, e->ms = 0, e->per = 1, e->moved = 0;
    if (v->count < enough)
        return;
    const int32_t way = twice_distance(end - half, half) - twice_distance(r, half), ms = twice_time(end - half, half, r->time) - twice_time(r, half, r->time);
    if (away_from_zero(way) < 4 * depth || ms <= 0)             /* less is noise */
        return;
    e->way = way;
    e->per = ms;
    e->ms = 2 * (int32_t)(time - r->time) - twice_time(end - last, last, r->time);
    e->moved = 2 * (int64_t)away_from_zero(way) * (int32_t)(time - end[-1].time);
}

/* How far from there a reading is, above 0: nearer. Times 4 * per, as is `moved`, what it went since the last reading. */
int64_t misfit(const struct expected *e, int32_t twice)
{
    return (int64_t)(2 * twice - e->at) * e->per - (int64_t)e->way * e->ms;
}

void append_reading(struct vote *v, uint32_t time, int32_t twice)
{
    if (v->count == READINGS) {
        for (int i = 1; i < READINGS; i++)
            v->seen[i - 1] = v->seen[i];
        v->count--;
    }
    v->seen[v->count].time = time;
    v->seen[v->count++].distance = twice;
}

void add_reading(struct vote *v, uint32_t time, int32_t twice)
{
    if (v->count > 1 && (int32_t)(time - v->seen[v->count - 2].time) < APART)
        v->count--;
    append_reading(v, time, twice);
}
