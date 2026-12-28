/* Zebra stripes: which blocks, and laying them. See zebra.h.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include "zebra.h"

int32_t FM_Zebra_block(int32_t wide)
{
    return wide < 960 ? 3 : 4;
}

/* Where the first block of the upper row of a pair begins; it may be left of the screen. A row farther down all are one point farther left. */
static int32_t first(int32_t pair, int32_t period)
{
    const int32_t into = 2 * pair % period;
    return into ? -into : -period;
}

void FM_Zebra_look(uint32_t want[FM_Zebra_WORDS], const uint8_t *picture, const struct FM_Zebra_Screen *screen, int32_t pair)
{
    const int32_t block = FM_Zebra_block(screen->wide), period = 4 * block, wide = screen->right - screen->left;
    int32_t x = first(pair, period) + block / 2 - screen->left;                 /* the middle of the block, in the picture */
    int32_t step = block;                                                       /* to the next one; two beside each other are a stripe, then two are left out */
    for (int32_t word = 0; word < FM_Zebra_WORDS; word++) {
        uint32_t above = 0, near = 0;                                           /* over the upper limit, and over the lower one */
        for (uint32_t bit = 1; bit && x < wide; bit <<= 1, x += step, step = period - step) {
            if (x < 0)
                continue;
            const uint8_t *const two = picture + (x >> 1) * 4;
            const uint32_t sum = (uint32_t)two[0] + two[1];
            if (sum < 2 * FM_Zebra_UNTIL)
                continue;
            near |= bit;
            if (sum >= 2 * FM_Zebra_FROM)
                above |= bit;
        }
        want[word] = above | (near & want[word]);
    }
}

void FM_Zebra_counts(struct FM_Zebra_Counts *to, const uint16_t share[3][64])
{
    to->red[0] = to->red[1] = 0;
    for (uint32_t z = 0; z < 64; z++) {
        const int32_t r = share[0][z], g = share[1][z], b = share[2][z], red = r - g, blue = b - (r > g ? r : g), more = red >= blue ? red : blue;
        to->green[z] = (uint16_t)g;
        to->second[z] = (uint16_t)(more > 0 ? more : 0);
        to->red[z / 32] |= (uint32_t)(red >= blue) << z % 32;
    }
}

/* Width of a 3:2 picture as large as this one; the zones cover 124/125 of it and 24/25 of its height. */
static int32_t whole(const struct FM_Zebra_Screen *s)
{
    const int32_t wide = s->right - s->left, high = s->bottom - s->top;
    return wide * 2 >= high * 3 - 6 ? wide : high * 3 / 2;
}

static __attribute__((noinline)) int32_t edge(int32_t size, int32_t k, int32_t part)
{
    const int32_t at = size * 125 + (k - 4) * part;
    return at > 0 ? at / 250 : 0;
}

int32_t FM_Zebra_zone_rows(const struct FM_Zebra_Screen *s, uint32_t row, int32_t *begin)
{
    const int32_t high = s->bottom - s->top, part = 20 * whole(s), from = edge(high, (int32_t)row, part), to = edge(high, (int32_t)row + 1, part), end = (s->bottom + 1) / 2;
    *begin = from ? (from + s->top + 1) / 2 : s->top / 2;                      /* the first row of the picture that is looked at in a pair decides */
    const int32_t till = to ? (to + s->top + 1) / 2 : s->top / 2;
    return till < end ? till : end;
}

int32_t FM_Zebra_zone_columns(const struct FM_Zebra_Screen *s, uint32_t column, int32_t *begin)
{
    const int32_t wide = s->right - s->left, part = 31 * whole(s), from = edge(wide, (int32_t)column, part), to = edge(wide, (int32_t)column + 1, part);
    *begin = from < wide ? from : wide;
    return to < wide ? to : wide;
}

/* The first block whose middle is not left of `at`; `base`: the middle of block 0. */
static int32_t block_at(int32_t at, int32_t base, int32_t block)
{
    const int32_t d = at - base, period = 4 * block;
    return d <= 0 ? 0 : d / period * 2 + (d % period > 0) + (d % period > block);
}

/* Finer the nearer to the top: 16 steps for each halving of what is missing. */
static uint32_t bin_of(uint32_t value, uint32_t around)
{
    const uint32_t d = 255 * 32 + 510 + 16 - (32 * value + around), e = 27u - (uint32_t)__builtin_clz(d);
    return (e << 4) + (d >> e) - 16;
}

