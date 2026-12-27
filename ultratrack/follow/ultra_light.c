/* The light: how much brighter the subject is than at the press. measure() and usual() in ultratrack/sim/rebuild/anchor.py. */
#include "ultra.h"

enum { LIT = 64 * SUB };
#define t tracker
uint8_t bright[2][ROWS_40 * 40];
int32_t bright_kept;
#define PAIRS ((uint8_t *)&scratch)             /* the samples that count: before, now, before, .. */

/* This frame is the one to measure against from now on. */
void keep_light(void)
{
    bright_kept = !bright_kept;
    t.lit_at = picture_light;
    t.lit[0] = t.lit[1] = 0;
    t.lit_seen = t.time;
}

/* How many of the samples became at least k / (8 * UNLIT) times as bright; `more`: allowed besides, 1 / (8 * UNLIT) level. */
static int reach(int count, int k, int more)
{
    int n = 0;
    for (const uint8_t *p = PAIRS; count--; p += 2)
        n += p[1] * (8 * UNLIT) + more >= p[0] * k;
    return n;
}

/* The light of this frame: how much brighter it is than a kept picture, which is another one once the content has moved by LIT, so errors add up only then. That is the ratio of the
   middle sample, the largest that more than half of them reach, of only those about as bright as the subject. */
void measure_light(void)
{
    const int until = UNLIT * picture_light / t.lit_at, wide = columns(W40), high = rows_of(W40);
    int alike;
    t.lit[0] += t.shift[0];
    t.lit[1] += t.shift[1];
    for (int again = 0; again < 2; again++) {   /* the second time by how bright the subject is between the two: then there and back are the same */
        const uint32_t middle = t.middle * ((t.lit_at + picture_light) >> 1) >> 12;
        int k = 0, count = 0;
        for (int any = 0; any < 2 && count < 32; any++) {       /* if few are like the subject, all that is not clipped */
            uint8_t *to = PAIRS;
            const uint8_t *now = bright[!bright_kept];
            for (int j = 0; j < high; j++)
                for (int i = 0; i < wide; i++) {
                    const uint32_t x = i - ((t.lit[0] + 8 * SUB) >> 8), y = j - ((t.lit[1] + 8 * SUB) >> 8), v = *now++;
                    if (x < (uint32_t)wide && y < (uint32_t)high) {
                        const uint32_t u = bright[bright_kept][y * wide + x];
                        if (u - 8 < 232 && v - 8 < 232 && (any || u + v - middle <= 2 * middle))
                            *to++ = u, *to++ = v;
                    }
                }
            count = (to - PAIRS) / 2;
        }
        for (int more = 1 << 15; more; more >>= 1)
            if (2 * reach(count, 8 * (k + more), 0) > count)
                k += more;
        k = max(k, UNLIT / 16);
        /* That agree within an eighth and a level. If few do, it is not the same that they show: something is in front of it, or the movement was too fast or is not known. */
        const int agree = reach(count, 7 * k, 8 * UNLIT) - reach(count, 9 * k, -8 * UNLIT - 1);
        alike = count >= 32 && 3 * agree >= (4 * away_from_zero(k - until) > until && 4 * away_from_zero(k - UNLIT) > UNLIT ? 2 * count : count);
        if (alike)
            picture_light = clamp((uint32_t)t.lit_at * k >> 12, UNLIT / 16, 16 * UNLIT);
    }
    if (alike) {
        t.lit_seen = t.time;
        if (large(t.lit) < LIT)
            return;
    } else if (t.time - t.lit_seen < 1000)      /* not at once: what covers the view goes away again, and looks like a movement */
        return;
    keep_light();
}
