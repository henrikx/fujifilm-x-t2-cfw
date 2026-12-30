/* UltraTrack in AF-S with single point (ultratrack/docs/ultratrack-af-s.md): the lens stands still, our square follows the subject while the focus is held, and once let go the focus
   point is moved to it, by the event of the focus lever. Nothing here asks for the focus. Only with LONG_FILE=1. All places read here are the firmware's own variables: no pointer of it is used. */
#include "ultra.h"

#define CHOSEN      (*(const volatile uint8_t *)0x119357e)      /* menu/: 1 is ULTRATRACK in the list of AF-S; the original firmware leaves 0 */
#define FOCUS_AT_RELEASE 1             /* 0 leaves MOVE + FOCUS and FOCUS + RETURN out, with HIGHEST 0 in menu/page.S: a stored 2 or 4 is MOVE POINT, as anything unknown */
#define ON_RELEASE  (*(const volatile uint8_t *)0x119357f)      /* menu/page.S: AF-S ON RELEASE. Anything unknown is MOVE POINT, as the 0 of the original firmware */
#define FOCUS_MODE  (*(const volatile uint8_t *)0x119f2bc)      /* of the menus: the focus switch and the AF mode in one */
#define POINT       ((const volatile int8_t *)0x119f2e8)              /* column -12 to 12 and row -6 to 6, from the middle; up is more */
#define HALF        (*(const volatile uint8_t *)0x1193f76)      /* 1 while the shutter button is held */
#define AF_ON       (*(const volatile uint8_t *)0x121ac55)      /* 2 while held */
#define AF_ON_DONE  (*(const volatile uint8_t *)0x121a1d5)      /* 1 while AF-ON searches, 2 when that is over, also if it found nothing; 0 without AF-ON, a half press too */
#define IN_FOCUS    (*(const volatile uint8_t *)0x10c7600)      /* the last measurement: 2 in focus, 1 failed. Stays after letting go */
#define UI_STATE    (*(const volatile uint32_t *)0x22e7b78)     /* 0x2000 while the half press searches, 1 once it has an answer */
#define FRAME_STATUS (*(const volatile uint8_t *)0x10c7601)     /* the one the frame goes by: 0 none, 1 failed, 2 in focus */
#define AF_LOCK     (*(const volatile uint8_t *)0x121ac56)      /* 2 while locked */
#define AE_LOCK     (*(const volatile uint8_t *)0x121ac57)      /* the same of the exposure */
#define MENUS_BUSY  (*(const volatile uint8_t *)0x1218a7b)
#define FACES       (*(const volatile uint8_t *)0x1daea7c)      /* that the focus was given: any at all are focused on, wherever the point is (face-detection/face-detection.md) */
#define MAGNIFIED   (*(const volatile uint8_t *)0x119f785)      /* 0 at rest, 3 in the magnified view, where a place is no focus point's */
#define EVENT       (*(const volatile uint32_t *)0x120d8a0)     /* that the menus are at. From 0x8000 on they are not his: answers of the recording side, the clock */
#define EVENT_VALUE (*(const volatile uint32_t *)0x120d8a4)     /* what came with the event that the menus are at */
#define THIS_EVENT  ((volatile uint32_t *)0x120d8a0)            /* the two, and in the half word after them how: 0 pressed, 0x800 let go */
#define FRAME_SIZE  ((const volatile uint8_t *)0x119f2ea)       /* of the focus point, in points */
#define RECORDED    ((volatile int32_t *)(0x10cd5e4 + 0x1fa0 * *(const volatile uint32_t *)0x10c2fe0))      /* the recording side's own copy of the point, the one in use: column 12 + x, row 6 - y */
#define SENT        ((const volatile int32_t *)0x1cd92f4)       /* the same as the menus sent it last, in every mode. The recording side compares new settings with it and writes only what differs to its copy */
#define SENT_WHERE  (*(const volatile int16_t *)0x1cd92c2)      /* 0: it is at SENT, as always after the start */
#define FOCUSED_AT  ((const volatile int32_t *)0x118bbe8)       /* the same of the request that the AF task is at */
#define RECORDER    (*(const volatile uint8_t *)0x1cf9b48)      /* the recording side: 0 when it takes a request. One that comes too early is lost, and one that waits already with it */
#define KEPT        (*(const volatile uint8_t *)0x1217d00)      /* the menus' event has waited in a list of theirs: 1 for a word of the recording side; 2 is a press that they begin with once more; else 0 */
#define RECEIVED    ((const volatile uint32_t *)0x1d18fb4)      /* the event and its value as they last came from the mailbox (0x15c8428), only of the menus' task */
#define SHUTTER_AF(settings) (((const volatile uint8_t *)(settings))[0xe0])      /* of the recording side's settings: 0 with SHUTTER AF off */
#define ASKED       ((volatile uint8_t *)0x1cf9cd0)             /* what the menus ask of the recording side: 0 the message, 1 what for, 11 the focus mode, 0 is MF */
enum { AF_S_SINGLE = 2, FOR_HALF_PRESS = 0, FOR_AF_ON = 10,     /* kinds of request */
       A_REQUEST = 0x3d, FOR_HALF = 0, FOR_PICTURE = 1, FOR_BUTTON = 16, MANUAL = 0, FOCUSING = 4 | 8,       /* in ASKED; of a request's word 2 */
       LEVER = 0x33, MARK = 0x5afe, FOCUS_MARK, LET_GO_MARK, LEVER_SETTING = 0x31b, LEVER_ON = 2, MOVE_NOW = 0x5afe, POINTS_SETTING = 0x34d,
       STEP = 57344,                                            /* from point to point: 22.4 pixels, 1/2560 */
       MOVE_AND_FOCUS = 2, FOCUS_AND_RETURN = 4,                                       /* ON_RELEASE */
       SEARCHING_AF = 0x2000, ORANGE = 0x0096ff, RED = 0x0000e6, GREEN = 0x00c300, NO_ANSWER = 0xc3c3c3,       /* UI_STATE; colours from red in the low byte, GREEN and NO_ANSWER are the firmware's own, of a frame in focus and of one that says nothing */
       NOT_MOVED = 11 * 256, REPEAT = 100, TRIES = 10, LATE = 5000, AGAIN = 300, FOLLOWS = 2, STOP_AGAIN = 200, SLIPS_IN = 50,
       PRESSED = 2, HALF_PRESS = 0xa4, NOTHING_HELD = 0x15, OUR_PRESS = 0x20a0000, OUR_LET_GO = 0x20b0000, HOW = 0x38,
       SETTLED = 100, TAKEN = 10, ROOM = 2000, FROM_WITHIN = 0x8000, TICK = 0x8033, ASKED_FOR = 0x803e, A_PICTURE = 0x8042, PICTURES_OVER = 0x8046, NOT_ASKED_FOR = 0x803f, THROUGH = 0x801b, ONE_KEY = 0x1d, OTHER_KEY = 0x2011, STILL = 500, SOON = 4, ROOM_FOR = 40, EVENT_WORDS = 0x50 / 4, NOT_WORTH_IT = 2000, LONGEST = 4000, REFUSED = 500, SHOWN = 1000, SHOWN_GREEN = 500 };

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
void send_let_go(uint32_t *request);
void event_begins(void);
uint32_t one_point(void);
uint32_t may_move_point(void);
uint32_t half_press_how(uint32_t what);
void picture_settings(uint32_t *settings);      /* 7 words: what decides how the picture lies on the sensor */
uint32_t picture_places(const uint32_t *settings, uint32_t *places);                /* 0x58 bytes; 0 if that went well */
void picture_points(const uint32_t *places, uint32_t *columns, uint32_t *rows);     /* so many steps across the picture */
uint32_t within(int x, int y, uint32_t columns, uint32_t rows, uint32_t width, uint32_t height, int step_x, int step_y, int8_t *to_x, int8_t *to_y, uint8_t *stopped);  /* only calculates */
void way_of_point(uint32_t key, int8_t *x, int8_t *y, uint8_t *stopped, uint32_t by);