/* Up to 20 blocks beside each other in a pair of rows, as bits. */
static uint32_t blocks_of(const uint32_t *words, uint32_t from, uint32_t n)
{
    const uint32_t *const word = words + from / 32, into = from % 32;
    return (word[0] >> into | (into + n > 32 ? word[1] << (32 - into) : 0)) & ((1u << n) - 1);
}

static void put_blocks(uint32_t *words, uint32_t from, uint32_t n, uint32_t bits)
{
    uint32_t *const word = words + from / 32;
    const uint32_t into = from % 32, mask = (1u << n) - 1;
    word[0] = (word[0] & ~(mask << into)) | bits << into;
    if (into + n > 32)
        word[1] = (word[1] & ~(mask >> (32 - into))) | bits >> (32 - into);
}

uint32_t FM_Zebra_full(uint32_t (*want)[FM_Zebra_WORDS], uint8_t level[2], struct FM_Zebra_Work *work, const uint8_t *picture, uint32_t pitch, const struct FM_Zebra_Screen *s,
                       const struct FM_Zebra_Counts *counts, uint32_t zone)
{
    enum { CELLS_DOWN = (FM_Zebra_TALL + 15) / 16, CELLS_ACROSS = FM_Zebra_TILE / 4 + 1 };
    const int32_t block = FM_Zebra_block(s->wide), period = 4 * block, scale = whole(s);
    const uint32_t size = (uint32_t)((scale * 124 / 1000) * (scale * 8 / 100) / period), red = counts->red[zone / 32] >> zone % 32 & 1;
    int32_t begin, left;
    const int32_t end = FM_Zebra_zone_rows(s, zone / 8, &begin), right = FM_Zebra_zone_columns(s, zone % 8, &left);
    const uint32_t rows = end <= begin ? 0 : end - begin < FM_Zebra_TALL ? (uint32_t)(end - begin) : FM_Zebra_TALL;
    const uint32_t cells = (uint32_t)((left + s->left > 2 ? left + s->left - 2 : 0) / period / 2);          /* the first cell of the zone in any row; a cell is 4 blocks wide */
    uint32_t looked = 0, before[FM_Zebra_TALL];                                 /* what was striped last time, a bit for each block of the zone in a row */
    uint8_t from[FM_Zebra_TALL], many[FM_Zebra_TALL];                           /* the blocks of the zone in each row */

    for (uint32_t i = 0; i < rows; i++) {
        const int32_t base = first(begin + (int32_t)i, period) + block / 2 - s->left, a = block_at(left, base, block), n = block_at(right, base, block) - a;
        from[i] = (uint8_t)a;
        many[i] = (uint8_t)(n < 0 ? 0 : n < FM_Zebra_TILE ? n : FM_Zebra_TILE);
        before[i] = blocks_of(want[begin + (int32_t)i], from[i], many[i]);
        put_blocks(want[begin + (int32_t)i], from[i], many[i], 0);
    }
    for (uint32_t colour = 0; colour < 2; colour++) {
        const uint32_t share = colour ? counts->second[zone] : counts->green[zone];
        uint32_t around[CELLS_DOWN][CELLS_ACROSS], number[CELLS_DOWN][CELLS_ACROSS], top = 0, all = 0, sum = 0, held = 0, k = 0;
        if (share < FM_Zebra_LEAST) {
            level[colour] = FM_Zebra_NONE;
            continue;
        }
        for (uint32_t i = 0; i < rows; i++) {                                   /* how bright each block is; 0: striped already */
            const int32_t y = 2 * (begin + (int32_t)i) - s->top;
            const uint8_t *const row = picture + (uint32_t)(y > 0 ? y : 0) * pitch;
            const uint32_t striped = colour ? blocks_of(want[begin + (int32_t)i], from[i], many[i]) : 0;
            int32_t x = first(begin + (int32_t)i, period) + block / 2 - s->left + (from[i] >> 1) * period + (from[i] & 1) * block, step = from[i] & 1 ? period - block : block;
            looked += many[i];
            for (uint32_t n = 0; n < many[i]; n++, x += step, step = period - step) {
                const uint8_t *const two = row + (x >> 1) * 4;
                uint32_t v = (uint32_t)two[0] + two[1];
                if (!colour)
                    v >>= 1;
                else if (striped >> n & 1)
                    v = 0;
                else {
                    const int32_t own = (int32_t)v + ((red ? 359 * (two[3] - 128) : 454 * (two[2] - 128)) >> 7);
                    v = (v + (uint32_t)(own < 0 ? 0 : own > 510 ? 510 : own)) >> 2;
                }
                work->value[i][n] = (uint8_t)v;
                if (v > top)
                    top = v;
            }
        }
        const uint32_t low = top > FM_Zebra_BELOW ? top - FM_Zebra_BELOW : 1;
        for (uint32_t i = 0; i < CELLS_DOWN; i++)
            for (uint32_t c = 0; c < CELLS_ACROSS; c++)
                around[i][c] = number[i][c] = 0;
        for (uint32_t i = 0; i < rows; i++)                                     /* the surroundings */
            for (uint32_t n = 0; n < many[i]; n++) {
                const uint32_t v = work->value[i][n], c = (from[i] + n) / 4 - cells;
                if (v < low)
                    continue;
                around[i / 16][c] += v;
                number[i / 16][c]++;
            }
        for (uint32_t i = 0; i < CELLS_DOWN; i++)
            for (uint32_t c = 0; c < CELLS_ACROSS; c++) {
                all += number[i][c];
                around[i][c] = number[i][c] ? 2 * around[i][c] / number[i][c] : 0;
            }
        for (uint32_t b = 0; b < FM_Zebra_BINS; b++)
            work->bin[b] = 0;
        for (uint32_t i = 0; i < rows; i++)                                     /* how many are how bright. What was striped is then taken a little brighter: noise takes no stripe away */
            for (uint32_t n = 0; n < many[i]; n++) {
                const uint32_t v = work->value[i][n], c = (from[i] + n) / 4 - cells;
                uint32_t b = FM_Zebra_NONE;
                if (v >= low) {
                    b = bin_of(v, around[i / 16][c]);
                    work->bin[b]++;
                    if (before[i] >> n & 1)
                        b = bin_of(v + FM_Zebra_FROM - FM_Zebra_UNTIL < 255 ? v + FM_Zebra_FROM - FM_Zebra_UNTIL : 255, around[i / 16][c]);
                }
                work->value[i][n] = (uint8_t)b;
            }
        uint32_t most = share * size * 11 / 655350;
        most = most < 1 ? 1 : most > all ? all : most;
        for (uint32_t b = 0; level[colour] != FM_Zebra_NONE && b <= level[colour] && b < FM_Zebra_BINS; b++)
            held += work->bin[b];
        for (; k < FM_Zebra_BINS && (sum += work->bin[k]) < most; k++)
            ;
        if (level[colour] == FM_Zebra_NONE || held * 4 < most * 3 || held > sum + sum / 4 + 2)            /* the old one no longer fits this picture and this count */
            level[colour] = (uint8_t)k;
        for (uint32_t i = 0; i < rows; i++) {                                   /* which are striped */
            uint32_t bits = 0;
            for (uint32_t n = 0; n < many[i]; n++)
                bits |= (uint32_t)(work->value[i][n] <= level[colour]) << n;
            if (bits)
                put_blocks(want[begin + (int32_t)i], from[i], many[i], bits | blocks_of(want[begin + (int32_t)i], from[i], many[i]));
        }
    }
    return looked;
}

