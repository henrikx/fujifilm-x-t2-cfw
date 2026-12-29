/* The layer for our own build (docs/mods.md): the settings and what mods/highlight/ and mods/zebra/ see, as text at the end of XT2STATE.TXT on the card in slot 1 (docs/card-log.md). Off until the box
   is ticked in the menu. facts.h and the hooks are made from xt2-441.json.
   log_receive runs in the histogram's task, 0x86, core 1, priority 9, behind the follower: mods/zebra/ waits for its messages through it, so it comes here every 250 ms at least. It looks, makes the text and asks for
   the file; the firmware's own task for files opens, writes and closes, in turn with the pictures, and its answers change card.state only. log_text and on_ticked: the menus' task, 0x2e, core 0.
   Here only this memory is written. The choice is a setting of the firmware's own, changed and stored by it: nothing here writes flash, a register, or anything of the other mods. */
#include "log.h"
#include "../highlight/highlight.h"
#include "facts.h"

#define AT(type, at) (*(const volatile type *)(at))
#define BARRIER() __asm__ volatile("dmb sy" : : : "memory")
#define CALL(at, back, ...) ((back (*)(__VA_ARGS__))(at))
enum { EVERY = 40,              /* ms between two looks: the automatic exposure has a result each 73 ms */
       ROOM = 9216, NO_SUCH_FILE = 6, ROW = 40, WAIT = 400 /* reads at most while a plan is just being made */,
       AT_ONCE = 8, FAR = 64 /* files: taken in one look; more in one look are none, the firmware has set its ring back */, SILENT = 5000 /* ms */, AGAIN = 3 };

/* Of the other mods: all/build.sh says where. Only read. The first two are as in mods/highlight/ours.c, by words, as they are its own (tests/test_log.py compares them) */
extern const volatile uint32_t H_plan[8], H_fresh[198], H_kept[2][FM_Highlight_COLOURS][FM_Highlight_ZONES], Z_able_then, Z_ours, Z_want_by, Z_held_ms, U_shared[7], BUILD_SUM;
extern const volatile struct FM_Highlight_Given H_given;
extern const volatile struct FM_Highlight_Turns H_turns;
extern const volatile struct FM_Highlight_Marks H_marks;
extern const volatile struct FM_Highlight_Log H_odds;
enum { GOOD, OWN, PLAN_APERTURE, PLAN_MS, PHOTO, SENSITIVITY, SHUTTER, PLACE };                                          /* of H_plan */
enum { COUNT = 1, ALL = COUNT + FM_Highlight_COLOURS * FM_Highlight_ZONES, COUNTED = ALL + FM_Highlight_COLOURS, BRIGHTER };      /* of H_fresh */

static struct FM_CardLog all;
static struct FM_CardLog_Turn turn;
static struct FM_CardLog_Text text;
static struct FM_Highlight_Turns turns;                         /* at the last look at rest: a text is made when a menu is open or a photo was taken, and then this says other things */
static uint32_t zebra[8];                                       /* the same: BY to ON of the line ZEBRA */
static uint32_t running, looked, asked, open, first[2], number, finished;
static struct {                                                 /* belongs to the card from AT_CARD on, until state is another one */
    char text[ROOM] __attribute__((aligned(64)));
    char name[16];
    uint32_t bytes, file, new;
    volatile uint32_t state;
} card;
static uint16_t row[ROW];                                       /* log_text's */

/* The compiler calls these by itself, and there is no C library */
void *memcpy(void *to, const void *from, __SIZE_TYPE__ n)
{
    for (volatile uint8_t *t = to, *end = t + n; t < end; from = (const uint8_t *)from + 1)
        *t++ = *(const uint8_t *)from;
    return to;
}

void *memset(void *to, int value, __SIZE_TYPE__ n)
{
    for (volatile uint8_t *t = to, *end = t + n; t < end;)
        *t++ = value;
    return to;
}

static uint32_t clock_ms(void) { return CALL(CLOCK_MS, uint32_t, void)(); }

/* 0 is ticked, as for all boxes of that list; LOADED: before the settings are there all is 0 */
static int on(void) { return !AT(uint8_t, SWITCH) && !AT(uint8_t, SWITCH_KEPT) && AT(uint32_t, LOADED); }

