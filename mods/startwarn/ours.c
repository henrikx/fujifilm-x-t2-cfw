/* The layer for our own build (docs/mods.md): at power-on and at waking, what is not on auto as text over live view for four seconds (docs/start-warning.md). facts.h and the hooks are made from xt2-441.json.
   All of it runs on core 0. on_mode: the first task at power-on, later the menus' task; writes `starts`. on_drawn: the ui's task; writes `warning` and the texts. on_tick: task 3; writes `ticks`. on_ticked and
   warn_text: the menus' task. Nothing waits, and each hook lets the original go on. The choice in the menu is a setting of the firmware's own, changed and stored by it: nothing here writes flash or a register. */
#include "startwarn.h"
#include "facts.h"

#define AT(type, at) (*(const volatile type *)(at))
#define CALL(at, back, ...) ((back (*)(__VA_ARGS__))(at))
enum { FIRST_MEMORY = 0x200000, END_MEMORY = 0x3000000,     /* where the firmware's own pointers can lead */
       PROGRAM = 0x21, SHUTTER_FIXED, APERTURE_FIXED, BOTH_FIXED, FILM = 0x2c, PANORAMA = 0x1d, MULTI = 0x1f, FILTER = 0x20,
       POWER_ON = 1, LENS_LOOKED_FOR = 2, PICTURES = 3, ASLEEP = 0xd, POWER_OFF = 0xe, AUTO_LAST = 6 };

extern const uint32_t L_LEAF[];                                 /* of mods/log/: the box of its row, */
extern uint32_t L_on_ticked(void);                              /* and what it does when a row is ticked. all/build.sh says where */

static volatile uint32_t starts;
static struct FM_StartWarning warning;
static struct FM_StartWarning_Clock ticks;
static struct FM_StartWarning_Line line[FM_StartWarning_PLACES];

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
        *t++ = (uint8_t)value;
    return to;
}

static uint32_t clock_ms(void) { return CALL(CLOCK_MS, uint32_t, void)(); }
static int pressed(void) { return AT(uint8_t, HALF) == 1 || AT(uint8_t, AF_ON) == 2; }

/* 0 is ticked, as for all boxes of that list; LOADED: before the settings are there all is 0 */
static int on(void) { return !AT(uint8_t, SWITCH) && !AT(uint8_t, SWITCH_KEPT) && AT(uint32_t, LOADED); }

/* what a pointer of the firmware leads to, 0 if it leads nowhere */
static uint32_t behind(uint32_t pointer, uint32_t offset)
{
    const uint32_t to = AT(uint32_t, pointer);
    return to >= FIRST_MEMORY && to < END_MEMORY && !(to & 3) ? to + offset : 0;
}

int on_mode(void)
{
    const uint32_t from = AT(uint8_t, MODE), to = AT(uint8_t, MODE_NEXT);
    if (from != to)
        starts = FM_StartWarning_next(starts, to == PICTURES && (from == POWER_ON || from == LENS_LOOKED_FOR || from == ASLEEP || from == POWER_OFF));
    return 0;
}

uint32_t on_tick(uint32_t given)
{
    if (warning.state == FM_StartWarning_ON && FM_StartWarning_clock(&ticks, &warning, starts, pressed(), clock_ms()))
        CALL(DRAW_AGAIN, void, uint32_t, uint32_t)(REDRAW, 0);
    return CALL(TICK, uint32_t, uint32_t)(given);
}

/* ---- the settings */

static uint32_t sensitivity(uint32_t setting)
{
    static const uint16_t tens[] = { 0 /* 64, below */, 8, 10, 16, 20, 25, 32, 40, 50, 64, 80, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1280, 2560, 5120 };
    if (setting == AUTO_LAST + 1)
        return 64;
    if (setting == AUTO_LAST + 1 + sizeof tens / sizeof *tens)
        return 125;
    return setting > AUTO_LAST && setting <= AUTO_LAST + sizeof tens / sizeof *tens ? tens[setting - AUTO_LAST - 1] * 10u : 0;
}

