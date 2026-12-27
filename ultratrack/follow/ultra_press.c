/* What a half press means: ultratrack/sim/rebuild/press.py. The focus points are 45 pixels apart, so the subject can lie up to 22 pixels beside the one that was pressed. */
#include "ultra.h"

enum { REACH = 11, AROUND = 12, LARGEST = 12, ROUGH = 100, BUSY = 32, MIDDLE = 10, LESS = 25, PRESSED = 4, UNLIKE = 6, GRAIN = 9, CENTRED = 16,
       SIDE = PRESS_SIDE };
static struct area box;                         /* the window that the sums are of; they have a row and a column of zeros first */
static int wide;                                /* columns of the sums */

static int cell(int v) { return v >> 5; }
static int middle(int k) { return k * CELL + SUB; }

/* The part of a window, or if that is 0 of the picture, within r samples of the sample (i, j). */
static struct area part(const struct area *of, int i, int j, int r)
{
    const struct area all = { pyramid.left[W320], pyramid.top[W320], pyramid.right[W320], pyramid.end[W320] };
    if (!of)
        of = &all;
    struct area a = { clamp(i - r, of->l, of->r), clamp(j - r, of->t, of->b), min(i + r + 1, of->r), min(j + r + 1, of->b) };
    a.r = max(a.r, a.l);
    a.b = max(a.b, a.t);
    return a;
}

/* Sum over the (2r + 1)^2 samples around (x, y) * times / their number, cut off at the window. */
static int mean(const uint32_t *sums, int x, int y, int r, int times)
{
    const int l = max(x - r, box.l) - box.l, q = min(x + r + 1, box.r) - box.l, t = max(y - r, box.t) - box.t, b = min(y + r + 1, box.b) - box.t;
    const uint32_t *above = sums + t * wide, *below = sums + b * wide;
    return (below[q] - above[q] - below[l] + above[l]) * times / ((q - l) * (b - t));
}

/* The same * 16 for n places in a row, from the window's column `from` on; to: every `step`-th. */
static void mean_row(const uint32_t *sums, int from, int n, int y, int r, uint16_t *to, int step)
{
    const int t = max(y - r, box.t) - box.t, rows = min(y + r + 1, box.b) - box.t - t;
    const uint32_t *above = sums + t * wide, *below = above + rows * wide;
    for (int x = from; x < from + n; x++, to += step) {
        const int l = max(x - r, 0), q = min(x + r + 1, wide - 1);
        *to = (below[q] - above[q] - below[l] + above[l]) * 16 / (uint32_t)((q - l) * rows);
    }
}

/* One more row of running sums in both directions, below `to` - wide. */
static void add_sums(uint32_t *to, const uint16_t *row)
{
    uint32_t sum = 0;
    *to = 0;
    for (int x = 1; x < wide; x++) {
        sum += *row++;
        to[x] = to[x - wide] + sum;
    }
}

static void clear_sums(uint32_t *to)
{
    for (int x = 0; x < wide; x++)
        to[x] = 0;
}

/* ---- something small with more fine detail than there is on every side of it */

/* How much more fine detail there is at every place within `reach` samples of (x, y) than beside it, of 16, for n half sizes: the most, and where. price: so many of 256
   less at the end of the reach. */
