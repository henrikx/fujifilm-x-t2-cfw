/* The camera's pictures for UltraTrack, and how the scene moved from frame to frame: Pyramid, SceneMotion and brighter in sim/rebuild/anchor.py. */
#include "ultra.h"

enum { REACH_X = 23, REACH_Y = 11,              /* at 40 wide */
       KEEP = 4, EVIDENCE = 128, BLOCK = 8, DETAIL = 384, AROUND_X = 32, AROUND_Y = 24, BRIDGED = 3, FAR = 200 * SUB,
       SURE = 286,                              /* 1.12 of 256 */
       SETS = 4 };
struct smaller { int8_t half[ROWS_80 * 80], quarter[ROWS_40 * 40], spare[16]; };       /* the vector loops read a little too far */
struct detail {                                 /* brightness minus its 5 x 5 mean, cut off at +-127 */
    int8_t wide[ROWS * 160], spare[16];
    uint32_t total[LEVELS];                     /* sum of the distances from 0 */
    struct smaller *small;
};
static struct detail kept[SETS];                /* of this frame, the last one, the one before and the key; the key needs no smaller ones */
static struct smaller smaller[SETS - 1];
struct pyramid pyramid;
struct scene scene;
union scratch scratch;

/* shape: 1 16:9, 2 3:2, 3 1:1, as in open_picture(). 1:1 has the rows of 3:2; the firmware has it in columns 107 to 532 of 640 (0x1893670), anchor.SIDE of Python. */
void open_pyramid(const uint8_t *const at[LEVELS], int shape)
{
    const int band = shape == 1 ? 60 : 27, side = shape == 3 ? 107 : 0;
    pyramid.band = band;
    pyramid.side = side;
    for (int k = 0; k < LEVELS; k++) {
        const int w = 320 >> k;
        pyramid.at[k] = at[k];
        pyramid.top[k] = (band * w + 639) / 640;
        pyramid.end[k] = (480 - band) * w / 640;
        pyramid.left[k] = (side * w + 1279) / 1280 * 2;          /* even: two samples share their colour */
        pyramid.right[k] = w - pyramid.left[k];
    }
}

static int rows(int k) { return pyramid.end[k] - pyramid.top[k]; }
static int8_t *level(struct detail *d, int k) { return k == W160 ? d->wide : k == W80 ? d->small->half : d->small->quarter; }
static struct detail *set(int number) { return &kept[number - 1]; }

static void add_up(struct detail *d, int smallest)
{
    for (int k = W160; k <= smallest; k++)
        d->total[k] = sum_of_sizes(level(d, k), columns(k), columns(k), rows(k));
}

/* The light has changed by so much at once: what is kept of the last frames is brought to it. */
void relight_scene(int light)
{
    for (int i = 1; i <= SETS; i++) {
        if (i != scene.last && i != scene.key && i != scene.before.set)
            continue;
        const int smallest = i == scene.last || i == scene.before.set ? W40 : W160;
        for (int k = W160; k <= smallest; k++)
            for (int8_t *p = level(set(i), k), *end = p + rows(k) * columns(k); p != end; p++)
                *p = clamp(*p * light >> 12, -127, 127);
        add_up(set(i), smallest);
    }
}

/* Mean truncated difference, 1/256 level, where both pictures overlap, b shifted by (dx, dy) against a. every: that many rows apart, 1 or 2; apart: and every second column. */
static int difference(int a, int b, int k, int dx, int dy, int cap, int every, int apart)
{
    const int all = columns(k), w = all - away_from_zero(dx), h = (rows(k) - away_from_zero(dy) + every - 1) >> (every - 1);
    const int8_t *p = level(set(a), k) + max(0, -dy) * all + max(0, -dx), *q = level(set(b), k) + max(0, dy) * all + max(0, dx);
    const uint32_t sum = apart ? cut_difference_apart(p, q, every * all, w, h, cap) : cut_difference(p, q, every * all, w, h, cap);
    return sum * 256 / (h * (apart ? (w + 1) / 2 : w));
}

/* The value with n others before it if they were sorted. All below 16384. */
uint32_t nth(const uint16_t *v, int count, int n)
{
    static uint16_t often[256];
    int k = 0;
    for (int step = 0; ; step = 1) {
        for (int i = 0; i < 256; i++)
            often[i] = 0;
        for (const uint16_t *p = v, *end = v + count; p != end; p++)
            if (!step)
                often[*p >> 6]++;
            else if (*p >> 6 == k)
                often[*p & 63]++;
        int i = 0;
        while (n >= often[i])
            n -= often[i++];
        if (step)
            return k << 6 | i;
        k = i;
    }
}