static uint32_t kelvin(uint32_t setting)
{
    static const uint8_t hundreds[] = { 25, 0, 0, 27, 28, 0, 0, 30, 31, 32, 33, 34, 36, 37, 38, 40, 42, 43, 45, 48, 50, 53, 56, 59, 63, 67, 71, 77, 83, 91, 100 };
    static const uint16_t between[] = { 0, 2550, 2650, 0, 0, 2850, 2950 };
    if (setting >= sizeof hundreds)
        return 0;
    return hundreds[setting] ? hundreds[setting] * 100u : between[setting];
}

static uint32_t drive(uint32_t mode)
{
    static const uint8_t bracketing[] = { FM_StartWarning_AE_BKT, FM_StartWarning_FILM_BKT, FM_StartWarning_DR_BKT, 0, FM_StartWarning_ISO_BKT, FM_StartWarning_WB_BKT, FM_StartWarning_FOCUS_BKT };
    if (mode == PANORAMA || mode == MULTI || mode == FILTER)
        return mode == PANORAMA ? FM_StartWarning_PANORAMA : mode == MULTI ? FM_StartWarning_MULTI : FM_StartWarning_FILTER;
    const uint32_t kind = AT(uint8_t, DRIVE_MODE);
    if (kind == 1)
        return AT(uint8_t, SPEED) >= 5 ? FM_StartWarning_CH : FM_StartWarning_CL;
    return kind >= 4 && kind - 4 < sizeof bracketing ? bracketing[kind - 4] : 0;
}

static uint32_t focal_length(void)
{
    if (AT(uint8_t, LENS_KNOWN) != 1)
        return 0;
    const int32_t step = AT(int16_t, ZOOM_STEP), steps = CALL(ZOOM_STEPS, int32_t, void)();
    if (step < 0 || step >= steps)
        return 0;
    const int32_t length = CALL(FOCAL_LENGTH, int32_t, int32_t)(step);
    return length > 0 ? (uint32_t)length : 0;
}

/* What can't be read for certain stays 0 */
static struct FM_StartWarning_Settings settings(void)
{
    struct FM_StartWarning_Settings s = { 0 };
    uint32_t mode = AT(uint8_t, RECORD_MODE), at;
    if (mode == FILM) {
        s.movie = 1;
        return s;
    }
    s.drive = (uint8_t)drive(mode);
    if (mode == PANORAMA || mode == MULTI || mode == FILTER)
        mode = CALL(DIALS_MODE, uint32_t, uint32_t)(0) & 0xff;
    const int lens = AT(uint8_t, LENS_WORKS) == 1;              /* without one the firmware says that the aperture is not on auto */
    if (mode == SHUTTER_FIXED || mode == BOTH_FIXED) {
        if ((at = behind(RECORDING, BULB)) && AT(int32_t, at) == -1)
            s.shutter = FM_StartWarning_BULB;
        else if ((at = behind(SHOWN, SHOWN_SHUTTER)) && AT(uint8_t, NO_SHUTTER) != 1)
            s.shutter = AT(int32_t, at);
    }
    if ((mode == APERTURE_FIXED || mode == BOTH_FIXED) && lens && (at = behind(SHOWN, SHOWN_APERTURE)) && AT(uint8_t, NO_APERTURE) != 1)
        s.aperture = AT(uint16_t, at);
    s.iso = sensitivity(AT(uint8_t, SENSITIVITY));
    s.ev = AT(int8_t, COMPENSATION);
    s.all_fixed = mode == BOTH_FIXED && s.iso;
    s.focus_manual = AT(uint8_t, FOCUS_MODE) == 0;
    s.ois_off = lens && AT(uint8_t, OIS_THERE) == 1 && AT(uint8_t, OIS_MODE) == 0;
    s.balance = AT(uint8_t, BALANCE);
    s.kelvin = kelvin(AT(uint8_t, TEMPERATURE));
    s.focal = s.shutter ? focal_length() : 0;
    return s;
}

