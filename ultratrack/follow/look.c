/* How the subject looks and where it is seen: class Look in ultratrack/sim/guard.py. */
#include "follow.h"

enum { N = 16, WEIGHT = 704, SMALL = 8, SMALL_WEIGHT = 176,     /* sums of the weights: 1, in the middle quarter 8 */
       GREY = 128 * 128 };

uint32_t divide(uint64_t a, uint32_t b)
{
    uint64_t rest = 0;
    uint32_t q = 0;
    for (int i = 63 - (a >> 32 ? 0 : 32); i >= 0; i--) {
        rest = rest << 1 | (a >> i & 1);
        q <<= 1;
        if (rest >= b)
            rest -= b, q |= 1;
    }
    return q;
}

/* The compiler calls it to clear a struct: whole aligned words, and zeros. */
void *memset(void *to, int value, __SIZE_TYPE__ n)
{
    uint32_t *a = to;
    for (n /= 4; n; n--)
        *a++ = value;
    return to;
}

/* The compiler calls it to copy a struct: whole aligned words. */
void *memcpy(void *to, const void *from, __SIZE_TYPE__ n)
{
    uint32_t *a = to;
    const uint32_t *b = from;
    for (n /= 4; n; n--)
        *a++ = *b++;
    return to;
}

uint32_t root(uint64_t v)
{
    uint32_t r = 0;
    for (uint32_t bit = v >> 32 ? 1u << 31 : 1u << 15; bit; bit >>= 1)
        if ((uint64_t)(r | bit) * (r | bit) <= v)
            r |= bit;
    return r;
}

/* First column or row at 320 wide of the patch around v. */
static int first_of(int v) { return (v - (N - 1) * PIXEL) >> (PIXEL_BITS + 1); }

static int weight(int i, int n) { return i % n >= n / 4 && i % n < n - n / 4 && i / n >= n / 4 && i / n < n - n / 4 ? 8 : 1; }

/* Moved inside the picture if necessary. */
void take_patch(int16_t patch[3][256], int x, int y)
{
    const int top = (picture.band + 1) / 2, left = (picture.side + 1) / 2;
    const int i = clamp(first_of(x), left, 320 - left - N), j = clamp(first_of(y), top, 240 - top - N);
    for (int k = 0; k < N * N; k++) {
        const int at = i + k % N;
        const uint8_t *p = picture.wide + (j + k / N) * 640 + (at & ~1) * 2;
        patch[0][k] = p[at & 1] << 7;
        patch[1][k] = p[2] << 7;
        patch[2][k] = p[3] << 7;
    }
}

static uint32_t total(const int16_t *v)
{
    uint32_t sum = 0;
    for (int i = 0; i < N * N; i++)
        sum += v[i] * weight(i, N);
    return sum;
}

/* Weighted spread of the brightness plus 4 levels: about what noise alone makes of a plain subject. 1/256 level. */
uint32_t contrast_of(const int16_t patch[3][256])
{
    uint64_t squares = 0;
    const uint32_t sum = total(patch[0]);
    for (int i = 0; i < N * N; i++)
        squares += (uint64_t)(uint32_t)(patch[0][i] * patch[0][i]) * weight(i, N);
    return (2 * root(WEIGHT * squares - (uint64_t)sum * sum) + WEIGHT / 2) / WEIGHT + 4 * 256;
}

static void set_mean(struct model *m, int n, int weight, const uint32_t mean[3])
{
    m->n = n;
    for (int c = 0; c < 3; c++)
        m->mean[c] = mean[c];
    m->per_mean = divide(1ull << 45, mean[0] < weight * 128u ? weight * 128u : mean[0]);
}

void make_look(struct look *l)
{
    uint32_t mean[3];
    for (int c = 0; c < 3; c++)
        mean[c] = total(l->patch[c]);
    set_mean(&l->large, N, WEIGHT, mean);
    const int level = (mean[0] + WEIGHT / 2) / WEIGHT;
    for (int i = 0; i < N * N; i++)
        l->large.detail[i] = l->patch[0][i] - level;
    l->contrast = contrast_of(l->patch);
    l->per_contrast = divide((1ull << 48) / 22528, l->contrast);
    l->least = l->most = PLAIN;
}