struct finest { int more, x, y; };
static void compare(int x, int y, int reach, const uint8_t *sizes, int n, int price, struct finest *out)
{
    static uint8_t samples[3][3][WINDOW_ROWS + 3 * 48];         /* of three rows, three planes */
    static uint16_t fine[SIDE + 8];
    uint32_t *const sums = scratch.press.sums;
    const int i = cell(x), j = cell(y);
    for (int k = 0; k < n; k++)
        out[k] = (struct finest){ 0, x, y };
    const struct area a = part(0, i, j, reach + 4 * sizes[n - 1] + 3);
    const int w = a.r - a.l, h = a.b - a.t;
    if (min(w, h) < 2 * sizes[n - 1])
        return;
    box = a;
    wide = w + 1;
    clear_sums(sums);
    for (int v = -1; v < h; v++) {
        if (v + 1 < h)
            cut_out(W320, a.l, a.t + v + 1, w, 1, samples[(v + 1) % 3][0] + BEFORE, sizeof samples[0], sizeof samples[0][0]);
        if (v < 0)
            continue;
        const uint8_t *row = samples[v % 3][0] + BEFORE;
        fine_row(v ? samples[(v + 2) % 3][0] + BEFORE : 0, row, v + 1 < h ? samples[(v + 1) % 3][0] + BEFORE : 0, sizeof samples[0][0], w, fine);
        add_sums(sums + (v + 1) * wide, fine);
    }
    for (int k = 0; k < n; k++) {
        const int r = sizes[k], d = 2 * r + 2;
        struct area near = part(&box, i, j, reach);
        const int none = near.l == near.r || near.t == near.b;
        if (none)                               /* all are too far away: then Python takes the first one */
            near = (struct area){ a.l, a.t, a.l + 1, a.t + 1 };
        const struct area all = { max(near.l - d, a.l), max(near.t - d, a.t), min(near.r + d, a.r), min(near.b + d, a.b) };
        uint16_t (*const means)[SIDE] = scratch.press.means;
        for (int v = all.t; v < all.b; v++)
            for (int u = all.l; u < all.r; u++)
                means[v - a.t][u - a.l] = mean(sums, u, v, r, 1) + GRAIN;
        int best = -1;
        for (int v = near.t; v < near.b; v++) {
            const uint16_t *row = means[v - a.t], *above = means[max(v - d, a.t) - a.t], *below = means[min(v + d, a.b - 1) - a.t];
            for (int u = near.l; u < near.r; u++) {
                const int c = u - a.l, l = max(u - d, a.l) - a.l, q = min(u + d, a.r - 1) - a.l;
                const int most = max(max(max(row[l], row[q]), max(above[l], above[c])), max(max(above[q], below[l]), max(below[c], below[q])));
                const int more = row[c] * 16 / most;
                if (more * 256 <= best)
                    continue;
                const int worth = more * (256 - (none ? 0 : farther(u - i, v - j)) * price / reach);
                if (worth > best) {
                    best = worth;
                    out[k] = (struct finest){ more, middle(u), middle(v) };
                }
            }
        }
    }
}

/* How much fine detail there is in the 5 x 5 samples around (x, y), near the press. */
static int detail(int x, int y) { return mean(scratch.press.sums, cell(x), cell(y), 2, 16) + 1; }

static void new_grain(struct grain *g, int x, int y)
{
    static const uint8_t small[5] = { 3, 4, 5, 6, 8 }, larger[1] = { MIDDLE };
    struct finest f[5];
    *g = (struct grain){ .usual = BUSY - 1 };
    compare(x, y, REACH, small, 5, 0, f);
    for (int k = 0; k < 5; k++)
        if (f[k].more > g->usual)
            *g = (struct grain){ small[k], f[k].more, f[k].x, f[k].y, 0, 0 };
    if (g->r)
        return;
    compare(x, y, REACH, larger, 1, 0, f);
    if (f->more >= LESS)
        *g = (struct grain){ MIDDLE, f->more, f->x, f->y, 0, 0 };
}

/* The place within `reach` samples of (x, y) that has it, the nearer the better. least: of 8 of the usual. */
int find_grain(const struct grain *g, int x, int y, int reach, int least, int32_t to[2])
{
    const uint8_t size = g->r;
    struct finest f;
    compare(x - g->dx, y - g->dy, reach, &size, 1, 96, &f);
    to[0] = f.x + g->dx;
    to[1] = f.y + g->dy;
    return 8 * f.more >= least * g->usual;
}

/* ---- by its tone */

