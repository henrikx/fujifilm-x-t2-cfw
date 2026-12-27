/* How the subject looks and where it is seen: Look and the costs of Tracker in sim/rebuild/anchor.py. */
#include "ultra.h"

enum { STAYED = 40,                             /* cost of claiming that a patch was left behind */
       SLIPPED_GAIN = 30, AWAY = 100, SAME = 14, SAME_AROUND = 15, LEFT = 50,           /* Tuning in Python */
       NOWHERE = 0xffff };
static const uint8_t samples_of[SCALES] = { 12, 20, 9 }, first_of_area[SCALES] = { 0, 9, 0 }, inner_weight[9] = { 1, 2, 1, 2, 4, 2, 1, 2, 1 };
static const uint8_t patches_of[SCALES] = { 9, 25, 1 };
static const uint16_t starts[SCALES] = { 0, 3 * 14 * 14, 3 * (14 * 14 + 22 * 22) }, packed_at[SCALES] = { 0, 144 + 96, 144 + 96 + 400 + 240 };
int32_t picture_light;
struct expected_place expected;

static int outer_weight(int k) { return k == 12 ? 4 : k / 5 % 4 && k % 5 % 4 ? 2 : 1; }

/* w x h samples from (left, top) on, those outside the picture as the nearest inside; `plane` bytes from Y to Cb and from Cb to Cr. Writes a little more, see BEFORE. */
void cut_out(int level, int left, int top, int w, int h, uint8_t *to, int stride, int plane)
{
    const int from = pyramid.left[level], end = pyramid.right[level], l = clamp(left, from, end - 1), r = clamp(left + w, l + 1, end), odd = l & 1;
    for (int y = top; y < top + h; y++, to += stride) {
        const uint8_t *row = pyramid.at[level] + clamp(y, pyramid.top[level], pyramid.end[level] - 1) * (640 >> level);
        uint8_t *p = to + max(l - left, 0);
        if (left + w <= from || left >= end)       /* all of it is beside the picture */
            p = to;
        unpack_row(row + (l - odd) * 2, r - l + odd, p - odd, plane);
        for (int c = 0; c < 3; c++, p += plane) {
            uint8_t *q = to + c * plane;
            const int first = p[0], last = p[r - l - 1];
            for (int i = 0; i < p - q; i++)
                q[i] = first;
            for (uint8_t *s = p + (r - l); s < q + w; s++)
                *s = last;
        }
    }
}

static void corner_of(int area, int x, int y, int32_t to[2])
{
    const int bits = 5 + area, back = ((samples_of[area] - 1) << bits) / 2;
    to[0] = (x - back) >> bits;
    to[1] = (y - back) >> bits;
}

void take_look(struct appearance *l, int x, int y, int light)
{
    uint8_t *to = l->samples;
    l->x = x;
    l->y = y;
    l->light = light;
    l->known[0] = l->known[1] = 0;
    for (int area = 0; area < SCALES; area++) {
        l->made[area] = 0;
        const int n = samples_of[area], wide = n + 2, half = (n + 1) / 2;
        int32_t at[2];
        corner_of(area, x, y, at);
        cut_out(area, at[0] - 1, at[1] - 1, wide, wide, scratch.look.window[0][0] + BEFORE, WINDOW, sizeof scratch.look.window[0]);
        for (int c = 0; c < 3; c++) {
            const uint8_t *a = scratch.look.window[c][0] + BEFORE;
            for (int i = 0; i < wide * wide; i++)
                *to++ = a[i / wide * WINDOW + i % wide];
            /* the contrast; of the colours every second sample in every second row */
            const int step = c ? 2 : 1, m = c ? half : n;
            int sum = 0, off = 0;
            a += WINDOW + 1;
            for (int i = 0; i < m * m; i++)
                sum += a[(i / m * WINDOW + i % m) * step];
            sum /= m * m;
            for (int i = 0; i < m * m; i++)
                off += away_from_zero(a[(i / m * WINDOW + i % m) * step] - sum);
            if (c < 2)
                l->scale[area][c] = off;
            else
                l->scale[area][1] += off;
        }
        l->scale[area][0] /= n * n;
        l->scale[area][1] /= half * half;
    }
}

