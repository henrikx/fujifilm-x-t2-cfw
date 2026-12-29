/* UltraTrack in AF-S with single point (ultratrack/docs/ultratrack-af-s.md): the lens stands still, our square follows the subject while the focus is held, and once let go the focus
   point is moved to it, by the event of the focus lever. Nothing here asks for the focus. Only with LONG_FILE=1. All places read here are the firmware's own variables: no pointer of it is used. */
#include "ultra.h"

#define CHOSEN      (*(const volatile uint8_t *)0x119357e)      /* menu/: 1 is ULTRATRACK in the list of AF-S; the original firmware leaves 0 */
#define FOCUS_MODE  (*(const volatile uint8_t *)0x119f2bc)      /* of the menus: the focus switch and the AF mode in one */
#define POINT       ((const volatile int8_t *)0x119f2e8)              /* column -12 to 12 and row -6 to 6, from the middle; up is more */
#define HALF        (*(const volatile uint8_t *)0x1193f76)      /* 1 while the shutter button is held */
#define AF_ON       (*(const volatile uint8_t *)0x121ac55)      /* 2 while held */
#define AF_ON_DONE  (*(const volatile uint8_t *)0x121a1d5)      /* 1 while AF-ON searches, 2 when that is over, also if it found nothing; 0 without AF-ON, a half press too */
#define IN_FOCUS    (*(const volatile uint8_t *)0x10c7600)      /* the last measurement: 2 in focus, 1 failed. Stays after letting go */
#define AF_LOCK     (*(const volatile uint8_t *)0x121ac56)      /* 2 while locked */
#define FACES       (*(const volatile uint8_t *)0x1daea7c)      /* that the focus was given: any at all are focused on, wherever the point is (face-detection/face-detection.md) */
#define MAGNIFIED   (*(const volatile uint8_t *)0x119f785)      /* 0 at rest, 3 in the magnified view, where a place is no focus point's */
#define EVENT_VALUE (*(const volatile uint32_t *)0x120d8a4)     /* what came with the event that the menus are at */
#define FRAME_SIZE  ((const volatile uint8_t *)0x119f2ea)       /* of the focus point, in points */
#define RECORDED    ((volatile int32_t *)(0x10cd5e4 + 0x1fa0 * *(const volatile uint32_t *)0x10c2fe0))      /* the recording side's own copy of the point, the one in use: column 12 + x, row 6 - y */
#define SENT        ((const volatile int32_t *)0x1cd92f4)       /* the same as the menus sent it last, in every mode. The recording side compares new settings with it and writes only what differs to its copy */
#define SENT_WHERE  (*(const volatile int16_t *)0x1cd92c2)      /* 0: it is at SENT, as always after the start */
#define FOCUSED_AT  ((const volatile int32_t *)0x118bbe8)       /* the same of the request that the AF task is at */
#define ASKED       ((volatile uint8_t *)0x1cf9cd0)             /* what the menus ask of the recording side: 0 the message, 1 what for, 11 the focus mode, 0 is MF */
enum { AF_S_SINGLE = 2, FOR_HALF_PRESS = 0, FOR_AF_ON = 10,     /* kinds of request */
       A_REQUEST = 0x3d, FOR_HALF = 0, FOR_PICTURE = 1, FOR_BUTTON = 16, MANUAL = 0, FOCUSING = 4 | 8,       /* in ASKED; of a request's word 2 */
       LEVER = 0x33, MARK = 0x5afe, LEVER_SETTING = 0x31b, LEVER_ON = 2, POINTS_SETTING = 0x34d, NOT_RUNNING = 0x11,
       STEP = 57344,                                            /* from point to point: 22.4 pixels, 1/2560 */
       NOT_MOVED = 11 * 256, REPEAT = 100, TRIES = 10, LATE = 5000, AGAIN = 300, FOLLOWS = 2, STOP_AGAIN = 200, SLIPS_IN = 50 };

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
uint32_t send_half(uint32_t *request);
uint32_t send_button(uint32_t *request);
void picture_settings(uint32_t *settings);      /* 7 words: what decides how the picture lies on the sensor */
uint32_t picture_places(const uint32_t *settings, uint32_t *places);                /* 0x58 bytes; 0 if that went well */
void picture_points(const uint32_t *places, uint32_t *columns, uint32_t *rows);     /* so many steps across the picture */
uint32_t within(int x, int y, uint32_t columns, uint32_t rows, uint32_t width, uint32_t height, int step_x, int step_y, int8_t *to_x, int8_t *to_y, uint8_t *stopped);  /* only calculates */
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
    volatile uint32_t asked;                    /* the clock when the menus last asked for a focus: HALF comes some ms later */
    volatile uint32_t put;                      /* the next request gets the place to[] */
    volatile uint32_t changed;                  /* the recording side may have another place than the menus: until even() has seen that it doesn't */
    volatile uint32_t taking;                   /* single_result() is at work: what tells whose the place is changes meanwhile */
    volatile uint32_t evened;                   /* the clock when even() last had something to do */
    volatile uint32_t room[2];                  /* columns and rows of the picture, at the last press: 1:1 has fewer */
    volatile uint32_t coarse;                   /* 91 points */
    volatile int32_t from[2], origin[2], first[2], last[2];     /* the point at the start; where that is, and the square at first and now, 1/256 pixel */
    volatile int32_t was[2];                    /* the menus' point at the start: another one than from[] after a press that came before the move (ultratrack/docs/ultratrack-af-s.md) */
    volatile int8_t to[2];                      /* our place at the recording side */
} s;

