/* Movement prediction for the subject follower of the X-T2 4.41: start the original search where the movement of the whole
   picture puts the subject. The same method as class Movement in ultratrack/sim/variants.py.
   Runs only in the follower's task (0x50), so nothing here is entered twice. Integers only: no float registers are touched. */
#include <stdint.h>

/* the original's variables */
#define IMAGE_160   (*(const uint8_t *volatile *)0x1c6dc28) /* 160x120 level in the task's copy of the frame message */
#define SHAPE       (*(volatile uint8_t *)0x1c75c0c)        /* 1: 16:9, 2: 3:2, 3: 1:1 */
#define KIND        (*(volatile uint8_t *)0x1c75ce0)        /* start kind */
#define WIDE_TRACKING 2
struct follower {                       /* 0x1c759dc */
    int32_t size[2];                    /* working image */
    int32_t other[6];
    int32_t score;                      /* +0x20: of the last search */
    int32_t others[43];
    int32_t shift[2];                   /* +0xd0: start of the search, from the last match, working pixels */
    int32_t more[77];
    int32_t lost;                       /* +0x20c: frames without a match; stays 0 in frame task modes 7 and 8 */
};
#define NO_MATCH 10000000               /* score */
_Static_assert(__builtin_offsetof(struct follower, score) == 0x20, "score");
_Static_assert(__builtin_offsetof(struct follower, shift) == 0xd0, "shift");
_Static_assert(__builtin_offsetof(struct follower, lost) == 0x20c, "lost");

enum { WIDTH = 160, HEIGHT = 120, MOST_X = 60, MOST_Y = 30,
       FURTHEST = 1 << 20 };            /* of the sum: times 640 it still fits in 32 bits */

struct sums { uint16_t column[WIDTH], row[HEIGHT]; };       /* at most 120 * 255 and 160 * 255 */
static struct {
    uint32_t have;                      /* 1 + index in `sums` of the last frame; 0: none */
    int32_t total[2];                   /* movement since the last match, 160x120 pixels */
    uint32_t skipped;                   /* the last frame did not fit; `have` is an older one */
    struct sums sums[2];
} state;

struct area { int left, right, top, bottom; };

/* The part of the image that holds the picture: not the black bands. Even columns, two pixels share a word. */
static struct area picture(void)
{
    struct area a = { 0, WIDTH, 7, 113 };           /* 3:2: 27 of 480 rows above and below */
    if (SHAPE == 1)
        a.top = 16, a.bottom = 105;                 /* 16:9: 60 rows, and one row to be safe */
    else if (SHAPE == 3)
        a.left = 28, a.right = 132;                 /* 1:1: 107 of 640 columns left and right */
    return a;
}

static void add_up(const uint8_t *image, struct area a, struct sums *s)
{
    for (int x = a.left; x < a.right; x++)
        s->column[x] = 0;
    for (int y = a.top; y < a.bottom; y++) {
        const uint32_t *p = (const uint32_t *)(image + y * WIDTH * 2) + a.left / 2;
        uint16_t *c = s->column + a.left, *end = s->column + a.right;
        uint32_t sum = 0;
        while (c != end) {
            uint32_t v = *p++, y0 = v & 0xff, y1 = v >> 8 & 0xff;      /* Y0 Y1 C0 C1 */
            c[0] += y0;
            c[1] += y1;
            c += 2;
            sum += y0 + y1;
        }
        s->row[y] = sum;
    }
}

static uint32_t sum_of(const uint16_t *a, int n)
{
    uint32_t sum = 0;
    while (n--)
        sum += *a++;
    return sum;
}

/* n * n times the mean distance of the n values from their mean: at most 160 * 160 * 27030 < 2^31. */
static uint32_t detail(const uint16_t *a, int n)
{
    int32_t mean = sum_of(a, n);
    uint32_t e = 0;
    for (int i = 0; i < n; i++) {
        int32_t x = a[i] * n - mean;
        e += x < 0 ? -x : x;
    }
    return e;
}

/* Shift from a to b (n values each) with the smallest mean difference of the overlap, brightness taken out. The nearest shift
   wins a tie, so a picture without detail gives 0. For an overlap of m the sum e below is m * m times the mean difference:
   at most 160 * 2 * 160 * 27030 < 2^31. pixels: how many were added up for each value.
   If the two agree within half a brightness level as they are, there is no movement to be seen: a wall or a clear sky, where
   noise alone would give any shift. In turns a shift of one pixel already makes 1 level or more.
   *unlike: even the best shift leaves a larger difference than one of the two has detail, so they do not show the same thing: a
   black frame, a flash. It takes both directions, or a shift that could do harm (4 pixels, 16 in the 640 wide image): in a very
   fast turn to the side the rows differ too, because they show other things. In rendered turns the best shift left at most 0.7
   of the detail. Python has neither rule. */