/* The scene has moved. */
void carry_look(struct appearance *l, int dx, int dy)
{
    l->x += dx;
    l->y += dy;
    l->known[0] = l->known[1] = 0;
}

/* w x h samples in rows of `wide`, brought to the light k, to *to on */
struct light_of { int32_t k, grey, last, low, high, sum; };     /* last: the last column there is, repeated behind it; low, high, sum: of all so far */
static uint8_t *put(uint8_t *to, const uint8_t *from, int wide, int step, int w, int h, struct light_of *o)
{
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            const int p = from[(y * wide + min(x, o->last)) * step], v = o->k == UNLIT ? p : ((p - o->grey) * o->k >> 12) + o->grey;
            o->low = min(o->low, v);
            o->high = max(o->high, v);
            o->sum += v;
            *to++ = v;
        }
    return to;
}

/* The samples of an area side by side as compare_places() takes them: patch rows from above; in one, first pieces of 8 samples with all their rows from the left on, then a piece
   of 4 with two rows in 8 bytes. The colours the same, with both colours of a piece before the next one; there 6 in a row count as 8, and 2 as 4. FAR_OFF: row by row. */
static void pack(struct appearance *l, int area, int k)
{
    const int n = samples_of[area], wide = n + 2, all = wide * wide;
    const uint8_t *a = l->samples + starts[area] + wide + 1;
    uint8_t *to = l->packed + packed_at[area];
    struct light_of o = { k, 0, 8, 1000, -1000, 0 }, c = { k, 128, 5, 1000, -1000, 0 };
    if (area == FAR_OFF)
        put(to, a, wide, 1, n, n, &o);
    else
        for (int y = 0; y < n; y += 4) {
            int x = 0;
            for (; x < n - 4; x += 8)
                to = put(to, a + y * wide + x, wide, 1, 8, 4, &o);
            to = put(to, a + y * wide + x, wide, 1, 4, 4, &o);
        }
    if (area == FAR_OFF)
        for (int plane = 1; plane < 3; plane++)
            put(l->packed + packed_at[area] + 88 + 25 * (plane - 1), a + plane * all, wide, 2, 5, 5, &c);
    else
        for (int y = 0; y < n; y += 4)
            for (int x = 0; x < n; x += 16)     /* 8 of the colours */
                for (int plane = 1; plane < 3; plane++) {
                    c.last = min(n - x, 16) / 2 - 1;
                    to = put(to, a + plane * all + y * wide + x, wide, 2, x ? 4 : 8, 2, &c);
                }
    l->made[area] = k;
    l->sum[area] = o.sum;
    l->least[area] = o.low;
    l->greatest[area] = o.high;
    if (o.low < 0 || o.high > 255 || c.low < 0 || c.high > 255)
        l->least[area] = 255, l->greatest[area] = 0;
}

/* The samples of a look in the light of now, into s; returns the sum of their brightness. loose: between what they may lie if the picture moves by up to
   half a sample: halfway to each of their neighbours. */
static int in_this_light(struct appearance *l, int area, int loose, struct samples *s)
{
    const int n = samples_of[area], wide = n + 2, k = UNLIT * picture_light / l->light, as_before = away_from_zero(k - UNLIT) < UNLIT / 16;
    int sum = 0, contrast = l->scale[area][0];
    s->n = n;
    s->patches = patches_of[area];
    s->loose = loose;
    s->packed = 0;
    if (NEON && !loose) {
        const int light = as_before ? UNLIT : k;
        if (l->made[area] != light)
            pack(l, area, light);
        s->least = l->least[area];
        s->greatest = l->greatest[area];
        if (s->least <= s->greatest) {
            s->packed = l->packed + packed_at[area];
            sum = l->sum[area];
        }
    }
    for (int c = 0; c < 3 && !s->packed; c++) {
        const uint8_t *a = l->samples + starts[area] + c * wide * wide + wide + 1;
        const int step = c ? 2 : 1, grey = c ? 128 : 0;
        int16_t *low = c ? s->colour[0][c - 1] : s->luma[0], *high = c ? s->colour[1][c - 1] : s->luma[1];
        for (int y = 0; y < n; y += step)
            for (int x = 0; x < n; x += step) {
                const uint8_t *p = a + y * wide + x;
                int v[3] = { *p, *p, *p };
                if (loose) {
                    v[1] = (*p + min(*p, min(min(p[-1], p[1]), min(p[-wide], p[wide])))) >> 1;
                    v[2] = (*p + max(*p, max(max(p[-1], p[1]), max(p[-wide], p[wide]))) + 1) >> 1;
                }
                for (int i = 0; i < 3 && !as_before; i++)
                    v[i] = ((v[i] - grey) * k >> 12) + grey;
                if (!c)
                    sum += v[0];
                *low++ = clamp(v[1], -1000, 1000);          /* no sample comes near that */
                *high++ = clamp(v[2], -1000, 1000);
            }
    }
    if (!as_before)
        contrast = contrast * k >> 12;
    s->cap = clamp(3 * contrast, 24, 90);
    s->noise = 256 * scene.noise;
    s->per_contrast = 0xffffffffu / (contrast + 3 + scene.noise) + 1;
    return sum;
}