static struct {
    volatile uint32_t on;                       /* 1 from our start in the frame task, FOLLOWS once the follower has it */
    volatile uint32_t starting;                 /* the next start is ours */
    volatile uint32_t ended;                    /* when the firmware ended the lock, ms, | 1: the last button is let go. AF-L may still hold the focus, that is not ours */
    volatile uint32_t resume;                   /* the next start goes on where the square was */
    volatile uint32_t known;                    /* first and last are there */
    volatile uint32_t pending;                  /* the point is to be moved */
    volatile uint32_t stopped;                  /* the clock at the last word to the follower to stop */
    volatile uint32_t magnified;                /* during this lock: the point stays */
    volatile uint32_t metered;                  /* the last half press came while AF-ON held the focus, or with FOCUS + RETURN: it only meters, and its pictures don't focus */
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
    volatile uint32_t by_button;                /* AF-ON began the lock */
    /* MOVE + FOCUS: a half press of our own, which the menus know nothing of. Not an AF-ON: one that searches can't be let go before it is through, and a picture would wait for it */
    volatile uint32_t wanted;                   /* once the move is through */
    volatile uint32_t ours;                     /* from the press until the recording side is through with it: results of a half press are ours, not his */
    volatile uint32_t going;                    /* the clock when it was pressed, | 1, until let go. Written by the menus' task, so that ours is let go before what he presses is asked for */
    volatile uint32_t got, dropped;             /* the clock at its result, whatever that is, | 1, 0 once he has done something since; when it was let go, | 1 */
    volatile uint32_t failed;                   /* it found nothing. Only with got */
    volatile uint32_t only_meters;              /* the last half press of his asked for no focus: SHUTTER AF off */
    uint32_t enough;                            /* the ui: when it was first to be let go, | 1 */
    /* FOCUS + RETURN: the menus' point is his own all the time. The place at the subject is only the recording side's, as before a move (from[] and was[] differ), and only for our own focus */
    volatile uint32_t holds;                    /* it stands there until ours is let go */
    volatile uint32_t done;                     /* the clock at the last word of a picture, or when something else than shooting was drawn, | 1; 0 from a new press */
    uint32_t picture, before;                   /* the menus' task: the picture that the last word was of, until it is over; the same at a new press: its last word comes late */
    volatile uint32_t taken;                    /* the menus have seen that the recording side took the letting go of ours */
    /* The menus' task: what he did since ours was in his way */
    uint32_t closing, began;                    /* ours is being let go for him, since then */
    uint32_t late, latest;                      /* so many ms after he did it all of it goes on, until he has done nothing for a while; the clock at the last */
    volatile uint32_t count;
    uint32_t oldest;                            /* its place in later[] */
} s;
/* What waits: when he did it, and the menus' whole event, 0x50 bytes. How far a ring was turned and the like comes behind value and how. One more than may wait. In the improved Wide/Tracking's memory, which has room */
static struct { uint32_t at, event[EVENT_WORDS]; } later[ROOM_FOR + 1] __attribute__((section(".bss.later")));

