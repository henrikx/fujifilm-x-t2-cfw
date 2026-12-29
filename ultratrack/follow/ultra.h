/* UltraTrack, the camera code of ultratrack/sim/rebuild/ (ultratrack/docs/ultratrack.md): its building blocks. Integers only, equal to the Python
   to the last bit when that is given pictures in the camera's 4:2:2. Places are 1/16 pixel (SUB) of the 640x480 image, costs 1/256 of "as unlike as chance",
   light 1/4096 (UNLIT). Everything runs in the follower's task, so nothing is entered twice and tables are static. */
#include "follow.h"

enum { SUB = 16, UNLIT = 1 << 12,
       W320 = 0, W160, W80, W40, LEVELS,        /* the reduced pictures: 320 >> level wide */
       ROWS_320 = 2 * ROWS, ROWS_80 = 52, ROWS_40 = 26 };       /* that hold the picture, at 3:2; 16:9 has fewer */

/* Division that rounds down, as in Python; b > 0. */
static inline int floor_div(int a, int b)
{
    const int q = a / b;
    return q - (a < q * b);
}
static inline int max(int a, int b) { return a > b ? a : b; }
static inline int min(int a, int b) { return a < b ? a : b; }
static inline int farther(int x, int y) { return max(away_from_zero(x), away_from_zero(y)); }

/* ultra_scene.c: the pictures, how the scene moved, the light */
extern struct pyramid { const uint8_t *at[LEVELS]; int32_t top[LEVELS], end[LEVELS], left[LEVELS], right[LEVELS], band, side; } pyramid;    /* 4:2:2; rows top to end - 1
                                                   and columns left to right - 1 hold the picture; what is black above and below, and at the sides, of 640 */
static inline int columns(int k) { return pyramid.right[k] - pyramid.left[k]; }
static inline int rows_of(int k) { return pyramid.end[k] - pyramid.top[k]; }
void open_pyramid(const uint8_t *const at[LEVELS], int shape);
struct shift { int32_t x, y, sure; };           /* 1/16 pixel */
enum { PLACES = 6 };                            /* so many of them must have detail for a movement */
extern struct scene {
    int32_t last, key, kx, ky;                  /* kept pictures, numbers from 1 on, 0 none: the last frame; an older one, and how far the content has moved since */
    struct { int32_t set, x, y, frames; } before;       /* the frame before an unclear one, the same, and in how many frames it was tried */
    int32_t skipped, places, noise, rich, sparse, torn, quality;      /* as in SceneMotion */
} scene;
void begin_scene(void);
void move_scene(const int32_t at[2], int bridge, struct shift *out);    /* the next frame; at may be 0 */
void relight_scene(int light);
void take_brightness(uint8_t to[ROWS_40 * 40]);
int vertex(const int32_t c[3]);
uint32_t nth(const uint16_t *v, int count, int n);

/* ultra_light.c */
extern uint8_t bright[2][ROWS_40 * 40];         /* the brightness of this frame, and of the one that the light is measured against */
extern int32_t bright_kept;                     /* the latter */
void keep_light(void);                          /* this frame is that from now on */
void measure_light(void);

/* ultra_look.c: how the subject looks, and where it is seen. Three areas around it, INNER 12 x 12 samples of the picture 320 wide, OUTER 20 x 20 of 160,
   FAR_OFF 9 x 9 of 80; the first two are compared in patches of 4 x 4. */
enum { INNER, OUTER, FAR_OFF, SCALES, PATCHES = 25,
       PACKED = 144 + 96 + 400 + 240 + 88 + 50 + 6 };