/* ---- the card; the answers come from the task for files */

static void closed(uint32_t error)
{
    BARRIER();
    card.state = error ? FM_CardLog_FAILED : FM_CardLog_WRITTEN;
}

static void dropped(uint32_t error)
{
    (void)error;
    BARRIER();
    card.state = FM_CardLog_FAILED;
}

static void written(uint32_t error, uint32_t bytes)
{
    if (error || bytes != card.bytes)
        CALL(DROP_FILE, void, void (*)(uint32_t), uint32_t)(dropped, card.file);
    else
        CALL(CLOSE_FILE, void, void (*)(uint32_t), uint32_t, uint32_t, uint32_t)(closed, card.file, 0, 0);
}

static void opened(uint32_t error, uint32_t file)
{
    card.file = file;
    const uint32_t functions = AT(uint32_t, FILES), new_file = functions ? AT(uint32_t, functions + NEW_FILE) : 0;
    if (error == NO_SUCH_FILE && !card.new && new_file) {
        card.new = 1;
        CALL(new_file, void, void (*)(uint32_t, uint32_t), char *, uint32_t)(opened, card.name, 1);
    } else if (error || !file)
        dropped(error);
    else
        CALL(WRITE_FILE, void, void (*)(uint32_t, uint32_t), uint32_t, uint32_t, const void *)(written, file, card.bytes, card.text);
}

static void save(void)
{
    static const char name[] = "A:\\XT2STATE.TXT";
    for (uint32_t i = 0; i < sizeof name; i++)
        card.name[i] = name[i];
    CALL(FLUSH, void, const void *, uint32_t)(card.text, ROOM);
    card.new = 0;
    asked = looked;
    card.state = FM_CardLog_AT_CARD;
    BARRIER();
    CALL(OPEN_FILE, void, void (*)(uint32_t, uint32_t), char *, uint32_t)(opened, card.name, 2);
}

/* ---- what is seen */

static int resting(void)
{
    const uint32_t live = AT(uint8_t, STATE_LIVE);
    return (live == LIVE_SCREEN || live == LIVE_FINDER) && !AT(uint8_t, MENU_OPEN) && !AT(uint8_t, FILM);
}

static void look(uint32_t ms)
{
    struct FM_CardLog_Look k;
    const int rest = resting();
    k.ms = ms;
    k.why = H_marks.now.why;
    k.counted = H_fresh[COUNTED];
    for (uint32_t n = 0; rest && !H_plan[GOOD] && n < WAIT; n++)
        BARRIER();
    const uint32_t good = H_plan[GOOD];
    k.photo_sensitivity = H_plan[SENSITIVITY];                  /* as mods/highlight/ got it: the reading's own place, 0x1c21ac4, has other messages in it most of the time */
    k.photo_shutter = H_plan[SHUTTER];
    k.photo_aperture = H_plan[PLACE];
    k.live_sensitivity = AT(int16_t, LIVE_SENSITIVITY);
    k.live_shutter = AT(int16_t, LIVE_SHUTTER);
    k.live_aperture = AT(uint8_t, LIVE_APERTURE);
    k.darker = good ? (int32_t)H_plan[PHOTO] - (k.live_sensitivity - k.live_shutter) : FM_CardLog_NONE;
    k.mode = AT(uint8_t, MODE);
    k.state = AT(uint8_t, STATE_LIVE);
    k.flags = (good != 0) | (Z_able_then & 3) << 1 | (Z_ours != 0) << 3 | (AT(uint8_t, ALERT_WISH) != 0) << 4 | (AT(uint8_t, MENU_OPEN) != 0) << 5 | (AT(uint8_t, FILM) != 0) << 6;
    if (rest)
        for (uint32_t n = 0; n < sizeof turns / 4; n++)
            ((uint32_t *)&turns)[n] = ((const volatile uint32_t *)&H_turns)[n];
    if (rest) {
        const uint32_t now[8] = { Z_able_then, Z_want_by, Z_ours, Z_held_ms, AT(uint8_t, ALERT_WISH), AT(uint8_t, INFORMATION), AT(uint8_t, OTHER_VIEW), AT(uint8_t, ALERT_ON) };
        for (uint32_t n = 0; n < 8; n++)
            zebra[n] = now[n];
    }
    FM_CardLog_look(&all, &k, rest);
}

