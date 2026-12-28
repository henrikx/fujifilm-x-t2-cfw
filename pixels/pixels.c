/* The bad pixels that the camera's own PIXEL MAPPING found, repaired in film too: pixels/bad-pixels-in-video.md. The firmware does it in photos only.

   The lists of PIXEL MAPPING and of the factory exist once in the camera. They are only read here, in their copy in memory. Longer lists are put together in our own
   memory, and the firmware is given their address in place of the factory's. Whatever is not as expected: the factory's list, as without us. */
#include <stdint.h>

enum { MAPPED = 0xc0000, MAPPED_CHECK = 0x1240, MAPPED_MOST = 1024,             /* the list of PIXEL MAPPING, and its count again behind it */
       FILM_4K = 0x139500, FILM_4K_COUNT = 0x2318,                              /* the factory's for the frames of a 4K film, both kinds of rows */
       SWITCHES = 0xb4, USE_MAPPED = 0x10,                                      /* the switch that photos ask, too */
       MODES = 0xc9, MODE_OF_FACTORY = 4, MODE_OF_MAPPED = 0x10,                /* how the unit in memory is to go through each of the two lists, 0x1676fb8 and 0x1677188 */
       STREAM_MOST = 2048, FILM_MOST = 3072,                                    /* room in our lists. The unit in the stream takes 4096 */
       WIDTH = 6032, HEIGHT = 4032, EDGE = 2,                                   /* the raw picture; so far from the edge of a list's picture nothing is added */
       MOVIE = 0x2c, SIZE_4K = 6 };

/* A list of the unit in the stream from the sensor, for one half of the columns (even or odd): sorted by row and column.
   Entry: column / 2 (13 bits), 2 bits, row (13 bits from bit 16), 2 bits. The two times two bits say which neighbours to use. */
struct half { const uint32_t *list; uint16_t count; int16_t dx, dy; uint8_t on; uint32_t cut; };     /* cut: crop_list is to do something, only in film */
/* What a list stands for: row y of it is row (first + (y << step)) of the raw picture, column x is x + dx. third: the two fields of an entry in the columns 2 and 5
   of six, by y % 3; those of the others are the same everywhere. The rows and the fields are as seen in one camera's lists.
   cut: the live view between photos has this list too, but uncut. */
struct film { uint32_t at; uint16_t dx, first, step, columns, rows; uint8_t pairs, cut, third[3]; };
#define TWO(a, b) ((a) | (b) << 2)
static const struct film films[] = {
    { 0x52000, 0, 289, 1, 6032, 1724, 1, 0, { TWO(0, 1), TWO(0, 0), TWO(2, 2) } },         /* Full HD to 60 */
    { 0x5a000, 0, 1, 2, 6032, 1008, 1, 1, { TWO(2, 2), TWO(0, 1), TWO(0, 0) } },           /* Full HD 120 and 100 */
    { 0xac000, 408, 528, 1, 5216, 1488, 0, 0, { TWO(0, 0), TWO(2, 2), TWO(0, 1) } },       /* 4K: only what the screen shows, every second row */
};

/* What the unit for frames in memory is to do: once for each list. Entry, 36 bits: column (14), which neighbours (3), a zero, row (14), which neighbours (4). */
struct run { uint32_t mode; const uint8_t *list; uint32_t count; };
struct runs { uint32_t count; const void *offset; struct run run[3]; };

extern const uint8_t *volatile FACTORY;
void crop_list(uint32_t half, struct half *out);
int repair_frame(const uint8_t *picture, void *place, const struct runs *runs);

static struct {
    uint32_t lists[2][2][STREAM_MOST];          /* two per half, used in turn: the one before may still be read */
    uint8_t film[FILM_MOST * 9 / 2 + 64] __attribute__((aligned(64)));
    uint32_t found[MAPPED_MOST];                /* the pixels to add to one list, sorted: row << 16 | column */
    uint8_t how[MAPPED_MOST];
    uint32_t turn[2], busy;
    uint32_t film_sum, film_factory;            /* what the 4K list was made of */
    volatile uint32_t film_count;               /* 0: there is none */
} state;

static inline uint32_t three(const uint8_t *p) { return p[0] | p[1] << 8 | (uint32_t)p[2] << 16; }
static inline uint32_t mod3(uint32_t v) { return v - (v * 43691 >> 17) * 3; }      /* below 65536; the compiler would call a function that is not there */
static inline uint32_t two(const uint8_t *p) { return p[0] | p[1] << 8; }

struct pixel { uint32_t x, y, how; };           /* how: the 3 and the 4 bits, and at bit 7 the one between that is always 0 */

static struct pixel unpack(const uint8_t *list, uint32_t i)
{
    const uint8_t *p = list + (i * 9 >> 1);
    uint32_t low = p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24, high = p[4];
    if (i & 1) {
        low = low >> 4 | high << 28;
        high >>= 4;
    }
    return (struct pixel){ low & 0x3fff, low >> 18, (low >> 14 & 7) | (high & 15) << 3 | (low >> 17 & 1) << 7 };
}

