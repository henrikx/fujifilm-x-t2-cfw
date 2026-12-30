/* The layer for our own build (docs/mods.md): FORMAT stops once at the card we were started from (docs/format-guard.md). facts.h and the hooks are made from xt2-441.json.
   All of it runs on core 0, each word of the state has one writer. on_question: the menus' task. on_drawn: the ui's. on_order: the task that formats. Nothing waits, nothing of the firmware's is written. */
#include "formatguard.h"
#include "facts.h"

#define AT(type, at) (*(const volatile type *)(at))
#define CALL(at, back, ...) ((back (*)(__VA_ARGS__))(at))

extern int S_on_drawn(void);                                    /* of mods/startwarn/; all/build.sh says where */

static struct FM_FormatGuard guard;

/* The card in slot 1, the only slot that can start the camera, as one number. It is from when the card was last taken into use; without a card the firmware offers no FORMAT */
static __attribute__((noinline)) uint32_t card(void)
{
    uint32_t sum = 0;
    for (uint32_t k = 0; k < 16; k += 4)
        sum = sum * 31 + AT(uint32_t, CARD + k);
    return sum;
}

__attribute__((used)) int on_question(void)
{
    if (!AT(uint32_t, ROW_NOW) && FM_FormatGuard_press(&guard, card(), CALL(CLOCK_MS, uint32_t, void)())) {
        CALL(SCREEN, void, uint32_t)(CALL(DEPTH, uint32_t, void)() == 3 ? LIST_SCREEN_3 : LIST_SCREEN);
        return 0;
    }
    return CALL(QUESTION, int, void)();
}

int on_order(void (*then)(int), uint32_t drive)
{
    if ((drive & 0xff) != DRIVE || !FM_FormatGuard_order(&guard, card()))
        return 0;
    if (then)
        then(1);
    return 1;
}

static int place(void)
{
    if (AT(uint32_t, LIST) != FORMAT_LIST || !AT(uint8_t, MENU_OPEN))
        return FM_FormatGuard_ELSEWHERE;
    const uint32_t state = AT(uint16_t, MENU_STATE);
    return state == IN_QUESTION ? FM_FormatGuard_QUESTION : state == AT_WORK ? FM_FormatGuard_WORKING : state == IN_LIST && !AT(uint32_t, ROW_NOW) ? FM_FormatGuard_CHOICE : FM_FormatGuard_ELSEWHERE;
}

struct element {                /* what ELEMENT takes: docs/start-warning.md, mods/startwarn/ours.c */
    uint32_t zero, message;
    const char *text;
    uint32_t kind;              /* 0xd: one byte for each letter */
    int16_t x, y, x_more, y_more, width, height, box_width, box_height;
    uint8_t across, down, more[8];
    int16_t letter_width, letter_height, more_width, line_height, more_height, wide, high;
    uint8_t style, more_style[3];
    uint32_t colour, back, edge;        /* strength in %, blue, green, red */
    uint8_t direction[12];
};
_Static_assert(sizeof(struct element) == 84 && __builtin_offsetof(struct element, letter_width) == 0x2a && __builtin_offsetof(struct element, colour) == 0x3c, "as in the firmware");

enum { LEFT = 40, TOP = 300, SIZE = 26, STEP = 34, WIDTH = 580, OPAQUE = 100 };            /* free of the rows SLOT 1 and SLOT 2, on the screen (720x480) and in the viewfinder (640x480) */
static const char text[] = "THIS CARD STARTS OUR PROGRAM.\0" "FORMAT TAKES IT AWAY.\0" "PRESS AGAIN TO FORMAT ANYWAY.";
/* One line of it, all but text and y. Beside the code, where our part of the file can be written too: shorter than filling it each time */
static struct element line __attribute__((section(".template"))) = {
    .kind = 0xd, .x = LEFT, .box_width = WIDTH, .box_height = STEP, .letter_width = SIZE, .letter_height = SIZE, .line_height = STEP, .style = 0xb, .colour = 0xffffff00 | OPAQUE, .back = OPAQUE, .edge = OPAQUE };

int on_drawn(void)
{
    S_on_drawn();
    if (FM_FormatGuard_drawn(&guard, card(), place())) {
        const char *next = text;
        for (int32_t y = TOP; y < TOP + 3 * STEP; y += STEP) {
            line.text = next;
            line.y = (int16_t)y;
            CALL(ELEMENT, void, const struct element *)(&line);
            while (*next++) { }
        }
    }
    return 0;
}
