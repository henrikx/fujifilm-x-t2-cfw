/* cc log.c test.c && ./a.out */
#include "log.h"
#include <stdio.h>
#include <string.h>

static int failed, tried;
#define CHECK(x) (tried++, (x) ? (void)0 : (void)(failed++, printf("line %d: %s\n", __LINE__, #x)))
#define HAS(x) CHECK(strstr(out, x) != 0)

static struct FM_CardLog l;
static char out[20000];

static struct FM_CardLog_Look at(uint32_t ms, int why, int darker)
{
    return (struct FM_CardLog_Look){ .ms = ms, .counted = ms - 73, .darker = darker, .photo_sensitivity = 800, .photo_shutter = 1000, .live_sensitivity = 1500, .live_shutter = 600,
                                     .photo_aperture = 2, .live_aperture = 1, .why = why, .mode = 0x24, .state = 4, .flags = 3 };
}

static void look(uint32_t ms, int why, int darker, int rest)
{
    const struct FM_CardLog_Look k = at(ms, why, darker);
    FM_CardLog_look(&l, &k, rest);
}

static uint32_t text(uint32_t room, uint32_t ms)
{
    struct FM_CardLog_Text t;
    memset(out, 0, sizeof out);
    FM_CardLog_begin(&t, out, room, 7, ms, 4000000000u);
    FM_CardLog_history(&t, &l, ms);
    return FM_CardLog_finish(&t, &l, ms + 500);
}

static uint32_t sum(const char *p, const char *end)
{
    uint32_t n = 0;
    while (p < end)
        n = n * 31 + (uint8_t)*p++;
    return n;
}

static void history(void)
{
    memset(&l, 0, sizeof l);
    for (uint32_t ms = 1000; ms < 2000; ms += 50)
        look(ms, 0, 45, 1);
    CHECK(l.rests == 4 && l.busies == 0);                       /* nothing changes: four a second */
    look(2000, 1, 45, 1);
    look(2050, 1, -6, 1);
    CHECK(l.rests == 6 && l.rest[5].darker == -6);
    for (uint32_t k = 0; k < 100; k++)
        look(2100 + 50 * k, k % 2, 0, 0);                       /* a press */
    CHECK(l.rests == 6 && l.busies == 100 && l.last.ms == 2050);
    for (uint32_t k = 0; k < 40; k++)
        look(8000 + 40 * k, k % 2 ? 8 : 0, k % 2 ? 16 : 0, 1);
    CHECK(l.rests == 46);
    CHECK(l.spans == 1);
    const uint32_t n = text(sizeof out, 10000);
    CHECK(n == strlen(out));
    HAS("XT2 STATE 7 MS 10000 BUILD 4000000000\r\n");
    HAS("REST 32\r\nL -1680 0 0 73 800 1000 2 1500 600 1 36 4 3\r\n");
    HAS("OTHER 16\r\n");
    HAS("SPAN -9000 LOOKS 62 WHY 40 2 0 0 0 0 0 0 20 0 DARKER -6 45 CHANGES 0 0 MODES 36:62\r\n");
    char *const end = strstr(out, "END ");
    CHECK(end != 0);
    uint32_t said = 0;
    CHECK(end && sscanf(end, "END %u\r\n", &said) == 1 && said == sum(out, end));
}

static void spans(void)
{
    memset(&l, 0, sizeof l);
    for (uint32_t k = 0; k < 1700; k++) {                       /* 85 s */
        struct FM_CardLog_Look n = at(5000 + 50 * k, 8, FM_CardLog_NONE);
        n.live_shutter += k % 2 * 16;
        n.mode = 0x24 + k % 6;
        FM_CardLog_look(&l, &n, 1);
    }
    CHECK(l.spans == 9);
    text(sizeof out, 90000);
    int n = 0;
    for (const char *p = out; (p = strstr(p, "SPAN ")); p++)
        n++;
    CHECK(n == 6);
    HAS("LOOKS 200 WHY 0 0 0 0 0 0 0 0 200 0 DARKER - - CHANGES 200 0 MODES ");
    CHECK(l.span[2].mode[0] != l.span[2].mode[1]);
    memset(&l, 0, sizeof l);
    look(0xffffff00u, 0, 1, 1);                                 /* the clock begins again */
    look(0x100, 0, 2, 1);
    text(sizeof out, 0x200);
    HAS("L -768 0 1 ");
}

static void events(void)
{
    memset(&l, 0, sizeof l);
    look(1000, 8, FM_CardLog_NONE, 1);
    FM_CardLog_event(&l, FM_CardLog_PHOTO, 1200, 100, 41, 1);
    FM_CardLog_event(&l, FM_CardLog_PHOTO, 1250, 100, 41, 2);
    FM_CardLog_event(&l, FM_CardLog_ASKED, 1300, 0, 0, 0);
    FM_CardLog_event(&l, FM_CardLog_ASKED, 1400, 0, 0, 0);
    CHECK(l.events == 3 && l.event[0].files == 3);
    text(sizeof out, 1500);
    HAS("PHOTO 100 41 3 -800 LOOK -1000 8 - 73 800 1000 2 1500 600 1 36 4 3\r\nASKED 0 0 0 -700 LOOK");
    HAS("MORE 0 MADE -500\r\n");
    CHECK(l.events == 0);
    for (uint32_t k = 0; k < 30; k++)
        FM_CardLog_event(&l, FM_CardLog_PHOTO, 2000 + k, 100, 50 + k, 1);
    CHECK(l.events == FM_CardLog_EVENTS && l.more == 6);
    text(sizeof out, 3000);
    HAS("MORE 6 MADE -500\r\n");
}

