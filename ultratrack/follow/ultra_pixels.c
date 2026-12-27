/* UltraTrack's loops over pixels. NEON=1 (build.sh): the same with the vector unit; both give the same numbers. */
#include "ultra.h"

/* Fine detail of one sample: how far 9 times its colours are from 9 times their mean over 3 x 3 samples, fewer at the edges. */
static int fine_at(const uint8_t *const rows[3], int plane, int n, int x)
{
    int all = 0;
    for (int c = 0; c < 3; c++) {
        int sum = 0, m = 0;
        for (int k = 0; k < 3; k++)
            for (int i = max(x - 1, 0); rows[k] && i <= min(x + 1, n - 1); i++)
                sum += rows[k][c * plane + i], m++;
        all += away_from_zero(9 * rows[1][c * plane + x] - 9 * sum / m);
    }
    return all;
}

/* The mean of 25 values of at most 6375 in all: * 5243 >> 17 rounds down exactly. */
enum { PER_25 = 5243 };

/* What the place in column x is worth, if there is `sum` in the box around it: put into `best` if that is more, or as much and further left. */
static void compare_place(const struct row_search *s, uint32_t sum, int x, struct best_place *best)
{
    const int d = min(max(s->across[0][x], s->down[0]), max(s->across[1][x], s->down[1])) >> 5;
    if (d > s->reach)
        return;
    const int share = min(sum * 256 / s->mass, 256), price = share - d * 128 / max(s->reach, 1);
    if (price > best->price || (price == best->price && x < best->x))
        *best = (struct best_place){ price, share, x };
}

#if !NEON
static int luma(const uint8_t *row, int x) { return row[(x & ~1) * 2 + (x & 1)]; }

/* Brightness of a 4:2:2 picture minus its 5 x 5 mean, edges repeated. */
void detail_of(const uint8_t *from, int stride, int w, int rows, int8_t *to)
{
    static uint16_t column[164];
    for (int y = 0; y < rows; y++) {
        for (int x = 0; x < w; x++) {
            uint32_t sum = 0;
            for (int k = y - 2; k <= y + 2; k++)
                sum += luma(from + clamp(k, 0, rows - 1) * stride, x);
            column[x + 2] = sum;
        }
        column[0] = column[1] = column[2];
        column[w + 2] = column[w + 3] = column[w + 1];
        for (int x = 0; x < w; x++)
            *to++ = clamp(luma(from + y * stride, x) - (int)((column[x] + column[x + 1] + column[x + 2] + column[x + 3] + column[x + 4]) * PER_25 >> 17), -127, 127);
    }
}

uint32_t sum_of_sizes(const int8_t *a, int stride, int w, int h)
{
    uint32_t sum = 0;
    for (; h; h--, a += stride)
        for (int x = 0; x < w; x++)
            sum += away_from_zero(a[x]);
    return sum;
}

/* Sum of |a - b|, each at most cap. */
uint32_t cut_difference(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap)
{
    uint32_t sum = 0;
    for (; h; h--, a += stride, b += stride)
        for (int x = 0; x < w; x++)
            sum += min(away_from_zero(a[x] - b[x]), cap);
    return sum;
}

/* The same for every second column. */
uint32_t cut_difference_apart(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap)
{
    uint32_t sum = 0;
    for (; h; h--, a += stride, b += stride)
        for (int x = 0; x < w; x += 2)
            sum += min(away_from_zero(a[x] - b[x]), cap);
    return sum;
}

/* n samples of a 4:2:2 row, from an even one on, into three planes. May write up to 16 at a time. */
void unpack_row(const uint8_t *row, int n, uint8_t *to, int plane)
{
    for (int x = 0; x < n; x++) {
        to[x] = luma(row, x);
        to[plane + x] = row[(x & ~1) * 2 + 2];
        to[2 * plane + x] = row[(x & ~1) * 2 + 3];
    }
}

void compare_places(const struct samples *s, const uint8_t *window, int stride, int plane, int odd, int from, int to, const int8_t *off, uint16_t *costs)
{
    const int m = s->n == 9 ? 9 : 4, half = (m + 1) / 2;
    (void)odd;
    costs += from * s->patches;
    for (int k = from; k < to; k++)
        for (int j = 0; j < s->n; j += m)
            for (int i = 0; i < s->n; i += m) {
                uint32_t e = 0, g = 0;
                for (int q = 0; q < m * m; q++) {
                    const int y = j + q / m, x = i + q % m, v = window[y * stride + x + k] - off[k];
                    e += min(max(max(v - s->luma[1][y * s->n + x], s->luma[0][y * s->n + x] - v), 0), s->cap);
                }
                for (int q = 0; q < 2 * half * half; q++) {
                    const int c = q / (half * half), y = j / 2 + q / half % half, x = i / 2 + q % half, at = y * ((s->n + 1) / 2) + x, v = window[(c + 1) * plane + 2 * y * stride + 2 * x + k];
                    g += min(max(max(v - s->colour[1][c][at], s->colour[0][c][at] - v), 0), 40);
                }
                e = e * 256 / (m * m);
                g = g * 256 / (m * m / 4);
                e = (e > s->noise ? e - s->noise : 0) + (g > s->noise ? g - s->noise : 0);
                *costs++ = min((uint64_t)e * s->per_contrast >> 32, 512);
            }
}

void next_columns(uint16_t *column, const uint8_t *more, const uint8_t *less, int n)
{
    for (int i = 0; i < n; i++)
        column[i] += more[i] - (less ? less[i] : 0);
}

void every_second(uint8_t *row, int n) { (void)row, (void)n; }

void weigh_places(const uint16_t *costs, int n, int patches, const uint16_t *most, const uint16_t *weights, uint16_t *to)
{
    uint32_t of = 0;
    for (int i = 0; i < patches; i++)
        of += weights[i];
    for (; n; n--) {
        uint32_t sum = 0;
        for (int i = 0; i < patches; i++)
            sum += min(*costs++, most[i]) * weights[i];
        *to++ = sum / of;
    }
}

/* One more row in the sums of the columns, and one less; either may be 0. */
void add_rows(struct around *a, const uint8_t *more, const uint8_t *less)
{
    for (int sign = 1; sign >= -1; sign -= 2) {
        const uint8_t *row = sign > 0 ? more : less;
        for (int x = a->first; row && x < a->end; x++) {
            a->column[0][ASIDE + x] += sign * luma(row, x);
            a->column[1][ASIDE + x] += sign * row[(x & ~1) * 2 + 2];
            a->column[2][ASIDE + x] += sign * row[(x & ~1) * 2 + 3];
        }
    }
}