/* Offset, 1/16, of the least of three costs, c[1]: two lines of equal slope, as fits absolute differences. */
int vertex(const int32_t c[3])
{
    const int d = max(c[0], c[2]) - c[1];
    return d > 0 ? floor_div(SUB * (c[0] - c[2]), 2 * d) : 0;
}

/* Which blocks of the picture 80 wide have detail; returns how many. They stand side by side in `which`, also if there are fewer across. */
static int full(int number, int least, uint8_t which[ROWS_80 / BLOCK][80 / BLOCK])
{
    const int8_t *p = set(number)->small->half;
    const int w = columns(W80);
    int count = 0;
    for (int j = 0; j < rows(W80) / BLOCK; j++, p += BLOCK * w)
        for (int i = 0; i < w / BLOCK; i++) {
            count += which[j][i] = sum_of_sizes(p + i * BLOCK, w, BLOCK, BLOCK) * 256 >= (uint32_t)least * BLOCK * BLOCK;
        }
    return count;
}

/* Is there detail in enough places, and does this shift keep a part of it in the picture? */
static int enough(int number, int x, int y)
{
    uint8_t which[ROWS_80 / BLOCK][80 / BLOCK];
    const int all = full(number, DETAIL, which), h = rows(W80) / BLOCK, w = columns(W80);
    int stay = 0;
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w / BLOCK; i++) {
            const int u = i * BLOCK + BLOCK / 2 + x, v = j * BLOCK + BLOCK / 2 + y;
            stay += which[j][i] && u >= 0 && u < w && v >= 0 && v < h * BLOCK;
        }
    return stay >= scene.places && 5 * stay >= all;
}

/* From where on 2 * r samples around k are taken, if n of them are shifted by d; -1: too few are in both pictures. */
static int first_near(int k, int d, int n, int r)
{
    const int low = max(0, -d) + 2, high = n - max(0, d) - 2;
    return high - low < 2 * r ? -1 : min(max(k - r, low), high - 2 * r);
}

struct found { int x, y, cost, inside; };
/* The best shift from a to b within two samples of (x, y) at 160 wide, around the place `at` up to three times that. */
static struct found fine(int a, int b, int x, int y, int cap, const int32_t *at)
{
    const int w = columns(W160);
    for (int more = 2; ; more--) {
        int32_t c[5][5];
        const int8_t *m = 0, *n = 0;
        if (at) {
            const int l = first_near((at[0] >> 6) - pyramid.left[W160], x, w, AROUND_X), t = first_near((at[1] >> 6) - pyramid.top[W160], y, rows(W160), AROUND_Y);
            if (l >= 0 && t >= 0) {
                m = set(a)->wide + t * w + l;
                n = set(b)->wide + (t + y) * w + l + x;
                const uint32_t sum = sum_of_sizes(m, w, 2 * AROUND_X, 2 * AROUND_Y);
                if ((uint64_t)(4 * sum) * (rows(W160) * w) < (uint64_t)(3 * set(a)->total[W160]) * (4 * AROUND_X * AROUND_Y))
                    m = 0;                      /* too little there */
            }
        }
        int i = 0, j = 0;
        for (int v = 0; v < 5; v++)
            for (int u = 0; u < 5; u++) {
                c[v][u] = m ? (int)(cut_difference(m, n + (v - 2) * w + u - 2, w, 2 * AROUND_X, 2 * AROUND_Y, cap) * 256 / (4 * AROUND_X * AROUND_Y))
                            : difference(a, b, W160, x + u - 2, y + v - 2, cap, 2, 1);
                if (c[v][u] < c[j][i])
                    i = u, j = v;
            }
        const int across = i > 0 && i < 4, down = j > 0 && j < 4;
        x += i - 2;
        y += j - 2;
        if (m && more && !(across && down))     /* rolled so far that it is another shift here */
            continue;
        const int32_t column[3] = { down ? c[j - 1][i] : 0, c[j][i], down ? c[j + 1][i] : 0 };
        return (struct found){ 64 * x + (across ? 4 * vertex(&c[j][i - 1]) : 0), 64 * y + (down ? 4 * vertex(column) : 0), c[j][i], across && down };
    }
}