static void pack(uint8_t *list, uint32_t i, struct pixel e)
{
    uint8_t *p = list + (i * 9 >> 1);
    uint32_t low = e.x | (e.how & 7) << 14 | e.y << 18, high = e.how >> 3;
    if (i & 1) {
        *p = (*p & 15) | low << 4;
        p++;
        low = low >> 4 | high << 28;
        high = 0;
    }
    for (uint32_t k = 0; k < 4; k++, low >>= 8)
        p[k] = low;
    if (!(i & 1))
        p[4] = high;
}

/* The list of PIXEL MAPPING as photos accept it (0x1676e40): switched on, count, temperature and time the same in front and behind. 0: none, or damaged. */
static uint32_t mapped(const uint8_t *factory)
{
    const uint8_t *p = factory + MAPPED, *check = p + MAPPED_CHECK;
    uint32_t n = three(p);
    if (!(factory[SWITCHES] & USE_MAPPED) || n > MAPPED_MOST || !two(p + 5))
        return 0;
    for (uint32_t k = 0; k < 7; k++)
        if (p[k] != check[k])
            return 0;
    for (uint32_t k = 0; k < n; k++) {
        struct pixel e = unpack(p + 0x40, k);
        if (e.x >= WIDTH || e.y >= HEIGHT || e.how >> 7)
            return 0;
    }
    return n;
}

/* One more in found[], in its place. They come sorted, so this moves nothing in practice. */
static uint32_t put(uint32_t n, uint32_t key, uint32_t how)
{
    uint32_t i = n;
    while (i && state.found[i - 1] > key)
        i--;
    if (i && state.found[i - 1] == key)
        return n;
    for (uint32_t k = n; k > i; k--) {
        state.found[k] = state.found[k - 1];
        state.how[k] = state.how[k - 1];
    }
    state.found[i] = key;
    state.how[i] = how;
    return n + 1;
}

static int inside(uint32_t v, uint32_t size) { return v - EDGE < size - 2 * EDGE; }

/* The pixels of PIXEL MAPPING that this half of this list lacks because they are not the factory's: into found[], as entries of the list without the two fields. */
static uint32_t of_stream(const struct film *film, const uint8_t *factory, uint32_t half)
{
    uint32_t n = 0, all = mapped(factory);
    for (uint32_t k = 0; k < all; k++) {
        struct pixel e = unpack(factory + MAPPED + 0x40, k);
        uint32_t x = e.x - film->dx, y = e.y - film->first;             /* too small: very large */
        if (y & ((1 << film->step) - 1))
            continue;                                                   /* a row that this mode doesn't read */
        y >>= film->step;
        if (!inside(x, film->columns) || !inside(y, film->rows))
            continue;
        if (film->pairs && mod3(e.y)) {
            /* In the rows 1 and 5 of six (all rows here are odd) two green pixels stand side by side, columns 0 and 1, 3 and 4. The mode reads only the first of them, and
               both places show it. Seen in one camera's lists: those for these modes have both or none, and never a second one that only the list for photos has. */
            if (mod3(x) == 1)
                continue;
            if (!mod3(x) && (x & 1) != half)
                x++;
        }
        if ((x & 1) == half)
            n = put(n, y << 16 | x >> 1, 0);
    }
    return n;
}

/* The factory's list with found[] in it, sorted. Returns how many it has now; 0: something is wrong, or nothing to add. */
static uint32_t merge(const struct film *film, const struct half *out, uint32_t half, uint32_t add, uint32_t *to)
{
    uint32_t i = 0, k = 0, n = 0, last = 0, added = 0;
    if (!add || !out->count || out->count + add > STREAM_MOST)
        return 0;
    while (i < out->count || k < add) {
        uint32_t entry = i < out->count ? out->list[i] & 0x7fffffff : 0xffffffff, place = i < out->count ? entry & 0x1fff1fff : 0xffffffff;
        if (i < out->count && ((i && place <= last) || (place & 0x1fff) >= film->columns / 2u || place >> 16 >= film->rows))
            return 0;                                                   /* the factory's are sorted and lie in the picture, else we don't know what this is */
        if (k < add && state.found[k] < place) {
            uint32_t f = state.found[k++], x = (f & 0x1fff) * 2 + half, y = f >> 16;
            uint32_t column = mod3(x), fields = column == 0 ? TWO(1, 1) : column == 1 ? TWO(1, 2) : film->third[mod3(y)];
            to[n++] = f | (fields & 3) << 13 | (fields >> 2) << 29;
            added++;
            continue;
        }
        if (k < add && state.found[k] == place)
            k++;                                                        /* the factory knows it */
        last = place;
        to[n++] = entry;
        i++;
    }
    to[n - 1] |= 1u << 31;                                              /* the last one */
    return added ? n : 0;
}

/* To memory, where the unit reads it. Each line with the interrupts off, so that it is this core's when it is written back. */
static void to_memory(const uint8_t *p, uint32_t n)
{
    for (const uint8_t *end = p + n; p < end; p += 32) {
        uint32_t flags, word;
        __asm__ volatile ("mrs %0, cpsr\n cpsid i\n ldr %1, [%2]\n mcr p15, 0, %2, c7, c10, 1\n dsb\n msr cpsr_c, %0" : "=&r"(flags), "=&r"(word) : "r"(p) : "memory");
    }
}