static uint32_t digits(uint32_t at, uint32_t n)
{
    uint32_t v = 0;
    while (n--) {
        const uint32_t d = AT(uint8_t, at++) - '0';
        if (d > 9)
            return 0;
        v = v * 10 + d;
    }
    return v;
}

/* A picture that was put into the firmware's list of files to be saved: "A:\DCIM\100_FUJI\DSCF0001.JPG". Of the name only the numbers are kept: the letters in it are the owner's to choose. */
static void photo(uint32_t name, uint32_t slot, uint32_t ms)
{
    const uint32_t folder = digits(name + 8, 3), file = digits(name + 21, 4), kind = AT(uint8_t, name + 26);
    if (folder && file)
        FM_CardLog_event(&all, FM_CardLog_PHOTO, ms, folder, file, (kind == 'J' ? 1 : kind == 'R' ? 2 : 4) << 4 * slot);
}

static void events(uint32_t ms)
{
    for (uint32_t slot = 0; slot < 2; slot++) {
        const uint32_t end = AT(uint32_t, PICTURES + SLOT_2 * slot);
        BARRIER();
        uint32_t n = end < PICTURES_MOST && first[slot] < PICTURES_MOST ? (end < first[slot] ? end + PICTURES_MOST : end) - first[slot] : FAR;
        if (n >= FAR) {
            first[slot] = end;
            continue;
        }
        for (n = n < AT_ONCE ? n : AT_ONCE; n; n--) {
            photo(PICTURE_NAME + SLOT_2 * slot + PICTURE_BYTES * first[slot], slot, ms);
            first[slot] = first[slot] + 1 < PICTURES_MOST ? first[slot] + 1 : 0;
        }
    }
    const uint32_t now = AT(uint8_t, MENU_OPEN) != 0;
    if (now && !open)
        FM_CardLog_event(&all, FM_CardLog_ASKED, ms, 0, 0, 0);
    open = now;
}

static int saving(uint32_t ring) { return AT(uint32_t, ring) != AT(uint32_t, ring + 4); }

/* Never while a picture is being taken or saved, a button is held for one, or the camera is at film */
static int disturbing(void)
{
    const uint32_t live = AT(uint8_t, STATE_LIVE);
    return saving(PICTURES) || saving(STEPS) || saving(PICTURES + SLOT_2) || saving(STEPS + SLOT_2) || AT(uint8_t, FILM)
        || !(AT(uint8_t, MENU_OPEN) || live == LIVE_SCREEN || live == LIVE_FINDER);
}

/* ---- the text */

/* The lens's list, 1/1000 stop, and what the automatic exposure makes of it, 1/100 stop, for the zoom of now: what mods/highlight/ compares two apertures with. Only read. */
static void lens(void)
{
    const uint32_t places = CALL(PLACES, uint32_t, void)(), zoom = CALL(ZOOM, uint32_t, void)();
    const struct FM_CardLog_Value values[] = {
        { "PLACES", places }, { "ZOOMS", CALL(ZOOMS, uint32_t, void)() }, { "ZOOM", zoom }, { "PHOTO", all.last.photo_aperture }, { "LIVE", all.last.live_aperture },
        { "AVPHOTO", CALL(APERTURE, int, uint32_t, uint32_t)(all.last.photo_aperture, zoom) }, { "AVLIVE", CALL(APERTURE, int, uint32_t, uint32_t)(all.last.live_aperture, zoom) } };
    FM_CardLog_values(&text, "LENS", values, sizeof values / sizeof *values);
    for (uint32_t own = 0; own < 2; own++) {
        FM_CardLog_text(&text, own ? "EFFECT" : "TABLE");
        for (uint32_t k = 0; k < places && k < 31; k++) {
            FM_CardLog_text(&text, " ");
            FM_CardLog_number(&text, CALL(own ? APERTURE : TABLE, int, uint32_t, uint32_t)(k, zoom));
        }
        FM_CardLog_text(&text, "\r\n");
    }
}

