/* The subject as a spot that stands out from its surroundings: Blob, Tones and Mate in ultratrack/sim/rebuild/blob.py. */
#include "ultra.h"

enum { FAINT = 10, EVENLY = 24, RING = 96, LARGE = 12, ALIKE = 205, UNEVEN = 128, MANY = 6, LEAST = 90, MOST = 512, SPREAD = 4, FADED = 32, SURE = 3, MATE_FOR = 1000,
       AWAY_FOR = 400, BEYOND = 24, SEEN = 5, MATCHED = 64, SIZES = 8,
       NONE = -1000 };
static const uint8_t sizes[SIZES] = { 3, 4, 6, 8, 12, 16, 24, 32 };
struct tones tones;
static struct around around;
static struct area box;                         /* the window that scratch.spot.weight holds */
static struct area filled;                      /* the part of it that is written, the rest is 0: new_blob() leaves out what no one reads */
static struct area counted;                     /* and the part of it whose surroundings count, the rest is no different */
static struct area ready;                       /* the part of `filled` that is done: find_spot() begins with where the subject can be, have() does the rest if it is needed */
static struct area gone[FLOCK ? SEEN : 1];      /* parts of `filled` where the weights are cleared: the other spots */
static int gone_n;
#if FLOCK
static struct blob weighed;                     /* whose weights these are, as it was then */
static void weigh_for(const struct blob *b) { weighed = *b; }
#else
static const struct blob *whose;                /* the same, it doesn't change */
#define weighed (*whose)
static void weigh_for(const struct blob *b) { whose = b; }
#endif
static int grown;                               /* have() has added to `ready` */
static int sized;                               /* sizes_at() has the sizes of what is both in `ready` and in `counted`, none of them cut at 255 */

static int left_out;                            /* the first column that has a place in scratch.spot.weight */
enum { SIZED = 200 };                           /* so many columns at most have room for their sizes beside their weights */

static uint16_t *weights(int y) { return scratch.spot.weight[y - pyramid.top[W320]] - left_out; }
static uint8_t *sizes_at(int y) { return (uint8_t *)(scratch.spot.weight[y - pyramid.top[W320]] + SIZED + 8) - left_out; }
static const uint8_t *row_of(int y) { return pyramid.at[W320] + y * 640; }
static int cell(int v) { return v >> 5; }
static int size_of(const struct area *a) { return max(a->r - a->l, 0) * max(a->b - a->t, 0); }
static int within(int x, int y, int i, int j, int r) { return farther(x - i, y - j) <= r; }

/* The part of a window within r samples of the sample (i, j). */
static struct area part(const struct area *of, int i, int j, int r)
{
    struct area a = { max(i - r, of->l), max(j - r, of->t), min(i + r + 1, of->r), min(j + r + 1, of->b) };
    a.l = min(a.l, of->r);                      /* a place beyond the picture */
    a.t = min(a.t, of->b);
    a.r = max(a.r, a.l);
    a.b = max(a.b, a.t);
    return a;
}

/* The same of the picture, for a place in 1/16 pixel. */
static struct area window(int x, int y, int r)
{
    const struct area all = { pyramid.left[W320], pyramid.top[W320], pyramid.right[W320], pyramid.end[W320] };
    return part(&all, cell(x), cell(y), r);
}

/* 2^31 / n, rounded up: sum * this >> 31 is sum / n, rounded down, as long as sum * n < 2^31. A sum is 255 * rows * columns at the most, and there are up to 2 * WIDEST + 1 of both:
   that is so. Dividing by the rows and then by the columns is the same as by both at once. */
_Static_assert(255ull * (2 * WIDEST + 1) * (2 * WIDEST + 1) * (2 * WIDEST + 1) < 1ull << 31, "sum * n < 2^31");
static int32_t inverse(uint32_t n) { return 0x7fffffffu / n + 1; }

/* Another window: all of it is wanted, and nothing is cleared in it yet. */
static void look_at(int x, int y, int r)
{
    ready = filled = box = window(x, y, r);
    left_out = grown = gone_n = 0;
}

/* Row by row, how the samples of `wanted`, a part of `counted`, differ from the mean within `radius` samples: first_row(), then next_row() for each, into around.off. */
static struct { struct area wanted; int y, height; } rows;

static void first_row(const struct area *wanted, int radius)
{
    rows.wanted = *wanted;
    rows.y = wanted->t;
    rows.height = 0;
    around.radius = radius;
    around.from = wanted->l;
    around.to = wanted->r;
    around.first = max(wanted->l - radius, box.l);
    around.end = min(wanted->r + radius, box.r);
    for (int c = 0; c < 3; c++)
        for (int x = 0; x < ASIDE + COLUMNS + ASIDE; x++)
            around.column[c][x] = 0;
    for (int x = around.from; x < around.to; x++)
        around.per[x] = inverse(min(x + radius + 1, box.r) - max(x - radius, box.l));
    int y = max(rows.y - radius, box.t);
    const int end = min(rows.y + radius + 1, box.b);
    for (; y < end; y++)
        add_rows(&around, row_of(y), 0);
}

static void next_row(void)
{
    const int r = around.radius, y = rows.y++, low = max(y - r, box.t), high = min(y + r + 1, box.b);
    if (high - low != rows.height) {
        rows.height = high - low;
        around.per_row = inverse(rows.height);
    }
    difference_row(&around, row_of(y));
    add_rows(&around, y + r + 1 < box.b ? row_of(y + r + 1) : 0, y - r >= box.t ? row_of(y - r) : 0);
}

static int size_at(int x) { return away_from_zero(around.off[0][x]) + away_from_zero(around.off[1][x]) + away_from_zero(around.off[2][x]); }

static void clear(int y, int from, int to)
{
    for (uint16_t *p = weights(y) + from, *end = weights(y) + to; p < end; p++)
        *p = 0;
}

static void clear_gone(const struct area *a)
{
    for (int y = a->t; y < a->b; y++)
        clear(y, a->l, a->r);
}

static int is_gone(int x, int y)
{
    int is = 0;
    for (const struct area *a = gone; a < gone + gone_n; a++)
        is |= x >= a->l && x < a->r && y >= a->t && y < a->b;
    return is;
}

static struct tone_scale scale(const struct blob *b)
{
    struct tone_scale t = { { b->tone[0], b->tone[1], b->tone[2], 0 }, b->every, b->every, 0, 0 };
    if (!b->every)
        t.most = max(b->tone[0] * b->tone[0] + b->tone[1] * b->tone[1] + b->tone[2] * b->tone[2], 1);
    while (t.most << t.up < 1 << 17)
        t.up++;
    t.per = divide(1ull << 44, t.most << t.up) + 1;
    return t;
}