void difference_row(struct around *a, const uint8_t *row)
{
    for (int c = 0; c < 3; c++) {
        const uint16_t *before = a->column[c] + ASIDE + a->from - a->radius - 1, *after = before + 2 * a->radius + 1;
        uint32_t sum = 0;                       /* of the columns within the radius */
        for (const uint16_t *p = before; p < after; p++)
            sum += *p;
        for (int x = a->from; x < a->to; x++) {
            sum += *after++ - *before++;
            a->off[c][x] = (c ? row[(x & ~1) * 2 + 1 + c] : luma(row, x)) - (uint32_t)(((uint64_t)sum * a->per_row >> 31) * a->per[x] >> 31);
        }
    }
}

/* How far the differences go towards the subject's own, or if `every`, how large they are: 0 up to a quarter of it, 256 from the whole on. */
void weigh_row(const struct around *a, const struct tone_scale *t, uint16_t *to)
{
    for (int x = a->from; x < a->to; x++) {
        int32_t sum = 0;
        for (int c = 0; c < 3; c++)
            sum += t->every ? away_from_zero(a->off[c][x]) : a->off[c][x] * t->tone[c];
        sum = clamp(sum, 0, t->most);
        const uint32_t share = (uint64_t)((uint32_t)sum << t->up << 8) * t->per >> 44;
        *to++ = share < 64 ? 0 : (share - 64) * 256 / 192;
    }
}

/* How large the differences are, 255 at the most; returns the largest, uncut. */
int size_row(const struct around *a, int from, int to, uint8_t *sizes)
{
    int most = 0;
    for (int x = from; x < to; x++) {
        const int size = away_from_zero(a->off[0][x]) + away_from_zero(a->off[1][x]) + away_from_zero(a->off[2][x]);
        *sizes++ = min(size, 255);
        most = max(most, size);
    }
    return most;
}

uint32_t sum_of_bytes(const uint8_t *p, int n)
{
    uint32_t sum = 0;
    while (n-- > 0)
        sum += *p++;
    return sum;
}

/* weigh_row() with t->every, from these sizes. */
void weigh_sizes(const uint8_t *sizes, int n, const struct tone_scale *t, uint16_t *to)
{
    for (; n > 0; n--) {
        const uint32_t share = (uint64_t)((uint32_t)min(*sizes++, t->most) << t->up << 8) * t->per >> 44;
        *to++ = share < 64 ? 0 : (share - 64) * 256 / 192;
    }
}

uint32_t centre_row(const uint16_t *p, int n, uint32_t *across)
{
    uint32_t sum = 0;
    for (int i = 0; i < n; i++)
        sum += p[i], *across += p[i] * i;
    return sum;
}

/* Brightness in steps of 16, colours in steps of 4 around grey, the rest in the outer steps. */
void number_row(const uint8_t *row, int from, int to, uint16_t *numbers)
{
    for (int x = from; x < to; x++) {
        const uint8_t *p = row + (x & ~1) * 2;
        numbers[x] = (luma(row, x) >> 4) << 6 | clamp((p[2] - 112) >> 2, 0, 7) << 3 | clamp((p[3] - 112) >> 2, 0, 7);
    }
}

void smooth_tones(uint32_t *often)
{
    for (int t = 0; t < TONES; t++)
        often[t] *= 64;
    for (int bits = 6; bits >= 0; bits -= 3) {
        const int step = 1 << bits, last = bits == 6 ? 15 : 7;
        for (int t = 0; t < TONES; t++) {
            if (t >> bits & last)
                continue;
            uint32_t *p = often + t, before = *p;
            for (int k = 0; k <= last; k++, p += step) {
                const uint32_t v = *p;
                *p = (before + 2 * v + (k < last ? p[step] : v)) / 4;
                before = v;
            }
        }
    }
}

/* above, below: 0 if there is no such row in the window */
void fine_row(const uint8_t *above, const uint8_t *row, const uint8_t *below, int plane, int n, uint16_t *to)
{
    const uint8_t *const rows[3] = { above, row, below };
    for (int x = 0; x < n; x++)
        to[x] = fine_at(rows, plane, n, x);
}

void add_weights(uint16_t *sums, const uint16_t *more, const uint16_t *less, int n)
{
    for (int x = 0; x < n; x++)
        sums[x] += (more ? more[x] : 0) - (less ? less[x] : 0);
}

void best_in_row(const struct row_search *s, int from, int to, struct best_place *best)
{
    uint32_t sum = 0;
    for (int x = from - s->r; x < from + s->r; x++)
        sum += s->sums[x];
    for (int x = from; x < to; x++) {
        sum += s->sums[x + s->r];
        compare_place(s, sum, x, best);
        sum -= s->sums[x - s->r];
    }
}

uint32_t unlike_patches(const uint8_t *window, const uint8_t *look, int most)
{
    uint32_t least = ~0u;
    for (int shift = 0; shift < 25; shift++, window += shift % 5 ? 1 : SIZE_WIDE - 4) {
        uint32_t sum = 0;
        for (int i = 0; i < 15; i++) {
            int d = 0;
            for (int j = 0; j < 32; j++) {
                const int at = (i / 3 * 4 + j / 8) * SIZE_WIDE + i % 3 * 8 + j % 8;
                d += away_from_zero(window[at] - look[at]);
            }
            sum += min(d, most);
        }
        sum = sum << 5 | shift;
        least = sum < least ? sum : least;
    }
    return least;
}
#else
#include <arm_neon.h>
#define ALWAYS static inline __attribute__((always_inline))
#define FAST __attribute__((noinline, optimize("O2")))

static const uint8_t first_bytes[32] = { 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255 };      /* from [16 - n]: n bytes */
ALWAYS uint32_t all_of(uint32x4_t v)
{
    const uint32x2_t sum = vadd_u32(vget_low_u32(v), vget_high_u32(v));
    return vget_lane_u32(vpadd_u32(sum, sum), 0);
}
ALWAYS uint8x8_t luma(const uint8_t *p) { return vreinterpret_u8_u16(vld2_u16((const uint16_t *)p).val[0]); }     /* 8 of a 4:2:2 row */

void detail_of(const uint8_t *from, int stride, int w, int rows, int8_t *to)
{
    static uint16_t column[176];
    for (int y = 0; y < rows; y++) {
        for (int x = 0; x < w; x += 8) {
            uint16x8_t sum;
            if (y)
                sum = vsubw_u8(vaddw_u8(vld1q_u16(column + 2 + x), luma(from + min(y + 2, rows - 1) * stride + 2 * x)), luma(from + max(y - 3, 0) * stride + 2 * x));
            else
                sum = vaddw_u8(vaddw_u8(vmull_u8(luma(from + 2 * x), vdup_n_u8(3)), luma(from + stride + 2 * x)), luma(from + 2 * stride + 2 * x));
            vst1q_u16(column + 2 + x, sum);
        }
        column[0] = column[1] = column[2];
        column[w + 2] = column[w + 3] = column[w + 1];
        const uint8_t *p = from + y * stride;
        for (const uint16_t *c = column, *end = c + w; c < end; c += 8, p += 16, to += 8) {
            const uint16x8_t sum = vaddq_u16(vaddq_u16(vaddq_u16(vld1q_u16(c), vld1q_u16(c + 1)), vaddq_u16(vld1q_u16(c + 2), vld1q_u16(c + 3))), vld1q_u16(c + 4));
            const int16x8_t mean = vshrq_n_s16(vqdmulhq_n_s16(vreinterpretq_s16_u16(sum), PER_25), 2);          /* * 2 >> 16 >> 2 */
            vst1_s8(to, vmax_s8(vqmovn_s16(vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(luma(p))), mean)), vdup_n_s8(-127)));
        }
        to -= -w & 7;
    }
}