/* ---- the drawing */

enum { LEVEL, LEFT_UP /* the camera's left side is up */, RIGHT_UP, WAYS };

struct element {                /* what ELEMENT takes, as the firmware's own tables have it */
    uint32_t zero;
    uint32_t message;
    const char *text;
    uint32_t kind;              /* 0xd: one byte for each letter */
    int16_t x, y, x_more, y_more, width, height, box_width, box_height;
    uint8_t across, down, more[8];
    int16_t letter_width, letter_height, more_width, line_height, more_height, wide, high;
    uint8_t style, more_style[3];
    uint8_t strength, colour[3] /* blue first */, back_strength, back[3], edge_strength, edge[3];
    uint8_t direction[12];
};
_Static_assert(sizeof(struct element) == 84 && __builtin_offsetof(struct element, across) == 0x20 && __builtin_offsetof(struct element, letter_width) == 0x2a && __builtin_offsetof(struct element, style) == 0x38
               && __builtin_offsetof(struct element, strength) == 0x3c && __builtin_offsetof(struct element, edge_strength) == 0x44, "as in the firmware");

static void write(const char *text, uint32_t colour, int32_t x, int32_t y, int32_t width, int32_t size, uint32_t way)
{
    static const uint8_t colours[][3] = { { 255, 255, 255 }, { 255, 220, 0 }, { 255, 48, 32 } };
    struct element e = { 0 };
    e.text = text;
    e.kind = 0xd;
    e.x = (int16_t)(way == LEVEL ? x : x + width);              /* where it ends, when it is turned [E] */
    e.y = (int16_t)y;
    e.box_width = (int16_t)width;                               /* nothing is drawn outside */
    e.box_height = (int16_t)(size + 2);
    e.letter_width = e.letter_height = (int16_t)size;
    e.line_height = (int16_t)(size + 2);
    e.style = 0xb;
    e.strength = 100;
    e.edge_strength = 100;                                      /* black */
    for (uint32_t k = 0; k < 3; k++)
        e.colour[k] = colours[colour][2 - k];
    CALL(ELEMENT, void, const struct element *)(&e);
}

static int32_t width_of(const char *text, int32_t size)
{
    uint16_t width = 0;
    if (*text)
        CALL(TEXT_WIDTH, uint32_t, uint32_t, const char *, uint32_t, uint32_t, uint32_t, uint16_t *)(0, text, 0, (uint32_t)size, (uint32_t)size, &width);
    return width < 1000 ? width : 0;
}

enum { LEFT, MIDDLE, RIGHT };
/* Where each text begins, has its middle, or ends; free of what the firmware shows there. In the firmware's own units: 720x480 for the screen, 640x480 for the viewfinder. When it draws its upright screens the
   picture is 480 wide, and the places are where the camera's own top, side and bottom are then: near the same dials, but the texts can be read. */