static int inside(const struct area *a, const struct area *of) { return a->l >= of->l && a->t >= of->t && a->r <= of->r && a->b <= of->b; }

/* The tones of a row in the light in which they were learned first. */
static void number_in_light(const struct blob *b, int y, int from, int to, uint16_t *numbers)
{
    const int k = UNLIT * picture_light / b->light;
    uint16_t lit[16];                                   /* a division for each of the 16 steps of brightness, not for each pixel */
    for (int i = 0; i < 16; i++)
        lit[i] = min((i * 16 + 8) * UNLIT / k, 255) / 16 * 64;
    number_row(row_of(y), from, to, numbers);
    for (uint16_t *p = numbers + from; p < numbers + to; p++)
        *p = lit[*p / 64] + *p % 64;
}

/* The weights in `ready`, and if there is room sizes_at(), how large the differences are. near: 0, or a part of `ready`: returns the largest size there. */
static int weigh_all(const struct blob *b, const struct area *near)
{
    const struct area w = { clamp(counted.l, ready.l, ready.r), counted.t, clamp(counted.r, ready.l, ready.r), counted.b };
    const struct tone_scale t = scale(b);
    int most = 0, largest = 0, begun = 0;
    weigh_for(b);
    left_out = ready.l;
    sized = !b->toned && ready.r - ready.l <= SIZED;
    for (int y = ready.t; y < ready.b; y++) {
        uint16_t *const p = weights(y);
        if (b->toned) {
            static uint16_t numbers[COLUMNS];
            number_in_light(b, y, ready.l, ready.r, numbers);
            for (int x = ready.l; x < ready.r; x++)
                p[x] = tones.weight[numbers[x]];
        } else if (y < w.t || y >= w.b || w.l == w.r) {
            clear(y, ready.l, ready.r);
        } else {
            if (!begun) {
                const struct area all = { w.l, y, w.r, w.b };
                first_row(&all, 3 * b->r);
                begun = 1;
            }
            next_row();
            if (sized) {
                largest = max(largest, size_row(&around, w.l, w.r, sizes_at(y) + w.l));
                if (near && y >= near->t && y < near->b)
                    most = max(most, size_row(&around, near->l, near->r, sizes_at(y) + near->l));
            }
            weigh_row(&around, &t, p + w.l);
            clear(y, ready.l, w.l);
            clear(y, w.r, ready.r);
        }
    }
    sized &= largest < 256;
    for (int k = 0; k < gone_n; k++)
        clear_gone(&gone[k]);
    return most;
}

/* This part of `filled` is wanted. If it is not all there: as much more as that, and the next time everything. */
static void have(const struct area *a)
{
    if (inside(a, &ready))
        return;
    ready = grown ? filled : (struct area){ min(a->l, ready.l), min(a->t, ready.t), max(a->r, ready.r), max(a->b, ready.b) };
    grown = 1;
    weigh_all(&weighed, 0);
}

/* Once more with b->every, from the sizes of the last time: they are cut at 255, but `every` is less. */
static void weigh_again(const struct blob *b)
{
    const struct tone_scale t = scale(b);
    if (FLOCK)
        weigh_for(b);
    for (int y = counted.t; y < counted.b; y++)
        weigh_sizes(sizes_at(y) + counted.l, counted.r - counted.l, &t, weights(y) + counted.l);
}

static uint32_t sum_in(const struct area *a)
{
    uint32_t sum = 0, across = 0;
    for (int y = a->t; y < a->b; y++)
        sum += centre_row(weights(y) + a->l, a->r - a->l, &across);
    return sum;
}

/* The centre of the weight near (x, y), found by moving a box of half size r to the centre of what is in it. ring: also how much there is around it. */
static int settle(int r, int x, int y, int ring, struct spot *out)
{
    int i = cell(x), j = cell(y), cx = 0, cy = 0;
    uint32_t mass = 0;
    for (int again = 0; again < 4; again++) {
        const struct area a = part(&filled, i, j, r);
        have(&a);
        uint32_t across = 0, down = 0;
        mass = 0;
        for (int v = a.t; v < a.b; v++) {
            const uint32_t row = centre_row(weights(v) + a.l, a.r - a.l, &across);
            mass += row;
            down += row * (v - a.t);
        }
        if (!mass)
            return 0;
        cx = a.l * 16 + across * 16 / mass;
        cy = a.t * 16 + down * 16 / mass;
        const int u = i, v = j;
        i = (cx + 8) >> 4;
        j = (cy + 8) >> 4;
        if (u == i && v == j)
            break;
    }
    out->x = cx * 2 + SUB;
    out->y = cy * 2 + SUB;
    out->mass = mass;
    out->ring = 0;
    if (FLOCK)
        out->merged = 0;
    if (ring) {
        const struct area a = part(&filled, i, j, r + max(r, 6));
        have(&a);
        out->ring = (sum_in(&a) - mass) * 256 / mass;
    }
    return 1;
}

/* The core of a spot: what is thick in it, the body, that stays while the wings beat. (x, y): where it is expected. */
static void body(const struct blob *b, struct spot *s, int x, int y)
{
    struct spot c;
    s->core[0] = s->x;
    s->core[1] = s->y;
    if (b->r < 6 || !(b->even || b->every) || s->mass >= 100 * (2 * b->r + 1) * (2 * b->r + 1))         /* a box full of it has none */
        return;
    if (farther(x - s->x, y - s->y) > b->r * CELL / 2)
        x = s->x, y = s->y;
    if (settle(max(b->r / 3, 2), x, y, 0, &c) && farther(c.x - s->x, c.y - s->y) <= b->r * CELL)
        s->core[0] = c.x, s->core[1] = c.y;
}

/* Does this tone cover all that stands out around the sample (i, j)? If not, b->every is set. most: from weigh_all(). */
static int whole(struct blob *b, int i, int j, int most)
{
    const struct area a = part(&counted, i, j, b->r), all = part(&filled, i, j, b->r);
    const int enough = max(2 * FAINT, most / 6);
    int other = 0, own = 0;
    for (int y = a.t; y < a.b; y++)
        for (int x = a.l; x < a.r; x++)
            other += !weights(y)[x] & (sizes_at(y)[x] > enough);
    for (int y = all.t; y < all.b; y++)
        for (int x = all.l; x < all.r; x++)
            own += weights(y)[x] > 0;
    if (most < MANY * FAINT || 4 * other < own)
        return 1;
    b->every = max(4 * FAINT, most / 4);
    return 0;
}