static int held(void) { return HALF == 1 || AF_ON == 2 || AF_LOCK == 2; }

/* The point is still to be moved for an earlier lock. */
static int ahead(void) { return s.from[0] != s.was[0] || s.from[1] != s.was[1]; }

/* Our place to the recording side. The mark first: whoever looks in between sees that there may be something of ours. */
static void record(void)
{
    volatile int32_t *const at = RECORDED;      /* one of two, and they may change over in the middle */
    s.changed = 1;
    at[0] = 12 + s.to[0];
    at[1] = 6 - s.to[1];
}

static int by_him(void) { return POINT[0] != s.was[0] || POINT[1] != s.was[1]; }

static int ours(void) { return FOCUS_MODE == AF_S_SINGLE && CHOSEN == 1 && !MAGNIFIED && !movie() && !by_him() && !s.magnified; }

/* So long after letting go that nothing is moved any more: playback, a menu. When AF-L was let go is only known to the ui: before it has looked, it counts from when it was last seen to hold. */
static int late(uint32_t now) { return (int32_t)(now - (s.pending ? s.since : s.ended ? s.ended : s.kept && !held() ? s.seen : now)) > LATE; }

/* May our place stand at the recording side? Only from letting go to the move, and in a lock that began before it: also while the next one takes over from that. */
static int owed(uint32_t now) { return ours() && !late(now) && (s.taking || s.pending || ahead() || ((s.on || s.starting) && (s.ended || s.kept))); }

/* In every other case it gets what the menus sent last. They don't do it themselves: settings in which the point is the same as before leave our place where it is, also with a new focus mode. New settings
   begin as a copy of the ones in use, so ours may slip into them while this is done: the mark goes only when it is looked at anew some time later and nothing is left. */
static void even(void)
{
    volatile int32_t *const at = RECORDED;
    if (SENT_WHERE)
        return;
    s.changed = 0;                              /* before looking: the AF task may come with a new place of ours right after */
    const uint32_t now = clock_ms();
    const int32_t column = SENT[0], row = SENT[1];
    if (at[0] != column || at[1] != row) {
        s.changed = 1;
        s.evened = now;
        at[0] = column;
        at[1] = row;
    } else if (now - s.evened < SLIPS_IN)
        s.changed = 1;
}

static void stay(void)
{
    s.from[0] = s.was[0];
    s.from[1] = s.was[1];
    s.pending = 0;                              /* last: the ui may look in between */
    if (s.changed)
        even();
}

static int recomposed(void) { return s.known && farther(s.last[0] - s.first[0], s.last[1] - s.first[1]) > NOT_MOVED; }

static int nearest_point(int from, int way, int coarse)
{
    const int step = STEP << coarse;
    return floor_div(from * STEP + way * 10 + step / 2, step) << coarse;
}

/* The point nearest to where the square last stood, k: 0 the column, 1 the row. */
static int subject(int k)
{
    if (!recomposed())
        return s.from[k];
    return clamp(nearest_point(s.from[k], k ? s.origin[1] - s.last[1] : s.last[0] - s.origin[0], s.coarse), k ? -6 : -12, k ? 6 : 12);
}

/* ... and with the firmware's own limits for the frame's size and the picture's shape, in to[]. Any task: the shape is from the press, the rest is only calculated. */
static void place(uint8_t *stopped)
{
    int8_t x, y;
    *stopped = 0;
    within(subject(0), subject(1), s.room[0] ? s.room[0] : 24, s.room[1] ? s.room[1] : 12, FRAME_SIZE[0], FRAME_SIZE[1], 0, 0, &x, &y, stopped);
    s.to[0] = x;
    s.to[1] = y;
}

/* The menus' task, at each press and before the move: the grid, and how far the points go, as 0xc1d8b0 asks for it. */
static void grid(void)
{
    uint32_t settings[7] = { 0 }, places[0x58 / 4] = { 0 }, columns = 24, rows = 12;
    s.coarse = !all_points(setting(POINTS_SETTING, 0));
    picture_settings(settings);
    if (!picture_places(settings, places))
        picture_points(places, &columns, &rows);
    s.room[0] = columns;
    s.room[1] = rows;
}