static const struct { int16_t x, y; uint8_t from; } places[2][WAYS][FM_StartWarning_PLACES] = {
    { { { 50, 88, LEFT }, { 50, 124, LEFT }, { 384, 88, LEFT }, { 676, 88, RIGHT }, { 360, 322, MIDDLE }, { 50, 330, LEFT }, { 50, 366, LEFT }, { 676, 206, RIGHT } },
      { { 435, 84, RIGHT }, { 435, 120, RIGHT }, { 435, 400, RIGHT }, { 435, 540, RIGHT }, { 45, 345, LEFT }, { 45, 84, LEFT }, { 45, 120, LEFT }, { 240, 500, MIDDLE } },
      { { 45, 504, LEFT }, { 45, 540, LEFT }, { 45, 290, LEFT }, { 45, 84, LEFT }, { 435, 345, RIGHT }, { 435, 504, RIGHT }, { 435, 540, RIGHT }, { 240, 124, MIDDLE } } },
    { { { 45, 84, LEFT }, { 45, 114, LEFT }, { 345, 84, LEFT }, { 600, 84, RIGHT }, { 320, 364, MIDDLE }, { 45, 364, LEFT }, { 45, 394, LEFT }, { 600, 225, RIGHT } },
      { { 435, 84, RIGHT }, { 435, 114, RIGHT }, { 435, 360, RIGHT }, { 435, 510, RIGHT }, { 45, 308, LEFT }, { 45, 84, LEFT }, { 45, 114, LEFT }, { 240, 470, MIDDLE } },
      { { 45, 480, LEFT }, { 45, 510, LEFT }, { 45, 255, LEFT }, { 45, 84, LEFT }, { 435, 308, RIGHT }, { 435, 480, RIGHT }, { 435, 510, RIGHT }, { 240, 124, MIDDLE } } } };

/* Of the screens over live view these are drawn for a camera held upright: each stands behind the one for a level camera */
static int upright(uint32_t screen)
{
    return screen & 1 ? (screen >= 0x27 && screen <= 0x41) || (screen >= 0x7d && screen <= 0x83) : (screen >= 6 && screen <= 0x20) || (screen >= 0x48 && screen <= 0x66) || (screen >= 0x88 && screen <= 0x8e);
}

static __attribute__((noinline)) void draw(uint32_t finder, uint32_t way)
{
    const struct FM_StartWarning_Settings s = settings();
    const uint32_t n = FM_StartWarning_lines(line, &s);
    const int32_t size = finder ? 25 : 30, gap = size / 3;
    if (n && way != LEVEL)
        CALL(UPRIGHT, void, uint32_t)(0x5a);
    for (uint32_t k = 0; k < n; k++) {
        const int32_t name = width_of(line[k].name, size) + gap, value = width_of(line[k].value, size), all = name + value;
        const int32_t higher = s.drive == FM_StartWarning_PANORAMA && way == LEVEL && line[k].place == FM_StartWarning_ISO ? 30 : 0;    /* the firmware shows there how far the sweep has come */
        const int32_t y = places[finder][way][line[k].place].y - higher;
        const uint32_t from = places[finder][way][line[k].place].from;
        const int32_t x = places[finder][way][line[k].place].x - (from == LEFT ? 0 : from == MIDDLE ? all / 2 : all);
        write(line[k].name, FM_StartWarning_NAME, x, y, name - gap, size, way);
        if (value)
            write(line[k].value, line[k].colour, x + name, y, value, size, way);
    }
    if (n && way != LEVEL)
        CALL(UPRIGHT, void, uint32_t)(0);
}

int on_drawn(void)
{
    const uint32_t number = starts;
    if (warning.number == number && warning.state == FM_StartWarning_OVER)
        return 0;
    const uint32_t screen = AT(uint16_t, SCREEN), output = AT(uint8_t, OUTPUT);
    const int live = screen && (screen <= 0x42 || (screen >= 0x47 && screen <= 0x66) || (screen >= 0x79 && screen <= 0x8f));     /* as single_screen of follow/ */
    if (FM_StartWarning_draw(&warning, number, live && output <= 2 && !AT(uint8_t, MENU_OPEN) && AT(uint8_t, MODE) == PICTURES && on(), pressed(), clock_ms()))
        draw(output != 0, !upright(screen) ? LEVEL : AT(uint8_t, TURNED_OVER) == 1 ? RIGHT_UP : LEFT_UP);
    return 0;
}

/* ---- the menu */

/* MENU/OK on a row of DISPLAY CUSTOM SETTING: which one? */
uint32_t on_ticked(void)
{
    const uint32_t which = L_on_ticked();
    if (which == ROW_VALUE)
        CALL(SET, uint32_t, uint32_t, uint32_t, uint32_t)(PROPERTY, !(CALL(GET, uint32_t, uint32_t, uint32_t)(PROPERTY, 0) & 0xff), 0);
    return which;
}