static uint32_t sum_of_part(const struct area *a)       /* of the sizes */
{
    uint32_t sum = 0;
    for (int y = a->t; y < a->b; y++)
        sum += sum_of_bytes(sizes_at(y) + a->l, a->r - a->l);
    return sum;
}

/* Mean difference in the surroundings of the spot, whichever way, 256 = the subject's. What is gone does not differ.
   alike: if not 0, also, of 256: do the samples of the spot differ from the surroundings in the same way? */
static int uneven(const struct blob *b, const struct spot *s, int *alike)
{
    const int i = cell(s->x), j = cell(s->y), r = b->r, inner = r + 1 + r / 2;
    const struct area a = part(&counted, i, j, r + max(r, 6)), of = part(&box, i, j, r + max(r, 6)), in = part(&box, i, j, inner);
    const int n = size_of(&of) - size_of(&in), usual = b->every ? b->every : away_from_zero(b->tone[0]) + away_from_zero(b->tone[1]) + away_from_zero(b->tone[2]);
    int sum[3] = { 0, 0, 0 };
    uint32_t all = 0, clear = 0;
    struct area again = a;                      /* what is computed once more */
    if (sized) {
        const struct area near = part(&a, i, j, r), close = part(&a, i, j, inner);
        for (const struct area *g = gone; g < gone + gone_n; g++)
            for (int y = max(g->t, a.t); y < min(g->b, a.b); y++)
                for (int x = max(g->l, a.l); x < min(g->r, a.r); x++)
                    sizes_at(y)[x] = 0;
        all = sum_of_part(&a) - sum_of_part(&close);
        again = near;
        if (!alike)
            again.b = again.t;
    }
    if (again.b > again.t)
        first_row(&again, 3 * weighed.r);
    for (int y = again.t; y < again.b; y++) {
        next_row();
        if (alike && away_from_zero(y - j) <= r)
            for (int x = max(i - r, a.l); x < min(i + r + 1, a.r); x++) {
                const int size = size_at(x);
                if (size > FAINT) {
                    clear += size;
                    for (int c = 0; c < 3; c++)
                        sum[c] += around.off[c][x];
                }
            }
        for (int x = a.l; x < a.r && !sized; x++)
            if (!within(x, y, i, j, inner) && !is_gone(x, y))
                all += size_at(x);
    }
    if (alike)
        *alike = (uint32_t)(away_from_zero(sum[0]) + away_from_zero(sum[1]) + away_from_zero(sum[2])) * 256 / max(clear, 1);
    return all * 256 / max(n * usual, 1);
}

/* Is what was found at (x, y) with this size the subject? 1 yes, 0 no, -1 no, and it will not be with a larger one. */
static int judge(struct blob *b, int found, struct spot *s, int x, int y)
{
    if (!found || s->ring > RING / 2 || farther(s->x - x, s->y - y) > (b->r + 2) * CELL)
        return 0;
    int alike;
    b->rough = max(EVENLY, uneven(b, s, &alike) * 3 / 2);
    b->even = alike >= ALIKE;
    body(b, s, x, y);
    b->mass = s->mass;
    b->dx = s->core[0] - x;
    b->dy = s->core[1] - y;
    return b->r > LARGE && (!b->even || b->rough > UNEVEN) && !(b->every && b->rough <= UNEVEN / 2) ? -1 : 1;
}

/* The difference of the 5 x 5 samples in the middle from their surroundings; those that differ most say what the tone is. Returns 0 if it is faint. */
static int take_tone(struct blob *b, int i, int j)
{
    const struct area middle = part(&counted, i, j, 2);
    int tone[3] = { 0, 0, 0 }, all = 0;
    first_row(&middle, 3 * b->r);
    for (int v = 0; v < 5; v++) {
        next_row();
        for (int u = i - 2; u <= i + 2; u++) {
            const int size = size_at(u);
            all += size;
            for (int c = 0; c < 3; c++)
                tone[c] += around.off[c][u] * size;
        }
    }
    for (int c = 0; c < 3; c++)
        b->tone[c] = floor_div(tone[c], max(all, 1));
    return away_from_zero(b->tone[0]) + away_from_zero(b->tone[1]) + away_from_zero(b->tone[2]) >= FAINT;
}

/* b->r stays 0 if the subject at (x, y) does not stand out from plain surroundings. most: its largest half size.
   Python tries all sizes for a subject that may have several tones, and if there is none and it did have several somewhere, all again for one with a single tone. Here both
   go on side by side, as they share the most work: b is the first try, `one` the second from where they part. */
void new_blob(struct blob *b, int x, int y, int most)
{
    const int i = cell(x), j = cell(y);
    struct blob one;
    int first = 0, second = 0, parted = 0;      /* what judge() said */
    *b = (struct blob){ .rough = -1 };
    for (int k = 0; k < SIZES && sizes[k] <= most && (!first || (parted && !second)); k++) {
        const int r = sizes[k];
        look_at(x, y, 5 * r);
        counted = part(&box, i, j, r < 16 ? 7 * r / 2 : 3 * r);
        if (i - 2 < box.l || i + 2 >= box.r || j - 2 < box.t || j + 2 >= box.b)
            break;
        struct blob now = *b;
        struct spot s;
        now.r = r;
        now.every = 0;
        if (!take_tone(&now, i, j))
            continue;
        const struct area near = part(&counted, i, j, r);
        ready = filled = counted;
        const int most_there = weigh_all(&now, &near);
        int found = settle(r, x, y, 1, &s);
        const int several = !first && !whole(&now, i, j, most_there);       /* dark wings and a light belly: everything that is not sky counts */
        if (several && !parted)
            parted = 1, one = *b;
        if (parted && !second) {
            struct blob with = now;
            struct spot t = s;
            with.every = 0;
            with.even = one.even;
            second = judge(&with, found, &t, x, y);
            one = with;
        }
        if (!first) {
            if (several) {
                weigh_again(&now);
                found = settle(r, x, y, 1, &s);
            }
            first = judge(&now, found, &s, x, y);
            *b = now;
            if (first > 0)
                return;
        }
    }
    if (parted)
        *b = one;
    if (!parted || second <= 0)
        b->r = 0;
}

/* ---- where it is now */