/* Whatever is in it and however small the place is: never behind the end, and the last line is there. */
static void room(void)
{
    for (uint32_t size = 100; size < 9000; size += 97) {
        memset(&l, 0xff, sizeof l);
        l.events = FM_CardLog_EVENTS;
        l.spans = l.rests = l.busies = 1000000;
        struct FM_CardLog_Text t;
        memset(out, '!', sizeof out);
        FM_CardLog_begin(&t, out, size, ~0u, ~0u, ~0u);
        FM_CardLog_history(&t, &l, 5);
        const uint32_t n = FM_CardLog_finish(&t, &l, 5);
        CHECK(n <= size && out[size] == '!' && out[n] == '!' && out[n - 1] == '\n');
        out[n] = 0;
        CHECK(strstr(out, "END ") != 0);
    }
}

static void zones(void)
{
    struct FM_CardLog_Text t;
    uint16_t z[64] = { 0 };
    memset(out, 0, sizeof out);
    FM_CardLog_begin(&t, out, 5000, 1, 1, 1);
    FM_CardLog_zones(&t, "NONE", z);
    z[8] = 65535;
    FM_CardLog_zones(&t, "ONE", z);
    static const struct FM_CardLog_Value v[] = { { "MODE", 2 }, { "SEVENLT", -3 } };
    FM_CardLog_values(&t, "SET", v, 2);
    HAS("NONE 0\r\nONE\r\n0 0 0 0 0 0 0 0\r\n65535 0 0 0 0 0 0 0\r\n");
    HAS("SET MODE=2 SEVENLT=-3\r\n");
}

static void turns(void)
{
    struct FM_CardLog_Turn t = { 0 };
    uint32_t state = FM_CardLog_IDLE;
    CHECK(FM_CardLog_turn(&t, &state, 0, 0, 1000) == FM_CardLog_NOTHING);
    CHECK(FM_CardLog_turn(&t, &state, 1, 1, 2000) == FM_CardLog_MAKE);          /* also while the camera is busy: the numbers are those of now */
    state = FM_CardLog_READY;
    CHECK(FM_CardLog_turn(&t, &state, 1, 1, 9000) == FM_CardLog_NOTHING);
    CHECK(FM_CardLog_turn(&t, &state, 1, 0, 9200) == FM_CardLog_NOTHING);
    CHECK(FM_CardLog_turn(&t, &state, 1, 0, 9301) == FM_CardLog_WRITE);
    state = FM_CardLog_AT_CARD;
    CHECK(FM_CardLog_turn(&t, &state, 5, 0, 99999) == FM_CardLog_NOTHING);      /* the text belongs to the card, however long it takes */
    state = FM_CardLog_WRITTEN;
    CHECK(FM_CardLog_turn(&t, &state, 5, 0, 100000) == FM_CardLog_MAKE && t.written == 1 && state == FM_CardLog_IDLE);
    uint32_t writes = 0;
    state = FM_CardLog_READY;
    for (uint32_t ms = 100000; ms < 120000; ms += 40)
        if (FM_CardLog_turn(&t, &state, 0, 0, ms) == FM_CardLog_WRITE) {
            writes++;
            state = FM_CardLog_FAILED;
        }
    CHECK(writes == 3 && t.lost == 1 && t.written == 1 && state == FM_CardLog_IDLE);
    state = FM_CardLog_WRITTEN;
    FM_CardLog_turn(&t, &state, 0, 0, 130000);
    CHECK(!t.lost && t.written == 2);
}

/* What goes with a photo is what was seen before the press, not live view beginning again behind it */
static void before(void)
{
    memset(&l, 0, sizeof l);
    for (uint32_t ms = 1000; ms <= 2000; ms += 50)
        look(ms, 0, 45, 1);
    look(2050, 1, 0, 0);
    look(2100, 5, 9, 1);                                        /* too short to be a rest */
    look(2150, 1, 0, 0);
    look(2200, 6, 10, 1);
    FM_CardLog_event(&l, FM_CardLog_PHOTO, 2210, 100, 1, 1);
    CHECK(l.event[0].look.ms == 2000 && l.event[0].look.darker == 45);
    FM_CardLog_event(&l, FM_CardLog_ASKED, 2220, 0, 0, 0);
    CHECK(l.event[1].look.ms == 2200);
    for (uint32_t ms = 2250; ms <= 9000; ms += 50)
        look(ms, 7, 11, 1);
    FM_CardLog_event(&l, FM_CardLog_PHOTO, 9010, 100, 2, 1);    /* no press was seen for this one */
    CHECK(l.event[2].look.ms == 9000);
}

int main(void)
{
    before();
    history();
    spans();
    events();
    room();
    zones();
    turns();
    printf("%d checks, %d failed\n", tried, failed);
    return failed != 0;
}