/* A result of the unit that was not as it has to be: when, in ms from now, which kind, what stood in the unit, zones with points missing, for how many results all had been well, and ms since the one before */
static __attribute__((noinline)) void odd(const char *title, const volatile struct FM_Highlight_Odd *o, uint32_t ms)
{
    const uint32_t form = o->form;
    const struct FM_CardLog_Value values[] = { { "MS", (int32_t)(o->ms - ms) }, { "MODE", form >> 24 }, { "WIDE", form >> 12 & 0xfff }, { "HIGH", form & 0xfff }, { "LIMIT", o->limit },
        { "R", o->missing[0] }, { "G", o->missing[1] }, { "B", o->missing[2] }, { "CALM", o->calm }, { "GAP", o->gap } };
    FM_CardLog_values(&text, title, values, sizeof values / sizeof *values);
}

static void make(uint32_t ms)
{
    const uint32_t which = AT(uint32_t, SETTINGS_WHICH) & 1, rec = SETTINGS + which * SETTINGS_COPY;
    const struct FM_CardLog_Value set[] = {
        { "EXPMODE", AT(uint8_t, SET_MODE) }, { "ISO", AT(uint8_t, SET_ISO) }, { "AUTOISO", AT(uint8_t, SET_AUTO_ISO) }, { "COMP", AT(uint8_t, SET_COMPENSATION) }, { "DR", AT(uint8_t, rec + RANGE_CHOSEN) },
        { "DRNOW", AT(uint8_t, RANGE) }, { "DROTHER", AT(uint8_t, RANGE_OTHER) }, { "RAW", AT(uint8_t, rec + RAW_RECORDED) }, { "QUALITY", AT(uint8_t, SET_QUALITY) }, { "FOCUS", AT(uint8_t, SET_FOCUS) },
        { "AFMODE", AT(uint8_t, rec + AF_AREA) }, { "SHUTTER", AT(uint8_t, SET_SHUTTER) }, { "DRIVE", AT(uint8_t, SET_DRIVE) }, { "METER", AT(uint8_t, SET_METERING) }, { "BOOST", AT(uint8_t, SET_BOOST) } };
    const struct FM_CardLog_Value ultra[] = {
        { "CHOICEC", AT(uint8_t, ULTRA_C) }, { "CHOICES", AT(uint8_t, ULTRA_S) }, { "PRESSED", U_shared[0] >> 1 }, { "MISSED", U_shared[2] }, { "SURE", U_shared[3] }, { "ACTIVE", U_shared[4] },
        { "CHOICE", U_shared[5] }, { "SAME", U_shared[6] == U_shared[0] }, { "HALF", AT(uint8_t, HALF) }, { "AFON", AT(uint8_t, AF_ON) }, { "AFLOCK", AT(uint8_t, AF_LOCK) }, { "RESULT", AT(uint8_t, FOCUS_RESULT) } };
    const struct FM_CardLog_Value high[] = {
        { "WHY", all.last.why }, { "OWN", turns.own }, { "OURS", turns.ours }, { "DELAY", turns.delay }, { "TRIES", turns.tries }, { "REST", turns.rest }, { "WAITED", turns.waited },
        { "TEST", turns.test }, { "CALM", turns.calm }, { "LATE", turns.late }, { "DARK", turns.dark }, { "FAULT", turns.fault }, { "BRIGHT", H_fresh[BRIGHTER] },
        { "GIVEN", H_given.ms ? (int32_t)(ms - H_given.ms) : FM_CardLog_NONE }, { "COUNTED", H_fresh[COUNTED] ? (int32_t)(ms - H_fresh[COUNTED]) : FM_CardLog_NONE } };
    const struct FM_CardLog_Value stripes[] = {
        { "BY", zebra[0] }, { "WANT", zebra[1] }, { "OURS", zebra[2] }, { "HELDAGO", zebra[3] ? (int32_t)(ms - zebra[3]) : FM_CardLog_NONE }, { "ALERT", zebra[4] }, { "INFO", zebra[5] }, { "VIEW", zebra[6] }, { "ON", zebra[7] } };
    const struct FM_CardLog_Value clock[] = { { "Y", AT(uint8_t, DATE) }, { "M", AT(uint8_t, DATE + 1) }, { "D", AT(uint8_t, DATE + 2) }, { "H", AT(uint8_t, DATE + 3) }, { "MIN", AT(uint8_t, DATE + 4) },
        { "S", AT(uint8_t, DATE + 5) } };
    static const char colour[FM_Highlight_COLOURS][8] = { "SHARE R", "SHARE G", "SHARE B" };
    uint16_t zone[FM_Highlight_ZONES];

    FM_CardLog_begin(&text, card.text, ROOM, ++number, ms, BUILD_SUM);
#define VALUES(title, v) FM_CardLog_values(&text, title, v, sizeof v / sizeof *v)
    VALUES("CLOCK", clock);
    VALUES("SET", set);
    VALUES("ULTRA", ultra);
    VALUES("COUNT", high);
    const uint32_t faults = H_odds.faults, odds = H_odds.odds;
    const struct FM_CardLog_Value failed[] = { { "FAULTS", faults }, { "ODD", odds }, { "AWAY", turns.away }, { "FAILS", turns.fails } };
    VALUES("FAILED", failed);
    if (faults) {
        odd("FIRST", &H_odds.first, ms);
        odd("FAULT", &H_odds.fault, ms);
    }
    if (odds)
        odd("ODD", &H_odds.odd, ms);
    VALUES("ZEBRA", stripes);
    lens();
    char *const shares = text.at;
    for (uint32_t n = 0, before = 1; n < AGAIN && ((before & 1) || H_given.number != before); n++) {        /* odd or another one: core 0 has written in between */
        text.at = shares;
        before = H_given.number;
        BARRIER();
        for (uint32_t c = 0; c < FM_Highlight_COLOURS; c++) {   /* 1/65535 of the points of a zone; from GIVEN ms ago */
            for (uint32_t z = 0; z < FM_Highlight_ZONES; z++)
                zone[z] = H_given.share[c][z];
            FM_CardLog_zones(&text, colour[c], zone);
        }
        BARRIER();
    }
    const uint32_t whole = H_fresh[ALL + 1];
    for (uint32_t z = 0; z < FM_Highlight_ZONES; z++) {         /* what the last count said, whether it was of use or not: green, 1/10000 */
        const uint32_t there = H_fresh[COUNT + FM_Highlight_ZONES + z];
        zone[z] = whole && whole < 0x10000 && there < whole ? (whole - there) * 10000 / whole : 0;
    }
    FM_CardLog_zones(&text, "LAST G", zone);
    for (uint32_t z = 0; z < FM_Highlight_ZONES; z++) {         /* how bright live view is: mean of the green points, 0 to 4095 */
        const uint32_t n = H_kept[1][1][z], mean = n ? H_kept[0][1][z] / n : 0;
        zone[z] = mean < 0xffff ? mean : 0xffff;
    }
    FM_CardLog_zones(&text, "MEAN G", zone);
    FM_CardLog_history(&text, &all, ms);
    finished = 0;
}