__attribute__((used)) static const uint16_t ROW[] = { 'S', 'T', 'A', 'R', 'T', ' ', 'W', 'A', 'R', 'N', 'I', 'N', 'G', 0 };

/* In front of hook_log of mods/log/, which all/files.py lets the follower's bridge call here first: (message, line). Only ip and r3 may change, as there. */
__attribute__((naked, section(".text.hooks"))) void hook_warn(void)
{
    __asm__("movw    ip, %0\n"
            "cmp     r0, ip\n"
            "ldrne   pc, =L_hook_log\n"
            "ldr     r0, =ROW\n"
            "bx      lr\n"
            ".ltorg" : : "i"(ROW_TEXT));
}

/* The list DISPLAY CUSTOM SETTING as the firmware has it, with the rows of mods/log/ and ours at its end: the box of our row, all rows with their boxes, and the texts of the rows */
#define BOX(value, box) value, box
__attribute__((used)) const uint32_t LEAF[6] = { PROPERTY << 16 | LIST_KIND, 1, 0, LIST, LEAF_VALUES, LEAF_ROWS };
__attribute__((used)) const uint32_t VALUES[] = {
    BOX(0x02, 0xebeaac), BOX(0x04, 0xebcaf0), BOX(0x11, 0xeb1e4c), BOX(0x07, 0xebd290), BOX(0x08, 0xeb0290), BOX(0x05, 0xebfe34), BOX(0x1b, 0xec1fe4), BOX(0x13, 0xe9b738), BOX(0x03, 0xeb13d0),
    BOX(0x14, 0xeaf688), BOX(0x0f, 0xee9190), BOX(0x0e, 0xe9f600), BOX(0x12, 0xeba070), BOX(0x0a, 0xee1a00), BOX(0x16, 0xea1f78), BOX(0x0b, 0xedf310), BOX(0x15, 0xecddc0), BOX(0x17, 0xebea58),
    BOX(0x06, 0xe9f440), BOX(0x0c, 0xea7588), BOX(0x0d, 0xeb13b4), BOX(0x1a, 0xeb76fc), BOX(0x00, 0xeb35c4), BOX(0x01, 0xea1864), BOX(0x10, 0xe9f700), BOX(0x18, 0xed9fb8), BOX(0x09, 0xec2a5c),
    BOX(0x19, 0xea8df0), BOX(LOG_VALUE, (uint32_t)L_LEAF), BOX(ROW_VALUE, (uint32_t)LEAF), 0x7ffffffe, 0 };
#define TEXT(message) { PICTURE, 0, message, 0, 0, 0, 0, 0, 0, 0, 0, 0 }
__attribute__((used)) const uint32_t ROWS[][12] = {
    TEXT(0x8cc), TEXT(0x8cd), TEXT(0x8ce), TEXT(0x8cf), TEXT(0x8d0), TEXT(0x8d1), TEXT(0xbb6), TEXT(0x8d2), TEXT(0x8d3), TEXT(0x8d4), TEXT(0x5fc), TEXT(0x5fb), TEXT(0x8d5), TEXT(0x8d6), TEXT(0x8d7),
    TEXT(0x8d8), TEXT(0x8d9), TEXT(0x8da), TEXT(0x8db), TEXT(0x8dc), TEXT(0x8dd), TEXT(0xb2d), TEXT(0x8de), TEXT(0x8df), TEXT(0x8e0), TEXT(0xa2c), TEXT(0x8e1), TEXT(0xa5c), TEXT(LOG_TEXT), TEXT(ROW_TEXT),
    { -1u, -1u, -1u, -1u, -1u, -1u, -1u, -1u, -1u, -1u, -1u, -1u } };
