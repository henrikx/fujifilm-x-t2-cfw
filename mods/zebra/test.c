/* zebra.c on the PC, no firmware: cc -Wall -Wextra -Werror zebra.c test.c -o t && ./t
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include "zebra.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { WIDE = 1024, HIGH = 768, INK = 0x01020180, SOFT = 0x01020140 };
static const uint32_t inks[2] = { INK, SOFT };
static uint32_t faint;                         /* FM_Zebra_FAINT or 0 */
static uint8_t picture[HIGH][WIDE * 2];
static uint32_t layer[HIGH * WIDE], want[FM_Zebra_PAIRS][FM_Zebra_WORDS], have[FM_Zebra_PAIRS][FM_Zebra_WORDS];
static int failed, tried;
#define CHECK(x) (tried++, (x) ? (void)0 : (void)(failed++, printf("line %d: %s\n", __LINE__, #x)))

static const struct FM_Zebra_Screen rear = { 720, 480, 0, 0, 720, 480 }, wide_rear = { 720, 480, 0, 37, 720, 442 }, finder = { 1024, 768, 0, 43, 1024, 725 }, inner = { 1024, 768, 128, 101, 896, 613 };

static void light(int32_t x, int32_t y, uint8_t value) { picture[y][x / 2 * 4 + x % 2] = value; }      /* x, y in the picture */

static uint32_t thin;
static uint32_t once(const struct FM_Zebra_Screen *s)
{
    uint32_t n = 0, lay[FM_Zebra_WORDS];
    for (int32_t p = s->top / 2; 2 * p < s->bottom; p++) {
        const int32_t y = 2 * p < s->top ? s->top : 2 * p;
        FM_Zebra_look(want[p], picture[y - s->top], s, p);
        FM_Zebra_thinned(lay, want[p], s, p, thin);
        lay[FM_Zebra_WORDS - 1] |= faint;
        const uint32_t k = FM_Zebra_paint(layer, s, p, lay, have[p], inks);
        CHECK(k <= FM_Zebra_ROW && !memcmp(have[p], lay, sizeof lay));
        n += k;
    }
    return n;
}

static void clear(uint8_t value)
{
    memset(want, 0, sizeof want), memset(have, 0, sizeof have), memset(layer, 0, sizeof layer);
    for (int32_t y = 0; y < HIGH; y++)
        for (int32_t x = 0; x < WIDE; x++)
            picture[y][2 * x] = x % 2 ? 90 : value, picture[y][2 * x + 1] = x % 2 ? 160 : value;
}

static int32_t inked(void) { int32_t n = 0; for (int32_t k = 0; k < WIDE * HIGH; k++) n += layer[k] == INK; return n; }

static void everywhere(const struct FM_Zebra_Screen *s)
{
    clear(255);
    once(s);
    const int32_t period = 4 * FM_Zebra_block(s->wide);
    int32_t wrong = 0;
    for (int32_t y = 0; y < s->high; y++)
        for (int32_t x = 0; x < s->wide; x++) {
            const int inside = x >= s->left + 4 && x < s->right - 4 && y >= s->top && y < s->bottom, stripe = (x + y) % period < period / 2;
            const uint32_t is = layer[y * s->wide + x];
            const int edge = !inside && x >= s->left && x < s->right && y >= s->top && y < s->bottom;      /* a block whose middle is outside is left away */
            wrong += edge ? is != 0 && !(is == INK && stripe) : is != (inside && stripe ? INK : 0u);
        }
    CHECK(wrong == 0);
    CHECK(abs(2 * inked() - (s->right - s->left) * (s->bottom - s->top)) < (s->bottom - s->top) * 12);         /* half of it */
    const int32_t n = inked();
    for (int k = 0; k < 50; k++)
        CHECK(once(s) == 0);
    CHECK(inked() == n);
}