struct appearance {
    int32_t x, y, light;                        /* carried along by the scene; the light when it was taken */
    int32_t known[2];                           /* `stayed` is known, for the plain comparison and the loose one */
    int32_t scale[SCALES][2];                    /* contrast of brightness and colour, levels */
    uint8_t samples[3 * (14 * 14 + 22 * 22 + 11 * 11) + 1];             /* per area Y, Cb, Cr, with one sample more on every side */
    uint16_t stayed[2][9 + 25];                 /* cost of the patches where the scene carried them */
    int32_t made[SCALES], sum[SCALES];          /* the change of light `packed` holds the samples for, by area; 0 not made; their brightness added up */
    uint8_t least[SCALES], greatest[SCALES];    /* brightness in there. least > greatest: something does not fit into 8 bits */
    uint8_t packed[PACKED] __attribute__((aligned(8)));                     /* the samples in the order in which the vector unit wants them (pack() in ultra_look.c) */
};
extern int32_t picture_light;                   /* of this frame, since the press */
extern struct expected_place { int32_t x, y, vx, vy, prior, doubt; } expected;          /* where the subject should be in this frame, 1/16 pixel */
struct place_seen { int32_t total, first, recent, x, y; };                              /* cost with that of the distance, by the first look, by the recent one */
struct side_seen { int32_t cost, rest, x, y; };
void take_look(struct appearance *l, int x, int y, int light);
void carry_look(struct appearance *l, int dx, int dy);
void surface(struct appearance *l, int area, int x, int y, int rx, int ry, int loose, int32_t corner[2]);
void joint(struct appearance *l, int x, int y, int reach, int loose, uint16_t *to, int32_t corner[2]);
void look_around(struct appearance *first, struct appearance *recent, int x, int y, int reach, struct place_seen *out);
int far_places(struct appearance *first, struct appearance *recent, int rx, int ry, int side, int adrift, int32_t out[3][2]);
void partly(struct appearance *l, int x, int y, int reach, int strips, int u, int v, int both, struct side_seen *out);
int slipped(struct appearance *first, int cost, int x, int y, int seen, struct place_seen *out);
int left_behind(struct appearance *origin, int x, int y);
int unlike_look(struct appearance *l, int x, int y);
void cut_out(int level, int left, int top, int w, int h, uint8_t *to, int stride, int plane);

/* ultra_blob.c: the subject as a spot that stands out from its surroundings, by its difference from their mean (Blob), or by how much more often its tones occur in it
   (Tones, `toned`; there is one of these, its table is `tones`) */
enum { CELL = 2 * SUB, TONES = 1024, LARGEST_SPOT = 32 };       /* a sample of the picture 320 wide; the largest half size, samples */
struct blob {
    int32_t r, mass, dx, dy, even, every, rough, tone[3], toned, light;       /* r: half size, 0 none; dx, dy: from the place that is followed to its middle; rough: -1 not known;
                                                                           light: of the tones, when they were learned */
#if !FLOCK
    struct { int32_t x, y, time, vx, vy, count; } mate;                 /* another one like it, seen from it; count 0: none */
#endif
};
struct spot { int32_t x, y, mass, ring, core[2], merged; };             /* merged: with another one, its weight says nothing about the subject */
#if FLOCK                                       /* link.sh: several others are remembered, and its size and tone follow a bird that turns (ultratrack/docs/birds.md) */
enum { MATES = 6 };
extern struct flock {                           /* what goes with the spot, not with the tones */
    struct mate { int32_t x, y, time, vx, vy, count, mass; } mates[MATES];              /* the others like it, seen from it */
    int32_t n, least;                           /* so many; its half size at the press */
} flock;
void begin_flock(const struct blob *b);
int in_flock(uint32_t time);                    /* is there another one like the subject near it? */
#else
static inline void begin_flock(const struct blob *b) { (void)b; }
static inline int in_flock(uint32_t time) { return (void)time, 0; }
#endif
struct area { int32_t l, t, r, b; };            /* columns l to r - 1, rows t to b - 1 */
extern struct tones { uint16_t own[TONES], other[TONES], weight[TONES]; } tones;
void new_blob(struct blob *b, int x, int y, int most);
void new_tones(struct blob *b, int x, int y, const struct blob *spot);
int find_spot(struct blob *b, int x, int y, int reach, int u, int v, uint32_t time, struct spot *out);         /* (u, v): another place where it can be, or the same */
int spot_there(struct blob *b, int x, int y);
void learn_tones(struct blob *b, int x, int y, int seen);
void took_spot(struct blob *b, const struct spot *s);

/* ultra_press.c: what a half press means */
struct grain { int32_t r, usual, x, y, dx, dy; };               /* something small with more detail than all around: half size, 0 none; how much more; where; from there to the
                                                                   place that is followed */
void press_spot(struct blob *b, struct grain *g, int32_t at[2]);
int find_grain(const struct grain *g, int x, int y, int reach, int least, int32_t to[2]);

/* ultra_square.c: the square on the screen */
enum { USUAL = 30 };                            /* its side if nothing says how large the subject is */
extern struct square { int32_t wide, x, y, vx, vy, time, placed, ux, uy, start; } square;      /* its side now and at the press, 1/16 pixel; 1/256 pixel, 1/4096 pixel per ms, 1/256 pixel in 16 ms */
extern volatile uint32_t square_side;           /* where the square's hook reads it, in one word: bits 0 to 7 half of its side, 8 it is not sure, 10 to 20 and 21 to 31 its middle, 1/2 pixel; 0: not
                                                   known */
int square_size(int spot, int grain);
void begin_square(int side);
void move_square(uint32_t time, const int32_t at[2], const int32_t shift[2], int seen, int size);      /* size: of the subject against the press */

