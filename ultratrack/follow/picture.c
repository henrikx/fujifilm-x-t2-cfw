/* Movement of the picture and change of the light from frame to frame: class Light in ultratrack/sim/guard.py. */
#include "follow.h"

enum { WIDTH = 160, STRIP = 20, STRIPS = 8, MOST_X = 60, MOST_Y = 30,
       KEEP = 8,                    /* the older picture stays until this one has moved so far from it: slow turns and slow changes of the light would count as none */
       EMPTY = 4, WAIT = 500,       /* a picture with less than a quarter of the last one's contrast tells nothing, for up to so many ms */
       BAD = SHARE(.6) };           /* more than this left of the contrast by the best movement: perhaps no measurement at all */
struct picture picture;
struct light light;
static uint8_t luma[2][ROWS][WIDTH];
struct sums { uint16_t column[WIDTH], strip[STRIPS][ROWS]; };
static struct sums sums[2], kept;                   /* of the same two pictures; of the trusted one, whose brightness is not kept */
static uint32_t now;                                /* index of this frame. The older picture is the other one */
struct older { int32_t far[2]; uint32_t level; int32_t whole; };       /* how far the last frame had moved from it; the light then; its `luma` is there too */
static struct older last, trusted;                  /* the latter from before the first doubtful measurement */
static struct { uint32_t contrast, empty, empty_since, trusted, trusted_since; int32_t gone[2]; } own;    /* contrast of the last picture used, 1/1024 level; movement since the trusted state */

static int first_row(void) { return picture.band / 4 + 1; }
static int end_row(void) { return (480 - picture.band) / 4; }
static int first_column(void) { return picture.side ? 30 : 0; }     /* 1:1: 30 to 129 are inside the picture. The five strips, 20 to 119, have 7 black columns: the
                                                                              same in every row, so without effect */
static int strips(void) { return picture.side ? 5 : STRIPS; }

/* shape: 1 16:9, 2 3:2, 3 1:1, as at 0x1c75c0c; 0, which the camera does not offer, counts as 3:2 */
void open_picture(const uint8_t *wide, const uint8_t *small, int shape)
{
    picture.wide = wide;
    picture.small = small;
    picture.band = shape == 1 ? 60 : 27;
    picture.side = shape == 3 ? 107 : 0;
    struct sums *s = &sums[now];
    picture.luma = luma[now];
    for (int x = 0; x < WIDTH; x++)
        s->column[x] = 0;
    const int rows = end_row() - first_row();
    for (int y = 0; y < rows; y++) {
        const uint32_t *p = (const uint32_t *)(small + (first_row() + y) * WIDTH * 2);
        uint8_t *to = luma[now][y];
        uint16_t *c = s->column;
        for (int k = 0; k < STRIPS; k++) {
            uint32_t sum = 0;
            for (int i = 0; i < STRIP / 2; i++) {
                const uint32_t v = *p++, a = v & 0xff, b = v >> 8 & 0xff;
                *to++ = a;
                *to++ = b;
                *c++ += a;
                *c++ += b;
                sum += a + b;
            }
            s->strip[k][y] = sum;
        }
    }
}

/* Shift from a to b (n values each, at most 160, of at most 40800) with the smallest mean difference of the overlap, brightness taken out. The nearest one,
   then the negative one wins a tie. For an overlap of m the sum e is m * m times the mean difference: below 2^31, see arm/movement.c. */
int find_shift(const uint16_t *a, const uint16_t *b, int n, int most)
{
    uint32_t least = 0, least_m2 = 0;
    int shift = 0;
    int32_t back = 0;                               /* sum of the differences in the overlap */
    for (int i = 0; i < n; i++)
        back += a[i] - b[i];
    int32_t on = back;
    for (int j = 0; j <= most; j++) {
        const int m = n - j;
        const uint32_t m2 = m * m;
        if (j) {
            back += b[m] - a[j - 1];
            on += b[j - 1] - a[m];
        }
        for (int way = !j; way < 2; way++) {
            const uint16_t *u = way ? a : a + j, *v = way ? b + j : b, *end = u + m;
            const int32_t mean = way ? on : back;
            uint32_t e = 0;
            while (u != end) {
                const int32_t x = (*u++ - *v++) * m - mean;
                e += x < 0 ? -x : x;
            }
            if (!least_m2 || (uint64_t)e * least_m2 < (uint64_t)least * m2)
                least = e, least_m2 = m2, shift = way ? j : -j;
        }
    }
    return shift;
}