static int held(void) { return HALF == 1 || AF_ON == 2; }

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

static int returns(void) { return FOCUS_AT_RELEASE && ON_RELEASE == FOCUS_AND_RETURN; }

/* So long after letting go that nothing is moved any more: playback, a menu. */
static int late(uint32_t now) { return !s.holds && (int32_t)(now - (s.pending ? s.since : s.ended ? s.ended : now)) > LATE; }

/* May our place stand at the recording side? Only from letting go to the move, and in a lock that began before it: also while the next one takes over from that. */
static int owed(uint32_t now) { return ours() && !late(now) && (s.taking || s.pending || ahead() || ((s.on || s.starting) && s.ended && (s.known || !returns()))); }

/* In every other case it gets what the menus sent last. They don't do it themselves: settings in which the point is the same as before leave our place where it is, also with a new focus mode. New settings
   begin as a copy of the ones in use, so ours may slip into them while this is done: the mark goes only when it is looked at anew some time later and nothing is left. */
static void even(void)
{
    volatile int32_t *const at = RECORDED;
    const int nowhere = SENT_WHERE != 0;        /* in playback. FOCUS + RETURN comes there with a place of ours, and the first press out of it asks before new settings are sent: the menus' point itself, as they send it */
    if (nowhere && FOCUS_MODE != AF_S_SINGLE)
        return;
    s.changed = 0;                              /* before looking: the AF task may come with a new place of ours right after */
    const uint32_t now = clock_ms();
    const int32_t column = nowhere ? 12 + POINT[0] : SENT[0], row = nowhere ? 6 - POINT[1] : SENT[1];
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

/* FOCUS + RETURN: the point is where he put it again, and nothing of the lock before counts any more. */
static void go_home(void)
{
    s.holds = s.wanted = s.put = s.known = 0;
    stay();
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

/* Our square stood somewhere when AF-ON was let go, also a white one: then the camera tries where the subject was last seen. With MOVE + FOCUS a half press alone will do, without a picture. */
static int found(void) { return (s.by_button || (ON_RELEASE == MOVE_AND_FOCUS && !s.done)) && s.known && !s.magnified; }

/* May the point be moved to the subject? FOCUS + RETURN: only after AF-ON, and not when a picture was taken in it. */
static int movable(void)
{
    if (!ours())
        return 0;
    if (returns())
        return !s.done && recomposed() && found();
    return recomposed() || ahead();
}

/* May the camera focus where the point was moved to? Asked before and all the time during it, and then nothing may be held either. */
static int may_focus(void)
{
    return FOCUS_AT_RELEASE && (ON_RELEASE == MOVE_AND_FOCUS || returns()) && ours() && !FACES && AF_LOCK != 2;
}

static void press_ours(void)
{
    uint32_t request[3] = { HALF_PRESS, half_press_how(HOW), OUR_PRESS };
    s.got = s.dropped = s.taken = 0;
    if (s.holds)
        s.put = 1;
    s.ours = 1;                                 /* the result may come before we are back */
    s.wanted = 0;                               /* after it: with neither of them the point goes back */
    send_half(request);
    s.going = clock_ms() | 1;                   /* after it: whoever sees this may let it go */
}

static void let_go_ours(void)
{
    uint32_t request[3] = { OUR_LET_GO, NOTHING_HELD, 0 };
    if (!s.going)
        return;
    s.going = 0;
    s.dropped = clock_ms() | 1;
    send_let_go(request);
}

/* The menus' task, before anything he does. The recording side takes some 0.1 s to let go, as after any press, and loses whatever it is asked for until then: Fuji's menus wait for that themselves, but they
   don't know of ours. A lost press is no picture, and a lost change to playback would be waited for until the battery is taken out. Fuji's own menus sleep in this task too (0x14f5858). */
static void make_room(void)
{
    s.wanted = 0;
    let_go_ours();
    s.got = 0;                                  /* what is shown of ours ends */
    if (!s.ours)
        return;
    if ((int32_t)(clock_ms() - s.dropped) < ROOM)
        do
            sleep_ms(TAKEN);
        while (RECORDER && (int32_t)(clock_ms() - s.dropped) < ROOM);
    s.ours = s.got = 0;                         /* its answer may have come meanwhile */
}

/* The ui, whatever it draws. In the views for shooting it only sends word to the menus' task; elsewhere the event would be a key, and he can't ask for a focus. */
static void our_focus(uint32_t now, int shooting)
{
    if (s.count)
        send_event(TICK, 0);                    /* should there be none on its way */
    if (s.going) {
        if (shooting && may_focus() && !held() && (s.got ? (int32_t)(now - s.got) < SETTLED : (int32_t)(now - s.going) < LONGEST))
            return;
        if (!s.enough)
            s.enough = now | 1;
        if (!shooting || (int32_t)(now - s.enough) >= REFUSED)     /* the menus don't take it */
            let_go_ours();
        else
            send_event(LEVER, LET_GO_MARK);
        return;
    }
    s.enough = 0;
    if (s.ours && s.dropped && (int32_t)(now - s.dropped) >= ROOM)
        s.ours = 0;
    if (!s.wanted || !shooting || s.pending)
        return;
    if (!may_focus() || now - s.since > NOT_WORTH_IT)
        s.wanted = 0;
    else if (!held() && now - s.tried >= REPEAT && now - s.asked >= REPEAT) {      /* the byte of what he has just let go stays some ms. A press takes the wish away itself */
        s.tried = now;
        send_event(LEVER, FOCUS_MARK);
    }
}

static void begin_following(void)
{
    s.starting = 1;
    start_follower(0, 0, 12 + s.from[0], 6 - s.from[1], 0, 0);
}

/* AF task: a request's result has gone to the camera. */
void single_result(const uint8_t *result)
{
    const uint32_t kind = request_kind();
    if (kind == FOR_HALF_PRESS && s.ours) {
        s.failed = result[2];                   /* before got: the ui may look in between. Nothing found, or not in focus */
        s.got = clock_ms() | 1;
        return;
    }
    if (result[2] || (kind != FOR_HALF_PRESS && kind != FOR_AF_ON) || FOCUS_MODE != AF_S_SINGLE || CHOSEN != 1 || MAGNIFIED || movie() || !held())
        return;
    s.taking = 1;                               /* the ui may draw at any time */
    s.on = s.pending = s.wanted = 0;
    if (follower_runs() == 1)                   /* focused anew, on the point: so is what is followed */
        stop_follower(0);
    s.ended = s.resume = s.known = s.magnified = 0;
    s.by_button = kind == FOR_AF_ON;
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

/* FOCUS + RETURN: the shutter works as with SHUTTER AF off, whatever that is set to. Only AF-ON focuses, and ours. */
static int shutter_only(void) { return returns() && !s.ours && FOCUS_MODE == AF_S_SINGLE && CHOSEN == 1 && !MAGNIFIED && !movie() && !FACES; }

/* The recording side has taken over what the menus ask for (0x163fe00), and goes on. A half press while AF-ON holds the focus, with SHUTTER AF on, would focus anew at the point, which is still where
   he began. It is made one of manual focus, for this request alone: Fuji's own way to meter without focusing (0x163ff80), and so are its pictures. The same goes for AF-ON itself when it is asked for
   again after a picture, still held: at a new press it is not yet noted as held. No setting is changed: the byte is written at each request. */
uint32_t on_ask(void)
{
    const uint32_t what = ASKED[1];
    if (ASKED[0] == A_REQUEST) {
        if ((what == FOR_HALF || what == FOR_PICTURE) && shutter_only())
            s.metered = 1;
        else if (what == FOR_HALF || what == FOR_BUTTON)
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

/* It starts on a request without focusing (0x1640004) by telling that nothing is in focus: here AF-ON's still is, so the square stays green, and the shutter may be released with priority on FOCUS. With
   anything else than "in focus" it is told: the shutter is refused after a search that failed, but not without an answer (0x14ef7b4). A half press alone with FOCUS + RETURN holds no focus: told, or the frame and the dot
   stay green from the focus before (2026-12-30). */
void on_no_focus(uint32_t first, uint32_t second)
{
    if (!metering() || IN_FOCUS != 2 || (returns() && AF_ON != 2))
        tell_focus(first, second);
}

/* ... and sends the request to the AF task (0x1730030). For AF-ON the firmware doesn't look at the focus mode: the parts are left out here, as it does itself with adjustment 0x57e5 at 2. */
void on_send(uint32_t message, uint32_t *request, uint32_t bytes)
{
    if (metering() && ASKED[1] == FOR_BUTTON)
        request[2] &= ~FOCUSING;
    if (ASKED[1] == FOR_HALF) {
        if (s.ours)
            request[2] |= FOCUSING;             /* whatever SHUTTER AF is: it stands for AF-ON. on_shutter_af() is the other half of it */
        else
            s.only_meters = !(request[2] & FOCUSING) || !SHUTTER_AF(RECORDED - 1);     /* AF-S asks for the parts with OFF too */
    }
    send_request(message, request, bytes);
}

/* The AF task asks some 30 times whether SHUTTER AF is on (0xd32280), and with OFF a half press finds nothing and leaves the lens. Ours is to focus whatever he has chosen: only the answer is another. */
uint32_t on_shutter_af(const uint8_t *settings) { return s.ours || SHUTTER_AF(settings); }

/* AF task: the firmware ends the lock (0x178dfb0 when a button is let go, 0x1754364): also when AF-L goes on holding the focus. */
uint32_t on_end(void)
{
    const uint32_t now = clock_ms();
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

/* The colours (ultratrack/docs/ultratrack-af-s.md). AF-C: orange from a search that the shutter has to wait for, and from two records in a row with the measured place over two depths of field from the lens to one about one depth:
   the original doesn't move the lens for less (0x17703a4). At the side and by contrast the camera's own "in focus" counts, which the shutter goes by. What has not been measured changes nothing.
   A new press is orange until its first record in focus. */
static struct {
    volatile uint32_t press, orange;    /* the press it is of; what the square's hook is to show */
    uint32_t far;                       /* records in a row that were far off */
} colour;

void colour_measured(int32_t off, uint32_t depth, int searching)
{
    if (colour.press != shared.pressed)
        colour.press = shared.pressed, colour.orange = 1, colour.far = 0;
    if (searching) {
        colour.orange = 1;              /* until something is in focus */
    } else if (off != NOT_KNOWN) {
        const uint32_t away = off < 0 ? -off : off;
        if (away > 2 * depth) {
            if (++colour.far >= 2)
                colour.orange = 1;
        } else {
            colour.far = 0;
            if (4 * away <= 5 * depth)
                colour.orange = 0;
        }
    }
}

int square_orange(void) { return colour.press != shared.pressed || colour.orange; }

/* AF-S, and our square is not up: what the firmware's frame at the focus point is to say, three bytes of its colour from red, or 0: its own. By the camera's own words (docs/focus-while-locked.md);
   both bytes of the status stay after letting go and through the next search, so only while something is held. */
static uint32_t frame_colour(void)
{
    if (FOCUS_MODE != AF_S_SINGLE || CHOSEN != 1 || MAGNIFIED || movie())
        return 0;
    if (s.wanted || (s.going && !s.got))        /* MOVE + FOCUS */
        return ORANGE;
    if (s.got && !s.closing && !held()) {       /* the answer of ours, until he does something. FOCUS + RETURN: green at his own point too, as he would hardly see it at the subject */
        const int32_t since = s.going ? 0 : clock_ms() - s.dropped;      /* | 1: may be 1 ms from now */
        if (since < (s.failed ? SHOWN : SHOWN_GREEN) && (s.failed || returns()))
            return s.failed ? RED : GREEN;
    }
    uint32_t answered;
    if (AF_ON == 2) {
        if (AF_ON_DONE == 1)
            return ORANGE;
        answered = AF_ON_DONE == 2;
    } else {
        if (HALF != 1)
            return 0;
        if (s.only_meters)                      /* the status is of an earlier search then, and the firmware goes by it too: red after one that failed, and with FOCUS + RETURN green is no answer of the shutter's either */
            return FRAME_STATUS == 1 || (FRAME_STATUS && returns()) ? NO_ANSWER : 0;
        if (UI_STATE == SEARCHING_AF)
            return ORANGE;
        answered = UI_STATE == 1;
    }
    return answered && FRAME_STATUS == 1 ? RED : 0;
}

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

/* The ui, whatever it draws: ends what the firmware doesn't. That is a lock let go before the frame task had our start (the firmware's end finds nothing running then), and one in which the view was
   magnified. */
static void end_ours(uint32_t now)
{
    if (MAGNIFIED && s.pending)
        stay();
    if (s.holds && !(returns() && ours()))
        go_home();                              /* the lever, the focus switch, the magnified view, film */
    if (s.changed && !owed(now))
        even();
    if (!s.on)
        return;
    const int lock = held() && FOCUS_MODE == AF_S_SINGLE;
    if (MAGNIFIED && !s.magnified) {
        s.stopped = now - STOP_AGAIN;           /* at once */
        s.ended = now | 1;
        s.magnified = 1;
    }
    if (s.on == FOLLOWS && s.ended && (!lock || s.magnified) && now - s.stopped >= STOP_AGAIN && follower_runs() == 1) {
        s.stopped = now;
        stop_follower(0);
    }
}

/* The ui, FOCUS + RETURN: a lock is over. The place at the subject stands for our own focus, and without one the point is where it was. */
static void stand(void)
{
    uint8_t stopped;
    if (!s.wanted || !movable()) {
        s.known = 0;
        stay();
        return;
    }
    place(&stopped);
    s.from[0] = s.to[0];
    s.from[1] = s.to[1];
    s.known = 0;                                /* from[] has it now */
    s.holds = 1;
    record();
}

/* The square on the point where our focus is asked for: orange while the camera searches there, green in focus, red when nothing was found. */
static void show_place(uint32_t tint)
{
    const uint32_t colour = tint == ORANGE ? 1 << 9 : tint == RED ? 1u << 31 : tint == GREEN ? 0 : 1 << 8;      /* square/square.S */
    square_side = square.wide >> 5 | colour | (640 + s.to[0] * 224 / 5) << 10 | (480 - s.to[1] * 224 / 5) << 21;
}

/* The ui, some 13 times a second in the shooting view, and again when it draws the frame of the focus point. 1: our square is drawn instead; 0: the frame as it is; else the frame in this colour. */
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
    } else if (s.on != FOLLOWS && !s.starting && !s.pending && !s.holds && ahead() && !held() && now - s.ended >= STOP_AGAIN && follower_runs() != 1) {   /* let go before the follower had begun */
        s.on = 0;
        over = 1;
    }
    if (over) {
        s.since = s.ended ? s.ended : now;
        s.wanted = found() && !(returns() && s.done) && may_focus() && (int32_t)(s.asked - s.since) < 0;       /* no new press yet */
        if (returns())
            stand();
        else if (s.magnified || !(recomposed() || ahead()))
            stay();
        else {
            s.tries = 0;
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
    if (s.done && (returns() || !s.by_button))
        s.wanted = 0;                           /* the word of the picture may come after he let go */
    if (s.holds && !s.wanted && (!s.ours || s.dropped))
        go_home();                              /* ours is let go, found or not, or nothing came of it */
    our_focus(now, 1);
    if (s.on != FOLLOWS) {
        const uint32_t tint = frame_colour();
        if (returns() && ours() && (ahead() || (tint == RED && !held()))) {      /* the point is back already when nothing was found, and it is told where that was */
            show_place(tint);
            return 1;
        }
        if (tint && !(s.pending && s.wanted))
            return tint;                        /* at the point, where the camera is at it */
    }
    if (s.pending && s.wanted)
        square_side |= 1 << 9;                  /* it waits for MOVE + FOCUS */
    return s.on == FOLLOWS || s.pending || (ahead() && FOCUS_MODE == AF_S_SINGLE);
}

/* The ui is about to draw the screen of this number (0x24c0378). With INFO OFF or the information display there is no frame but in the lock, so what is left to do is done here. Only in the views
   for shooting, by the table at 0x27865ac: elsewhere the event would be a key. Menus are 0xf7, playback 0xc9. */
void single_screen(uint32_t number)
{
    if (number - 1 < 0x42 || number - 0x47 < 0x20 || number - 0x79 < 0x17)
        single_tick();
    else {
        s.done = clock_ms() | 1;
        if (returns() && s.ended)             /* not in a lock that goes on */
            go_home();
        end_ours(clock_ms());
        our_focus(clock_ms(), 0);
    }
}

/* The menus' task, 0x144de5c, by on_lever in hooks.S: is the lever on? For our event it is, once. The two others are only word for our own focus: that it comes here at all says that the menus are at rest. */
uint32_t lever_is_on(uint32_t number, uint32_t a)
{
    if (EVENT_VALUE == FOCUS_MARK) {
        if (s.wanted && !s.going && !s.pending && !s.count && !RECORDER && may_focus() && !held() && clock_ms() - s.asked >= REPEAT)
            press_ours();
        return 0;
    }
    if (EVENT_VALUE == LET_GO_MARK) {
        let_go_ours();
        return 0;
    }
    if (EVENT_VALUE == MARK) {
        if (!s.pending || MAGNIFIED || by_him() || held() || clock_ms() - s.asked < REPEAT)
            return 0;
        if (AF_LOCK != 2 && AE_LOCK != 2)
            return LEVER_ON;
        return !MENUS_BUSY && one_point() == 1 && may_move_point() == 1 ? MOVE_NOW : 0;     /* what 0x14dfa70 asks, but for AF-L and AE-L: the focus and the exposure stay locked, and only the point is another */
    }
    return setting(number, a);
}

static void copy_event(volatile uint32_t *to, const volatile uint32_t *from)
{
    for (int k = 0; k < EVENT_WORDS; k++)
        to[k] = from[k];
}

/* The oldest that waits is the menus' event now. */
static void next_of_his(void)
{
    copy_event(THIS_EVENT, later[s.oldest].event);
    s.oldest = (s.oldest + 1) % (ROOM_FOR + 1);
    s.count--;
}

/* He did this now: the menus' event is a tick instead, or the oldest when no more may wait, whether its time has come or not. */
static void wait_its_turn(uint32_t now)
{
    const uint32_t k = (s.oldest + s.count++) % (ROOM_FOR + 1);
    later[k].at = now;
    copy_event(later[k].event, THIS_EVENT);
    if (s.count > ROOM_FOR) {
        next_of_his();
        return;
    }
    THIS_EVENT[0] = TICK;
    THIS_EVENT[1] = 0;
    *(volatile uint16_t *)&THIS_EVENT[2] = 0;
}

/* Not from the mailbox: the menus make some keys themselves, as AF-ON of the event of the button that has it, and begin with a press they kept once more. What came last from outside still lies where it was
   received, with how in the event itself. Two keys may be exchanged by a setting behind that. */
static int made(uint32_t event, uint32_t value)
{
    const uint32_t came = RECEIVED[0] & ~0xc00;
    return KEPT == 2 || (KEPT == 0 && (RECEIVED[1] != value || (came != event && !((came == ONE_KEY && event == OTHER_KEY) || (came == OTHER_KEY && event == ONE_KEY)))));
}

static void a_picture(uint32_t which, int over, uint32_t now)
{
    if (which == s.before) {
        if (over)
            s.before = 0;
        return;
    }
    s.done = now | 1;
    s.picture = over ? 0 : which;
}

/* The recording side is through with ours, and the menus have had its word that it was taken: they would take that for the answer to what he asks next. */
static int through(uint32_t now)
{
    const int32_t since = now - s.dropped;
    return since >= ROOM || (!RECORDER && (s.taken || since >= REFUSED));
}

/* The menus' task has the next event, 0x1410008. What he does ends ours first, and that takes some 0.1 s. From then on the menus get all that he does so much later, each thing as long after the one before
   as he did it, until he has done nothing for STILL ms: for them and the camera it is as if ours had never been and he had begun later. The original loses a press when the time to the one before, to its
   letting go or to what the camera does meanwhile is another: it keeps a press while AF-ON searches, a dial's setting is on its way or a picture is taken, and forgets it when it is let go before that is over.
   What the camera and the menus themselves say goes on at once. What waits comes out at a tick. The firmware doesn't send one while another waits (0xcf8a18), so any will do, and at every event with
   something waiting one more is asked for; the ui does it too. */
void on_event(void)
{
    const uint32_t event = EVENT, value = EVENT_VALUE, now = clock_ms();
    const int his = event && event < FROM_WITHIN && !(event == LEVER && value - MARK <= LET_GO_MARK - MARK);
    int free = event == TICK;                   /* one of his may come in its place */
    if (event == A_PICTURE || event == PICTURES_OVER)       /* of every kind of shooting: the first of a burst after some 0.1 s, the second one for a single picture too */
        a_picture(value, event == PICTURES_OVER, now);
    if ((event == ASKED_FOR || event == NOT_ASKED_FOR) && value == OUR_LET_GO)
        s.taken = 1;
    else if (event == THROUGH && value == OUR_LET_GO && !s.going && !s.closing)
        s.ours = 0;
    else if (his && made(event, value)) {
        if (s.ours && !s.closing)
            make_room();
    } else if (his) {
        if (s.ours && !s.closing) {
            let_go_ours();
            s.closing = 1;
            s.began = now;
        } else if (!s.closing && !s.count && now - s.latest >= STILL)
            s.late = 0;
        s.latest = now;
        if (s.closing || s.count || s.late) {
            wait_its_turn(now);
            free = EVENT == TICK;
        }
    }
    if (his)
        s.got = 0;                              /* what is shown of ours ends */
    if (s.closing && through(now)) {
        s.closing = s.ours = s.got = 0;         /* its answer may have come meanwhile */
        s.late = now - s.began;
    }
    if (s.count) {
        if (free) {
            if (!s.closing && now - later[s.oldest].at >= s.late)
                next_of_his();
            else
                sleep_ms(SOON);
        }
        send_event(TICK, 0);
    }
    event_begins();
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
    s.tried = clock_ms();                       /* POINT has it before our focus is asked for */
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
    if (s.changed && !owed(now))                /* nothing was drawn since he let go */
        even();
    if (FOCUS_MODE != AF_S_SINGLE || CHOSEN != 1)
        return;
    grid();
    if (another || !(s.pending || s.on || s.starting) || returns() || late(now) || !movable())
        return;
    place(&stopped);
    s.put = 1;
}

/* The first of the buttons is pressed, or AF-ON. FOCUS + RETURN: always at his own point. */
static void new_press(void)
{
    if (returns())
        go_home();
    s.done = 0;
    s.before = s.picture;
    s.picture = 0;
}

/* 0x14e2d24, the half press. */
uint32_t on_half(uint32_t *request)
{
    make_room();
    if (HALF != 1 && AF_ON != 2)
        new_press();
    before_asking(AF_ON == 2);
    return send_half(request);
}

/* 0x14fca00, AF-ON: 2 pressed, 1 let go. */
uint32_t on_button(uint32_t *request)
{
    if ((uint8_t)request[1] == PRESSED) {
        make_room();
        if (AF_ON != 2)
            new_press();
        before_asking(HALF == 1 || AF_ON == 2);
    }
    return send_button(request);
}