static uint16_t *costs_of(int area) { return area == OUTER ? scratch.look.outer : scratch.look.inner; }

/* Difference of the look from every place within (rx, ry) samples of (x, y), per patch, into scratch: 2 * rx + 1 places a row. A change of the brightness of the whole area by
   up to 16 levels (inner: 8) is free. corner: the first place's left top sample. Centre outside the picture: 512. */
void surface(struct appearance *l, int area, int x, int y, int rx, int ry, int loose, int32_t corner[2])
{
    static struct samples s;
    static uint16_t column[WINDOW];
    enum { PLANE = sizeof scratch.look.window[0] };
    const int n = samples_of[area], total = in_this_light(l, area, loose, &s), most = area == INNER ? 8 : 16, w = 2 * rx + 1, patches = patches_of[area];
    const int limit = 17 * n * n, per = (1 << 26) / (n * n);    /* sum / (n * n), rounded down: exact up to there */
    uint8_t *window = scratch.look.window[0][0] + BEFORE;
    corner_of(area, x, y, corner);
    corner[0] -= rx;
    corner[1] -= ry;
    cut_out(area, corner[0], corner[1], w + n - 1, 2 * ry + n, window, WINDOW, PLANE);
    for (int i = 0; i < w + n; i++)
        column[i] = 0;
    for (int j = 0; j < 2 * ry + n; j++) {
        if (j < n)
            next_columns(column, window + j * WINDOW, 0, w + n);
        if (s.packed)
            for (int c = 1; c < 3; c++)
                every_second(window + c * PLANE + j * WINDOW, w + n);
    }
    uint16_t *to = costs_of(area);
    const int from = clamp(pyramid.left[area] - corner[0] - n / 2, 0, w), end = clamp(pyramid.right[area] - corner[0] - n / 2, from, w);        /* with their middle in the picture */
    for (int j = 0; j <= 2 * ry; j++, window += WINDOW, to += w * patches) {
        const int beyond = corner[1] + j + n / 2 < pyramid.top[area] || corner[1] + j + n / 2 >= pyramid.end[area], first = beyond ? w : from, last = beyond ? w : end;
        int8_t off[33 + 32];
        int sum = -total;
        for (int i = 0; i < n; i++)
            sum += column[i];
        for (int i = 0; i < w; i++) {
            const int part = clamp(sum, -limit, limit);
            off[i] = clamp((part * per + per / 2) >> 26, -most, most);
            sum += column[i + n] - column[i];
        }
        if (first < last)
            compare_places(&s, window, WINDOW, PLANE, corner[0] & 1, first, last, off, to);
        for (uint16_t *p = to; p < to + first * patches; p++)
            *p = 512;
        for (uint16_t *p = to + last * patches; p < to + w * patches; p++)
            *p = 512;
        next_columns(column, window + n * WINDOW, window, w + n);
    }
}

/* Cost of the patches of the look where the scene carried them. */
static const uint16_t *stayed(struct appearance *l, int loose)
{
    uint16_t *to = l->stayed[loose];
    if (!l->known[loose]) {
        for (int area = INNER; area <= OUTER; area++) {
            int32_t corner[2];
            surface(l, area, l->x, l->y, 0, 0, loose, corner);
            for (int k = 0; k < (area == INNER ? 9 : 25); k++)
                to[first_of_area[area] + k] = costs_of(area)[k] + STAYED;
        }
        l->known[loose] = 1;
    }
    return to;
}