/* Up to 160 samples a row: the 16 bits that a row is added up in are enough. */
uint32_t sum_of_sizes(const int8_t *a, int stride, int w, int h)
{
    const uint8x16_t rest = vld1q_u8(first_bytes + 16 - (((w - 1) & 15) + 1));
    uint32x4_t sum = vdupq_n_u32(0);
    for (stride -= (w - 1) & ~15; h; h--, a += stride) {
        uint16x8_t row = vdupq_n_u16(0);
        for (const int8_t *end = a + ((w - 1) & ~15); a != end; a += 16)
            row = vpadalq_u8(row, vreinterpretq_u8_s8(vabsq_s8(vld1q_s8(a))));
        row = vpadalq_u8(row, vandq_u8(vreinterpretq_u8_s8(vabsq_s8(vld1q_s8(a))), rest));
        sum = vpadalq_u16(sum, row);
    }
    return all_of(sum);
}

/* The most of a scene's time goes here, so the loop over the rows is written out: the compiler moves the sums from register to register in every row. The 16 bits of a sum hold what
   there is: `cap` is at most 60, and no part of a picture has more than 53 rows of 160 with every second sample, or 52 of 80 with all of them. */
#define ROWS_OF(MASK) __asm__ volatile( \
    ".syntax unified\n" \
    "1:  movs    %[k], %[blocks]\n" \
    "    beq     3f\n" \
    "2:  vld1.8  {q8}, [%[a]]!\n" \
    "    vld1.8  {q9}, [%[b]]!\n" \
    "    subs    %[k], #1\n" \
    "    vabd.s8 q8, q8, q9\n" \
    "    vmin.u8 q8, q8, %q[most]\n" \
    MASK \
    "    vpadal.u8 %q[sum], q8\n" \
    "    bne     2b\n" \
    "3:  cbnz    %[many], 4f\n" \
    "    vld1.8  {d16}, [%[a]], %[stride]\n"               /* no more than 8 are left */ \
    "    vld1.8  {d18}, [%[b]], %[stride]\n" \
    "    subs    %[h], #1\n" \
    "    vabd.s8 d16, d16, d18\n" \
    "    vmin.u8 d16, d16, %e[most]\n" \
    "    vand    d16, d16, %e[rest]\n" \
    "    vpadal.u8 %e[sum], d16\n" \
    "    bne     1b\n" \
    "    b       5f\n" \
    "4:  vld1.8  {q8}, [%[a]], %[stride]\n" \
    "    vld1.8  {q9}, [%[b]], %[stride]\n" \
    "    subs    %[h], #1\n" \
    "    vabd.s8 q8, q8, q9\n" \
    "    vmin.u8 q8, q8, %q[most]\n" \
    "    vand    q8, q8, %q[rest]\n" \
    "    vpadal.u8 %q[sum], q8\n" \
    "    bne     1b\n" \
    "5:\n" \
    : [a] "+l" (a), [b] "+l" (b), [h] "+l" (h), [k] "=&l" (k), [sum] "+w" (sum) \
    : [blocks] "l" (blocks), [many] "l" (many), [stride] "r" (stride - blocks * 16), [most] "w" (most), [rest] "w" (rest), [counted] "w" (counted) \
    : "q8", "q9", "cc", "memory")

ALWAYS uint32_t cut_rows(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap, int apart)
{
    const uint8x16_t most = vdupq_n_u8(cap), counted = vreinterpretq_u8_u16(vdupq_n_u16(255));
    const int blocks = (w - 1) >> 4, many = (w - 1) & 8;
    uint8x16_t rest = vld1q_u8(first_bytes + 15 - ((w - 1) & 15));
    uint16x8_t sum = vdupq_n_u16(0);
    int k;
    if (apart) {
        rest = vandq_u8(rest, counted);
        ROWS_OF("    vand    q8, q8, %q[counted]\n");
    } else
        ROWS_OF("");
    return all_of(vpaddlq_u16(sum));
}

uint32_t cut_difference(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap) { return cut_rows(a, b, stride, w, h, cap, 0); }
uint32_t cut_difference_apart(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap) { return cut_rows(a, b, stride, w, h, cap, 1); }

void unpack_row(const uint8_t *row, int n, uint8_t *to, int plane)
{
    for (; n > 0; n -= 16, row += 32, to += 16) {
        const uint16x8x2_t v = vld2q_u16((const uint16_t *)row);
        const uint8x16x2_t c = vtrnq_u8(vreinterpretq_u8_u16(v.val[1]), vreinterpretq_u8_u16(v.val[1]));
        vst1q_u8(to, vreinterpretq_u8_u16(v.val[0]));
        vst1q_u8(to + plane, c.val[0]);
        vst1q_u8(to + 2 * plane, c.val[1]);
    }
}

/* v * per >> 32; per in two halves */
ALWAYS uint16x4_t times(uint16x4_t v, uint16x4_t per)
{
    return vshrn_n_u32(vsraq_n_u32(vmull_lane_u16(v, per, 1), vmull_lane_u16(v, per, 0), 16), 16);
}
ALWAYS uint16x4_t halves(uint32_t per) { return vreinterpret_u16_u32(vdup_n_u32(per)); }
ALWAYS uint16x8_t both_times(uint16x8_t v, uint16x4_t per) { return vcombine_u16(times(vget_low_u16(v), per), times(vget_high_u16(v), per)); }