static __attribute__((noinline)) void run(uint32_t ms)
{
    if (!running) {                                             /* just ticked, or the camera was just switched on */
        running = 1;
        first[0] = AT(uint32_t, PICTURES), first[1] = AT(uint32_t, PICTURES + SLOT_2);
        open = AT(uint8_t, MENU_OPEN) != 0;
        looked = ms - EVERY;
    }
    if (ms - looked < EVERY)
        return;
    looked = ms;
    look(ms);
    events(ms);
    const uint32_t todo = FM_CardLog_turn(&turn, &card.state, all.events, disturbing(), ms);
    if (todo == FM_CardLog_MAKE) {
        make(ms);
        card.state = FM_CardLog_READY;
    } else if (todo == FM_CardLog_WRITE) {
        if (!finished)
            card.bytes = FM_CardLog_finish(&text, &all, ms);
        finished = 1;
        save();
    }
}

/* Unticked: what was not written is dropped, and nothing old is there when it is ticked again. */
static __attribute__((noinline)) void stop(void)
{
    running = 0;
    if (card.state != FM_CardLog_AT_CARD)
        card.state = FM_CardLog_IDLE;
    for (uint32_t n = 0; n < sizeof all / 4; n++)
        ((volatile uint32_t *)&all)[n] = 0;
}

