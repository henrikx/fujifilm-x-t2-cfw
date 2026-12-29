/* Camera code of ultratrack/sim/guard.py for the X-T2 4.41: the improved Wide/Tracking around the original follower. Integers only.
   Places are pixels of the 640x480 image, as in Python, in 1/256 (PIXEL). Differences and shares are in 1/65536, brightness in patches in 1/128 of a level.
   Everything but the two message hooks runs in the follower's task (0x50), so nothing is entered twice. */
#include <stdint.h>

enum { PLAIN = 1 << 13,                 /* gain of unchanged light */
       ONE = 1 << 16,
       PIXEL_BITS = 8, PIXEL = 1 << PIXEL_BITS,
       ROWS = 106 };                    /* of the 160x120 picture inside the bands of 3:2; 16:9 has 89 */
#define SHARE(x) ((uint32_t)((x) * ONE + .5))

/* picture.c: this frame's picture, the movement since the last one and the light since the press */
struct picture {
    const uint8_t *wide, *small;        /* 320x240 and 160x120, 4:2:2: Y0 Y1 Cb Cr */
    int32_t band, side;                 /* black rows above and below, black columns left and right, 640 wide */
    uint8_t (*luma)[160];               /* brightness of `small`, from the first row that is not black */
};
extern struct picture picture;
extern struct light {
    uint32_t have;                      /* there is an older picture */
    uint32_t level;                     /* brightness against the start, 1/65536 */
    int32_t shift[2], before[2];        /* movement in this frame and in the one before */
    int32_t back[2];                    /* what must be added to the movement of earlier frames: it was none */
    uint32_t unsure;                    /* an empty picture, or one whose movement may be measured wrongly */
} light;
void open_picture(const uint8_t *wide, const uint8_t *small, int shape);
void new_light(uint32_t time);
void trust_light(void);
void forget_picture(void);

/* look.c: how the subject looks, and where it is seen */
struct model {                          /* n x n pixels; the middle quarter weighs INNER */
    int32_t n;
    uint32_t mean[3], per_mean;         /* weighted sums of 1/128 levels; 2^45 / mean[0] */
    int16_t detail[256];                /* brightness against the mean */
};
struct look {
    int16_t patch[3][256];
    struct model large;                 /* at 320 wide; the 8 x 8 one at 160 is only made for the first look */
    uint32_t contrast, per_contrast;    /* 1/256 level; 2^48 / 22528 / contrast */
    uint32_t level;                     /* of the light when it was taken */
    uint32_t least, most;               /* gains allowed since, 1/8192 */
};
struct place { uint32_t difference; int32_t x, y; };
struct first_look { struct look look; struct model small; };
void take_patch(int16_t patch[3][256], int x, int y);
uint32_t contrast_of(const int16_t patch[3][256]);
void make_look(struct look *l);                 /* from l->patch */
void make_small(struct first_look *l);
void best(const struct look *l, int x, int y, int reach, struct place *out);
int scan(const struct first_look *l, int x, int y, int reach, int odd, struct place *out, int most);

void wake_vectors(void);                        /* hooks.S */
/* pixels.c */
void scale_detail(int16_t *to, const int16_t *detail, uint32_t gain, int count);
uint32_t compare_pixels(const uint8_t *p, int stride, const int16_t *detail, int mean, int n);

#define AT_INFINITY ((int (*)(int zoom, int))0xd1ce48)          /* the lens's place for infinity, by its zoom's step. The original's, which only reads the lens's data; ARM code and too far for a plain call */
struct lens { int32_t way, focal; };                          /* its way from infinity in its own units, larger is nearer; its focal length, 1/10 mm */
#if BOTH_SIDES
int way_in_picture(struct lens *lens, int place, int zoom);    /* ultra_size.c */
#endif
static inline int clamp(int v, int low, int high) { return v < low ? low : v > high ? high : v; }
static inline int away_from_zero(int v) { return v < 0 ? -v : v; }
uint32_t divide(uint64_t a, uint32_t b);        /* the result must fit */
uint32_t root(uint64_t v);

/* vote.c: how far the subject is, by its last readings */
enum { READINGS = 8, MEDIAN = 32 };     /* kept; the most that twice_median() takes */
struct reading { uint32_t time; int32_t distance; };            /* twice the distance */
struct vote { uint32_t count; struct reading seen[READINGS]; };
struct expected { int32_t at, way, ms, per; int64_t moved; };
int32_t twice_median(const int32_t *v, int n);
int32_t recent_distance(const struct vote *v);
void expect(struct expected *e, const struct vote *v, uint32_t time, int32_t depth, uint32_t enough);
int64_t misfit(const struct expected *e, int32_t twice);
void append_reading(struct vote *v, uint32_t time, int32_t twice);
void add_reading(struct vote *v, uint32_t time, int32_t twice);