/* The cost of m x m samples at eight places that share a row, in 16 bits: whatever the look is like. to: `patches` apart */
static __attribute__((noinline)) void compare_eight(const struct samples *s, const uint8_t *window, int stride, int plane, const int8_t *off, int n, uint16_t *to)
{
    const int m = s->n == 9 ? 9 : 4;
    const uint16x8_t none = vdupq_n_u16(0), noise = vdupq_n_u16(s->noise);
    for (int j = 0; j < s->n; j += m)
        for (int i = 0; i < s->n; i += m, to++) {
            uint16x8_t e = none, g = none, less = vreinterpretq_u16_s16(vnegq_s16(vmovl_s8(vld1_s8(off))));
            for (int c = 0; c < 3; c++) {       /* the brightness, minus its difference; the colours, of which there is every second */
                const int half = c > 0, count = (m + half) >> half, across = (s->n + half) >> half, high = half ? 200 : 400;
                const int16x8_t cap = vdupq_n_s16(half ? 40 : s->cap);
                const uint8_t *p = window + c * plane + j * stride + i;
                const int16_t *low = (half ? s->colour[0][c - 1] : s->luma[0]) + (j >> half) * across + (i >> half);
                if (c == 1)
                    e = g, g = less = none;
                for (int y = 0; y < count; y++, p += (stride - count) << half, low += across - count)
                    for (int x = 0; x < count; x++, p += 1 << half, low++) {
                        const int16x8_t v = vreinterpretq_s16_u16(vaddw_u8(less, vld1_u8(p)));
                        const int16x8_t d = vmaxq_s16(vmaxq_s16(vsubq_s16(v, vld1q_dup_s16(low + high)), vsubq_s16(vld1q_dup_s16(low), v)), vdupq_n_s16(0));
                        g = vaddq_u16(g, vreinterpretq_u16_s16(vminq_s16(d, cap)));
                    }
            }
            if (m == 4) {
                e = vshlq_n_u16(e, 4);
                g = vshlq_n_u16(g, 6);
            } else {                                /* * 256 / 81 and * 256 / 20: at most 7290 and 2000 */
                e = both_times(vshlq_n_u16(e, 3), halves((32ull << 32) / 81 + 1));
                g = both_times(vshlq_n_u16(g, 4), halves((16ull << 32) / 20 + 1));
            }
            static uint16_t cost[8] __attribute__((aligned(8)));       /* not on the stack, which may be no multiple of 8 */
            vst1q_u16(cost, vminq_u16(both_times(vaddq_u16(vqsubq_u16(e, noise), vqsubq_u16(g, noise)), halves(s->per_contrast)), vdupq_n_u16(512)));
            for (int k = 0; k < n; k++)
                to[k * s->patches] = cost[k];
        }
}

/* How a difference in 8 bits comes out right, though the change of brightness may lead beyond them: with that added to the look (IN_LOOK) if it stays inside there; else (IN_BOTH) it
   is also taken from the picture, and the larger difference counts: if that goes beyond too, the difference is far above `cap` either way. NONE: colours, nothing to add. */
enum change { NONE, IN_LOOK, IN_BOTH };
ALWAYS uint8x8_t capped(uint8x8_t p, uint8x8_t l, uint8x8_t more, uint8x8_t less, uint8x8_t cap, enum change way)
{
    uint8x8_t d = vabd_u8(p, way == NONE ? l : way == IN_LOOK ? vadd_u8(l, more) : vqsub_u8(vqadd_u8(l, more), less));
    if (way == IN_BOTH)
        d = vmax_u8(d, vabd_u8(vqsub_u8(vqadd_u8(p, less), more), l));
    return vmin_u8(d, cap);
}

ALWAYS uint8x8_t two_fours(const uint8_t *a, const uint8_t *b)
{
    return vreinterpret_u8_u32(vtrn_u32(vreinterpret_u32_u8(vld1_u8(a)), vreinterpret_u32_u8(vld1_u8(b))).val[0]);
}

/* The brightness of 12 x 12 or 20 x 20 samples at one place: sums of 4 x 4, * 16. `less`: also 256 - more, if that is not 0. */
ALWAYS void bright_patches(const uint8_t *window, int stride, int n, const uint8_t *packed, uint8x8_t more, uint8x8_t less, uint8x8_t cap, uint16_t *to, enum change way)
{
    for (int j = n; j; j -= 4, window += 4 * stride) {
        const uint8_t *p = window;
        for (int i = n - 4; i; i -= 8, p += 8, to += 2) {
            uint16x4_t sum = vdup_n_u16(0);
            const uint8_t *q = p;
            for (int y = 4; y; y--, q += stride, packed += 8)
                sum = vpadal_u8(sum, capped(vld1_u8(q), vld1_u8(packed), more, less, cap, way));
            vst1_u16(to, vpadd_u16(sum, sum));
        }
        uint16x4_t sum = vpaddl_u8(capped(two_fours(p, p + stride), vld1_u8(packed), more, less, cap, way));
        p += 2 * stride;
        sum = vpadal_u8(sum, capped(two_fours(p, p + stride), vld1_u8(packed + 8), more, less, cap, way));
        packed += 16;
        sum = vpadd_u16(sum, sum);
        vst1_u16(to++, vpadd_u16(sum, sum));
    }
}
static FAST void bright_plain(const uint8_t *window, int stride, int n, const uint8_t *packed, int off, int cap, uint16_t *to)
{
    bright_patches(window, stride, n, packed, vdup_n_u8(off), vdup_n_u8(0), vdup_n_u8(cap), to, IN_LOOK);
}
static __attribute__((noinline)) void bright_beyond(const uint8_t *window, int stride, int n, const uint8_t *packed, int off, int cap, uint16_t *to)
{
    bright_patches(window, stride, n, packed, vdup_n_u8(max(off, 0)), vdup_n_u8(max(-off, 0)), vdup_n_u8(cap), to, IN_BOTH);
}

/* The colours of the same, of which the picture has every second: sums of 2 x 2 of both colours */
ALWAYS void coloured_patches(const uint8_t *window, int stride, int plane, int n, const uint8_t *packed, uint16_t *to)
{
    const uint8x8_t cap = vdup_n_u8(40), no = vdup_n_u8(0);
    for (int j = n; j; j -= 4, window += 4 * stride) {
        uint16x4_t sum = vdup_n_u16(0);
        const uint8_t *p = window;
        for (int c = 0; c < 2; c++, p += plane, packed += 16) {
            sum = vpadal_u8(sum, capped(vld1_u8(p), vld1_u8(packed), no, no, cap, NONE));
            sum = vpadal_u8(sum, capped(vld1_u8(p + 2 * stride), vld1_u8(packed + 8), no, no, cap, NONE));
        }
        vst1_u16(to, sum);
        to += 3;
        if (n == 20) {
            p = window + 8;
            sum = vdup_n_u16(0);
            for (int c = 0; c < 2; c++, p += plane, packed += 8)
                sum = vpadal_u8(sum, capped(two_fours(p, p + 2 * stride), vld1_u8(packed), no, no, cap, NONE));
            vst1_lane_u16(++to, vadd_u16(sum, vext_u16(sum, sum, 2)), 0);
            to++;
        }
    }
}

/* The far off area, 9 x 9, at eight places */
ALWAYS uint16x8_t far_patch(const uint8_t *p, int stride, const uint8_t *packed, uint8x8_t more, uint8x8_t less, uint8x8_t cap, enum change way)
{
    uint16x8_t sum = vdupq_n_u16(0);
    for (int y = 9; y; y--, p += stride - 9)
        for (int x = 9; x > 0; x -= 2, p += 2, packed += 2) {
            uint8x8_t d = capped(vld1_u8(p), vld1_dup_u8(packed), more, less, cap, way);
            if (x == 1) {
                sum = vaddw_u8(sum, d), p++, packed++;
                break;
            }
            sum = vaddw_u8(sum, vadd_u8(d, capped(vld1_u8(p + 1), vld1_dup_u8(packed + 1), more, less, cap, way)));
        }
    return sum;
}