/* The weighted mean of the patches at every place that surface() has compared, each at most `most`. */
static void weigh(int area, int reach, const uint16_t *most, const uint16_t *weights)
{
    weigh_places(costs_of(area), (2 * reach + 1) * (2 * reach + 1), patches_of[area], most, weights, area == INNER ? scratch.look.inner_sum : scratch.look.outer_sum);
}

/* The outer area's place, of 2 * r + 1, that belongs to the inner area's: the centre of an inner cell in outer cells. */
static int outer_place(int inner, int first, int r) { return clamp((inner + 6) / 2 - 10 - first, 0, 2 * r); }

/* Inner and outer area together at every place within `reach` samples (even) of (x, y). Each patch counts as moved with the subject or as left behind, whichever fits
   better; the middle one always is the subject, and has to fit by itself: the others may all be sky, which fits anywhere. */
void joint(struct appearance *l, int x, int y, int reach, int loose, uint16_t *to, int32_t corner[2])
{
    const int r = reach / 2 + 1, n = 2 * reach + 1;
    const uint16_t *left = stayed(l, loose);
    uint16_t weights[MOST_PATCHES], most[MOST_PATCHES];
    int32_t outer[2];
    for (int area = INNER; area <= OUTER; area++) {
        surface(l, area, x, y, area == INNER ? reach : r, area == INNER ? reach : r, loose, area == INNER ? corner : outer);
        for (int k = 0; k < MOST_PATCHES; k++) {
            const int there = k < patches_of[area];
            weights[k] = !there ? 0 : area == INNER ? inner_weight[k] : outer_weight(k);
            most[k] = !there ? 0 : k == patches_of[area] / 2 ? 512 : left[first_of_area[area] + k];
        }
        weigh(area, area == INNER ? reach : r, most, weights);
    }
    uint8_t across[33];
    for (int i = 0; i < n; i++)
        across[i] = outer_place(corner[0] + i + 64, outer[0] + 32, r);          /* 64: positive, so that / rounds down */
    for (int j = 0; j < n; j++) {
        const int v = outer_place(corner[1] + j + 64, outer[1] + 32, r);
        const uint16_t *in = scratch.look.inner + j * n * 9 + 4, *const out = scratch.look.outer + v * (2 * r + 1) * 25 + 12;
        const uint16_t *a = scratch.look.inner_sum + j * n, *b = scratch.look.outer_sum + v * (2 * r + 1);
        for (int i = 0; i < n; i++, in += 9) {
            const int u = across[i], all = (a[i] + b[u]) >> 1, middle = (*in + out[u * 25]) >> 2;
            *to++ = max(all, middle);
        }
    }
}

/* Cost of being away from the expected places, the scene's and that of the subject's own movement. */
static int far_cost(int x, int y)
{
    x -= expected.x;
    y -= expected.y;
    const int d = min(farther(x, y), farther(x - expected.vx, y - expected.vy)), n = d >> 7;
    return min(d, 8 * SUB) * 4 / SUB + (n ? min(32 - __builtin_clz(n), 6) : 0) * expected.prior;
}

static int along(const uint16_t *a, const uint16_t *b, int step)                /* vertex() of three looks */
{
    const int32_t c[3] = { (a[-step] + b[-step]) >> 1, (a[0] + b[0]) >> 1, (a[step] + b[step]) >> 1 };
    return vertex(c);
}

