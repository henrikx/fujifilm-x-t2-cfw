/* Has what the square is on become larger while the focus is held at the side? Then its distance has changed, and the AF task is asked for a short
   search. Farther is not searched, so smaller says nothing; with BOTH_SIDES it asks too, and a look to both sides decides which way. The same as class Signal in ultratrack/sim/rebuild/size_signal.py, with its reasons there. It reads the
   pictures and where the tracker is, and changes nothing in it. */
#include "ultra.h"
#include <arm_acle.h>

enum { SAME = 8, SIZES = 17,                    /* index of size 1; the sizes are 24 / 256 apart */
       ALL = 6, REACH = 2,                          /* sizes in a measurement; how far the look is shifted */
       CALM = 2, LEAST_CHANGE = 17, DEPTHS = 4, FLOOR = 8, UNLIKE = 110, LEAST_GAIN = 22, GAIN_NEAR = 12, TALLER = 8, TIMES = 3, ALIKE = 500, RENEW = 5, CONTRAST = 8 * STRIP, PAUSE = 3072, WAIT = 1500 };             /* as in Rule */

static struct size {
    uint32_t key, next, asked_at;               /* the press and the searches before, that all of this belongs to; from then on it has been calm and larger; the last try */
    uint32_t detail;                            /* the look's contrast * STRIP, 0: there is none */
    uint8_t mean, k, index, patience, alike;    /* its brightness; the size in the middle; sizes read of this measurement; how often nothing may fit until there is a new look; how often it
                                                   was another size, in a row. Always the same way: the next one that counts is at most a step from the last */
    uint8_t cost[ALL];                          /* of no change, and of five sizes around k */
    int8_t height, before;                      /* the change, 3/512, that the last reading has in its height alone; the one in the last measurement, 0: nothing fitted */
    uint8_t look[STRIP];                        /* with REACH samples on each side of it that do not count */
#if STRAIGHT
    int16_t zoom;                               /* its step then */
#endif
} size_kept;

#if MEASURE
struct size_seen size_seen;
#endif

/* The original's. Its functions only read the lens's data; they are ARM code and too far for a plain call from Thumb code. Places are in the lens's units, as the depth of field. */
#define IN_PICTURE  ((int (*)(int zoom))0xd1e390)               /* one of its units in the picture, 1/100 um; 0xffff: not known. Another one for each lens: the depth of field is made with it (0xd1e4a4) */
#define LENS_DATA   ((int (*)(int id))0xce35f4)                 /* 16 bits */
enum { FOCAL_LENGTH = 0x1a2134 };                               /* 1/10 mm, for each step */

/* How far the lens is from its place for infinity, in the picture, 1/100 um; 0 if it does not say how far a unit goes, or its focal length. */
#if !BOTH_SIDES
static inline
#endif
int way_in_picture(struct lens *lens, int place, int zoom)
{
    lens->way = place - AT_INFINITY(zoom, 0);
    lens->focal = LENS_DATA(FOCAL_LENGTH + 2 * zoom);
    const int unit = (int16_t)IN_PICTURE(zoom);
    return unit > 0 && lens->focal ? lens->way * unit : 0;
}

/* The picture around a place as it would be if a sample of the look were so many of this picture across and down, / 256. Returns the rows in the middle, those of the look. */
uint8_t *read_as(int level, int x, int y, int wide, int high)
{
    enum { ROW = sizeof scratch.size.near[0][0], ACROSS = 50, DOWN = sizeof scratch.size.near[0] / ROW };       /* enough for 448: 27 and 23 steps, and the next sample */
    uint8_t *to = scratch.size.window;
    __asm__("" : "+r" (to));                    /* one address for all, else the compiler keeps five */
    uint8_t *const near = to + SIZE_HIGH * SIZE_WIDE + STRIP + 1;
    cut_out(level, (x - ((ACROSS - 1) * 16 << level)) >> (level + 5), (y - ((DOWN - 1) * 16 << level)) >> (level + 5), ACROSS, DOWN, near, ROW, sizeof scratch.size.near[0]);
    y = (DOWN - 1) * 256 - (SIZE_HIGH - 1) * high;                                                              /* 1/512 sample */
    for (int j = SIZE_HIGH; j; j--, y += 2 * high) {
        x = (ACROSS - 1) * 256 - (SIZE_WIDE - 1) * wide;
        for (int i = SIZE_WIDE; i; i--, x += 2 * wide) {
            const uint8_t *const p = near + (y >> 9) * ROW + (x >> 9);
            const int f = x >> 1 & 255, a = p[0] * 256 + (p[1] - p[0]) * f, b = p[ROW] * 256 + (p[ROW + 1] - p[ROW]) * f;
            *to++ = (a * 256 + (b - a) * (y >> 1 & 255)) >> 16;
        }
    }
    return to - (REACH + SIZE_H) * SIZE_WIDE;
}

/* How much the samples of a look's rows differ from their mean, all together. */
int detail_in(const uint8_t *rows, int *mean)
{
    const int m = *mean = sum_of_bytes(rows, STRIP) / STRIP;
    int detail = 0;
    for (int i = STRIP; i--;)
        detail = __usada8(rows[i], m, detail);              /* + the difference */
    return detail;
}