ALWAYS uint16x8_t far_colours(const uint8_t *p, int stride, int plane, const uint8_t *packed)
{
    const uint8x8_t cap = vdup_n_u8(40), no = vdup_n_u8(0);
    uint16x8_t sum = vdupq_n_u16(0);
    for (int c = 0; c < 2; c++, p += plane - 10 * stride)
        for (int y = 5; y; y--, p += 2 * stride - 5) {
            uint8x8_t row = no;
            for (int x = 5; x; x--)
                row = vadd_u8(row, capped(vld1_u8(p++), vld1_dup_u8(packed++), no, no, cap, NONE));
            sum = vaddw_u8(sum, row);
        }
    return sum;
}

/* 9 x 9 samples are * 256 / 81, 2 * 5 * 5 of the colours * 256 / 20: at most 7290 and 2000 */
static __attribute__((noinline)) void far_row(const struct samples *s, const uint8_t *window, int stride, int plane, int odd, int from, int to, const int8_t *off, uint16_t *costs)
{
    uint16_t colours[2 * (WIDEST_FAR / 2 + 1 + 8)];
    const uint16x8_t noise = vdupq_n_u16(s->noise);
    const uint8x8_t cap = vdup_n_u8(s->cap);
    const uint16x4_t per = halves(s->per_contrast);
    int low = 0, high = 0;
    for (int k = from; k < to; k++)
        low = min(low, off[k]), high = max(high, off[k]);
    const int inside = s->least + low >= 0 && s->greatest + high <= 255;
    for (int k = (from + odd) >> 1; 2 * k < to + odd; k += 8) {
        const uint16x8_t g = vqsubq_u16(both_times(vshlq_n_u16(far_colours(window + plane + k, stride, plane, s->packed + 88), 4), halves((16ull << 32) / 20 + 1)), noise);
        const uint16x8x2_t twice = vzipq_u16(g, g);
        vst1q_u16(colours + 2 * k, twice.val[0]);
        vst1q_u16(colours + 2 * k + 8, twice.val[1]);
    }
    for (int k = from; k < to; k += 8) {
        const int8x8_t o = vld1_s8(off + k), none = vdup_n_s8(0);
        const uint16x8_t e = inside ? far_patch(window + k, stride, s->packed, vreinterpret_u8_s8(o), vdup_n_u8(0), cap, IN_LOOK)
            : far_patch(window + k, stride, s->packed, vreinterpret_u8_s8(vmax_s8(o, none)), vreinterpret_u8_s8(vmax_s8(vneg_s8(o), none)), cap, IN_BOTH);
        const uint16x8_t both = vaddq_u16(vqsubq_u16(both_times(vshlq_n_u16(e, 3), halves((32ull << 32) / 81 + 1)), noise), vld1q_u16(colours + odd + k));
        vst1q_u16(costs + k, vminq_u16(both_times(both, per), vdupq_n_u16(512)));
    }
}

FAST void compare_places(const struct samples *s, const uint8_t *window, int stride, int plane, int odd, int from, int to, const int8_t *off, uint16_t *costs)
{
    static uint16_t colours[33 / 2 + 2][MOST_PATCHES];          /* of two places each */
    const int n = s->n, patches = s->patches;
    if (!s->packed) {
        for (int k = from; k < to; k += 8)
            compare_eight(s, window + k, stride, plane, off + k, min(to - k, 8), costs + k * patches);
        return;
    }
    if (n == 9) {
        far_row(s, window, stride, plane, odd, from, to, off, costs);
        return;
    }
    const uint16x4_t noise = vdup_n_u16(s->noise), most = vdup_n_u16(512), per = halves(s->per_contrast);
    for (int k = (from + odd) >> 1; 2 * k < to + odd; k++) {
        coloured_patches(window + plane + k, stride, plane, n, s->packed + n * n, colours[k]);
        for (uint16_t *p = colours[k]; p < colours[k] + patches; p += 4)
            vst1_u16(p, vqsub_u16(vshl_n_u16(vld1_u16(p), 6), noise));
    }
    costs += from * patches;
    for (int k = from; k < to; k++, costs += patches) {
        (s->least + off[k] >= 0 && s->greatest + off[k] <= 255 ? bright_plain : bright_beyond)(window + k, stride, n, s->packed, off[k], s->cap, costs);
        const uint16_t *g = colours[(k + odd) >> 1];
        for (uint16_t *p = costs; p < costs + patches; p += 4, g += 4)
            vst1_u16(p, vmin_u16(times(vadd_u16(vqsub_u16(vshl_n_u16(vld1_u16(p), 4), noise), vld1_u16(g)), per), most));
    }
}

void next_columns(uint16_t *column, const uint8_t *more, const uint8_t *less, int n)
{
    for (; n > 0; n -= 8, column += 8, more += 8) {
        uint16x8_t v = vaddw_u8(vld1q_u16(column), vld1_u8(more));
        if (less)
            v = vsubw_u8(v, vld1_u8(less)), less += 8;
        vst1q_u16(column, v);
    }
}

void every_second(uint8_t *row, int n)
{
    for (const uint8_t *from = row; n > 0; n -= 16, from += 16, row += 8)
        vst1_u8(row, vld2_u8(from).val[0]);
}

void weigh_places(const uint16_t *costs, int n, int patches, const uint16_t *most, const uint16_t *weights, uint16_t *to)
{
    uint32_t of = 0;
    for (int i = 0; i < patches; i++)
        of += weights[i];
    const uint32_t per = (1 << 21) / of + 1;    /* exact up to 512 * 36 */
    for (; n; n--, costs += patches) {
        uint16x4_t sum = vdup_n_u16(0);
        for (int i = 0; i < patches; i += 4)
            sum = vmla_u16(sum, vmin_u16(vld1_u16(costs + i), vld1_u16(most + i)), vld1_u16(weights + i));
        sum = vpadd_u16(sum, sum);
        *to++ = vget_lane_u16(vpadd_u16(sum, sum), 0) * per >> 21;
    }
}

ALWAYS void add_plane(uint16_t *to, uint8x16_t more, uint8x16_t less)
{
    const uint16x8_t a = vld1q_u16(to), b = vld1q_u16(to + 8);
    vst1q_u16(to, vsubw_u8(vaddw_u8(a, vget_low_u8(more)), vget_low_u8(less)));
    vst1q_u16(to + 8, vsubw_u8(vaddw_u8(b, vget_high_u8(more)), vget_high_u8(less)));
}

static __attribute__((noinline)) void keep_only(uint16_t *at, const uint16_t *mask)
{
    const uint16x8_t a = vld1q_u16(mask), b = vld1q_u16(mask + 8);
    for (int c = 0; c < 3; c++, at += ASIDE + COLUMNS + ASIDE) {
        vst1q_u16(at, vandq_u16(vld1q_u16(at), a));
        vst1q_u16(at + 8, vandq_u16(vld1q_u16(at + 8), b));
    }
}