/* Sum of the brightness in a part of one of the two pictures. */
static uint32_t box(const uint8_t (*of)[WIDTH], int x0, int x1, int y0, int y1)
{
    uint32_t sum = 0;
    for (int y = y0; y < y1; y++) {
        const uint8_t *p = of[y] + x0, *end = of[y] + x1;
        while (p != end && ((uintptr_t)p & 3))
            sum += *p++;
        for (; end - p >= 4; p += 4)
            sum = __builtin_arm_usada8(*(const uint32_t *)p, 0, sum);
        while (p != end)
            sum += *p++;
    }
    return sum;
}

/* The same without the picture: in a strip that is only partly in it, every row is taken to be spread over the columns as the whole strip is. */
static uint32_t box_of_sums(const struct sums *s, int x0, int x1, int y0, int y1)
{
    uint32_t sum = 0;
    for (int k = x0 / STRIP; k * STRIP < x1; k++) {
        uint32_t strip = 0, all = 0, part = 0;
        for (int y = y0; y < y1; y++)
            strip += s->strip[k][y];
        for (int x = k * STRIP; x < (k + 1) * STRIP; x++) {
            all += s->column[x];
            if (x >= x0 && x < x1)
                part += s->column[x];
        }
        sum += part == all ? strip : divide((uint64_t)strip * part, all);
    }
    return sum;
}

/* Sum of the distances from the mean of n values, times n * n. */
static uint32_t spread(const int32_t *v, int n)
{
    int32_t all = 0;
    uint32_t sum = 0;
    for (int i = 0; i < n; i++)
        all += v[i];
    for (int i = 0; i < n; i++)
        sum += away_from_zero(v[i] * n - all);
    return sum;
}

/* The sums of the columns or rows inside the picture; returns how many there are. */
static int profile(const struct sums *s, int rows, int32_t *to)
{
    const int x0 = first_column(), n = strips(), h = end_row() - first_row();
    if (!rows) {
        for (int x = 0; x < n * STRIP; x++)
            to[x] = s->column[x0 + x];
        return n * STRIP;
    }
    for (int y = 0; y < h; y++) {
        to[y] = 0;
        for (int k = 0; k < n; k++)
            to[y] += s->strip[x0 / STRIP + k][y];
    }
    return h;
}

/* Contrast of the columns plus that of the rows, 1/1024 level. */
static uint32_t contrast_in(const struct sums *s)
{
    static int32_t v[WIDTH];
    const uint32_t w = strips() * STRIP, h = end_row() - first_row();
    profile(s, 0, v);
    const uint32_t columns = divide((uint64_t)spread(v, w) << 10, w * w * h);
    profile(s, 1, v);
    return columns + divide((uint64_t)spread(v, h) << 10, h * h * w);
}

/* What the movement leaves unexplained, as a share of the contrast; of rows and columns the worse. */
static uint32_t left_over(const struct sums *a, const struct sums *b, const int32_t axes[2])
{
    static int32_t u[WIDTH], v[WIDTH];
    const uint32_t size[2] = { strips() * STRIP, end_row() - first_row() };
    uint32_t most = 0;
    for (int k = 0; k < 2; k++) {
        const int d = axes[k], n = profile(a, k, u) - away_from_zero(d);
        profile(b, k, v);
        const int32_t *p = u + (d < 0 ? -d : 0), *q = v + (d > 0 ? d : 0);
        const uint32_t of = spread(q, n) + n * n * size[!k];
        for (int i = 0; i < n; i++)
            u[i] = p[i] - q[i];                     /* p is not before u + i */
        const uint32_t share = divide((uint64_t)spread(u, n) << 16, of);
        most = share > most ? share : most;
    }
    return most;
}

/* Movement of the content from a to b, 160 wide. */
static void moved(const struct sums *a, const struct sums *b, int32_t axes[2])
{
    const int x0 = first_column(), n = strips(), h = end_row() - first_row();
    const int x = find_shift(a->column + x0, b->column + x0, n * STRIP, MOST_X);
    /* the rows only in the strips that both show; the nearest whole strip, a half to the even one, as Python rounds */
    const int far = away_from_zero(x);
    int d = (far + STRIP / 2) / STRIP;
    if (d * STRIP - far == STRIP / 2)
        d &= ~1;
    if (x < 0)
        d = -d;
    static uint16_t rows[2][ROWS];
    for (int y = 0; y < h; y++)
        rows[0][y] = rows[1][y] = 0;
    for (int k = 0; k < n - away_from_zero(d); k++) {
        const uint16_t *u = a->strip[x0 / STRIP + k + (d < 0 ? -d : 0)], *v = b->strip[x0 / STRIP + k + (d > 0 ? d : 0)];
        for (int y = 0; y < h; y++)
            rows[0][y] += u[y], rows[1][y] += v[y];
    }
    axes[0] = x;
    axes[1] = find_shift(rows[0], rows[1], h, MOST_Y);
}

