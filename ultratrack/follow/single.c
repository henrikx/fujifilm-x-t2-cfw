/* UltraTrack in AF-S with single point (ultratrack/docs/ultratrack-af-s.md): the lens stands still, our square follows the subject while the focus is held, and once let go the focus
   point is moved to it, by the event of the focus lever. Nothing here asks for the focus. Only with LONG_FILE=1. All places read here are the firmware's own variables: no pointer of it is used. */
#include "ultra.h"

#define CHOSEN      (*(const volatile uint8_t *)0x119357e)      /* menu/: 1 is ULTRATRACK in the list of AF-S; the original firmware leaves 0 */
#define FOCUS_MODE  (*(const volatile uint8_t *)0x119f2bc)      /* of the menus: the focus switch and the AF mode in one */
#define POINT       ((volatile int8_t *)0x119f2e8)              /* column -12 to 12 and row -6 to 6, from the middle; up is more */
#define HALF        (*(const volatile uint8_t *)0x1193f76)      /* 1 while the shutter button is held */
#define AF_ON       (*(const volatile uint8_t *)0x121ac55)      /* 2 while held */
#define AF_ON_DONE  (*(const volatile uint8_t *)0x121a1d5)      /* 1 while AF-ON searches, 2 when that is over, also if it found nothing; 0 without AF-ON, a half press too */
#define IN_FOCUS    (*(const volatile uint8_t *)0x10c7600)      /* the last measurement: 2 in focus, 1 failed. Stays after letting go */
#define AF_LOCK     (*(const volatile uint8_t *)0x121ac56)      /* 2 while locked */
#define FACES       (*(const volatile uint8_t *)0x1daea7c)      /* that the focus was given: any at all are focused on, wherever the point is (face-detection/face-detection.md) */
#define MAGNIFIED   (*(const volatile uint8_t *)0x119f785)      /* 0 at rest, 3 in the magnified view, where a place is no focus point's */
#define EVENT_VALUE (*(const volatile uint32_t *)0x120d8a4)     /* what came with the event that the menus are at */
#define ASKED       ((volatile uint8_t *)0x1cf9cd0)             /* what the menus ask of the recording side: 0 the message, 1 what for, 11 the focus mode, 0 is MF */
enum { AF_S_SINGLE = 2, FOR_HALF_PRESS = 0, FOR_AF_ON = 10,     /* kinds of request */
       A_REQUEST = 0x3d, FOR_HALF = 0, FOR_PICTURE = 1, FOR_BUTTON = 16, MANUAL = 0, FOCUSING = 4 | 8,       /* in ASKED; of a request's word 2 */
       LEVER = 0x33, MARK = 0x5afe, LEVER_SETTING = 0x31b, LEVER_ON = 2, POINTS_SETTING = 0x34d, NOT_RUNNING = 0x11,
       STEP = 57344,                                            /* from point to point: 22.4 pixels, 1/2560 */
       NOT_MOVED = 11 * 256, REPEAT = 100, TRIES = 10, LATE = 5000, AGAIN = 300, FOLLOWS = 2, STOP_AGAIN = 200 };

/* the original's */
void give_result(uint8_t *result);
uint32_t request_kind(void);
void start_follower(void *then, void *found, int column, int row, int c, int d);        /* both only send a message to the frame task */
void stop_follower(void *then);
uint32_t end_follower(void);
uint32_t setting(uint32_t number, uint32_t a);
uint32_t all_points(uint32_t number);           /* 1 with 325 points, 0 with 91 */
void send_event(uint32_t event, uint32_t value);
uint32_t pass_on(void);
void tell_focus(uint32_t first, uint32_t second);
void send_request(uint32_t message, uint32_t *request, uint32_t bytes);
void way_of_point(uint32_t key, int8_t *x, int8_t *y, uint8_t *stopped, uint32_t by);

static struct {
    volatile uint32_t on;                       /* 1 from our start in the frame task, FOLLOWS once the follower has it */
    volatile uint32_t starting;                 /* the next start is ours */
    volatile uint32_t ended, kept;              /* when the firmware ended the lock, ms, | 1; it did, but AF-L holds it */
    volatile uint32_t resume;                   /* the next start goes on where the square was */
    volatile uint32_t known;                    /* first and last are there */
    volatile uint32_t pending;                  /* the point is to be moved */
    volatile uint32_t seen, stopped;            /* the clock when AF-L was last seen to hold, and at the last word to the follower to stop */
    volatile uint32_t magnified;                /* during this lock: the point stays */
    volatile uint32_t metered;                  /* the last half press came while AF-ON held the focus: it only meters, and its pictures don't focus */
    uint32_t tries, tried, again, since;        /* the clock at the last try, at the last start anew, when it was let go */
    volatile int32_t from[2], origin[2], first[2], last[2];     /* the point at the start; where that is, and the square at first and now, 1/256 pixel */
} s;