void add_rows(struct around *a, const uint8_t *more, const uint8_t *less)
{
    enum { PLANE = ASIDE + COLUMNS + ASIDE };
    static uint16_t nothing[2 * COLUMNS];           /* never written; not const, as there is less room for code than for memory, which is cleared at the start */
    static const uint16_t edge[48] = { [16 ... 31] = 0xffff };
    const int first = a->first & ~15, last = a->end & ~15;
    const uint16_t *p = more ? (const uint16_t *)(more + 2 * first) : nothing, *q = less ? (const uint16_t *)(less + 2 * first) : nothing;
    for (uint16_t *to = a->column[0] + ASIDE + first, *end = a->column[0] + ASIDE + a->end; to < end; to += 16, p += 16, q += 16) {
        __builtin_prefetch(p + 320);            /* what is needed in the next call */
        __builtin_prefetch(q + 320);
        const uint16x8x2_t v = vld2q_u16(p), w = vld2q_u16(q);
        const uint8x16x2_t c = vtrnq_u8(vreinterpretq_u8_u16(v.val[1]), vreinterpretq_u8_u16(v.val[1])), d = vtrnq_u8(vreinterpretq_u8_u16(w.val[1]), vreinterpretq_u8_u16(w.val[1]));
        add_plane(to, vreinterpretq_u8_u16(v.val[0]), vreinterpretq_u8_u16(w.val[0]));
        add_plane(to + PLANE, c.val[0], d.val[0]);
        add_plane(to + 2 * PLANE, c.val[1], d.val[1]);
    }
    keep_only(a->column[0] + ASIDE + first, edge + 16 - (a->first & 15));
    if (a->end & 15)
        keep_only(a->column[0] + ASIDE + last, edge + 32 - (a->end & 15));
}


ALWAYS uint32x4_t running(uint32x4_t v, uint32x4_t before)
{
    const uint32x4_t none = vdupq_n_u32(0);
    v = vaddq_u32(v, vextq_u32(none, v, 3));
    return vaddq_u32(vaddq_u32(v, vextq_u32(none, v, 2)), before);
}

void difference_row(struct around *a, const uint8_t *row)
{
    static uint8_t samples[3][COLUMNS + 16];
    const int from = a->from, to = a->to, radius = a->radius, even = from & ~15;
    const int32x2_t per_row = vdup_n_s32(a->per_row);
    unpack_row(row + 2 * even, to - even, samples[0] + even, sizeof samples[0]);
    for (int c = 0; c < 3; c++) {
        const uint16_t *before = a->column[c] + ASIDE + from - radius - 1, *after = before + 2 * radius + 1, *p = before;
        uint32x4_t some = vdupq_n_u32(0);
        for (; p + 8 <= after; p += 8)
            some = vpadalq_u16(some, vld1q_u16(p));
        const uint32x2_t pair = vadd_u32(vget_low_u32(some), vget_high_u32(some));
        uint32_t sum = vget_lane_u32(vpadd_u32(pair, pair), 0);
        while (p < after)
            sum += *p++;
        uint32x4_t all = vdupq_n_u32(sum);      /* of the columns within the radius of the last one */
        const int32_t *per = a->per + from;
        const uint8_t *q = samples[c] + from;
        for (int16_t *off = a->off[c] + from, *stop = a->off[c] + to; off < stop; off += 8, q += 8, before += 8, after += 8, per += 8) {
            const uint16x8_t less = vld1q_u16(before), more = vld1q_u16(after);
            const uint32x4_t first = running(vsubl_u16(vget_low_u16(more), vget_low_u16(less)), all);
            const uint32x4_t second = running(vsubl_u16(vget_high_u16(more), vget_high_u16(less)), vdupq_lane_u32(vget_high_u32(first), 1));
            const int32x4_t low = vqdmulhq_s32(vqdmulhq_lane_s32(vreinterpretq_s32_u32(first), per_row, 0), vld1q_s32(per));        /* a * b * 2 >> 32 */
            const int32x4_t high = vqdmulhq_s32(vqdmulhq_lane_s32(vreinterpretq_s32_u32(second), per_row, 0), vld1q_s32(per + 4));
            all = vdupq_lane_u32(vget_high_u32(second), 1);
            vst1q_s16(off, vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vld1_u8(q))), vcombine_s16(vmovn_s32(low), vmovn_s32(high))));
        }
    }
}

ALWAYS uint16x8_t weights_of(int32x4_t low, int32x4_t high, const struct tone_scale *t)
{
    const int32x4_t none = vdupq_n_s32(0), most = vdupq_n_s32(t->most), up = vdupq_n_s32(t->up + 8);
    const int32x2_t per = vdup_n_s32(t->per);           /* 2^27 at the most. a * b * 2 >> 32 >> 13 */
    low = vqdmulhq_lane_s32(vshlq_s32(vminq_s32(vmaxq_s32(low, none), most), up), per, 0);
    high = vqdmulhq_lane_s32(vshlq_s32(vminq_s32(vmaxq_s32(high, none), most), up), per, 0);
    const uint16x8_t v = vqsubq_u16(vreinterpretq_u16_s16(vcombine_s16(vshrn_n_s32(low, 13), vshrn_n_s32(high, 13))), vdupq_n_u16(64));
    return vsraq_n_u16(v, vmulq_n_u16(v, 171), 9);      /* * 256 / 192, up to 192 */
}

void weigh_row(const struct around *a, const struct tone_scale *t, uint16_t *to)
{
    const int16x4_t tone = vld1_s16(t->tone);
    for (int x = a->from; x < a->to; x += 8, to += 8) {
        const int16x8_t y = vld1q_s16(a->off[0] + x), u = vld1q_s16(a->off[1] + x), v = vld1q_s16(a->off[2] + x);
        int32x4_t low, high;
        if (t->every) {
            const int16x8_t sum = vaddq_s16(vaddq_s16(vabsq_s16(y), vabsq_s16(u)), vabsq_s16(v));
            low = vmovl_s16(vget_low_s16(sum));
            high = vmovl_s16(vget_high_s16(sum));
        } else {
            low = vmlal_lane_s16(vmlal_lane_s16(vmull_lane_s16(vget_low_s16(y), tone, 0), vget_low_s16(u), tone, 1), vget_low_s16(v), tone, 2);
            high = vmlal_lane_s16(vmlal_lane_s16(vmull_lane_s16(vget_high_s16(y), tone, 0), vget_high_s16(u), tone, 1), vget_high_s16(v), tone, 2);
        }
        vst1q_u16(to, weights_of(low, high, t));
    }
}