void FM_Zebra_thinned(uint32_t lay[FM_Zebra_WORDS], const uint32_t want[FM_Zebra_WORDS], const struct FM_Zebra_Screen *screen, int32_t pair, uint32_t thin)
{
    const uint32_t period = 4u * (uint32_t)FM_Zebra_block(screen->wide), down = 2 * (uint32_t)pair;
    const uint32_t number = down / period + (down % period != 0) + 15;          /* of the first stripe, counted along the diagonal, so that a stripe is there or not from top to bottom */
    uint32_t mask = 3;
    for (uint32_t k = 2u << thin; k < 32; k *= 2)
        mask |= mask << k;
    mask <<= 2 * (-number & ((1u << thin) - 1));
    for (int32_t word = 0; word < FM_Zebra_WORDS; word++)
        lay[word] = want[word] & mask;
}

uint32_t FM_Zebra_stripes(const uint32_t want[FM_Zebra_WORDS])
{
    uint32_t n = 0;
    for (int32_t word = 0; word < FM_Zebra_WORDS; word++) {
        uint32_t k = (want[word] | want[word] >> 1) & ~0u / 3;                /* one bit for each stripe; then they are counted */
        if (!k)
            continue;
        k = (k & ~0u / 5) + (k >> 2 & ~0u / 5);
        k = (k + (k >> 4)) & ~0u / 17;
        n += k * (~0u / 255) >> 24;
    }
    return n;
}