static int held(void) { return HALF == 1 || AF_ON == 2 || AF_LOCK == 2; }

static void begin_following(void)
{
    s.starting = 1;
    start_follower(0, 0, 12 + s.from[0], 6 - s.from[1], 0, 0);
}

/* AF task: a request's result has gone to the camera. */
void single_result(const uint8_t *result)
{
    const uint32_t kind = request_kind();
    if (result[2] || (kind != FOR_HALF_PRESS && kind != FOR_AF_ON) || FOCUS_MODE != AF_S_SINGLE || CHOSEN != 1 || MAGNIFIED || movie() || !held())
        return;
    s.on = s.pending = 0;
    if (follower_runs() == 1)                   /* focused anew, on the point: so is what is followed */
        stop_follower(0);
    s.ended = s.kept = s.resume = s.known = s.magnified = 0;
    if (FACES)
        return;                                 /* all Fuji's then: the start would be its own follower's, on the face */
    s.from[0] = POINT[0];
    s.from[1] = POINT[1];
    begin_following();
}

/* The two other places that give a result (0x176e144, 0x1771c00), of requests that are not continuous AF's: on_result() has the ones it knows. */
void on_single_result(uint8_t *result)
{
    give_result(result);
    single_result(result);
}

static int metering(void) { return s.metered && FOCUS_MODE == AF_S_SINGLE; }

/* The recording side has taken over what the menus ask for (0x163fe00), and goes on. A half press while AF-ON holds the focus, with SHUTTER AF on, would focus anew at the point, which is still where
   he began. It is made one of manual focus, for this request alone: Fuji's own way to meter without focusing (0x163ff80), and so are its pictures. The same goes for AF-ON itself when it is asked for
   again after a picture, still held: at a new press it is not yet noted as held. No setting is changed: the byte is written at each request. */
uint32_t on_ask(void)
{
    const uint32_t what = ASKED[1];
    if (ASKED[0] == A_REQUEST) {
        if (what == FOR_HALF || what == FOR_BUTTON)
            s.metered = AF_ON == 2 && AF_ON_DONE == 2 && IN_FOCUS == 2 && (s.on || s.starting) && !s.ended && CHOSEN == 1 && !MAGNIFIED && !movie();
        if (metering() && (what == FOR_HALF || what == FOR_BUTTON || what == FOR_PICTURE))
            ASKED[11] = MANUAL;
    }
    return pass_on();                           /* who asked looks at the answer */
}

/* It starts on a request without focusing (0x1640004) by telling that nothing is in focus: here AF-ON's still is, so the square stays green, and the shutter may be released with priority on FOCUS. */
void on_no_focus(uint32_t first, uint32_t second)
{
    if (!metering())
        tell_focus(first, second);
}

/* ... and sends the request to the AF task (0x1730030). For AF-ON the firmware doesn't look at the focus mode: the parts are left out here, as it does itself with adjustment 0x57e5 at 2. */
void on_send(uint32_t message, uint32_t *request, uint32_t bytes)
{
    if (metering() && ASKED[1] == FOR_BUTTON)
        request[2] &= ~FOCUSING;
    send_request(message, request, bytes);
}

/* AF task: the firmware ends the lock, but AF-L may have taken it over (0x178dfb0 when a button is let go, 0x1754364). */
uint32_t on_end(void)
{
    const uint32_t now = clock_ms();
    if ((s.on || s.starting) && AF_LOCK == 2 && FOCUS_MODE == AF_S_SINGLE) {
        s.seen = now;
        s.kept = 1;
        return NOT_RUNNING;
    }
    s.stopped = now;
    s.ended = now | 1;
    return end_follower();
}

/* Frame task: any new press. */
void single_press(void)
{
    s.on = s.starting;
    s.starting = s.pending = 0;
}

int single(void) { return s.on != 0; }

/* The follower's task: where it starts, 640x480. */
void single_start(volatile struct message *m)
{
    if (!s.on || m->face)
        return;
    m->kind = WIDE_TRACKING;
    for (int k = 0; k < 2; k++) {
        volatile int32_t *const at = k ? &m->y : &m->x;
        if (s.resume)
            *at = s.last[k] >> 8;
        else
            s.origin[k] = *at << 8;
    }
    s.resume = 0;
}

/* ... and whether ours follows. */
void single_started(int ours)
{
    if (s.on)
        s.on = ours ? FOLLOWS : 0;
}