/* Best place near (x, y). */
void look_around(struct appearance *first, struct appearance *recent, int x, int y, int reach, struct place_seen *out)
{
    const int n = 2 * reach + 1;
    const uint16_t *a = scratch.look.first, *b = a;
    int32_t corner[2];
    joint(first, x, y, reach, 0, scratch.look.first, corner);
    if (recent != first)
        joint(recent, x, y, reach, 0, scratch.look.recent, corner), b = scratch.look.recent;
    const int left = (corner[0] + 6) * 2 * SUB, top = (corner[1] + 6) * 2 * SUB;
    int best = 1 << 30, i = 0, j = 0, ci = 0, cj = 0;
    for (int k = 0; k < n * n; k++) {
        const int total = ((a[k] + b[k]) >> 1) + far_cost(left + k % n * 2 * SUB, top + k / n * 2 * SUB);
        if (total < best)
            best = total, i = k % n, j = k / n;
    }
    /* where the scene puts it, if nothing says otherwise: on a plain subject every place fits, and noise would decide */
    for (int k = 1; k < n; k++) {
        if (away_from_zero(left + k * 2 * SUB - expected.x) < away_from_zero(left + ci * 2 * SUB - expected.x))
            ci = k;
        if (away_from_zero(top + k * 2 * SUB - expected.y) < away_from_zero(top + cj * 2 * SUB - expected.y))
            cj = k;
    }
    int k = j * n + i;
    const int c = cj * n + ci, u = left + i * 2 * SUB, v = top + j * 2 * SUB, cx = left + ci * 2 * SUB, cy = top + cj * 2 * SUB;
    if (farther(cx - expected.x, cy - expected.y) <= SUB && ((a[c] + b[c]) >> 1) - ((a[k] + b[k]) >> 1) <= SAME) {
        expected.doubt = farther(u - expected.x, v - expected.y) > 2 * SUB;
        best = ((a[c] + b[c]) >> 1) + far_cost(cx, cy);
        k = c;
        out->x = expected.x;
        out->y = expected.y;
    } else {
        out->x = u + (i && i < n - 1 ? 2 * along(a + k, b + k, 1) : 0);
        out->y = v + (j && j < n - 1 ? 2 * along(a + k, b + k, n) : 0);
    }
    out->total = best;
    out->first = a[k];
    out->recent = b[k];
}

/* Up to three candidates from the picture 80 wide, best first. side: 0 around the expected place, 1, 2 the left or right half of the picture. adrift: anywhere. */
int far_places(struct appearance *first, struct appearance *recent, int rx, int ry, int side, int adrift, int32_t out[3][2])
{
    uint16_t (*const c)[72] = scratch.look.far;
    int32_t corner[2];
    if (adrift)
        rx = 32, ry = 20;
    if (side)
        rx = 20;
    const int w = 2 * rx + 1, h = 2 * ry + 1;
    for (int again = 0; again < (recent == first ? 1 : 2); again++) {
        surface(again ? recent : first, FAR_OFF, side ? (pyramid.left[W320] ? (side == 1 ? 240 : 400) : side == 1 ? 160 : 480) * SUB : expected.x, side ? 240 * SUB : expected.y, rx, ry, 0, corner);
        for (int j = 0; j < h; j++)
            for (int i = 0; i < w; i++)
                c[j][i] = scratch.look.inner[j * w + i] + (again ? c[j][i] : adrift ? 0 : far_cost((2 * (corner[0] + i) + 9) * 4 * SUB, (2 * (corner[1] + j) + 9) * 4 * SUB));
    }
    int n = 0;
    for (; n < 3; n++) {
        int u = 0, v = 0;
        for (int j = 0; j < h; j++)
            for (int i = 0; i < w; i++)
                if (c[j][i] < c[v][u])
                    u = i, v = j;
        if (c[v][u] == NOWHERE)
            break;
        out[n][0] = (2 * (corner[0] + u) + 9) * 4 * SUB;
        out[n][1] = (2 * (corner[1] + v) + 9) * 4 * SUB;
        for (int j = max(v - 2, 0); j <= min(v + 2, h - 1); j++)
            for (int i = max(u - 2, 0); i <= min(u + 2, w - 1); i++)
                c[j][i] = NOWHERE;
    }
    return n;
}

/* Is patch k of n x n on this side of the middle, or in it: 0 left, 1 right, 2 above, 3 below. */
static int on_side(int k, int n, int side, int middle)
{
    const int at = side < 2 ? k % n : k / n;
    return (side & 1 ? at : n - 1 - at) >= n / 2 + !middle;
}

/* Best place near (x, y) if of the subject, which goes its way (u, v) behind something, only one side shows: the one that comes out first, or (both) also the one that
   goes in last. strips: also if less than half of it does. */