/* ultra.c: the order and the rules */
enum { LOCKED, ANCHORED, SEARCHING };           /* seen; held by the scene; not seen for a while */
#define LENS_NOW    (*(const volatile int16_t *)0x11830a6)      /* the lens's place; larger is nearer */
#define ZOOM        (*(const volatile int16_t *)0x1d0348c)      /* the zoom's step at the last measurement by phase; a record's +0x22. The one at 0x1b47b9e is only that of a scan */
struct grown {                                  /* ultra_grown.c: how large the subject is against the press, AS_PRESSED */
    int32_t total, rate, base, taken, detail, mean, time, missed, steady, wants, cost, fits, off[2];        /* as in class Size */
};
extern struct blurred { int32_t soft, behind, again, near, heard, tried, full, full_mean, found[4]; } blurred;         /* the rest of it, there with AFTER_BLUR=1 only: a use without `if (AFTER_BLUR)` doesn't link */
struct tracker {
    int32_t shown[2], state;                    /* the result of a frame, inside the picture, 1/16 pixel. All times in ms, movements in 1/16 pixel a frame */
    int32_t at[2], v[2], u[2];                  /* the place; the subject's own movement; the one in the picture */
    int32_t steady[2], course[2];               /* the own one over the last frames; in 1024 ms */
    struct { int32_t at[2], set; } ahead, ghost, trial;         /* where it is if it went on like that; if the spot was none; where a spot has to show that it moves like it */
    int32_t time, dt, gap, lit_at, lit[2], lit_seen, middle, agreed, still, walked, part, whole, adrift, known, unseen, seen_at, pressed, tried, gone, sure_at, own, turned, renewed, changed, kept_for, slow, shift[2], plain;    /* as in Tracker */
    int32_t started, mean, running;             /* a frame was there; brightness of the last one that showed something; a picture was followed in this frame */
    struct appearance *origin, *first, *recent; /* 0: no press yet */
    struct blob blob, tones;
    struct grain grain;
    int32_t learned, known_at;                  /* the size at which the looks were taken, and the first one */
    struct grown size;
};
extern struct tracker tracker;
int large(const int32_t v[2]);
void begin_tracker(int x, int y);
void step_tracker(uint32_t time);

void begin_size(void);
int size_known(int x, int y, int seen, int small);   /* after each frame. seen: the subject is surely there; small: it is less than most of the look. Is its size known in this one? */

/* ultra_size.c: is the subject larger or smaller than when the focus was held? */
void size_signal(uint32_t time);
uint8_t *read_as(int level, int x, int y, int wide, int high);
int detail_in(const uint8_t *rows, int *mean);
uint32_t unlike_rows(uint8_t *rows, int mean, int detail, const uint8_t *kept, int kept_mean, int kept_detail);

/* ultra_pixels.c: the loops over pixels, plain and NEON */
void detail_of(const uint8_t *from, int stride, int w, int rows, int8_t *to);
uint32_t sum_of_sizes(const int8_t *a, int stride, int w, int h);
uint32_t cut_difference(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap);
uint32_t cut_difference_apart(const int8_t *a, const int8_t *b, int stride, int w, int h, int cap);

void unpack_row(const uint8_t *row, int n, uint8_t *to, int plane);
struct samples {                                /* of a look, as they would be in this light */
    int32_t n, patches, loose, cap;             /* loose: at the lowest and the highest, which differ */
    uint32_t noise, per_contrast;               /* 256 a level; 2^32 / contrast */
    int32_t least, greatest;                    /* brightness; that and `packed` as in struct appearance */
    const uint8_t *packed;                      /* 0: only the others are there */
    int16_t luma[2][400], colour[2][2][100];    /* where `packed` is not used */
};
/* The cost of the patches at the places `from` to `to` - 1 of a row. window: the left top sample of place 0, planes of 4:2:2, every second column of the colours if s->packed;
   odd: place 0 is the second of two that share their colours; off: how much brighter the picture is there; costs: place 0's, writes up to 7 more behind the last */
void compare_places(const struct samples *s, const uint8_t *window, int stride, int plane, int odd, int from, int to, const int8_t *off, uint16_t *costs);
void every_second(uint8_t *row, int n);                                                 /* of n samples, side by side */
void next_columns(uint16_t *column, const uint8_t *more, const uint8_t *less, int n);   /* column += more - less */
/* The weighted means of the patches at n places, each at most `most`; `most` and `weights` hold MOST_PATCHES, 0 behind the last */
enum { MOST_PATCHES = 28, WIDEST_FAR = 65 };
void weigh_places(const uint16_t *costs, int n, int patches, const uint16_t *most, const uint16_t *weights, uint16_t *to);