static void new_key(int now)
{
    scene.key = now;
    scene.kx = scene.ky = 0;
}

static void keep_before(int number, int x, int y, int frames)
{
    scene.before.set = number;
    scene.before.x = x;
    scene.before.y = y;
    scene.before.frames = frames;
}

static void between(int last, int now, const int32_t *at, struct shift *out)
{
    uint8_t which[ROWS_80 / BLOCK][80 / BLOCK];
    scene.torn = 0;
    out->x = out->y = 0;
    out->sure = 1;
    if (!last) {
        scene.key = now;
        scene.sparse = full(now, DETAIL * 4 / 5, which) < PLACES;
        return;
    }
    int cap[LEVELS];
    for (int k = W160; k <= W40; k++)
        cap[k] = clamp(3 * (set(last)->total[k] / (rows(k) * columns(k)) + 1), 6, 60);
    /* all shifts at 40 wide. A far one is judged on a small overlap, where chance does better: it has to be clearly better */
    enum { ALL = (2 * REACH_X + 1) * (2 * REACH_Y + 1) };
    uint16_t *const c = scratch.shifts[0], *to = c;
    for (int y = -REACH_Y; y <= REACH_Y; y++)
        for (int x = -REACH_X; x <= REACH_X; x++)
            *to++ = difference(last, now, W40, x, y, cap[W40], 2, 0);
    const int typical = nth(c, ALL, ALL / 2);
    to = c;
    for (int y = -REACH_Y; y <= REACH_Y; y++)
        for (int x = -REACH_X; x <= REACH_X; x++)
            *to++ += typical * (away_from_zero(x) * 3 / 2 + away_from_zero(y) * 2) / 256;
    struct { int x, y, cost; } best[KEEP + 1], tried[9 * (KEEP + 1)];
    int count = 0, still = 0, n = 0;
    while (count < KEEP) {
        int k = 0;
        for (int i = 1; i < ALL; i++)
            if (c[i] < c[k])
                k = i;
        const int x = k % 47, y = k / 47;
        best[count].x = x - REACH_X;
        best[count++].y = y - REACH_Y;
        still |= x == REACH_X && y == REACH_Y;
        for (int j = max(0, y - 1); j <= min(2 * REACH_Y, y + 1); j++)
            for (int i = max(0, x - 1); i <= min(2 * REACH_X, x + 1); i++)
                scratch.shifts[j][i] = 0xffff;
    }
    if (!still)
        best[count].x = best[count].y = 0, count++;
    /* the best few finer at 80 */
    int low = 0;
    for (int i = 0; i < 9 * count; i++) {
        const int x = 2 * best[i / 9].x + i % 3 - 1, y = 2 * best[i / 9].y + i % 9 / 3 - 1;
        int k = 0;
        while (k < n && (tried[k].x != x || tried[k].y != y))
            k++;
        if (k < n)
            continue;
        tried[n].x = x;
        tried[n].y = y;
        tried[n].cost = difference(last, now, W80, x, y, cap[W80], 1, 0);
        const int nearer = away_from_zero(x) + away_from_zero(y) < away_from_zero(tried[low].x) + away_from_zero(tried[low].y);
        if (tried[n].cost < tried[low].cost || (tried[n].cost == tried[low].cost && nearer))
            low = n;
        n++;
    }
    const int x = tried[low].x, y = tried[low].y, cost = tried[low].cost;
    int rival = 1 << 30, beside = 0;
    for (int k = 0; k < n; k++)
        if (farther(tried[k].x - x, tried[k].y - y) > 2)
            rival = min(rival, tried[k].cost);
    if (rival == 1 << 30)
        rival = 2 * cost;
    scene.quality = 256 * min(rival, typical) / max(cost, 1);
    const int sure = scene.quality > SURE;
    static const int8_t aside[4][2] = { { 3, 0 }, { -3, 0 }, { 0, 3 }, { 0, -3 } };
    for (int k = 0; k < 4; k++)
        beside += difference(last, now, W80, x + aside[k][0], y + aside[k][1], cap[W80], 1, 0);
    if ((scene.places && !enough(last, x, y)) || (beside / 4 - cost < EVIDENCE && (!sure || farther(x, y) > 20))) {
        new_key(now);
        scene.torn = scene.rich;
        keep_before(scene.skipped < 2 ? last : 0, 0, 0, 1);
        scene.skipped++;
        out->sure = 0;
        return;
    }
    scene.skipped = 0;
    if (sure)
        scene.rich = full(now, DETAIL, which) >= 3 * PLACES || (scene.rich && scene.quality < 512);
    const struct found f = fine(last, now, 2 * x, 2 * y, cap[W160], at);
    out->x = f.x;
    out->y = f.y;
    out->sure = sure;
    scene.noise = min(f.cost / 256 + 1, 6);
    if (!sure && scene.rich) {
        scene.torn = 1;
        keep_before(last, 0, 0, 1);
    }
    /* the same against an older picture, so that small errors do not add up from frame to frame */
    const int kx = scene.kx + f.x, ky = scene.ky + f.y;
    if (sure && scene.key && away_from_zero(kx) < FAR && away_from_zero(ky) < FAR / 2) {
        const int32_t there[2] = { at ? at[0] - scene.kx : 0, at ? at[1] - scene.ky : 0 };
        const struct found g = fine(scene.key, now, (kx + 32) >> 6, (ky + 32) >> 6, cap[W160], at ? there : 0);
        if (g.inside && 2 * g.cost <= 3 * f.cost + 256 && farther(g.x - kx, g.y - ky) <= 6 * SUB) {
            out->x = g.x - scene.kx;
            out->y = g.y - scene.ky;
            scene.kx = g.x;
            scene.ky = g.y;
            return;
        }
    }
    new_key(now);
}