int size_row(const struct around *a, int from, int to, uint8_t *sizes)
{
    uint16x8_t all = vdupq_n_u16(0);
    int x = from, most = 0;
    for (; x + 8 <= to; x += 8, sizes += 8) {
        const int16x8_t y = vabsq_s16(vld1q_s16(a->off[0] + x)), u = vabsq_s16(vld1q_s16(a->off[1] + x)), v = vabsq_s16(vld1q_s16(a->off[2] + x));
        const uint16x8_t size = vreinterpretq_u16_s16(vaddq_s16(vaddq_s16(y, u), v));
        all = vmaxq_u16(all, size);
        vst1_u8(sizes, vqmovn_u16(size));
    }
    const uint16x4_t half = vmax_u16(vget_low_u16(all), vget_high_u16(all)), pair = vpmax_u16(half, half);
    most = vget_lane_u16(vpmax_u16(pair, pair), 0);
    for (; x < to; x++) {
        const int size = away_from_zero(a->off[0][x]) + away_from_zero(a->off[1][x]) + away_from_zero(a->off[2][x]);
        *sizes++ = min(size, 255);
        most = max(most, size);
    }
    return most;
}

uint32_t sum_of_bytes(const uint8_t *p, int n)
{
    uint32x2_t some = vdup_n_u32(0);
    for (; n >= 8; n -= 8, p += 8)
        some = vpadal_u16(some, vpaddl_u8(vld1_u8(p)));
    uint32_t sum = vget_lane_u32(vpadd_u32(some, some), 0);
    while (n-- > 0)
        sum += *p++;
    return sum;
}

void weigh_sizes(const uint8_t *sizes, int n, const struct tone_scale *t, uint16_t *to)
{
    for (; n > 0; n -= 8, sizes += 8, to += 8) {
        const int16x8_t v = vreinterpretq_s16_u16(vmovl_u8(vld1_u8(sizes)));
        vst1q_u16(to, weights_of(vmovl_s16(vget_low_s16(v)), vmovl_s16(vget_high_s16(v)), t));
    }
}

uint32_t centre_row(const uint16_t *p, int n, uint32_t *across)
{
    static const uint16_t first[8] = { 0, 1, 2, 3, 4, 5, 6, 7 };
    uint16x8_t place = vld1q_u16(first);
    uint32x4_t sums = vdupq_n_u32(0), all = sums;
    int i = 0;
    for (; i + 8 <= n; i += 8) {
        const uint16x8_t v = vld1q_u16(p + i);
        sums = vpadalq_u16(sums, v);
        all = vmlal_u16(vmlal_u16(all, vget_low_u16(v), vget_low_u16(place)), vget_high_u16(v), vget_high_u16(place));
        place = vaddq_u16(place, vdupq_n_u16(8));
    }
    const uint32x2_t both = vpadd_u32(vadd_u32(vget_low_u32(sums), vget_high_u32(sums)), vadd_u32(vget_low_u32(all), vget_high_u32(all)));
    uint32_t sum = vget_lane_u32(both, 0), more = vget_lane_u32(both, 1);
    for (; i < n; i++)
        sum += p[i], more += p[i] * i;
    *across += more;
    return sum;
}

/* Four tones side by side, each with those `step` before and after it, `last` + 1 in a row. */
ALWAYS void smooth_four(uint32_t *p, int step, int last)
{
    uint32x4_t v = vld1q_u32(p), before = v;
    for (int k = 0; k <= last; k++, p += step) {
        const uint32x4_t next = k < last ? vld1q_u32(p + step) : v;
        vst1q_u32(p, vshrq_n_u32(vaddq_u32(vaddq_u32(before, next), vshlq_n_u32(v, 1)), 2));
        before = v;
        v = next;
    }
}

void smooth_tones(uint32_t *often)
{
    for (int t = 0; t < TONES; t += 4)
        vst1q_u32(often + t, vshlq_n_u32(vld1q_u32(often + t), 6));
    for (int t = 0; t < 64; t += 4)
        smooth_four(often + t, 64, 15);
    for (int t = 0; t < TONES; t += 64) {
        smooth_four(often + t, 8, 7);
        smooth_four(often + t + 4, 8, 7);
    }
    for (int t = 0; t < TONES; t += 8) {
        const uint32x4_t a = vld1q_u32(often + t), b = vld1q_u32(often + t + 4);
        const uint32x4_t before_a = vextq_u32(vdupq_lane_u32(vget_low_u32(a), 0), a, 3), after_b = vextq_u32(b, vdupq_lane_u32(vget_high_u32(b), 1), 1);
        const uint32x4_t before_b = vextq_u32(a, b, 3), after_a = vextq_u32(a, b, 1);
        vst1q_u32(often + t, vshrq_n_u32(vaddq_u32(vaddq_u32(before_a, after_a), vshlq_n_u32(a, 1)), 2));
        vst1q_u32(often + t + 4, vshrq_n_u32(vaddq_u32(vaddq_u32(before_b, after_b), vshlq_n_u32(b, 1)), 2));
    }
}

void number_row(const uint8_t *row, int from, int to, uint16_t *numbers)
{
    for (int x = from & ~7; x < to; x += 8) {
        const uint16x4x2_t v = vld2_u16((const uint16_t *)(row + 2 * x));
        const uint8x8x2_t c = vtrn_u8(vreinterpret_u8_u16(v.val[1]), vreinterpret_u8_u16(v.val[1]));
        const uint8x8_t grey = vdup_n_u8(112), most = vdup_n_u8(7);
        const uint8x8_t cb = vmin_u8(vshr_n_u8(vqsub_u8(c.val[0], grey), 2), most), cr = vmin_u8(vshr_n_u8(vqsub_u8(c.val[1], grey), 2), most);
        vst1q_u16(numbers + x, vaddq_u16(vshll_n_u8(vshr_n_u8(vreinterpret_u8_u16(v.val[0]), 4), 6), vaddl_u8(vshl_n_u8(cb, 3), cr)));
    }
}

void fine_row(const uint8_t *above, const uint8_t *row, const uint8_t *below, int plane, int n, uint16_t *to)
{
    const uint8_t *const rows[3] = { above, row, below }, *const a = above ? above : below, *const b = below ? below : above;
    for (int x = 0; x < n; x += 8) {
        uint16x8_t all = vdupq_n_u16(0);
        for (int c = 0; c < 3 * plane; c += plane) {
            uint16x8_t sum = vaddl_u8(vld1_u8(a + c + x - 1), vld1_u8(a + c + x));
            sum = vaddw_u8(sum, vld1_u8(a + c + x + 1));
            if (a != b)
                sum = vaddw_u8(vaddw_u8(vaddw_u8(sum, vld1_u8(b + c + x - 1)), vld1_u8(b + c + x)), vld1_u8(b + c + x + 1));
            const uint8x8_t p = vld1_u8(row + c + x);
            sum = vaddw_u8(vaddw_u8(vaddw_u8(sum, vld1_u8(row + c + x - 1)), p), vld1_u8(row + c + x + 1));
            if (a == b)
                sum = vshrq_n_u16(vmulq_n_u16(sum, 3), 1);
            all = vabaq_u16(all, vmull_u8(p, vdup_n_u8(9)), sum);
        }
        vst1q_u16(to + x, all);
    }
    to[0] = fine_at(rows, plane, n, 0);
    to[n - 1] = fine_at(rows, plane, n, n - 1);
}