/* Sums and means of (2 * radius + 1)^2 samples of the picture 320 wide, cut off at a window; everything is indexed by the column in the picture. */
enum { WIDEST = 3 * LARGEST_SPOT, COLUMNS = 336, ASIDE = WIDEST + 16 };
struct around {
    int32_t radius, from, to, first, end;       /* the columns that are wanted, and those that count for them */
    int32_t per_row;                            /* the mean is sum * per_row >> 31, that is by the number of rows, * per[column] >> 31 */
    int32_t per[COLUMNS];
    uint16_t column[3][ASIDE + COLUMNS + ASIDE];        /* sums of the rows, column 0 at ASIDE; 0 outside first to end - 1 */
    int16_t off[3][COLUMNS];                    /* difference of the samples of this row from the mean around them */
};
void add_rows(struct around *a, const uint8_t *more, const uint8_t *less);
void difference_row(struct around *a, const uint8_t *row);
struct tone_scale { int16_t tone[4]; int32_t every, most, up; uint32_t per; };         /* tone is not used if every is not 0; share = min(.., most) << up, * 256 * per >> 44 */
void weigh_row(const struct around *a, const struct tone_scale *t, uint16_t *to);       /* to: the first column's */
int size_row(const struct around *a, int from, int to, uint8_t *sizes);
uint32_t sum_of_bytes(const uint8_t *p, int n);
void weigh_sizes(const uint8_t *sizes, int n, const struct tone_scale *t, uint16_t *to);
struct best_place { int16_t price, good, x; };
struct row_search {
    const uint16_t *sums;                       /* weight per column in the rows of the box, column 0's; 0 beside the picture */
    int32_t r, mass, reach, limit, nearest;     /* half size of the box, the usual weight in it; samples: from there on a full box is worth half, farther off than limit nothing; a
                                                   column to look at first */
    uint16_t down[2], across[2][COLUMNS];       /* how far this row, and each column, is from the two places where it is expected, 1/16 pixel */
};
enum { SIZE_W = 24, SIZE_H = 20, SIZE_WIDE = SIZE_W + 4, SIZE_HIGH = SIZE_H + 4, STRIP = SIZE_H * SIZE_WIDE };              /* samples of the look in ultra_size.c and ultra_grown.c, and of the picture it is shifted over; in the look's rows with those beside it */
uint32_t unlike_patches(const uint8_t *window, const uint8_t *look, int most);                  /* 32 times the sum of the differences in the 15 patches of 8 x 4, each at most `most`, at the
                                                                                                   best of the 5 x 5 places of the window, + which one that is. Both have rows of SIZE_WIDE */
void add_weights(uint16_t *sums, const uint16_t *more, const uint16_t *less, int n);    /* sums += more - less; either may be 0 */
void best_in_row(const struct row_search *s, int from, int to, struct best_place *best);        /* if one of these columns is better than `best`, or as good and further left */
uint32_t centre_row(const uint16_t *p, int n, uint32_t *across);                        /* the sum of n weights; adds each times its place to *across */
void smooth_tones(uint32_t *often);                                                     /* times 64, spread a little to the neighbours: steps of 64, 8 and 1 */
void number_row(const uint8_t *row, int from, int to, uint16_t *numbers);               /* numbers: column 0's */
void fine_row(const uint8_t *above, const uint8_t *row, const uint8_t *below, int plane, int n, uint16_t *to);

/* Working memory of one step, of no meaning after it. */
enum { PRESS_SIDE = 2 * (40 + 4 * 8 + 3) + 1, WINDOW_ROWS = 49, WINDOW = 112, BEFORE = 16 };           /* unpack_row() writes up to 1 sample before the place and 15 after it */
extern union scratch {
    uint16_t shifts[23][47];
    struct {
        uint16_t inner[33 * 33 * 9 + 8], outer[19 * 19 * 25 + 8];       /* costs: per row, place, patch. FAR_OFF is in inner too */
        uint16_t inner_sum[33 * 33], outer_sum[19 * 19], first[33 * 33], recent[33 * 33], far[41][72];
        uint8_t window[3][WINDOW_ROWS][WINDOW];
    } look;
    struct {
        uint16_t weight[ROWS_320][320 + 8];     /* 0 to 256, by row from the first of the picture on and column */
        uint32_t often[2][TONES];
    } spot;
    struct {
        union { uint32_t sums[(PRESS_SIDE + 1) * (PRESS_SIDE + 1)], planes[3][66 * 66]; };
        union { uint16_t means[PRESS_SIDE][PRESS_SIDE], tones[66 * 66][3]; };
    } press;
    struct {
        uint8_t window[SIZE_HIGH * SIZE_WIDE], look[SIZE_H * SIZE_WIDE], spare, near[3][42][64];
    } size;
} scratch;