void make_small(struct first_look *f)
{
    uint32_t mean[3];
    for (int c = 0; c < 3; c++)
        mean[c] = (f->look.large.mean[c] + 2) / 4;
    set_mean(&f->small, SMALL, SMALL_WEIGHT, mean);
    const int level = (f->look.large.mean[0] + WEIGHT / 2) / WEIGHT;
    for (int i = 0; i < SMALL * SMALL; i++) {
        const int16_t *p = f->look.patch[0] + i / SMALL * 2 * N + i % SMALL * 2;
        f->small.detail[i] = ((p[0] + p[1] + p[N] + p[N + 1] + 2) >> 2) - level;
    }
}

/* Differences of w places in a row from (x, y) on, weighted sums in 1/32 level: detail, and tone (12 % of brightness is free).
   luma: at (x, y); colour: the 4:2:2 picture, row_bytes per row. The gain is the part of a patch's change in brightness that the whole
   picture shows too. */
struct source { const uint8_t *luma; int stride; const uint8_t *colour; int row_bytes; };

__attribute__((optimize("O2")))         /* half of the dearest frame's instructions here: not made small like the rest (link.sh) */
static void compare_row(const struct model *m, uint32_t least, uint32_t most, const struct source *s, int x, int y, int w, uint32_t *out)
{
    const int n = m->n, q = n / 4, count = n * n, across = w + n - 1, weights = 11 * count / 4;
    static uint16_t column[3][160], inner[3][160];          /* static, here and below: the task has 6 KB of stack and nothing runs twice at once */
    for (int c = 0; c < 3; c++) {
        const int colour = c > 0, step = colour ? 4 : 1, start = colour ? x & ~1 : x, wide = colour ? (across + (x & 1) + 1) / 2 : across;
        uint16_t *all = column[c], *middle = inner[c];
        const uint8_t *p = colour ? s->colour + y * s->row_bytes + start * 2 + c + 1 : s->luma + y * s->stride + start;
        const int row = colour ? s->row_bytes : s->stride;
        for (int i = 0; i < wide; i++, p += step) {
            const uint8_t *v = p;
            uint32_t a = 0, b = 0;
            int k = 0;
            for (; k < q; k++, v += row)
                a += *v;
            for (; k < n - q; k++, v += row)
                b += *v;
            for (; k < n; k++, v += row)
                a += *v;
            all[i] = a + b;
            middle[i] = b;
        }
    }
    uint32_t sum[3];
    static int16_t scaled[256];
    uint32_t scaled_for = 0, per_gain = 0;
    int32_t free = 0, wanted[3] = { 0, 0, 0 };
    for (int i = 0; i < w; i++) {
        for (int c = 0; c < 3; c++) {
            const int half = c > 0, odd = half ? x & 1 : 0;
#define COLUMN(k) (((k) + odd) >> half)
            if (!i) {
                uint32_t a = 0, b = 0;
                for (int k = 0; k < n; k++)
                    a += column[c][COLUMN(k)];
                for (int k = q; k < n - q; k++)
                    b += inner[c][COLUMN(k)];
                sum[c] = a + 7 * b;
            } else {
                sum[c] += column[c][COLUMN(i + n - 1)] - column[c][COLUMN(i - 1)] + 7 * (inner[c][COLUMN(i + n - q - 1)] - inner[c][COLUMN(i + q - 1)]);
            }
        }
        uint32_t gain = least;
        if (least != most) {
            gain = (uint64_t)(sum[0] * 128) * m->per_mean >> 32;
            gain = gain < least ? least : gain > most ? most : gain;
        }
        if (gain != scaled_for) {
            scaled_for = gain;
            per_gain = (1u << 26) / gain;
            scale_detail(scaled, m->detail, gain, count);
            wanted[0] = (uint64_t)m->mean[0] * gain >> 13;
            for (int c = 1; c < 3; c++)
                wanted[c] = (int64_t)(int32_t)(m->mean[c] - weights * GREY) * gain >> 13;
            free = (uint64_t)(uint32_t)wanted[0] * 503316 >> 22;            /* .12 */
        }
        const int32_t bright = away_from_zero((int32_t)(sum[0] * 128) - wanted[0]) - free;
        uint32_t tone = bright > 0 ? bright : 0;
        for (int c = 1; c < 3; c++)
            tone += away_from_zero((int32_t)(sum[c] * 128 - weights * GREY) - wanted[c]);
        const int mean = (64 * sum[0] + weights) / (2 * weights);
        const uint32_t d = compare_pixels(s->luma + y * s->stride + x + i, s->stride, scaled, mean, n) + (tone + 4) / 8;
        out[i] = gain == PLAIN ? d : (uint64_t)d * per_gain >> 13;
    }
}