/* Behind the last one 7 are cleared: they are beside the picture, or do not count. */
void add_weights(uint16_t *sums, const uint16_t *more, const uint16_t *less, int n)
{
    uint16_t *const end = sums + n;
    if (more && less)
        for (; n > 0; n -= 8, sums += 8, more += 8, less += 8)
            vst1q_u16(sums, vsubq_u16(vaddq_u16(vld1q_u16(sums), vld1q_u16(more)), vld1q_u16(less)));
    else if (more)
        for (; n > 0; n -= 8, sums += 8, more += 8)
            vst1q_u16(sums, vaddq_u16(vld1q_u16(sums), vld1q_u16(more)));
    else if (less)
        for (; n > 0; n -= 8, sums += 8, less += 8)
            vst1q_u16(sums, vsubq_u16(vld1q_u16(sums), vld1q_u16(less)));
    vst1q_u16(end, vdupq_n_u16(0));
}

static uint32_t sum_of(const uint16_t *p, int n)
{
    uint32x4_t sum = vdupq_n_u32(0);
    uint32_t rest = 0;
    for (; n >= 8; n -= 8, p += 8)
        sum = vpadalq_u16(sum, vld1q_u16(p));
    while (n--)
        rest += *p++;
    return rest + all_of(sum);
}

/* Eight places at a time: only those that can be better than the best so far are looked at one by one. That one is looked for near `nearest` first, then there are few. */
void best_in_row(const struct row_search *s, int from, int to, struct best_place *best)
{
    static struct { uint32_t sums[8]; uint8_t ok[8]; } eight __attribute__((aligned(8)));      /* not on the stack: the compiler marks these stores :64, and they fail if the stack is no multiple of 8 */
    enum { BITS = 18 };                         /* d * 128 * 2^18 / reach, that rounded up, >> 18 is d * 128 / reach for d up to it */
    if (from >= to)
        return;
    const int r = s->r, first = clamp(s->nearest, from, to - 1);
    compare_place(s, sum_of(s->sums + first - r, 2 * r + 1), first, best);
    const uint16x8_t down = vdupq_n_u16(s->down[0]), other = vdupq_n_u16(s->down[1]), reach = vdupq_n_u16(s->reach);
    const uint32_t mass = s->mass, per = ((128u << BITS) + max(s->reach, 1) - 1) / max(s->reach, 1);
    const int32x4_t most = vdupq_n_s32(256), none = vdupq_n_s32(0);
    uint32x4_t all = vdupq_n_u32(sum_of(s->sums + from - r - 1, 2 * r + 1));
    for (int x = from; x < to; x += 8) {
        const uint16x8_t less = vld1q_u16(s->sums + x - r - 1), more = vld1q_u16(s->sums + x + r);
        const uint32x4_t low = running(vsubl_u16(vget_low_u16(more), vget_low_u16(less)), all);
        const uint32x4_t high = running(vsubl_u16(vget_high_u16(more), vget_high_u16(less)), vdupq_lane_u32(vget_high_u32(low), 1));
        all = vdupq_lane_u32(vget_high_u32(high), 1);
        const uint16x8_t d = vshrq_n_u16(vminq_u16(vmaxq_u16(vld1q_u16(s->across[0] + x), down), vmaxq_u16(vld1q_u16(s->across[1] + x), other)), 5);
        const int32x4_t enough = vdupq_n_s32(best->price + (x >= best->x));     /* with the way there, in 1/256 of the usual */
        const int32x4_t a = vreinterpretq_s32_u32(vsraq_n_u32(vreinterpretq_u32_s32(enough), vmulq_n_u32(vmovl_u16(vget_low_u16(d)), per), BITS));
        const int32x4_t b = vreinterpretq_s32_u32(vsraq_n_u32(vreinterpretq_u32_s32(enough), vmulq_n_u32(vmovl_u16(vget_high_u16(d)), per), BITS));
        const uint32x4_t good = vandq_u32(vcleq_s32(a, most), vcgeq_u32(vshlq_n_u32(low, 8), vmulq_n_u32(vreinterpretq_u32_s32(vmaxq_s32(a, none)), mass)));
        const uint32x4_t well = vandq_u32(vcleq_s32(b, most), vcgeq_u32(vshlq_n_u32(high, 8), vmulq_n_u32(vreinterpretq_u32_s32(vmaxq_s32(b, none)), mass)));
        const uint8x8_t which = vmovn_u16(vandq_u16(vcombine_u16(vmovn_u32(good), vmovn_u32(well)), vcleq_u16(d, reach)));
        const uint32x2_t words = vreinterpret_u32_u8(which);
        if (!vget_lane_u32(vpmax_u32(words, words), 0))
            continue;
        vst1q_u32(eight.sums, low);
        vst1q_u32(eight.sums + 4, high);
        vst1_u8(eight.ok, which);
        for (int i = 0; i < 8 && x + i < to; i++)
            if (eight.ok[i])
                compare_place(s, eight.sums[i], x + i, best);
    }
}

/* 8 bytes, and on to the next row. The compiler would keep more addresses, which takes more room. */
ALWAYS uint8x8_t next_eight(const uint8_t **p, int stride)
{
    uint8x8_t v;
    __asm__("vld1.8 {%P0}, [%1], %2" : "=w" (v), "+r" (*p) : "r" (stride) : "memory");
    return v;
}

uint32_t unlike_patches(const uint8_t *window, const uint8_t *look, int most)
{
    const uint16x4_t cap = vdup_n_u16(most);
    uint32x2_t least = vdup_n_u32(~0u), shift = vdup_n_u32(0);
    for (int down = 5; down; down--, window += SIZE_WIDE - 5)
        for (int across = 5; across; across--, window++) {
            uint32x2_t sum = vdup_n_u32(0);
            for (int i = SIZE_W - 8; i >= 0; i -= 8) {
                const uint8_t *p = window + i, *q = look + i;
                for (int j = 5; j; j--) {
                    uint16x8_t all = vdupq_n_u16(0);
                    for (int k = 4; k; k--)
                        all = vabal_u8(all, next_eight(&p, SIZE_WIDE), next_eight(&q, SIZE_WIDE));
                    uint16x4_t d = vadd_u16(vget_low_u16(all), vget_high_u16(all));
                    d = vpadd_u16(d, d);
                    sum = vpadal_u16(sum, vmin_u16(vpadd_u16(d, d), cap));
                }
            }
            least = vmin_u32(least, vadd_u32(vshl_n_u32(sum, 4), shift));                   /* it is twice the sum */
            shift = vadd_u32(shift, vdup_n_u32(1));
        }
    return vget_lane_u32(least, 0);
}
#endif