/* In place of the firmware's own waiting, for mods/zebra/, with the same answers. */
__attribute__((section(".text.first"))) int log_receive(uint32_t task, void *message, uint32_t ms)
{
    if (!on()) {
        if (running)
            stop();
        return CALL(RECEIVE, int, uint32_t, void *, uint32_t)(task, message, ms);
    }
    const uint32_t from = clock_ms();
    for (;;) {
        run(clock_ms());
        const uint32_t gone = clock_ms() - from, left = gone < ms ? ms - gone : 1;
        const int got = CALL(RECEIVE, int, uint32_t, void *, uint32_t)(task, message, left < EVERY ? left : EVERY);
        if (got != TIMED_OUT || left <= EVERY || !on())
            return got;
    }
}

/* ---- the menu */

/* MENU/OK on a row of DISPLAY CUSTOM SETTING: which one? The firmware knows its own rows by their numbers; ours is none of them, and it only draws the list again. */
uint32_t on_ticked(void)
{
    const uint32_t which = CALL(TICKED, uint32_t, void)();
    if (which == ROW_VALUE)
        CALL(SET, uint32_t, uint32_t, uint32_t, uint32_t)(PROPERTY, !(CALL(GET, uint32_t, uint32_t, uint32_t)(PROPERTY, 0) & 0xff), 0);
    return which;
}

const uint16_t *log_text(uint32_t message)
{
    static const char name[] = "SAVE LOG TO CARD";
    if (message != ROW_TEXT)
        return 0;
    char line[ROW];
    struct FM_CardLog_Text t = { line, line + ROW - 1, line, 0 };
    FM_CardLog_text(&t, name);
    if (on() && card.state == FM_CardLog_AT_CARD && looked - asked >= SILENT)
        FM_CardLog_text(&t, ", NO ANSWER");
    else if (on() && turn.lost)
        FM_CardLog_text(&t, ", NOT SAVED");
    else if (on() && turn.written) {
        FM_CardLog_text(&t, ", ");
        FM_CardLog_unsigned(&t, turn.written);
        FM_CardLog_text(&t, " SAVED");
    }
    *t.at = 0;
    for (uint32_t k = 0; k <= (uint32_t)(t.at - line); k++)
        row[k] = (uint8_t)line[k];
    return row;
}

/* In front of hook_text of menu/, which all/files.py lets the follower's bridge call here first: (message, line). Only ip and r3 may change, as there. */
__attribute__((naked, section(".text.hooks"))) void hook_log(void)
{
    __asm__("push    {r0, r1, r2, lr}\n"
            "bl      log_text\n"
            "mov     ip, r0\n"
            "pop     {r0, r1, r2, lr}\n"
            "cmp     ip, #0\n"
            "movne   r0, ip\n"
            "bxne    lr\n"
            "ldr     pc, =hook_text\n"
            ".ltorg");
}

/* The row in the list DISPLAY CUSTOM SETTING, as the firmware's own are made: the box of our row, and all rows with their boxes. The new last row takes the place of the end mark, all/files.py */
#define BOX(value, box) value, box
__attribute__((used)) const uint32_t LEAF[6] = { PROPERTY << 16 | LIST_KIND, 1, 0, LIST, LEAF_VALUES, LEAF_ROWS };
__attribute__((used)) const uint32_t VALUES[] = {
    BOX(0x02, 0xebeaac), BOX(0x04, 0xebcaf0), BOX(0x11, 0xeb1e4c), BOX(0x07, 0xebd290), BOX(0x08, 0xeb0290), BOX(0x05, 0xebfe34), BOX(0x1b, 0xec1fe4), BOX(0x13, 0xe9b738), BOX(0x03, 0xeb13d0),
    BOX(0x14, 0xeaf688), BOX(0x0f, 0xee9190), BOX(0x0e, 0xe9f600), BOX(0x12, 0xeba070), BOX(0x0a, 0xee1a00), BOX(0x16, 0xea1f78), BOX(0x0b, 0xedf310), BOX(0x15, 0xecddc0), BOX(0x17, 0xebea58),
    BOX(0x06, 0xe9f440), BOX(0x0c, 0xea7588), BOX(0x0d, 0xeb13b4), BOX(0x1a, 0xeb76fc), BOX(0x00, 0xeb35c4), BOX(0x01, 0xea1864), BOX(0x10, 0xe9f700), BOX(0x18, 0xed9fb8), BOX(0x09, 0xec2a5c),
    BOX(0x19, 0xea8df0), BOX(ROW_VALUE, (uint32_t)LEAF), 0x7ffffffe, 0 };