void partly(struct appearance *l, int x, int y, int reach, int strips, int u, int v, int both, struct side_seen *out)
{
    const int r = reach / 2 + 1, n = 2 * reach + 1;
    const int front = away_from_zero(u) >= away_from_zero(v) ? u > 0 : 2 + (v > 0);
    int32_t corner[2], outer[2];
    uint16_t weights[MOST_PATCHES], most[MOST_PATCHES];
    surface(l, INNER, x, y, reach, reach, 0, corner);
    surface(l, OUTER, x, y, r, r, 0, outer);
    for (int k = 0; k < MOST_PATCHES; k++)
        most[k] = 512, weights[k] = 0;
    out->rest = -1;
    for (int part = 0; part < (both ? 4 : 2); part++) {
        const int side = front ^ part >> 1, half = part & 1;
        if (!strips && !half)
            continue;
        for (int k = 0; k < 9; k++)
            weights[k] = inner_weight[k] * on_side(k, 3, side, half);
        weigh(INNER, reach, most, weights);
        for (int k = 0; k < 25; k++) {
            const int row = side < 2 ? k / 5 : k % 5;           /* the strip is no longer than the subject */
            weights[k] = outer_weight(k) * on_side(k, 5, side, half) * (half || (row > 0 && row < 4));
        }
        weigh(OUTER, r, most, weights);
        for (int k = 9; k < 12; k++)            /* for the next one of the inner area */
            weights[k] = 0;
        uint16_t *c = scratch.look.first;
        int best = 0, rest = 512;
        for (int k = 0; k < n * n; k++) {
            const int i = outer_place(corner[0] + k % n + 64, outer[0] + 32, r), j = outer_place(corner[1] + k / n + 64, outer[1] + 32, r);
            c[k] = (scratch.look.inner_sum[k] + scratch.look.outer_sum[j * (2 * r + 1) + i]) >> 1;
            if (c[k] < c[best])
                best = k;
        }
        for (int k = 0; k < n * n; k++)
            if (c[k] < rest && farther(k % n - best % n, k / n - best / n) > 4)
                rest = c[k];
        if (out->rest < 0 || c[best] * out->rest < out->cost * rest)            /* which stands out more */
            *out = (struct side_seen){ c[best], rest, (corner[0] + best % n + 6) * 2 * SUB, (corner[1] + best / n + 6) * 2 * SUB };
    }
}

/* A plain subject that walks can get away from the box little by little. Does the first look fit much better beside the place (x, y), where it costs `cost`?
   seen: that is no cover before the subject, so less will do. */
int slipped(struct appearance *first, int cost, int x, int y, int seen, struct place_seen *out)
{
    const uint16_t *a = scratch.look.first;
    int32_t corner[2];
    int k = 0;
    joint(first, x, y, 16, 0, scratch.look.first, corner);
    for (int i = 1; i < 33 * 33; i++)
        if (a[i] < a[k])
            k = i;
    if (a[k] + (seen && a[k] <= AWAY ? max(SLIPPED_GAIN, a[k] / 3) : a[k] + 10) > cost)
        return 0;
    *out = (struct place_seen){ a[k], a[k], a[k], (corner[0] + k % 33 + 6) * 2 * SUB, (corner[1] + k / 33 + 6) * 2 * SUB };
    return 1;
}

/* Something small in the middle of the first look has moved away from where the scene carried it, and the box, at (x, y), did not go with it: the middle differs, all
   around it is the same but for the noise. */
int left_behind(struct appearance *origin, int x, int y)
{
    int32_t corner[2];
    int least = 1 << 30, middle = 0;
    if (farther(x - origin->x, y - origin->y) > 12 * SUB || origin->scale[INNER][0] < 7)
        return 0;
    surface(origin, INNER, origin->x, origin->y, 1, 1, 0, corner);
    for (int i = 0; i < 9; i++) {
        int sum = 0;
        for (int k = 0; k < 9; k++)
            sum += scratch.look.inner[i * 9 + k];
        if (sum < least)
            least = sum, middle = scratch.look.inner[i * 9 + 4];
    }
    const int around = (least - middle) / 8;
    return around <= SAME_AROUND && middle >= max(LEFT, 3 * around);
}

/* How unlike the look it is around (x, y), by the inner area alone. */
int unlike_look(struct appearance *l, int x, int y)
{
    int32_t corner[2];
    int least = 1 << 30;
    surface(l, INNER, x, y, 1, 1, 0, corner);
    for (int i = 0; i < 9; i++) {
        int sum = 0;
        for (int k = 0; k < 9; k++)
            sum += scratch.look.inner[i * 9 + k] * inner_weight[k];
        least = min(least, sum);
    }
    return least / 16;
}