/* the original's */
void copy_chase_message(void);
void copy_frame_message(void);
uint32_t clock_ms(void);
uint32_t follower_runs(void);         /* 1 from message 0x1655 to 0x1656 of the frame task: the focus is asked for */
void flush_cache(const void *at, uint32_t bytes);

/* the original's variables */
#define MESSAGE     ((const volatile struct message *)0x1c6dc00)   /* the task's copy of the start or frame message */
#define TASK_STATE  (*(volatile uint8_t *)0x1aaf2fc)                /* 2: following */
struct message {
    uint32_t other[9];
    const uint8_t *wide, *small, *half, *quarter;       /* +0x24 to +0x30: 320, 160, 80 and 40 wide */
    uint32_t more[2];
    uint8_t flags, face, some[3], kind; /* +0x3c; face +0x3d, kind +0x41 */
    uint8_t size, rest;                 /* +0x42: of the subject, percent, in a start after a focus scan; picks the working image */
    uint32_t time;                      /* +0x44, ms */
    int32_t x, y;                       /* +0x48: where a start begins */
};
struct follower {                       /* 0x1c759dc */
    int32_t size[2];                    /* working image */
    int32_t other[6];
    uint32_t score;                     /* +0x20: of the last search */
    int32_t others[43];
    int32_t shift[2];                   /* +0xd0: start of the search, from the last match, working pixels */
    int32_t more[77];
    int32_t lost;                       /* +0x20c: frames without a match; stays 0 in frame task modes 7 and 8 */
};
#define FOLLOWER    ((struct follower *)0x1c759dc)
struct areas { int32_t shown[8], last[4]; };    /* 0x1c75c74: 640 wide, twice; +0x20 the last match, left and top first, working pixels */
#define AREAS       ((struct areas *)0x1c75c74)
#define GIVE_UP     (*(const volatile uint16_t *)(*(const volatile uint32_t *)0x1c759d8 + 0xdc))     /* frames until the result says "given up" and has no area */
#define WIDE_TRACKING 2
static inline int picture_shape(void)           /* 1 16:9, 2 3:2, 3 1:1 */
{
    const uint32_t shape = *(const volatile uint32_t *)0x1c6dc14;       /* height, width */
    return shape == (16u << 16 | 9) ? 1 : shape == (1u << 16 | 1) ? 3 : 2;
}
void keep_following(uint8_t *code);             /* choose.c: a result without a match never says "given up" */
_Static_assert(__builtin_offsetof(struct message, kind) == 0x41 && __builtin_offsetof(struct message, x) == 0x48 && __builtin_offsetof(struct message, small) == 0x28, "message");
_Static_assert(__builtin_offsetof(struct follower, shift) == 0xd0 && __builtin_offsetof(struct follower, lost) == 0x20c && __builtin_offsetof(struct follower, score) == 0x20, "follower");

/* choose.c */
enum { TOLD = 64, READS = 32 };
enum { AS_PRESSED = 4096 };      /* the subject's size then */
struct shared {
    /* words that the frame task (0x3e) and the follower's task share; each has one writer */
    volatile uint32_t pressed, rescanned;       /* frame task: time * 2 + 1 of the last new press, and of the last start it asked for after a focus scan */
    volatile uint32_t missed;                   /* follower: no match on the last frame */
    volatile uint32_t sure;                     /* follower: the match looks like the subject as usual. For the choice of the focus points */
    volatile uint32_t active;                   /* follower: there is a look */
    volatile uint32_t choice;                   /* follower: the entry of the menu for this press, 0 WIDE/TRACKING, 1 ULTRATRACK */
    volatile uint32_t followed;                 /* follower: the value of `pressed` its start belongs to */
    volatile uint32_t told_count, told[TOLD];   /* follower: per frame its time * 2 + sure, a ring; one word each, so that it always belongs together */
    volatile uint32_t read_count;               /* AF task: readings so far of the follower's point at a match. Written after the reading itself */
    volatile struct { uint32_t time; int32_t distance, depth; } read[READS];    /* in the camera's units, larger is nearer; the depth of field of that record */
    /* The short search at the side. */
    volatile uint32_t held;                     /* AF task: the value of `pressed` while the focus is held on a subject at the side, else 0 */
    volatile uint32_t searched;                 /* AF task: short searches that are over, with or without a peak, and the lens is back: the size counts anew */
    volatile uint32_t asked, asked_count;       /* follower: the value of `pressed` when the subject seemed to have come nearer; how often. The count is written after it */
    volatile uint32_t clock;                    /* follower: ms, its own time, in which a silence is GAP long at most (in a burst it gets no pictures) */
    volatile uint32_t size;                     /* follower: how large the subject is against the press (ultra_grown.c); AS_PRESSED with another tracking than UltraTrack */
#if STRAIGHT
    volatile int32_t changed;                   /* follower: by how much it has become larger since the focus was last found at the side, 3/512. Written before `asked_count` */
#endif
};
extern struct shared shared;