/* Running sums of the three planes of the window within n samples of the press. */
static void sum_planes(int i, int j, int n)
{
    static uint8_t samples[3][WINDOW];
    static uint16_t row[WINDOW];
    box = part(0, i, j, n);
    wide = box.r - box.l + 1;
    for (int c = 0; c < 3; c++)
        clear_sums(scratch.press.planes[c]);
    for (int y = box.t; y < box.b; y++) {
        cut_out(W320, box.l, y, wide - 1, 1, samples[0] + BEFORE, 0, WINDOW);
        for (int c = 0; c < 3; c++) {
            for (int x = 0; x < wide - 1; x++)
                row[x] = samples[c][BEFORE + x];
            add_sums(scratch.press.planes[c] + (y - box.t + 1) * wide, row);
        }
    }
}

/* The places near the press that differ most from their surroundings, the best first. */
static int stands_out(int x, int y, int32_t to[2][2])
{
    const int i = cell(x), j = cell(y);
    uint16_t *const d = scratch.press.means[0];
    uint32_t all = 0;
    int n = 0;
    sum_planes(i, j, REACH + AROUND + 2);
    const int w = wide - 1, count = w * (box.b - box.t);
    if (!count)
        return 0;
    for (int k = 0; k < count; k++)
        d[k] = 0;
    for (int v = box.t; v < box.b; v++)
        for (int c = 0; c < 3; c++) {           /* three samples wide, against the noise */
            uint16_t near[WINDOW], far[WINDOW], *to = d + (v - box.t) * w;
            mean_row(scratch.press.planes[c], 0, w, v, 1, near, 1);
            mean_row(scratch.press.planes[c], 0, w, v, AROUND, far, 1);
            for (int u = 0; u < w; u++, to++) {
                const int more = away_from_zero(near[u] - far[u]);
                *to += more;
                all += more;
            }
        }
    const int usual = all / count;
    for (; n < 2; n++) {
        int best = -1, at = 0;
        const struct area near = part(&box, i, j, REACH);
        for (int v = near.t; v < near.b; v++)
            for (int u = near.l; u < near.r; u++) {
                const int k = (v - box.t) * w + u - box.l;
                if (d[k] > best && d[k] != 0xffff)
                    best = d[k], at = k;
            }
        if (best < max(16 * 10 / 2, 5 * usual / 2))             /* too uneven all around for a spot */
            break;
        to[n][0] = middle(box.l + at % w);
        to[n][1] = middle(box.t + at / w);
        const struct area taken = part(&box, box.l + at % w, box.t + at / w, 4);
        for (int v = taken.t; v < taken.b; v++)
            for (int u = taken.l; u < taken.r; u++)
                d[(v - box.t) * w + u - box.l] = 0xffff;
    }
    return n;
}