static struct best_place best_of[ROWS_320];     /* per row of box */
struct wanted { int x, y, u, v, reach, limit, mass, r; };               /* where it is expected, two places */

static int away(const struct wanted *w, int x, int y) { return min(farther(x - w->x, y - w->y), farther(x - w->u, y - w->v)); }

#if FLOCK
/* Best place in every row of `in`, by how much weight is in the box there, up to the usual, and how far it is from where it is expected; not in the n areas `but`. */
static void best_in_rows(const struct wanted *w, const struct area *in, const struct area *but, int n)
{
    static uint16_t column[LARGEST_SPOT + 8 + COLUMNS + LARGEST_SPOT + 8];
    static struct row_search s;
    uint16_t *const sums = column + LARGEST_SPOT + 8;
    const int r = s.r = w->r;
    s.sums = sums;
    s.mass = w->mass;
    s.reach = w->reach;
    s.limit = w->limit;
    s.nearest = clamp(cell(w->x), 0, COLUMNS);
    for (int i = 0; i < (int)(sizeof column / sizeof *column); i++)
        column[i] = 0;
    for (int x = in->l; x < in->r; x++) {
        s.across[0][x] = away_from_zero(x * CELL + SUB - w->x);
        s.across[1][x] = away_from_zero(x * CELL + SUB - w->u);
    }
    const int l = max(in->l - r, box.l), wide = min(in->r + r, box.r) - l;
    for (int y = max(in->t - r, box.t); y < min(in->t + r, box.b); y++)
        add_weights(sums + l, weights(y) + l, 0, wide);
    for (int y = in->t; y < in->b; y++) {
        struct best_place *const best = &best_of[y - box.t];
        add_weights(sums + l, y + r < box.b ? weights(y + r) + l : 0, y - r - 1 >= box.t && y > in->t ? weights(y - r - 1) + l : 0, wide);
        s.down[0] = away_from_zero(y * CELL + SUB - w->y);
        s.down[1] = away_from_zero(y * CELL + SUB - w->v);
        *best = (struct best_place){ NONE, 0, 0 };
        for (int x = in->l; x < in->r;) {
            int to = in->r, on = 0;             /* the next columns that are in none of the areas; or behind the one that x is in */
            for (const struct area *a = but; a < but + n; a++)
                if (y >= a->t && y < a->b && x < a->r) {
                    if (x >= a->l)
                        on = max(on, a->r);
                    else
                        to = min(to, a->l);
                }
            if (!on)
                best_in_row(&s, x, on = to, best);
            x = on;
        }
    }
}

static int clean(const struct blob *b, const struct spot *s)
{
    return s->ring <= RING && LEAST * b->mass <= 256 * s->mass && 256 * s->mass <= MOST * b->mass;
}

/* ---- the others in a flock */

struct flock flock;

void begin_flock(const struct blob *b)
{
    flock.n = 0;
    flock.least = b->r;
}

int in_flock(uint32_t time)
{
    int is = 0;
    for (const struct mate *m = flock.mates; m < flock.mates + flock.n; m++)
        is |= m->count >= SURE && (int)time - m->time <= MATE_FOR;
    return is && !scene.rich;
}

/* Where it should be by now. */
static void mate_at(const struct mate *m, uint32_t time, int32_t to[2])
{
    const int32_t t = time - m->time;
    to[0] = m->x + (int32_t)((int64_t)m->vx * t >> 10);
    to[1] = m->y + (int32_t)((int64_t)m->vy * t >> 10);
}

/* Another spot is here, seen from the subject. separate: it is not a part of the subject. Is it one of the others that is known for sure? */
static int met(int r, int x, int y, int mass, int separate, uint32_t time)
{
    int32_t at[2], to[2] = { 0, 0 };
    int best = 1 << 30;
    struct mate *m = 0, *last = flock.mates;
    for (struct mate *k = flock.mates; k < flock.mates + flock.n; k++) {
        mate_at(k, time, at);
        const int d = farther(x - at[0], y - at[1]);
        if (d < best)
            best = d, m = k, to[0] = at[0], to[1] = at[1];
        if (k->count < last->count || (k->count == last->count && k->time < last->time))
            last = k;
    }
    if (best > (2 * r + 2) * CELL) {
        if (!separate)                          /* what is closer can be its own wing */
            return 0;
        if (flock.n == MATES)                   /* the one that is known least makes room */
            for (flock.n--; last < flock.mates + flock.n; last++)
                *last = last[1];
        flock.mates[flock.n++] = (struct mate){ x, y, time, 0, 0, 1, mass };
        return 0;
    }
    const int dt = max((int)time - m->time, 1), ex = x - to[0], ey = y - to[1];
    const int quick = farther(x, y) <= (2 * r + 3) * CELL ? 128 : 2048 >> min(m->count, 4);            /* when they touch, each pulls at the other's middle */
    *m = (struct mate){ to[0] + (ex >> 1), to[1] + (ey >> 1), time, m->vx + floor_div(ex * quick, dt), m->vy + floor_div(ey * quick, dt), m->count + 1,
                        m->mass + ((mass - m->mass) >> 2) };
    return m->count > SURE;
}

/* The spot `was` as large as it is now: a bird that turns shows its wings from the edge or their whole area. The first of the neighbouring sizes that holds nearly all of it, as at the
   press; else the one with the least around it. 0 if there is too much around all of them, or it is hardly there. odd: there is something near that is no bird. */
static int refit(struct blob *b, const struct spot *was, int odd, uint32_t time, struct spot *out)
{
    int k = 0, nearest = 1 << 30, found = 0;
    for (const struct mate *m = flock.mates; m < flock.mates + flock.n; m++)
        if (m->count > 1 || 2 * m->mass > 3 * b->mass) {                /* it doesn't grow into others */
            int32_t at[2];
            mate_at(m, time, at);
            nearest = min(nearest, cell(large(at)));
        }
    while (sizes[k] < b->r)
        k++;
    for (int i = k && sizes[k - 1] >= flock.least ? k - 1 : k; i < min(k + 3, SIZES); i++) {
        const int r = sizes[i];
        struct spot s;
        if (r > b->r && (odd || nearest <= r + b->r))
            break;
        if (!settle(r, was->x, was->y, 1, &s) || s.ring > RING || FADED * b->mass > 256 * s.mass || (r > b->r && s.mass > SPREAD * b->mass)
            || (r != flock.least && s.mass < 8 * (2 * r + 1) * (2 * r + 1)) || farther(s.x - was->x, s.y - was->y) > r * CELL || (found && s.ring >= out->ring))
            continue;
        *out = s;
        found = r;
        if (s.ring <= RING / 2)
            break;
    }
    if (found && found != b->r) {
        b->r = found;
        b->mass = out->mass;
    }
    return found;
}