static void only_where_it_is_bright(const struct FM_Zebra_Screen *s)
{
    clear(100);
    const int32_t w = s->right - s->left, h = s->bottom - s->top, r = 90;
    for (int32_t y = 0; y < h; y++)
        for (int32_t x = 0; x < w; x++)
            if ((x - w / 2) * (x - w / 2) + (y - h / 2) * (y - h / 2) < r * r)
                light(x, y, 254);
    once(s);
    int32_t outside = 0, missing = 0, period = 4 * FM_Zebra_block(s->wide);
    for (int32_t y = 0; y < h; y++)
        for (int32_t x = 0; x < w; x++) {
            const int32_t d = (x - w / 2) * (x - w / 2) + (y - h / 2) * (y - h / 2);
            const int32_t sx = x + s->left, sy = y + s->top;
            const int is = layer[sy * s->wide + sx] == INK;
            outside += d > (r + 5) * (r + 5) && is;                      /* the edge is right to a block */
            missing += d < (r - 5) * (r - 5) && is != ((sx + sy) % period < period / 2);
        }
    CHECK(outside == 0), CHECK(missing == 0), CHECK(inked() > 10000);
    for (int32_t y = 0; y < h; y++)
        for (int32_t x = 0; x < w; x++)
            light(x, y, 100);
    once(s);
    CHECK(inked() == 0);
    for (int32_t k = 0; k < WIDE * HIGH; k++)
        if (layer[k]) { CHECK(!"something stayed"); break; }
}

static void texts_stay(void)
{
    clear(255);
    for (int32_t k = 0; k < 720 * 480; k += 7)
        layer[k] = 0x56;                                                /* see-through black of the camera's own */
    layer[0] = 0xffffffff, layer[14] = 1, layer[21] = INK + 1;
    static uint32_t before[WIDE * HIGH];
    memcpy(before, layer, sizeof layer);
    once(&rear);
    int32_t changed = 0;
    for (int32_t k = 0; k < 720 * 480; k++)
        changed += before[k] && before[k] != layer[k];
    CHECK(changed == 0), CHECK(inked() > 720 * 480 / 3);
    clear(0), memcpy(layer, before, sizeof layer), memset(want, 0, sizeof want), memset(have, 0xff, sizeof have);       /* noted as painted, but a text was drawn there since */
    once(&rear);
    CHECK(!memcmp(before, layer, sizeof layer));
}

static void the_limit_has_two_sides(void)
{
    static const struct { uint8_t value; int is; } step[] = { { 252, 0 }, { 253, 1 }, { 252, 1 }, { 250, 1 }, { 249, 0 }, { 250, 0 }, { 252, 0 }, { 255, 1 } };
    clear(0);
    for (unsigned k = 0; k < sizeof step / sizeof *step; k++) {
        for (int32_t y = 0; y < HIGH; y++)
            for (int32_t x = 0; x < WIDE; x++)
                light(x, y, step[k].value);
        once(&rear);
        CHECK((inked() > 0) == step[k].is);
    }
}

static void colour_does_not_count(void)
{
    clear(100);
    for (int32_t y = 0; y < HIGH; y++)
        for (int32_t x = 1; x < WIDE; x += 2)
            picture[y][2 * x] = picture[y][2 * x + 1] = 255;
    once(&rear);
    CHECK(inked() == 0);
}

static void fewer_stripes_in_a_large_area(const struct FM_Zebra_Screen *s)
{
    static uint32_t all[WIDE * HIGH];
    clear(255), thin = 0;
    const uint32_t stripes = once(s);
    memcpy(all, layer, sizeof all);
    uint32_t counted = 0;
    for (int32_t p = 0; p < FM_Zebra_PAIRS; p++)
        counted += FM_Zebra_stripes(want[p]);
    CHECK(counted == stripes);
    const int32_t period = 4 * FM_Zebra_block(s->wide), full = inked();
    for (thin = 1; thin <= FM_Zebra_THINNEST; thin++) {
        once(s);
        int32_t wrong = 0, number = -1;
        for (int32_t y = s->top; y < s->bottom; y++)
            for (int32_t x = s->left; x < s->right; x++) {
                const uint32_t is = layer[y * s->wide + x];
                wrong += is && !all[y * s->wide + x];
                if (is && number < 0)
                    number = (x + y) / period % (1 << thin);
                wrong += all[y * s->wide + x] && (is != 0) != ((x + y) / period % (1 << thin) == number);              /* a stripe is there or not, over its whole length */
            }
        CHECK(wrong == 0), CHECK(abs((inked() << thin) - full) < full / 8);
    }
    thin = 0, once(s);
    CHECK(!memcmp(all, layer, sizeof all));
}