uint32_t FM_Zebra_thin(uint32_t thin, uint32_t stripes, uint32_t most)
{
    while (thin < FM_Zebra_THINNEST && stripes >> thin > most)
        thin++;
    while (thin && stripes >> (thin - 1) <= most / 4 * 3)
        thin--;
    return thin;
}

/* The layer may be memory without a cache, where each access takes its time: what is beside each other, a stripe's part of a row, is read and written at once. */
static __attribute__((noinline)) void turn(uint32_t *at, int32_t n, uint32_t from, uint32_t to)
{
#ifdef __arm__
    if (n == 6 || n == 8) {
        register uint32_t a __asm__("r4"), b __asm__("r5"), c __asm__("r6"), d __asm__("r7"), e __asm__("r8"), f __asm__("r9"), g __asm__("r10") = from, h __asm__("ip") = from;
        if (n == 6)
            __asm__ volatile("ldmia %6, {r4, r5, r6, r7, r8, r9}" : "=r"(a), "=r"(b), "=r"(c), "=r"(d), "=r"(e), "=r"(f) : "r"(at) : "memory");
        else
            __asm__ volatile("ldmia %8, {r4, r5, r6, r7, r8, r9, r10, ip}" : "=r"(a), "=r"(b), "=r"(c), "=r"(d), "=r"(e), "=r"(f), "=r"(g), "=r"(h) : "r"(at) : "memory");
        if (a == from && b == from && c == from && d == from && e == from && f == from && g == from && h == from) {
            a = b = c = d = e = f = g = h = to;
            if (n == 6)
                __asm__ volatile("stmia %0, {r4, r5, r6, r7, r8, r9}" : : "r"(at), "r"(a), "r"(b), "r"(c), "r"(d), "r"(e), "r"(f) : "memory");
            else
                __asm__ volatile("stmia %0, {r4, r5, r6, r7, r8, r9, r10, ip}" : : "r"(at), "r"(a), "r"(b), "r"(c), "r"(d), "r"(e), "r"(f), "r"(g), "r"(h) : "memory");
            return;
        }
    }
#endif
    for (; n > 0; n--, at++)
        if (*(volatile uint32_t *)at == from)
            *(volatile uint32_t *)at = to;
}

uint32_t FM_Zebra_paint(uint32_t *layer, const struct FM_Zebra_Screen *screen, int32_t pair, const uint32_t lay[FM_Zebra_WORDS], uint32_t have[FM_Zebra_WORDS], const uint32_t ink[2])
{
    const int32_t block = FM_Zebra_block(screen->wide), period = 4 * block, start = first(pair, period);
    uint32_t *const upper = layer + 2 * pair * screen->wide;
    const int32_t from = 2 * pair >= screen->top && 2 * pair + 1 < screen->bottom ? screen->left + 1 : screen->right, till = screen->right - 2 * block;           /* where a stripe lies in the picture as a whole */
    const uint32_t old = ink[have[FM_Zebra_WORDS - 1] / FM_Zebra_FAINT], new = ink[lay[FM_Zebra_WORDS - 1] / FM_Zebra_FAINT];
    uint32_t done = 0;
    for (int32_t word = 0; word < FM_Zebra_WORDS; word++) {
        const uint32_t to = lay[word], had = have[word];
        uint32_t left = old == new ? to ^ had : to | had;
        const int32_t begin = start + word * 16 * period;
        while (left) {
            const int32_t bit = 31 - __builtin_clz(left & -left);
            const uint32_t is = had >> bit & 1 ? old : 0, on = to >> bit & 1 ? new : 0;
            const int32_t both = !(bit & 1) && left >> bit >> 1 & 1 && !(((to ^ to >> 1) | (had ^ had >> 1)) >> bit & 1);              /* the whole width of a stripe, all of it alike */
            const int32_t x = begin + (bit >> 1) * period + (bit & 1) * block, wide = both ? 2 * block : block;
            left &= ~((both ? 3u : 1u) << bit);
            done++;
            if (both && x >= from && x <= till) {
                turn(upper + x, 2 * block, is, on);
                turn(upper + screen->wide + x - 1, 2 * block, is, on);
                continue;
            }
            for (int32_t row = 0; row < 2; row++) {
                const int32_t y = 2 * pair + row, begins = x - row > screen->left ? x - row : screen->left, end = x - row + wide < screen->right ? x - row + wide : screen->right;
                if (y >= screen->top && y < screen->bottom && end > begins)
                    turn(layer + y * screen->wide + begins, end - begins, is, on);
            }
        }
        have[word] = to;
    }
    return done;
}