/* A bird shows its dark side and its light one by turns. What differs most from the sky at the spot, and close to it, says what it is now. Returns 1 if that is something else. */
static int relearn(struct blob *b, const struct spot *s)
{
    const struct area a = part(&counted, cell(s->x), cell(s->y), b->r + 2);
    int most = 0, all = 0, sum[3] = { 0, 0, 0 }, old = 0, now = 0, same = 0;
    if (a.l >= a.r || a.t >= a.b)
        return 0;
    for (int pass = 0; pass < 2; pass++) {
        first_row(&a, 3 * weighed.r);
        for (int y = a.t; y < a.b; y++) {
            next_row();
            for (int x = a.l; x < a.r; x++) {
                const int size = size_at(x);
                if (2 * size < most || is_gone(x, y))
                    continue;
                if (!pass) {
                    most = max(most, size);
                    continue;
                }
                all += size;
                for (int c = 0; c < 3; c++)
                    sum[c] += around.off[c][x] * size;
            }
        }
    }
    for (int c = 0; c < 3; c++) {
        sum[c] = floor_div(sum[c], max(all, 1));
        old += away_from_zero(b->tone[c]);
        now += away_from_zero(sum[c]);
        same += sum[c] * b->tone[c];
    }
    const int other = same <= 0;
    if (now < FAINT || (other && 2 * now < 3 * old))
        return 0;
    for (int c = 0; c < 3; c++)
        b->tone[c] = other ? sum[c] : b->tone[c] + ((sum[c] - b->tone[c]) >> 3);
    return other;
}

/* Is one of the n spots, but not a itself, at (x, y) from a? */
static int one_at(const struct spot *of, int n, const struct spot *a, int x, int y, int within)
{
    int is = 0;
    for (const struct spot *b = of; b < of + n; b++)
        is |= b != a && farther(b->x - a->x - x, b->y - a->y - y) <= within;
    return is;
}

/* Which of these spots is the subject? In a flock they look alike. Where the others were, seen from it, says which it is, however the camera moved. */
static int among(struct blob *b, const struct spot *of, int n, const struct wanted *w, uint32_t time, struct spot *out)
{
    const int r = b->r, apart = (2 * r + 1) * CELL;
    struct { int32_t at[2], mass; } known[MATES];
    struct choice { const struct spot *s; int hits, worth, far, is_near; } order[SEEN];
    int m = 0, kept = 0, k = 0, tidy = 0;
    for (int i = 0; i < flock.n; i++) {
        const struct mate one = flock.mates[i];
        int32_t at[2];
        mate_at(&one, time, at);
        if ((int)time - one.time > (large(at) <= apart ? MATE_FOR : AWAY_FOR))
            continue;                           /* it should have been seen if it is not in the way */
        flock.mates[kept++] = one;
        if (one.count >= SURE) {
            known[m].at[0] = at[0];
            known[m].at[1] = at[1];
            known[m++].mass = one.mass;
        }
    }
    flock.n = kept;
    for (const struct spot *s = of; s < of + n; s++) {
        struct choice c = { s, 0, 0, away(w, s->x, s->y), 0 };
        const int far = cell(c.far);
        for (int i = 0; i < m; i++)
            c.hits += one_at(of, n, s, known[i].at[0], known[i].at[1], (r + 2) * CELL);
        c.is_near = far <= r + 3;
        if ((c.is_near ? FADED : LEAST) * b->mass > 256 * s->mass || !(c.hits || far <= w->reach || (n == 1 && !m)))
            continue;
        c.worth = min(s->mass * 256 / b->mass, 256) / 2 - far * 128 / max(w->reach, 1) + MATCHED * c.hits;
        tidy |= clean(b, s);
        int i = k++;
        for (; i && order[i - 1].worth < c.worth; i--)
            order[i] = order[i - 1];
        order[i] = c;
    }
    if (tidy) {                                 /* what is no bird is none of them, unless it is where the subject should be: then it can hide it */
        const int all = k;
        k = 0;
        for (int i = 0; i < all; i++)
            if (order[i].s->ring <= RING || order[i].is_near)
                order[k++] = order[i];
    }
    if (!k)
        return 0;
    const struct spot *const a = order[0].s;
    for (int i = 0; i < m && !order[0].hits; i++)
        if (farther(known[i].at[0], known[i].at[1]) > apart && 2 * order[0].far > away(w, a->x - known[i].at[0], a->y - known[i].at[1]))
            return 0;                           /* that is one of the others: the subject itself isn't seen */
    if (k > 1 && order[1].hits >= order[0].hits         /* nothing but the distance says which: then one has to be clearly nearer */
        && farther(a->x - order[1].s->x, a->y - order[1].s->y) > apart && min(order[0].far, order[1].far) * 2 > max(order[0].far, order[1].far))
        return 0;
    int over = -1, close = 1 << 30, mass = b->mass, odd = 0;
    for (int i = 0; i < m; i++) {               /* it and another one are one spot now */
        const int x = known[i].at[0], y = known[i].at[1], d = away_from_zero(x) + away_from_zero(y);
        if (farther(x, y) > apart || one_at(of, n, a, x, y, (2 * r + 2) * CELL))
            continue;
        mass += known[i].mass;
        if (d < close)
            close = d, over = i;
    }
    for (const struct spot *s = of; s < of + n; s++)
        odd |= s != a && s->ring > RING && 2 * s->mass > b->mass;       /* no bird, a branch perhaps */
    if (over >= 0 && !odd && a->mass <= MOST / 256 * mass) {            /* the path of both says where it is in it */
        const int other = max(a->mass - b->mass, 0) * 256 / a->mass;    /* so much of the weight is the other one's */
        *out = *a;
        out->core[0] = a->x - (known[over].at[0] * other >> 8);
        out->core[1] = a->y - (known[over].at[1] * other >> 8);
        return out->merged = 1;
    }
    for (const struct spot *s = of; s < of + n; s++) {
        const int x = s->x - a->x, y = s->y - a->y;
        if (s != a && met(r, x, y, s->mass, s->ring <= RING && farther(x, y) > apart, time)) {
            gone[gone_n] = part(&box, cell(s->x), cell(s->y), r + 1);   /* it does not count as something around the subject */
            clear_gone(&gone[gone_n++]);
        }
    }
    struct spot was, now;
    if (!settle(r, a->x, a->y, 1, &was))
        was = *a;
    const int fits = refit(b, &was, odd, time, &now), rough = odd ? b->rough : max(b->rough, UNEVEN / 2);
    if (!fits && !odd && was.ring <= 2 * RING && uneven(b, &was, 0) <= rough) {         /* something touches it */
        was.core[0] = was.x;
        was.core[1] = was.y;
        was.merged = 1;
        *out = was;
        return 1;
    }
    if (!fits || uneven(b, &now, 0) > rough)
        return 0;
    if (!b->every && relearn(b, &now)) {
        struct blob as = weighed;
        for (int c = 0; c < 3; c++)
            as.tone[c] = b->tone[c];
        weigh_all(&as, 0);
        if (settle(b->r, now.x, now.y, 1, &was))
            now = was, b->mass = now.mass;
    }
    body(b, &now, w->x, w->y);
    *out = now;
    return 1;
}