static int find_shift(const uint16_t *a, const uint16_t *b, int n, int most, int pixels, int *unlike)
{
    uint32_t least = 0, least_m2 = 0;
    int best = 0;
    int32_t mean_back = sum_of(a, n) - sum_of(b, n), mean_on = mean_back;       /* sum of the differences in the overlap */
    for (int j = 0; j <= most; j++) {                                   /* 0 -1 1 -2 2 .. */
        const int m = n - j;
        const uint32_t m2 = m * m;
        if (j) {
            mean_back += b[m] - a[j - 1];
            mean_on += b[j - 1] - a[m];
        }
        for (int on = !j; on < 2; on++) {
            const uint16_t *u = on ? a : a + j, *v = on ? b + j : b, *end = u + m;
            const int32_t mean = on ? mean_on : mean_back;
            uint32_t e = 0;
            while (u != end) {
                int32_t x = (*u++ - *v++) * m - mean;
                e += x < 0 ? -x : x;
            }
            if (!least_m2 || (uint64_t)e * least_m2 < (uint64_t)least * m2)
                least = e, least_m2 = m2, best = on ? j : -j;
        }
        if (!j && 2 * least < m2 * pixels)
            return 0;
    }
    uint32_t da = detail(a, n), db = detail(b, n);
    if ((uint64_t)least * (n * n) > (uint64_t)(da < db ? da : db) * least_m2)
        *unlike += best > -4 && best < 4 ? 1 : 2;
    return best;
}

/* Not even one brightness level of detail in both directions: black, or a plain wall. */
static int is_empty(const struct sums *s, struct area a)
{
    const uint32_t w = a.right - a.left, h = a.bottom - a.top;
    return detail(s->column + a.left, w) < w * w * h && detail(s->row + a.top, h) < h * h * w;
}

/* The follower has just started on a new subject: only remember this picture. */
void movement_start(void)
{
    const uint8_t *image = IMAGE_160;
    state.have = 0;
    state.total[0] = state.total[1] = 0;
    state.skipped = 0;
    if (KIND != WIDE_TRACKING || !image)
        return;
    add_up(image, picture(), &state.sums[0]);
    state.have = 1;
}

/* Before the search in the next frame. last: the matched areas, [8] to [11] are left, top, right and bottom in working pixels,
   the last two inside the area: 15 more than the first two, 31 at size step 4. */
void movement_search(struct follower *f, const int32_t *last)
{
    const uint8_t *image = IMAGE_160;
    if (KIND != WIDE_TRACKING || !state.have || state.have > 2)
        return;                                                         /* the original's own start */
    if (!image) {
        state.skipped = 1;
        return;
    }
    const struct area a = picture();
    const int w = a.right - a.left, h = a.bottom - a.top, matched = !f->lost && f->score < NO_MATCH;
    const struct sums *before = &state.sums[state.have - 1];
    struct sums *now = &state.sums[2 - state.have];
    add_up(image, a, now);
    if (matched)
        state.total[0] = state.total[1] = 0;
    int unlike = 0, moved[2] = { 0, 0 };
    if (!matched || !state.skipped) {                   /* else the match in the skipped frame already holds a part of it */
        moved[0] = find_shift(before->column + a.left, now->column + a.left, w, MOST_X, h, &unlike);
        moved[1] = find_shift(before->row + a.top, now->row + a.top, h, MOST_Y, w, &unlike);
    }
    unlike = unlike > 1;
    /* A frame that does not fit is skipped and the next one compared with the picture before it. Does that not fit either, then
       the scene has changed: go on from there, but never from an empty picture. */
    if (unlike && (is_empty(now, a) || !(state.skipped || is_empty(before, a)))) {
        state.skipped = 1;
    } else {
        state.skipped = 0;
        state.have = 3 - state.have;
    }
    for (int i = 0; i < 2; i++) {
        int32_t total = state.total[i] + (unlike ? 0 : moved[i]), at = last[8 + i];
        total = total > FURTHEST ? FURTHEST : total < -FURTHEST ? -FURTHEST : total;
        state.total[i] = total;
        int32_t shift = total * f->size[0] / WIDTH, end = f->size[i] - 5 - (last[10 + i] - at) - at;
        if (shift < 2 - at)
            shift = 2 - at;
        if (shift > end)
            shift = end;
        f->shift[i] = shift;
    }
}