/* The follower's task: after a frame. */
void single_frame(void)
{
    if (s.on != FOLLOWS || !square.placed)
        return;
    s.last[0] = square.x;
    s.last[1] = square.y;
    if (!s.known) {
        s.first[0] = square.x;
        s.first[1] = square.y;
        s.known = 1;
    }
}

/* The ui, whatever it draws: ends what the firmware doesn't. That is a lock AF-L had taken over, one let go before the frame task had our start (the firmware's end finds nothing running then), and one in
   which the view was magnified. */
static void end_ours(uint32_t now)
{
    if (MAGNIFIED)
        s.pending = 0;
    if (!s.on)
        return;
    const int lock = held() && FOCUS_MODE == AF_S_SINGLE;
    if (s.kept && lock)
        s.seen = now;
    else if (s.kept) {
        s.kept = 0;
        s.stopped = now - STOP_AGAIN;           /* at once */
        s.ended = s.seen | 1;                   /* or later, but then nothing was drawn: rather no move than a late one */
    }
    if (MAGNIFIED && !s.magnified) {
        s.kept = 0;
        s.stopped = now - STOP_AGAIN;
        s.ended = now | 1;
        s.magnified = 1;
    }
    if (s.on == FOLLOWS && s.ended && (!lock || s.magnified) && now - s.stopped >= STOP_AGAIN && follower_runs() == 1) {
        s.stopped = now;
        stop_follower(0);
    }
}

/* The ui, some 13 times a second in the shooting view, and again when it draws the frame of the focus point. Is our square to be drawn instead? */
int single_tick(void)
{
    const uint32_t now = clock_ms();
    end_ours(now);
    if (s.on == FOLLOWS && follower_runs() != 1) {
        if (!s.ended && s.known && held() && FOCUS_MODE == AF_S_SINGLE && !movie()) {   /* something else has stopped it, a burst */
            if (now - s.again < AGAIN)
                return 1;
            s.again = now;
            s.on = 0;
            s.resume = 1;
            begin_following();
            return 1;
        }
        s.on = 0;
        if (s.known && !s.magnified && farther(s.last[0] - s.first[0], s.last[1] - s.first[1]) > NOT_MOVED) {
            s.tries = 0;
            s.since = s.ended ? s.ended : now;
            s.tried = now - REPEAT / 2;         /* at the next drawing: the frame is drawn once more while playback comes up */
            s.pending = 1;
        }
    }
    if (s.pending && !held()) {
        if ((int32_t)(now - s.since) > LATE     /* after a long time in playback or a menu */
            || s.starting || FOCUS_MODE != AF_S_SINGLE || POINT[0] != s.from[0] || POINT[1] != s.from[1])
            s.pending = 0;                      /* moved, by us or by hand */
        else if (now - s.tried >= REPEAT) {
            s.tried = now;
            if (s.tries++ == TRIES)
                s.pending = 0;
            else
                send_event(LEVER, MARK);
        }
    }
    return s.on == FOLLOWS || s.pending;
}

/* The ui is about to draw the screen of this number (0x24c0378). With INFO OFF or the information display there is no frame but in the lock, so what is left to do is done here. Only in the views
   for shooting, by the table at 0x27865ac: elsewhere the event would be a key. Menus are 0xf7, playback 0xc9. */
void single_screen(uint32_t number)
{
    if (number - 1 < 0x42 || number - 0x47 < 0x20 || number - 0x79 < 0x17)
        single_tick();
    else
        end_ours(clock_ms());
}

/* The menus' task, 0x144de5c: is the lever on? For our event it is, once. */
uint32_t on_lever(uint32_t number, uint32_t a)
{
    if (EVENT_VALUE == MARK)
        return s.pending && !MAGNIFIED ? LEVER_ON : 0;
    return setting(number, a);
}

static int nearest_point(int from, int way, int coarse)
{
    const int step = STEP << coarse;
    return floor_div(from * STEP + way * 10 + step / 2, step) << coarse;
}

/* The menus' task, 0x154f9d8: where does the point go? The firmware's own limits for the frame's size count for ours too: it is asked for no step from our place. */
void on_place(uint32_t key, int8_t *x, int8_t *y, uint8_t *stopped, uint32_t by)
{
    if (EVENT_VALUE != MARK || !s.pending) {
        way_of_point(key, x, y, stopped, by);
        return;
    }
    s.pending = 0;
    const int coarse = !all_points(setting(POINTS_SETTING, 0)), old[2] = { POINT[0], POINT[1] };
    POINT[0] = clamp(nearest_point(s.from[0], s.last[0] - s.origin[0], coarse), -12, 12);
    POINT[1] = clamp(nearest_point(s.from[1], s.origin[1] - s.last[1], coarse), -6, 6);
    way_of_point(0, x, y, stopped, by);
    POINT[0] = old[0];
    POINT[1] = old[1];
}