/* One of at most two places by its tones: the nearer one, if it is clearly nearer. */
static int only(struct blob *b, const struct spot *of, int n, const struct wanted *w, uint32_t time, struct spot *out)
{
    (void)time;
    if (!clean(b, of))
        return 0;
    *out = *of;
    if (n > 1) {
        const int e = away(w, of[0].x, of[0].y), f = away(w, of[1].x, of[1].y);
        if (min(e, f) * 2 > max(e, f) || !clean(b, &of[f < e]))
            return 0;
        *out = of[f < e];
    }
    if (b->rough >= 0 && uneven(b, out, 0) > b->rough)
        return 0;
    body(b, out, w->x, w->y);
    return 1;
}

/* The subject within `reach` samples of (x, y), where it is expected, or of (u, v). */
int find_spot(struct blob *b, int x, int y, int reach, int u, int v, uint32_t time, struct spot *out)
{
    const int own = !b->toned && !scene.rich, limit = reach + (own ? BEYOND : 0);          /* the others are of use beyond its reach too: they say where it is after a jolt */
    struct wanted w = { x + b->dx, y + b->dy, u + b->dx, v + b->dy, reach, limit, b->mass, b->r };
    const int r = b->r, wide = limit + 3 * r + (farther(w.x - w.u, w.y - w.v) / 2 >> 5), mx = (w.x + w.u) >> 1, my = (w.y + w.v) >> 1;
    struct spot best[SEEN];
    struct area done[SEEN];
    int n = 0;
    if (!r)
        return 0;
    look_at(mx, my, wide + r);
    if (min(box.r - box.l, box.b - box.t) < 2 * r)
        return 0;
    counted = part(&box, cell(mx), cell(my), wide);
    /* only there can it be near enough */
    struct area near = { cell(min(w.x, w.u)) - limit - 1, cell(min(w.y, w.v)) - limit - 1, cell(max(w.x, w.u)) + limit + 2, cell(max(w.y, w.v)) + limit + 2 };
    near = (struct area){ max(near.l, box.l), max(near.t, box.t), min(near.r, box.r), min(near.b, box.b) };
    if (near.l >= near.r || near.t >= near.b)
        return 0;
    const int ring = r + max(r, 6);             /* settle() looks that far around the place it finds, mostly one of these */
    ready = (struct area){ max(near.l - ring, box.l), max(near.t - ring, box.t), min(near.r + ring, box.r), min(near.b + ring, box.b) };
    weigh_all(b, 0);
    best_in_rows(&w, &near, 0, 0);
    for (int again = 0; again < (own ? SEEN : 2); again++) {
        int k = near.t - box.t;
        if (again) {
            const struct area *const d = &done[again - 1], changed = { near.l, max(d->t, near.t), near.r, min(d->b, near.b) };
            best_in_rows(&w, &changed, done, again);
        }
        for (int i = k + 1; i < near.b - box.t; i++)
            if (best_of[i].price > best_of[k].price)
                k = i;
        const int i = best_of[k].x, j = k + box.t, m = 2 * r + 2, close = own && away(&w, i * CELL + SUB, j * CELL + SUB) >> 5 <= r + 2;
        if (best_of[k].price <= NONE || best_of[k].good < (close ? FADED : LEAST))      /* from the edge there is little of it: enough where it is expected */
            break;
        done[again] = (struct area){ i - m, j - m, i + m + 1, j + m + 1 };
        if (settle(r, i * CELL + SUB, j * CELL + SUB, 1, &best[n]) && !(n && one_at(best, n, &best[n], 0, 0, r * CELL)))
            n++;
    }
    return n && (own ? among : only)(b, best, n, &w, time, out);
}

#else
/* As before 2026-12-28, for the builds without room for the rest: it knows one other like the subject. */

/* Best place in every row of `in`, by how much weight is in the box there, up to the usual, and how far it is from where it is expected; not between the
   columns `left` and `right`. */
static void best_in_rows(const struct wanted *w, const struct area *in, int left, int right)
{
    static uint16_t column[LARGEST_SPOT + 8 + COLUMNS + LARGEST_SPOT + 8];
    static struct row_search s;
    uint16_t *const sums = column + LARGEST_SPOT + 8;
    const int r = s.r = w->r;
    s.sums = sums;
    s.mass = w->mass;
    s.limit = s.reach = w->reach;
    s.nearest = clamp(cell(w->x), 0, COLUMNS);
    for (int i = 0; i < (int)(sizeof column / sizeof *column); i++)
        column[i] = 0;
    for (int x = in->l; x < in->r; x++) {
        s.across[0][x] = away_from_zero(x * CELL + SUB - w->x);
        s.across[1][x] = away_from_zero(x * CELL + SUB - w->u);
    }
    const int l = max(in->l - r, box.l), n = min(in->r + r, box.r) - l;
    for (int y = max(in->t - r, box.t); y < min(in->t + r, box.b); y++)
        add_weights(sums + l, weights(y) + l, 0, n);
    for (int y = in->t; y < in->b; y++) {
        struct best_place *const best = &best_of[y - box.t];
        add_weights(sums + l, y + r < box.b ? weights(y + r) + l : 0, y - r - 1 >= box.t && y > in->t ? weights(y - r - 1) + l : 0, n);
        s.down[0] = away_from_zero(y * CELL + SUB - w->y);
        s.down[1] = away_from_zero(y * CELL + SUB - w->v);
        *best = (struct best_place){ NONE, 0, 0 };
        if (left > right)
            best_in_row(&s, in->l, in->r, best);
        else {
            best_in_row(&s, in->l, min(left, in->r), best);
            best_in_row(&s, max(right + 1, in->l), in->r, best);
        }
    }
}