/* From here on this frame is the older picture, and the next one takes the other's place. */
static void keep_this(void)
{
    last = (struct older){ { 0, 0 }, light.level, 1 };
    now = !now;
}

/* The movement from the older picture is used: movement, 640 wide, since the last frame and light on what both show. */
static void measured(const int32_t axes[2])
{
    const int x = axes[0], y = axes[1], x0 = first_column(), w = strips() * STRIP - away_from_zero(x), tall = end_row() - first_row() - away_from_zero(y);
    const int ax = x0 + (x < 0 ? -x : 0), bx = x0 + (x > 0 ? x : 0), ay = y < 0 ? -y : 0, by = y > 0 ? y : 0;
    for (int i = 0; i < 2; i++) {
        light.before[i] = light.shift[i];
        light.shift[i] = 4 * (axes[i] - last.far[i]);
        last.far[i] = axes[i];
    }
    /* (mean of b + 1) / (mean of a + 1), below 2^23 */
    const uint32_t dark = w * tall + (last.whole ? box(luma[!now], ax, ax + w, ay, ay + tall) : box_of_sums(&sums[!now], ax, ax + w, ay, ay + tall));
    const uint32_t bright = w * tall + box(luma[now], bx, bx + w, by, by + tall);
    light.level = last.level;
    if (100 * (uint32_t)away_from_zero((int32_t)(bright - dark)) > dark) {      /* below 1 % it is noise */
        const uint32_t level = divide((uint64_t)last.level * bright, dark);
        light.level = level < 1 << 6 ? 1 << 6 : level > 1 << 23 ? 1 << 23 : level;
    }
    if (away_from_zero(x) >= KEEP || away_from_zero(y) >= KEEP)
        keep_this();
}

/* This frame, at `time` ms, against the older picture: movement into light.shift and light.back, change of brightness into light.level. */
void new_light(uint32_t time)
{
    const struct sums *a = &sums[!now], *b = &sums[now];
    const uint32_t contrast = contrast_in(b);
    light.back[0] = light.back[1] = 0;
    if (!light.have) {
        light.have = 1;
        light.level = ONE;
        light.shift[0] = light.shift[1] = light.before[0] = light.before[1] = 0;
        light.unsure = own.empty = own.trusted = 0;
        own.contrast = contrast;
        keep_this();
        return;
    }
    if (EMPTY * contrast < own.contrast) {
        if (!own.empty)
            own.empty = 1, own.empty_since = time;
        if (time - own.empty_since < WAIT) {
            for (int i = 0; i < 2; i++)
                light.before[i] = light.shift[i], light.shift[i] = 0;
            light.unsure = 1;
            return;
        }
    }
    own.empty = 0;
    own.contrast = contrast;
    if (own.trusted && time - own.trusted_since > WAIT)
        own.trusted = 0;
    int32_t axes[2], before[2];
    moved(a, b, axes);
    const uint32_t left = left_over(a, b, axes);
    if (own.trusted) {
        moved(&kept, b, before);
        if (left_over(&kept, b, before) < (left < BAD ? left : BAD)) {      /* what was measured in between was nothing */
            __builtin_memcpy(&sums[!now], &kept, sizeof kept);
            last = trusted;
            own.trusted = light.unsure = 0;
            light.back[0] = -own.gone[0];
            light.back[1] = -own.gone[1];
            measured(before);
            return;
        }
    } else if (left > BAD) {
        __builtin_memcpy(&kept, a, sizeof kept);
        trusted = last;
        trusted.whole = 0;
        own.trusted = 1;
        own.trusted_since = time;
        own.gone[0] = own.gone[1] = 0;
    }
    measured(axes);
    own.gone[0] += light.shift[0];
    own.gone[1] += light.shift[1];
    light.unsure = own.trusted;
}

/* The subject was found: its place no longer hangs on earlier measurements. */
void trust_light(void)
{
    own.trusted = 0;
}

void forget_picture(void)
{
    light.have = 0;
}