/* May the point be moved to the subject? */
static int movable(void) { return ours() && (recomposed() || ahead()); }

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
    s.taking = 1;                               /* the ui may draw at any time */
    s.on = s.pending = 0;
    if (follower_runs() == 1)                   /* focused anew, on the point: so is what is followed */
        stop_follower(0);
    s.ended = s.kept = s.resume = s.known = s.magnified = 0;
    const int there = s.changed && !FACES && FOCUSED_AT[0] == 12 + s.to[0] && FOCUSED_AT[1] == 6 - s.to[1];
    for (int k = 0; k < 2; k++) {
        s.was[k] = POINT[k];
        s.from[k] = there ? s.to[k] : POINT[k];
    }
    s.taking = 0;
    if (FACES) {
        stay();
        return;                                 /* all Fuji's then: the start would be its own follower's, on the face */
    }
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
        if (s.put && (what == FOR_HALF || what == FOR_BUTTON)) {
            s.put = 0;
            record();
        } else if (s.changed && !owed(clock_ms()))
            even();                             /* nothing was drawn since: in every focus mode */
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
    if (s.on && AF_ON != 2 && movable()) {      /* the live view measures there from now on: a press that comes before the move needs no measurement of its own (before_asking()) */
        uint8_t stopped;
        place(&stopped);
        record();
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
    if (MAGNIFIED && s.pending)
        stay();
    if (s.changed && !owed(now))
        even();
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
    int over = 0;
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
        over = 1;
    } else if (s.on != FOLLOWS && !s.starting && !s.pending && ahead() && !held() && now - s.ended >= STOP_AGAIN && follower_runs() != 1) {   /* let go before the follower had begun */
        s.on = 0;
        over = 1;
    }
    if (over) {
        if (s.magnified || !(recomposed() || ahead()))
            stay();
        else {
            s.tries = 0;
            s.since = s.ended ? s.ended : now;
            s.tried = now - REPEAT / 2;         /* at the next drawing: the frame is drawn once more while playback comes up */
            s.pending = 1;
        }
    }
    if (s.pending && held())
        s.since = now;                          /* a press that has not found the focus */
    else if (s.pending) {
        if (late(now) || s.starting || FOCUS_MODE != AF_S_SINGLE || by_him())
            stay();                             /* moved, by us or by him */
        else if (now - s.tried >= REPEAT && now - s.asked >= REPEAT) {
            s.tried = now;
            if (s.tries++ == TRIES)
                stay();
            else
                send_event(LEVER, MARK);
        }
    }
    return s.on == FOLLOWS || s.pending || (ahead() && FOCUS_MODE == AF_S_SINGLE);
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
        return s.pending && !MAGNIFIED && !by_him() && !held() && clock_ms() - s.asked >= REPEAT ? LEVER_ON : 0;
    return setting(number, a);
}

/* The menus' task, 0x154f9d8: where does the point go? */
void on_place(uint32_t key, int8_t *x, int8_t *y, uint8_t *stopped, uint32_t by)
{
    if (EVENT_VALUE != MARK || !s.pending) {
        way_of_point(key, x, y, stopped, by);
        return;
    }
    grid();
    place(stopped);
    record();                                   /* on_end() had the frame's size of then */
    *x = s.to[0];
    *y = s.to[1];
    s.from[0] = s.was[0] = *x;                  /* POINT has it in a moment. changed stays: if that is where it was, the menus send nothing new */
    s.from[1] = s.was[1] = *y;
    s.pending = 0;
}

/* The menus' task is about to ask the recording side for a focus. If nothing else holds one and the point is still to be moved, this request gets its new place at once: on_ask() writes it to the
   recording side's own copy, no setting is touched, and nothing is sent. The menus have the old one until the event, after this lock. If nothing comes of that, even() puts it right. */
static void before_asking(int another)
{
    uint8_t stopped;
    const uint32_t now = clock_ms();
    s.asked = now;
    s.put = 0;
    if (s.changed && !owed(now))                /* nothing was drawn since AF-L was let go: once this press is noted as held, its lock would seem to go on */
        even();
    if (FOCUS_MODE != AF_S_SINGLE || CHOSEN != 1)
        return;
    grid();
    if (another || AF_LOCK == 2 || !(s.pending || s.on || s.starting) || late(now) || !movable())
        return;
    place(&stopped);
    s.put = 1;
}

/* 0x14e2d24, the half press. */
uint32_t on_half(uint32_t *request)
{
    before_asking(AF_ON == 2);
    return send_half(request);
}

/* 0x14fca00, AF-ON: 2 pressed, 1 let go. */
uint32_t on_button(uint32_t *request)
{
    if ((uint8_t)request[1] == 2)
        before_asking(HALF == 1 || AF_ON == 2);
    return send_button(request);
}