static int clean(const struct blob *b, const struct spot *s, int more)
{
    return s->ring <= RING * more && LEAST * b->mass <= 256 * s->mass && 256 * s->mass <= MOST * b->mass;
}

/* Where the other spot should be by now. */
static void mate_at(const struct blob *b, uint32_t time, int32_t to[2])
{
    const int32_t t = time - b->mate.time;
    to[0] = b->mate.x + (int32_t)((int64_t)b->mate.vx * t >> 10);
    to[1] = b->mate.y + (int32_t)((int64_t)b->mate.vy * t >> 10);
}

/* The other spot is here, seen from the subject. */
static void met(struct blob *b, int x, int y, uint32_t time)
{
    int32_t at[2];
    const int dt = max(time - b->mate.time, 1);
    if (b->mate.count)
        mate_at(b, time, at);
    if (!b->mate.count || time - b->mate.time > MATE_FOR || farther(at[0] - x, at[1] - y) > (2 * b->r + 2) * CELL) {
        b->mate.x = x;
        b->mate.y = y;
        b->mate.vx = b->mate.vy = 0;
        b->mate.count = 1;
    } else {
        const int ex = x - at[0], ey = y - at[1];
        b->mate.x = at[0] + (ex >> 1);
        b->mate.y = at[1] + (ey >> 1);
        b->mate.vx += floor_div(ex * 128, dt);
        b->mate.vy += floor_div(ey * 128, dt);
        b->mate.count++;
    }
    b->mate.time = time;
}

/* The subject within `reach` samples of (x, y), where it is expected, or of (u, v). */
int find_spot(struct blob *b, int x, int y, int reach, int u, int v, uint32_t time, struct spot *out)
{
    struct wanted w = { x + b->dx, y + b->dy, u + b->dx, v + b->dy, reach, reach, b->mass, b->r };
    const int r = b->r, wide = reach + 3 * r + (farther(w.x - w.u, w.y - w.v) / 2 >> 5), mx = (w.x + w.u) >> 1, my = (w.y + w.v) >> 1;
    struct spot best[2];
    int n = 0;
    if (!r)
        return 0;
    look_at(mx, my, wide + r);
    if (min(box.r - box.l, box.b - box.t) < 2 * r)
        return 0;
    counted = part(&box, cell(mx), cell(my), wide);
    /* only there can it be near enough */
    struct area near = { cell(min(w.x, w.u)) - reach - 1, cell(min(w.y, w.v)) - reach - 1, cell(max(w.x, w.u)) + reach + 2, cell(max(w.y, w.v)) + reach + 2 };
    near = (struct area){ max(near.l, box.l), max(near.t, box.t), min(near.r, box.r), min(near.b, box.b) };
    if (near.l >= near.r || near.t >= near.b)
        return 0;
    const int ring = r + max(r, 6);             /* settle() looks that far around the place it finds, mostly one of these */
    ready = (struct area){ max(near.l - ring, box.l), max(near.t - ring, box.t), min(near.r + ring, box.r), min(near.b + ring, box.b) };
    weigh_all(b, 0);
    best_in_rows(&w, &near, 1, 0);
    for (int again = 0; again < 2; again++) {
        int k = near.t - box.t;
        for (int i = k + 1; i < near.b - box.t; i++)
            if (best_of[i].price > best_of[k].price)
                k = i;
        if (best_of[k].price <= NONE || best_of[k].good < LEAST)
            break;
        const int i = best_of[k].x, m = 2 * r + 2;
        n += settle(r, i * CELL + SUB, (k + box.t) * CELL + SUB, 1, &best[n]);
        if (!again) {
            const struct area changed = { near.l, max(k + box.t - m, near.t), near.r, min(k + box.t + m + 1, near.b) };
            best_in_rows(&w, &changed, i - m, i + m);
        }
    }
    if (!n)
        return 0;
    struct spot a = best[0];
    int32_t other[2];
    const int known = !b->toned && b->mate.count >= SURE && time - b->mate.time <= MATE_FOR;
    if (known)
        mate_at(b, time, other);
    if (!known && !clean(b, &a, 1))
        return 0;
    if (n > 1) {                                /* two of them: the one from which the other is where it should be by now, */
        int i = -1;
        if (known) {
            const int dx = best[1].x - best[0].x, dy = best[1].y - best[0].y, e = farther(dx - other[0], dy - other[1]), f = farther(dx + other[0], dy + other[1]);
            if (2 * min(e, f) < max(e, f))
                i = f < e;
        }
        if (i < 0) {                            /* or the nearer one, if it is clearly nearer */
            const int e = away(&w, best[0].x, best[0].y), f = away(&w, best[1].x, best[1].y);
            if (min(e, f) * 2 > max(e, f))
                return 0;
            i = f < e;
        }
        a = best[i];
        const struct spot *const c = &best[1 - i];
        if (!b->toned && 2 * c->mass >= a.mass) {       /* it does not count as unevenness of the surroundings, unless the two are one */
            const int apart = farther(a.x - c->x, a.y - c->y) > (2 * r + 1) * CELL;
            if (apart && known) {
                gone[gone_n++] = part(&box, cell(c->x), cell(c->y), r + 1);
                clear_gone(gone);
                struct spot again;
                if (settle(r, a.x, a.y, 1, &again))
                    a = again;
            }
            if (apart || known)                 /* what is closer can be its own wing */
                met(b, c->x - a.x, c->y - a.y, time);
        }
    }
    if (known)
        mate_at(b, time, other);
    const int one = known && farther(other[0], other[1]) <= (3 * r + 2) * CELL && n == 1;               /* the two are one now */
    if (known && !clean(b, &a, 1 + one))
        return 0;
    if (b->rough >= 0 && !one && uneven(b, &a, 0) > b->rough)
        return 0;
    body(b, &a, w.x, w.y);
    *out = a;
    return 1;
}

#endif

/* Is anything of the subject's tone at this place of the subject? */
int spot_there(struct blob *b, int x, int y)
{
    const int r = b->r;
    x += b->dx;
    y += b->dy;
    look_at(x, y, 4 * r);
    if (min(box.r - box.l, box.b - box.t) < r)
        return 0;
    counted = part(&box, cell(x), cell(y), 3 * r);
    const struct area a = ready = part(&box, cell(x), cell(y), r);
    weigh_all(b, 0);
    return sum_in(&a) * 256 >= (uint32_t)(LEAST * b->mass);
}