/* How unlike the look that was kept, 240 at most, * 32, + where it is less so, as unlike_patches(). In the light and with the contrast of now: a blur takes some away. */
uint32_t unlike_rows(uint8_t *rows, int mean, int detail, const uint8_t *kept, int kept_mean, int kept_detail)
{
    uint8_t *const look = rows + (SIZE_HIGH - REACH) * SIZE_WIDE;
    const int gain = detail * 256 / kept_detail;
    for (int i = STRIP; i--;)
        look[i] = clamp(mean + ((kept[i] - kept_mean) * gain >> 8), 0, 255);
    const uint32_t level = detail / 32u + STRIP / 16, sum = unlike_patches(rows - REACH * SIZE_WIDE, look + REACH, 2 * level);
    return (sum >> 5) * 8 / level << 5 | (sum & 31);
}

/* After each frame. */
void size_signal(uint32_t time)
{
    struct size *size = &size_kept;
    __asm__("" : "+r" (size));                  /* as above */
    const uint32_t pressed = shared.pressed, key = pressed + 2 * shared.searched;               /* only grows */
#if STRAIGHT
    const int zoom = ZOOM;                      /* turned: larger or smaller, and nothing has moved */
    if (shared.held != pressed || size->key != key || size->zoom != zoom) {
        size->zoom = zoom;
#else
    if (shared.held != pressed || size->key != key) {
#endif
        size->key = key;
        size->detail = 0;
        goto usual;
    }
    if (large(tracker.shift) > CALM * tracker.dt) {
        size->index = 0;
        return;
    }
    if ((int32_t)(time - size->next) < 0 || (!size->detail && tracker.state != LOCKED))
        return;

    const int index = size->index;
    int wide = 256, high = 256;
    if (index == ALL)                           /* the height alone: who turns round becomes wider, not taller */
        high += size->height * 3 >> 1;
    else if (index)
        wide = high = 64 + 24 * (size->k + index - 3);
    uint8_t *const rows = read_as(W160, tracker.at[0], tracker.at[1], wide, high);
    int mean;
    const int detail = detail_in(rows, &mean);
    if (!size->detail) {
        if (detail < CONTRAST)
            return;
        for (int i = STRIP; i--;)
            size->look[i] = rows[i];
        size->mean = mean;
        size->detail = detail;
        size->k = SAME;
        size->patience = RENEW - 1;
        goto usual;
    }

    const int cost = unlike_rows(rows, mean, detail, size->look, size->mean, size->detail) >> 5;
    size->index = index + 1;
    if (index == ALL) {
        if (size->cost[0] - cost < TALLER)
            goto usual;
        size->index = 0;
        if (++size->alike < TIMES || time - size->next < ALIKE || time - size->asked_at < PAUSE)
            return;
        size->alike = 0;                        /* the look stays until the search is over, and if there is none it is asked again */
        size->asked_at = time;
        size->next = time + WAIT;
        shared.asked = pressed;
#if STRAIGHT
        shared.changed = size->before;
#endif
        __asm__ volatile("dmb ish" ::: "memory");       /* the other core sees the word before the count */
        shared.asked_count++;
#if MEASURE
        size_seen.nearer++;
#endif
        return;
    }
    size->cost[index] = cost;
    if (index < ALL - 1)
        return;

    size->height = size->before;
    size->before = 0;
    int best = 0, low = 255;
    for (int i = ALL - 1; i; i--)
        if (size->cost[i] <= low) {
            low = size->cost[i];
            best = i;
        }
    const int k = size->k + best - 3;
    if ((uint32_t)k - 5 <= SIZES - 3 - 5)       /* else the sizes around it would be too small or too large to read */
        size->k = k;
    if (low > UNLIKE) {
        if (!size->patience--)
            size->detail = 0;
        goto usual;
    }
    size->patience = RENEW - 1;
    if (best == 1 || best == ALL - 1)           /* it may go on beside them */
        goto usual;
    const int32_t near_best[3] = { size->cost[best - 1], low, size->cost[best + 1] };
    const int change = size->before = 16 * (k - SAME) + vertex(near_best);          /* 3/512 */
#if MEASURE
    size_seen.percent = 100 + change * 75 / 128;
#endif
    /* change * the lens's way from infinity = how far that is out of focus. Farther than 1.5 m, or if nothing is known, never less than 10 % */
    struct lens lens;
    const uint32_t in_picture = way_in_picture(&lens, LENS_NOW, ZOOM);
    int least = LEAST_CHANGE, gain_wanted = LEAST_GAIN;
    if (lens.way > 0) {
        const int limit = DEPTHS * 512 * shared.read[(shared.read_count - 1) % READS].depth / (3 * lens.way);
        if (limit && in_picture / 2 * 3 > (uint32_t)lens.focal * lens.focal)        /* the distance is focal length^2 / the way in the picture */
            least = FLOOR, gain_wanted = GAIN_NEAR;
        least = max(least, limit);
    }
#if BOTH_SIDES
    if (away_from_zero(change) < least || size->cost[0] - low < gain_wanted) {
#else
    if (change < least || size->cost[0] - low < gain_wanted) {
#endif
    usual:
        size->next = time;
        size->index = 0;
        size->alike = 0;
    }                                           /* else the height in the next frame */
}