void begin_scene(void)
{
    scene = (struct scene){ .places = PLACES, .noise = 1 };
}

/* Where the content went since the last frame. at: where in the last frame it is asked for. bridge: if the movement to the last frame was unclear, measure from
   the frame before it, or if that is unclear too, from the last one. */
void move_scene(const int32_t at[2], int bridge, struct shift *out)
{
    int now = 1;
    while (now == scene.last || now == scene.key || now == scene.before.set)
        now++;
    struct smaller *small = smaller;
    while ((scene.last && small == set(scene.last)->small) || (scene.before.set && small == set(scene.before.set)->small))
        small++;
    set(now)->small = small;
    for (int k = W160; k <= W40; k++)
        detail_of(pyramid.at[k] + pyramid.top[k] * (640 >> k) + 2 * pyramid.left[k], 640 >> k, columns(k), rows(k), level(set(now), k));
    add_up(set(now), W40);
    const int old = bridge ? scene.before.set : 0, x = scene.before.x, y = scene.before.y, frames = scene.before.frames, last = scene.last;
    scene.before.set = 0;
    scene.last = now;
    if (old) {
        const int32_t there[2] = { at ? at[0] - x : 0, at ? at[1] - y : 0 };
        between(old, now, at ? there : 0, out);
        if (out->sure) {
            scene.skipped = scene.before.set = 0;
            out->x -= x;
            out->y -= y;
            return;
        }
    }
    between(last, now, at, out);
    if (old)                                    /* what was not seen of the movement then is still missing: try again with the next one */
        keep_before(frames < BRIDGED ? old : 0, x + (out->sure ? out->x : 0), y + (out->sure ? out->y : 0), frames + 1);
}

/* The brightness of the picture 40 wide, row by row without the black columns. */
void take_brightness(uint8_t to[ROWS_40 * 40])
{
    const uint8_t *p = pyramid.at[W40] + pyramid.top[W40] * 80 + 2 * pyramid.left[W40];
    for (int j = rows(W40); j; j--, p += 80 - 2 * columns(W40))
        for (int i = columns(W40) / 2; i; i--, p += 4)
            *to++ = p[0], *to++ = p[1];
}

/* How much brighter b is than a, both from take_brightness(), counted only where both show the same if the content moved by (dx, dy). */
int brighter(const uint8_t *a, const uint8_t *b, int dx, int dy)
{
    const int x = (dx + 8 * SUB) >> 8, y = (dy + 8 * SUB) >> 8, all = columns(W40), w = all - away_from_zero(x), h = rows(W40) - away_from_zero(y);
    if (min(w, h) < 4)
        return UNLIT;
    a += max(0, -y) * all + max(0, -x);
    b += max(0, y) * all + max(0, x);
    uint32_t dark = 0, light = 0;
    for (int j = 0; j < h; j++, a += all - w, b += all - w)
        for (const uint8_t *end = a + w; a != end; )
            dark += *a++, light += *b++;
    dark = max(dark, 1);
    return clamp((light * UNLIT + dark / 2) / dark, UNLIT / 16, 16 * UNLIT);
}
