/* Which tracking follows: the hooks of the firmware end here and go on to the one chosen in the menu, or to none. See docs/port.md. */
#include "follow.h"

#define CHOICE      (*(const volatile uint8_t *)0x119357c)          /* menu/: 1 is WIDE/TRACKING chosen by hand, anything else ULTRATRACK; the original firmware leaves 0 */
#define DRIVE       (*(const volatile uint8_t *)0x119f25c)          /* the drive dial as the menus see it */
#define MOVIE       0x2c
#define AREA_MODE   (*(const volatile uint8_t *)0x1cfb272)          /* frame task: the area mode, the follower's kind comes from it */
#define MOVIE_VIEW  (*(const volatile uint8_t *)0x1cfb269)          /* frame task: live view of a movie */

extern volatile uint32_t one_box;       /* follow.ld. 1: one box, which ultratrack/square/ draws as UltraTrack's square; 0: the group. The firmware's own switch for it lies among the factory
                                           adjustments, which the camera has only once, so its five readers are led to this one instead (hook_one_box) and nothing is written there */
extern volatile uint32_t square_side;   /* ultra.h; its middle 0: no place yet, so the ui draws the start point's still frame instead (hook_moving) */
#ifndef ORIGINAL
#define ORIGINAL -1                     /* tests: the entry, 0 or 1, that is Fuji's untouched tracking */
#endif

static const struct tracking *const entries[2] = { ORIGINAL == 0 ? 0 : &improved, ORIGINAL == 1 ? 0 : &ultratrack };
struct shared shared;
static struct {
    uint32_t press_seen, started;       /* time * 2 + 1 of the press the choice belongs to; there was one */
    const struct tracking *use;         /* none: the original alone */
} own;

int movie(void) { return DRIVE == MOVIE || MOVIE_VIEW == 1; }

enum { GAP = 250 };                     /* ms: the most that the time between two results counts in the follower's clock */

/* For the choice of the focus points (wait.c): how sure the follower is of this frame. */
static void tell(void)
{
    static uint32_t last;
    const uint32_t time = ((volatile struct message *)MESSAGE)->time, passed = time - last;
    last = time;
    shared.clock += passed < GAP ? passed : GAP;
    shared.told[shared.told_count % TOLD] = time << 1 | (shared.sure && !shared.missed);
    __asm__ volatile("dmb ish" ::: "memory");           /* the other core sees the word before the count */
    shared.told_count++;
}

/* May ours follow this start? Fuji's own does in the entry left to it, in the other area modes, with a face, and in a movie. */
static int ours(const volatile struct message *m)
{
    return own.use && m->kind == WIDE_TRACKING && !m->face && !movie();
}

static int begin(volatile struct message *m)
{
    const uint32_t press = shared.pressed, pressed = !own.started || press != own.press_seen;
    if (pressed) {                              /* the choice holds from a press to the next */
        shared.choice = CHOICE != 1 || single();
        own.use = entries[shared.choice];
        own.started = 1;
        if ((int32_t)((press >> 1) - m->time) << 1 <= 0)        /* a press that came after this message belongs to the next one */
            own.press_seen = press;
    }
    if (!ours(m))
        return 0;
    m->size = 0;                                /* else the original goes to a smaller working image for a large subject, and ours know only the one 320 wide */
    if (m->wide && m->small) {                  /* the copy of the working image, which empties the cache, comes later */
        flush_cache(m->wide, 320 * 240 * 2);
        flush_cache(m->small, 160 * 120 * 2);
    }
    const int new = pressed || !shared.active;
    if (new)
        shared.size = AS_PRESSED;
    if (new)
        for (uint32_t *p = own.use->state, n = own.use->bytes / 4; n; n--)
            *p++ = 0;
    int32_t at[2] = { m->x, m->y };
    if (!own.use->start(new, at))
        return 0;
    m->x = at[0];
    m->y = at[1];
    return 1;
}

void keep_following(uint8_t *code)
{
    if (FOLLOWER->lost > GIVE_UP)
        FOLLOWER->lost = GIVE_UP;               /* else the result has no area */
    if (*code == 2)
        *code = 1;                              /* else the frame task starts the follower anew, on the last point */
}

/* The start message has been copied (0x18936b8). */
void on_start(void)
{
    copy_chase_message();
#if SINGLE
    single_start((volatile struct message *)MESSAGE);
#endif
    shared.active = begin((volatile struct message *)MESSAGE);
    shared.followed = own.press_seen;
    one_box = shared.active && own.use == &ultratrack && !single();
#if SINGLE
    single_started(shared.active);
#endif
    if (shared.active)
        tell();
#if MEASURE
    start_measured();
#endif
}

/* Before the original's search in a frame (0x189d91c). Not 0: leave it out. */
int before_search(struct follower *f, struct areas *a, uint8_t *parameters)
{
    PART(REST);
    return shared.active ? own.use->before(f, a, parameters) : 0;
}

/* Every way through the original's search ends here (0x189e1e0). */
void after_search(struct follower *f, struct areas *a, uint8_t *parameters)
{
    if (shared.active)
        own.use->after(f, a, parameters);
}

/* After the search, before its result is sent (0x1894648). */
void after_frame(uint8_t *code)
{
#if MEASURE
    frame_measured(shared.active);
#endif
    if (shared.active)
        own.use->result(code), tell();
#if SINGLE
    single_frame();
#endif
}

/* Frame task, message 0x1655: a new press. */
void on_press(void)
{
    copy_frame_message();
#if SINGLE
    single_press();
#endif
    shared.pressed = clock_ms() << 1 | 1;
    square_side = 0;                            /* the last press's until now. The follower is off and has finished its frame: 0x1656 waits for that */
    one_box = CHOICE != 1 && entries[1] && AREA_MODE == 5 && !movie();      /* the first boxes come before the follower's start, which has the last word */
#if MEASURE
    press_measured();
#endif
}

/* Frame task, message 0x1658, which only comes after a focus scan. 0: ignore it. While the subject is lost nothing is gained by a start. */
int on_rescan(void)
{
    copy_frame_message();
    if (!shared.active)
        return 1;
    if (shared.missed || TASK_STATE != 2)
        return 0;
    shared.rescanned = clock_ms() << 1 | 1;
    return 1;
}