static void how_thin(void)
{
    CHECK(FM_Zebra_thin(0, 1000, 1000) == 0 && FM_Zebra_thin(0, 1001, 1000) == 1 && FM_Zebra_thin(1, 1000, 1000) == 1 && FM_Zebra_thin(1, 751, 1000) == 1 && FM_Zebra_thin(1, 750, 1000) == 0);
    CHECK(FM_Zebra_thin(0, 16000, 1000) == 4 && FM_Zebra_thin(4, 1000000, 1000) == 4 && FM_Zebra_thin(4, 0, 1000) == 0);
}

static void nothing_beside_the_screen(void)
{
    static const struct FM_Zebra_Screen odd[] = { { 720, 480, 1, 1, 719, 479 }, { 720, 480, 717, 479, 720, 480 }, { 720, 480, 0, 0, 1, 1 }, { 1024, 768, 1021, 767, 1024, 768 }, { 720, 480, 100, 100, 100, 100 } };
    for (unsigned k = 0; k < sizeof odd / sizeof *odd; k++) {
        clear(255);
        once(&odd[k]);
        int32_t out = 0;
        for (int32_t i = 0; i < WIDE * HIGH; i++) {
            const int32_t x = i % odd[k].wide, y = i / odd[k].wide;
            out += layer[i] && !(x >= odd[k].left && x < odd[k].right && y >= odd[k].top && y < odd[k].bottom);
        }
        CHECK(out == 0);
    }
}

/* Every stripe changes, and only between our two inks; in a pair of rows where the light changes as well the new blocks come and the old ones go. */
static void two_strengths(const struct FM_Zebra_Screen *s)
{
    static uint32_t strong[WIDE * HIGH];
    clear(100);
    for (int32_t y = 0; y < s->bottom - s->top; y++)
        for (int32_t x = 0; x < s->right - s->left; x++)
            light(x, y, x % 97 < 40 || y % 50 < 20 ? 255 : 100);
    for (int32_t k = 0; k < WIDE * HIGH; k += 11)
        layer[k] = k % 2 ? 0x56 : 0x01020156;
    once(s);
    memcpy(strong, layer, sizeof layer);
    for (int k = 0; k < 4; k++) {
        faint = k % 2 ? 0 : FM_Zebra_FAINT;
        const uint32_t n = once(s);
        int32_t wrong = 0, ours = 0;
        for (int32_t p = 0; p < WIDE * HIGH; p++) {
            wrong += layer[p] != (faint && strong[p] == INK ? SOFT : strong[p]);
            ours += strong[p] == INK;
        }
        CHECK(n && !wrong && ours > 1000 && once(s) == 0);
    }
    faint = FM_Zebra_FAINT;
    for (int32_t y = 0; y < HIGH; y++)
        for (int32_t x = 0; x < WIDE; x++)
            light(x, y, x % 131 < 50 ? 255 : 100);
    once(s);
    CHECK(inked() == 0);
    faint = 0;
    for (int32_t y = 0; y < HIGH; y++)
        for (int32_t x = 0; x < WIDE; x++)
            light(x, y, 100);
    once(s);
    int32_t left = inked();
    for (int32_t k = 0; k < WIDE * HIGH; k++)
        left += layer[k] == SOFT;
    CHECK(left == 0);
}

int main(void)
{
    everywhere(&rear), everywhere(&wide_rear), everywhere(&finder), everywhere(&inner);
    only_where_it_is_bright(&rear), only_where_it_is_bright(&wide_rear), only_where_it_is_bright(&finder), only_where_it_is_bright(&inner);
    texts_stay(), the_limit_has_two_sides(), colour_does_not_count(), nothing_beside_the_screen();
    fewer_stripes_in_a_large_area(&rear), fewer_stripes_in_a_large_area(&wide_rear), fewer_stripes_in_a_large_area(&finder), how_thin(), two_strengths(&rear), two_strengths(&wide_rear), two_strengths(&finder);
    printf("%d checks, %d failed\n", tried, failed);
    return failed != 0;
}