/* The smallest difference within `reach` (at most 8) of (x, y), in steps of 2, the first of equal ones, and its place. No place nearer to the edge
   has a patch of its own. */
void best(const struct look *l, int x, int y, int reach, struct place *out)
{
    const int top = (picture.band + 1) & ~1, left = (picture.side + 1) & ~1, n = reach + 1;
    int xs[9], ys[9];
    for (int k = 0; k < n; k++) {
        xs[k] = clamp(x + (2 * k - reach) * PIXEL, (left + N) * PIXEL, (640 - left - N) * PIXEL);
        ys[k] = clamp(y + (2 * k - reach) * PIXEL, (top + N) * PIXEL, (480 - top - N) * PIXEL);
    }
    const int x0 = first_of(xs[0]), y0 = first_of(ys[0]), w = first_of(xs[n - 1]) - x0 + 1, h = first_of(ys[n - 1]) - y0 + 1;
    static uint8_t luma[26 * 26];
    static uint32_t found[10][10];
    for (int j = 0; j < h + N - 1; j++) {
        const uint8_t *p = picture.wide + (y0 + j) * 640;
        for (int i = 0; i < w + N - 1; i++)
            luma[j * 26 + i] = p[((x0 + i) & ~1) * 2 + ((x0 + i) & 1)];
    }
    /* seen from the picture's corner, though only the part around (x, y) is there */
    const struct source s = { luma - y0 * 26 - x0, 26, picture.wide, 640 };
    for (int j = 0; j < h; j++)
        compare_row(&l->large, l->least, l->most, &s, x0, y0 + j, w, found[j]);
    uint32_t least = 0xffffffff;
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++) {
            const uint32_t d = found[first_of(ys[j]) - y0][first_of(xs[i]) - x0];
            if (d < least)
                least = d, out->x = xs[i], out->y = ys[j];
        }
    out->difference = (uint64_t)least * l->per_contrast >> 24;
}

/* The `most` best places within `reach` pixels of (x, y) at 160 wide, best first; returns how many. Only every second row is tried, the odd or the even ones. */
int scan(const struct first_look *f, int x, int y, int reach, int odd, struct place *out, int most)
{
    enum { WIDTH = 160 - SMALL + 1, NONE = 0xffff };
    static uint16_t found[(ROWS - SMALL) / 2 + 1][WIDTH];
    const int top = picture.band / 4 + (picture.band > 0), left = picture.side / 4 + (picture.side > 0);
    enum { TO_SMALL = PIXEL_BITS + 2 };
    reach *= PIXEL;
    const int x0 = clamp(((x - reach) >> TO_SMALL) - 4, left, 160 - left - SMALL), x1 = clamp(((x + reach) >> TO_SMALL) - 4, left, 160 - left - SMALL);
    const int y0 = clamp(((y - reach) >> TO_SMALL) - 4, top, 120 - top - SMALL), y1 = clamp(((y + reach) >> TO_SMALL) - 4, top, 120 - top - SMALL);
    const struct source s = { picture.luma[0] - top * 160, 160, picture.small, 320 };
    const int w = x1 - x0 + 1, first = y0 + ((y0 + odd) & 1);
    int rows = 0, n = 0;
    for (int j = first; j <= y1; j += 2, rows++) {
        static uint32_t row[WIDTH];
        compare_row(&f->small, f->look.least, f->look.most, &s, x0, j, w, row);
        for (int i = 0; i < w; i++) {
            const uint32_t d = (uint64_t)row[i] * ((2u << 24) / SMALL_WEIGHT) >> 24;        /* 1/64 level */
            found[rows][i] = d < NONE ? d : NONE - 1;
        }
    }
    for (; n < most; n++) {
        uint32_t least = NONE;
        int bi = 0, bj = 0;
        for (int j = 0; j < rows; j++)
            for (int i = 0; i < w; i++)
                if (found[j][i] < least)
                    least = found[j][i], bi = i, bj = j;
        if (least == NONE)
            break;
        out[n].difference = least;
        out[n].x = (x0 + bi + SMALL / 2) * 4 * PIXEL;
        out[n].y = (first + 2 * bj + SMALL / 2) * 4 * PIXEL;
        for (int j = clamp(bj - 2, 0, rows - 1); j <= clamp(bj + 2, 0, rows - 1); j++)
            for (int i = clamp(bi - 4, 0, w - 1); i <= clamp(bi + 4, 0, w - 1); i++)
                found[j][i] = NONE;
    }
    return n;
}