/* single.c: UltraTrack in AF-S */
#if SINGLE
void single_result(const uint8_t *result);
void single_press(void);
int single(void);
void colour_measured(int32_t off, uint32_t depth, int searching);      /* AF task: the square's colour in AF-C */
int square_orange(void);
void single_start(volatile struct message *m);
void single_started(int ours);
void single_frame(void);
#else
static inline int single(void) { return 0; }
#endif

/* A tracking: what is done around the original's follower while it follows. choose.c picks one at each press and calls it; all in the follower's task. */
struct tracking {
    int (*start)(int new, int32_t at[2]);       /* the start message is there. new: a press, `state` is cleared. at: where to begin, may be changed. 0: the original alone */
    int (*before)(struct follower *f, struct areas *a, uint8_t *parameters);        /* before the original's search in a frame. Not 0: leave it out */
    void (*after)(struct follower *f, struct areas *a, uint8_t *parameters);        /* after it, on every way */
    void (*result)(uint8_t *code);              /* before the result is sent: 0 found, 1 no match, 2 given up */
    void *state;                                /* cleared at each press; everything else keeps what it has */
    uint32_t bytes;
};
int movie(void);
void frame_measured(uint32_t ours);             /* ../../measure/measure.c, from here on: only in the build that measures */
void start_measured(void);
void press_measured(void);
void record_measured(uint32_t time);
void refusal_measured(void);
void hold_measured(void);
enum { PART_BEFORE, PART_SCENE, PART_SPOT, PART_LOOKS, PART_REST, PARTS };     /* of a frame: what the original does until we are asked; UltraTrack's; all else */
enum { PROBE_CLOCK, PROBE_L1, PROBE_WAIT, PROBE_AHEAD, PROBE_PICTURE, PROBE_WRITE, PROBES };
void part_measured(uint32_t part);
extern struct size_seen { uint32_t nearer; int32_t percent; uint32_t found; } size_seen;    /* ultra_size.c: searches asked for since the camera was switched on; the last size, 100: no change,
                                                                                              0: none yet. wait.c: searches with a peak that was taken */
#if MEASURE
#define PART(name) part_measured(PART_##name)          /* the time from here on is that of this part */
#else
#define PART(name) ((void)0)
#endif
enum { NO_READING = 100 };
void record_logged(int32_t x, int32_t lens, int32_t off);           /* ../../measure/focus_log.c, from here on */
void focus_logged(int what, int32_t code);
void phase_logged(uint32_t code);
void after_logged(uint32_t code);
const uint16_t *focus_text(uint32_t back);
enum { SCAN_FLAGS, SCAN_OUTPUT, SCAN_PICK, SCAN_OWN, SCAN_START, SCAN_END, SCAN_PEAK, SCAN_GOAL, SCAN_DEPTH, SCAN_TIME, SCAN_CENTER, SCAN_COUNT, SCAN_LONG, SCAN_LONG_2, SCAN_FIELDS,
       NOT_KNOWN = INT32_MIN };                 /* of a contrast scan: 1 there is a peak, 2 a short search of ours; where the original's tracker would send the lens; its pick and the follower's own
                                                   point, 0 to 24; where the scan began and the lens was at the end; the pick's place, the subject's before, a depth of field; the window's middle.
                                                   From focus_log.c: 1/100 s since the press, the number of the scan, and a bit for each point of the kind LONG, 13 and 12 */
void scan_logged(const uint8_t *candidates, const int32_t *field);
const uint16_t *scan_text(uint32_t row);
uint32_t scan_pages(void);
enum { NO_FILE = ~0u };
int to_card(void);                              /* ../../measure/card_log.c, from the menu's task. 1: written just now */
uint32_t card_file(void);                       /* the number of the last text written, NO_FILE if it was not, 0 there was nothing to write */
char *line_text(char *to, const char *s, const uint32_t *v);    /* ../../measure/measure.c */
char *pages_text(char *to);
/* the original's files, a queue of one task: at once back, `then` gets 0 or the error, and the handle or the bytes. how: 0 read, 1 new, 2 more at the end */
uint32_t open_file(void (*then)(uint32_t error, uint32_t file), char *name, uint32_t how);
void write_file(void (*then)(uint32_t error, uint32_t bytes), uint32_t file, uint32_t bytes, const void *data);
void close_file(void (*then)(uint32_t error), uint32_t file, uint32_t a, uint32_t b);
void drop_file(void (*then)(uint32_t error), uint32_t file);
void sleep_ms(uint32_t ms);
extern const struct tracking improved;          /* follow.c: the improved Wide/Tracking */
extern const struct tracking ultratrack;        /* ultra.c */