/* The place near the press whose tone is most unlike that on each of its eight sides, against what is usual there: a flower, a sign, a bird on the grass. */
static void unlike(int x, int y, int32_t to[2])
{
    static const uint8_t toned[2] = { 2, 6 };
    static uint16_t near[35 * 35];
    const int i = cell(x), j = cell(y);
    int best = -1, best_usual = 0, best_least = 0, p = 0, q = 0;
    to[0] = x;
    to[1] = y;
    sum_planes(i, j, REACH + 3 * 6 + 3);
    if (min(box.r - box.l, box.b - box.t) < 4 * 6)
        return;
    for (int k = 0; k < 2; k++) {
        const int r = toned[k], d = 2 * r + 1;
        const struct area a = part(&box, i, j, REACH + 6), all = part(&box, i, j, REACH + 6 + d);
        uint16_t (*const means)[3] = scratch.press.tones;
        for (int v = all.t; v < all.b; v++)
            for (int c = 0; c < 3; c++)
                mean_row(scratch.press.planes[c], all.l - box.l, all.r - all.l, v, r, &means[(v - box.t) * wide + all.l - box.l][c], 3);
        int n = 0, worth = -1, least_there = 0, u_there = 0, v_there = 0, here = -1, least_here = 0, u_here = 0, v_here = 0;
        for (int v = a.t; v < a.b; v++)
            for (int u = a.l; u < a.r; u++) {
                const uint16_t *m = means[(v - box.t) * wide + u - box.l];
                int least = 1 << 30;
                for (int s = 0; s < 9; s++) {
                    if (s == 4)
                        continue;
                    const uint16_t *o = means[(clamp(v + (s / 3 - 1) * d, box.t, box.b - 1) - box.t) * wide + clamp(u + (s % 3 - 1) * d, box.l, box.r - 1) - box.l];
                    least = min(least, away_from_zero(m[0] - o[0]) + away_from_zero(m[1] - o[1]) + away_from_zero(m[2] - o[2]));
                }
                near[n++] = least;
                const int away = farther(u - i, v - j), w = least * (5 * REACH - 2 * away) / (5 * REACH);
                if (away <= REACH && w > worth)
                    worth = w, least_there = least, u_there = u, v_there = v;
                if (away <= PRESSED && w > here)
                    here = w, least_here = least, u_here = u, v_here = v;
            }
        const int usual = nth(near, n, n * 3 / 4) + 32;         /* two levels: noise */
        if (8 * here >= 5 * worth)              /* pressed on something of that kind: that one is meant */
            worth = here, least_there = least_here, u_there = u_here, v_there = v_here;
        if (!k || worth * best_usual > best * usual)
            best = worth, best_usual = usual, best_least = least_there, p = u_there, q = v_there;
    }
    if (best_least >= UNLIKE * best_usual) {
        to[0] = middle(p);
        to[1] = middle(q);
    }
}

/* ---- */

static void centred(struct blob *b, int32_t at[2])
{
    if (b->r && b->r <= CENTRED) {
        at[0] += b->dx;
        at[1] += b->dy;
        b->dx = b->dy = 0;
    }
}

/* The spot at the press or nearest to it, b->r = 0: none, or else what has more detail, g->r = 0: neither; and the place that is meant, instead of the pressed one. */
void press_spot(struct blob *b, struct grain *g, int32_t at[2])
{
    const int x = at[0], y = at[1];
    int32_t places[2][2];
    struct blob best = { 0 };
    int nearest = 0;
    g->r = 0;
    new_blob(b, x, y, LARGEST_SPOT);
    if ((b->r && farther(b->dx, b->dy) <= (b->r / 2 + 1) * CELL && b->rough <= ROUGH) || b->r > CENTRED) {
        centred(b, at);
        return;
    }
    const int n = stands_out(x, y, places);
    for (int k = 0; k < n; k++) {
        struct blob one;
        new_blob(&one, places[k][0], places[k][1], LARGEST);
        if (!one.r || one.rough > ROUGH)
            continue;
        const int u = places[k][0] + one.dx, v = places[k][1] + one.dy, away = farther(u - x, v - y) - one.r * CELL / 2;
        if (away <= (REACH + 1) * CELL && (!best.r || away < nearest)) {
            one.dx = one.dy = 0;
            best = one;
            nearest = away;
            at[0] = u;
            at[1] = v;
        }
    }
    if (best.r) {
        *b = best;
        return;
    }
    if (b->r && b->rough <= ROUGH) {
        centred(b, at);
        return;
    }
    new_grain(g, x, y);
    if (!g->r) {
        unlike(x, y, at);
        return;
    }
    b->r = 0;
    const int away = farther(x - g->x, y - g->y), same = 5 * detail(x, y) >= 4 * detail(g->x, g->y);
    if (away <= max(g->r * CELL * 3 / 4, same * PRESSED * CELL))        /* pressed on it: that place on it is meant */
        g->dx = x - g->x, g->dy = y - g->y;
    at[0] = g->x + g->dx;
    at[1] = g->y + g->dy;
    if (g->r == MIDDLE) {
        if (2 * detail(x, y) >= 3 * detail(at[0], at[1]))       /* the press is not on the ground beside it, but on something of its own */
            at[0] = x, at[1] = y;
        g->r = 0;
    }
}