/* The factory's list for frames of a 4K film with the ones of PIXEL MAPPING behind it. It is made on the film screen, before a recording: with
   4K chosen that screen runs in the sensor modes of Full HD. And only if it is not there yet. The recorded frames have all rows, not only those of the list of the stream. */
static void film_list(const uint8_t *factory)
{
    const int one_mode = !(factory[MODES] & MODE_OF_FACTORY) == !(factory[MODES] & MODE_OF_MAPPED);      /* a joined list is one run, and a run has one mode */
    uint32_t all = one_mode ? mapped(factory) : 0, n = three(factory + FILM_4K_COUNT), sum = all, add = 0;
    for (uint32_t k = 0; k < (all * 9 + 1) / 2; k++)
        sum = (sum << 5 | sum >> 27) + factory[MAPPED + 0x40 + k];
    if (state.film_count && state.film_sum == sum && state.film_factory == n)
        return;
    state.film_count = 0;
    __asm__ volatile ("dmb" : : : "memory");
    for (uint32_t k = 0; k < all; k++) {
        struct pixel e = unpack(factory + MAPPED + 0x40, k);
        uint32_t x = e.x - 408, y = e.y - 528;                          /* both multiples of 6, so the neighbours stay the right ones */
        if (inside(x, 5216) && inside(y, 2976))
            add = put(add, y << 16 | x, e.how);
    }
    if (!add || !n || n > FILM_MOST - MAPPED_MOST)
        return;
    const uint8_t *from = factory + FILM_4K;
    for (uint32_t k = 0; k < n; k++) {
        struct pixel e = unpack(from, k);
        if (e.x >= 5216 || e.y >= 2976 || e.how >> 7)
            return;
        uint32_t low = 0, high = add, key = e.y << 16 | e.x;
        while (low < high) {
            uint32_t middle = (low + high) / 2;
            if (state.found[middle] < key)
                low = middle + 1;
            else
                high = middle;
        }
        if (low < add && state.found[low] == key)
            state.how[low] = 0x80;                                      /* the factory knows it */
    }
    for (uint32_t k = 0; k < (n * 9 + 1) / 2; k++)
        state.film[k] = from[k];
    uint32_t count = n;
    for (uint32_t k = 0; k < add; k++)
        if (state.how[k] != 0x80)
            pack(state.film, count++, (struct pixel){ state.found[k] & 0xffff, state.found[k] >> 16, state.how[k] });
    if (count == n)
        return;
    to_memory(state.film, (count * 9 + 1) / 2);
    state.film_sum = sum;
    state.film_factory = n;
    __asm__ volatile ("dmb" : : : "memory");
    state.film_count = count;
}

/* In place of the call of crop_list at 0x15a94c0: the sensor mode has changed, and the firmware has picked the list for one half of the columns.
   Which film it is, if any, is told by the list itself and whether it is to be cut (pixels/lists.py). Two tasks come here, both on core 0. */
void on_list(uint32_t half, struct half *out)
{
    const uint8_t *factory = FACTORY;                                   /* 0 until the adjustments are loaded */
    if (factory && !((uintptr_t)factory & 3) && half < 2 && out->list && !__atomic_exchange_n(&state.busy, 1, __ATOMIC_ACQUIRE)) {
        for (const struct film *film = films; film != films + sizeof films / sizeof *films; film++)
            if ((const uint8_t *)out->list == factory + film->at + 0x4000 * half && (!film->cut || out->cut)) {
                uint32_t *to = state.lists[half][state.turn[half] & 1], n = merge(film, out, half, of_stream(film, factory, half), to);
                if (n) {
                    out->list = to;
                    out->count = n;
                    state.turn[half]++;
                }
                if (!half)
                    film_list(factory);
            }
        __atomic_store_n(&state.busy, 0, __ATOMIC_RELEASE);
    }
    crop_list(half, out);
}

/* In place of the call of repair_frame at 0x1677204: a picture in memory is about to be repaired, a photo or a frame of a 4K film. */
int on_frame(const uint8_t *picture, void *place, const struct runs *runs)
{
    const uint8_t *factory = FACTORY;
    uint32_t count = state.film_count;
    if (factory && count && count <= FILM_MOST && picture && picture[0x450] == MOVIE && picture[0x45d] == SIZE_4K && runs && runs->count - 1 < 3) {
        struct runs ours;
        ours.count = runs->count;
        ours.offset = runs->offset;
        for (uint32_t k = 0; k < 3; k++) {
            ours.run[k] = runs->run[k];
            if (k < runs->count && ours.run[k].list == factory + FILM_4K && ours.run[k].count == state.film_factory) {
                ours.run[k].list = state.film;
                ours.run[k].count = count;
            }
        }
        return repair_frame(picture, place, &ours);
    }
    return repair_frame(picture, place, runs);
}