/* It was the subject: its size changes slowly. */
void took_spot(struct blob *b, const struct spot *s)
{
    if (!FLOCK || !s->merged)
        b->mass += (s->mass - b->mass) >> (FLOCK && !b->toned && !scene.rich ? 2 : 4);
}

/* ---- tones */

/* Counts the tones of a row between the columns l and r - 1 whose weight is at least `least` and below `below`. */
static int count_row(const uint16_t *numbers, const uint16_t *weight, int l, int r, int least, int below, uint32_t *often)
{
    int n = 0;
    for (int x = max(l, box.l); x < min(r, box.r); x++)
        if (weight[x] >= least && weight[x] < below)
            often[numbers[x]]++, n++;
    return n;
}

/* Counts the tones in box: often[0] within r samples of (i, j), if the weight there is at least `least`; often[1] farther off than `from`, not farther than `to`, if the
   weight is less than `below`. n: how many each. */
static void count_tones(const struct blob *b, int i, int j, int r, int least, int from, int to, int below, int n[2])
{
    enum { ANY = 1 << 16 };
    static uint16_t numbers[COLUMNS];
    uint32_t (*const often)[TONES] = scratch.spot.often;
    n[0] = n[1] = 0;
    for (int t = 0; t < 2 * TONES; t++)
        often[t / TONES][t % TONES] = 0;
    for (int y = box.t; y < box.b; y++) {
        const uint16_t *w = weights(y);
        const int d = away_from_zero(y - j), gap = d <= from ? from : -1;           /* the columns left out in the middle: 2 * gap + 1, or none */
        number_in_light(b, y, box.l, box.r, numbers);
        if (d <= r)
            n[0] += count_row(numbers, w, i - r, i + r + 1, least, ANY, often[0]);
        if (d <= to) {
            n[1] += count_row(numbers, w, i - to, i - gap, 0, below, often[1]);
            n[1] += count_row(numbers, w, i + max(gap, 0) + 1, i + to + 1, 0, below, often[1]);
        }
    }
}

/* How often each tone occurs, 4096 in all, spread a little to the neighbouring tones: steps of 64, 8 and 1. */
static void spread_tones(uint32_t *often)
{
    uint32_t all = 0;
    smooth_tones(often);
    for (int t = 0; t < TONES; t++)
        all += often[t];
    all = max(all, 1);
    const int up = 31 - __builtin_clz(all);
    const uint32_t per = divide(((uint64_t)1 << (32 + up)) - 1, all);
    for (int t = 0; t < TONES; t++)
        if (often[t]) {                         /* * 4096 / all; the product is at most one too low */
            const uint32_t low = (uint64_t)often[t] * per >> (20 + up);
            often[t] = low + ((often[t] << 12) - low * all >= all);
        }
}

/* How much more often a tone occurs in the subject than around it. */
static void weigh_tones(void)
{
    for (int t = 0; t < TONES; t++) {
        const int a = tones.own[t], b = tones.other[t];
        tones.weight[t] = a > 4 && a > 2 * b ? min((a - 2 * b) * 256 / (a + b), 256) : 0;
    }
}

static void take_tones(void)
{
    spread_tones(scratch.spot.often[0]);
    spread_tones(scratch.spot.often[1]);
    for (int t = 0; t < TONES; t++) {
        tones.own[t] = scratch.spot.often[0][t];
        tones.other[t] = scratch.spot.often[1][t];
    }
    weigh_tones();
}

/* spot: if the subject is one before plain surroundings, its samples are known. */
void new_tones(struct blob *b, int x, int y, const struct blob *spot)
{
    int n[2], i = cell(x), j = cell(y);
    struct spot s;
    *b = (struct blob){ .rough = -1, .even = spot->even, .toned = 1, .light = picture_light };
    if (spot->r) {
        i = cell(x + spot->dx);
        j = cell(y + spot->dy);
        look_at(x, y, 5 * spot->r);
        counted = box;
        weigh_all(spot, 0);
        count_tones(b, i, j, spot->r, 128, spot->r, 1 << 20, 128, n);
        take_tones();
        weigh_all(b, 0);
        if (settle(spot->r, x + spot->dx, y + spot->dy, 1, &s)) {
            b->r = spot->r;
            b->mass = s.mass;
            b->dx = spot->dx;
            b->dy = spot->dy;
        }
        return;
    }
    for (int k = 1; sizes[k] <= LARGE; k++) {
        const int r = sizes[k];
        look_at(x, y, 3 * r + 6);
        count_tones(b, i, j, r, 0, r + 1 + r / 4, 2 * r + 6, 1 << 16, n);          /* any weight counts: read, but not written yet */
        if (n[0] < 9 || n[1] < 32)
            return;
        take_tones();
        weigh_all(b, 0);
        if (settle(r, x, y, 1, &s) && s.ring <= RING && s.mass >= 48 * n[0] && farther(s.x - x, s.y - y) <= (r / 2 + 2) * CELL) {
            b->r = r;
            body(b, &s, x, y);
            b->mass = s.mass;
            b->dx = s.core[0] - x;
            b->dy = s.core[1] - y;
            return;
        }
    }
}

/* Count the surroundings of (x, y), and the subject there if it is seen. */
void learn_tones(struct blob *b, int x, int y, int seen)
{
    const int r = b->r, i = cell(x + b->dx), j = cell(y + b->dy);
    int n[2];
    if (!r)
        return;
    look_at(x + b->dx, y + b->dy, 2 * r + 6);
    if (min(box.r - box.l, box.b - box.t) < r)
        return;
    weigh_all(b, 0);
    count_tones(b, i, j, r, 1, r + 1 + r / 4, 1 << 20, 1 << 16, n);
    if (n[1] >= 32) {
        spread_tones(scratch.spot.often[1]);
        for (int t = 0; t < TONES; t++)
            tones.other[t] += ((int)scratch.spot.often[1][t] - tones.other[t]) >> 2;
    }
    if (seen && n[0] >= 9) {
        spread_tones(scratch.spot.often[0]);
        for (int t = 0; t < TONES; t++)
            tones.own[t] += ((int)scratch.spot.often[0][t] - tones.own[t]) >> 5;
    }
    weigh_tones();
}
