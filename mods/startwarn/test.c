/* startwarn.c on the PC, no firmware: cc -Wall -Wextra -Werror startwarn.c test.c -o t && ./t
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <string.h>
#include "startwarn.h"

static int failed, tried;
#define CHECK(x) (tried++, (x) ? (void)0 : (void)(failed++, printf("line %d: %s\n", __LINE__, #x)))
#define S(...) (&(const struct FM_StartWarning_Settings){ __VA_ARGS__ })

/* the lines in one text: "ISO 400y|SS 1/60r" */
static const char *all(const struct FM_StartWarning_Settings *s)
{
    static char text[400];
    struct FM_StartWarning_Line line[FM_StartWarning_PLACES + 1];
    memset(line, 0x55, sizeof line);
    const uint32_t n = FM_StartWarning_lines(line, s);
    text[0] = 0;
    CHECK(n <= FM_StartWarning_PLACES);
    for (const char *c = (const char *)&line[n]; c < (const char *)&line[FM_StartWarning_PLACES + 1]; c++)
        if (*c != 0x55) { CHECK(!"writes behind its lines"); break; }
    for (uint32_t k = 0; k < n; k++) {
        CHECK(memchr(line[k].name, 0, sizeof line[k].name) && memchr(line[k].value, 0, sizeof line[k].value) && line[k].place < FM_StartWarning_PLACES);
        CHECK(!k || line[k].place > line[k - 1].place);
        sprintf(text + strlen(text), "%s%s %s%c", k ? "|" : "", line[k].name, line[k].value, "wyr"[line[k].colour]);
    }
    return text;
}
#define IS(text, ...) CHECK(!strcmp(all(S(__VA_ARGS__)), text) || (printf("  got \"%s\", not \"%s\"\n", all(S(__VA_ARGS__)), text), 0))

static void lines(void)
{
    IS("", 0);                                                              /* all on auto */
    IS("ISO 400y", .iso = 400);
    IS("ISO 2500y", .iso = 2500);
    IS("ISO 3200r", .iso = 3200);
    IS("ISO 51200r", .iso = 51200);
    IS("ISO 64y", .iso = 64);
    IS("", .iso = 1000000);                                                 /* nothing we know */

    IS("SS 1/60y", .shutter = 6000);                                        /* the limit without a lens known */
    IS("SS 1/50r", .shutter = 5000);
    IS("SS 1/59r", .shutter = 5900);
    IS("SS 1/250y", .shutter = 25000);
    IS("SS 1/32000y", .shutter = 3200000);
    IS("SS 1/4r", .shutter = 400);
    IS("SS 1/1.3r", .shutter = 130);
    IS("SS 1/2.5r", .shutter = 250);
    IS("SS 1sr", .shutter = -100);
    IS("SS 1.3sr", .shutter = -130);
    IS("SS 30sr", .shutter = -3000);
    IS("SS 900sr", .shutter = -90000);
    IS("SS BULBr", .shutter = FM_StartWarning_BULB);
    IS("", .shutter = 99);                                                  /* no such time */
    IS("", .shutter = INT32_MAX);
    IS("", .shutter = -99);
    IS("", .shutter = INT32_MIN + 1);

    IS("SS 1/60y", .shutter = 6000, .focal = 3500);                         /* 35 mm: 1/60 counts */
    IS("SS 1/50r", .shutter = 5000, .focal = 3500);
    IS("SS 1/50r", .shutter = 5000, .focal = 1000);                         /* also with 10 mm */
    IS("SS 1/200y", .shutter = 20000, .focal = 20000);                      /* 200 mm */
    IS("SS 1/160r", .shutter = 16000, .focal = 20000);
    IS("SS 1/200y", .shutter = 20000, .focal = 20040);                      /* 200.4 mm is 200 mm, 200.5 is 201 */
    IS("SS 1/200r", .shutter = 20000, .focal = 20050);
    IS("SS 1/60y", .shutter = 6000, .focal = 6000);
    IS("SS 1/60r", .shutter = 6000, .focal = 6200);
    IS("SS 1/60y", .shutter = 6000, .focal = 100);                          /* no lens is so: not known */
    IS("SS 1/60y", .shutter = 6000, .focal = 99999999);
    IS("SS 1/60y", .shutter = 6000, .focal = UINT32_MAX);

    IS("F 5.6y", .aperture = 560);
    IS("F 2.0y", .aperture = 200);                                           /* as cameras write it */
    IS("F 9.0r", .aperture = 900);                                           /* red from f/9 */
    IS("F 9.0r", .aperture = 895);
    IS("F 8.9y", .aperture = 894);
    IS("F 8.0y", .aperture = 800);
    IS("F 10r", .aperture = 1000);
    IS("F 1.4y", .aperture = 140);
    IS("F 16r", .aperture = 1600);
    IS("F 22r", .aperture = 2200);
    IS("", .aperture = 20);
    IS("", .aperture = 65535);

    IS("EV +0.3y", .ev = 1);
    IS("EV -0.7y", .ev = -2);
    IS("EV +1y", .ev = 3);
    IS("EV +1.3y", .ev = 4);
    IS("EV -1.3y", .ev = -4);
    IS("EV +1.7r", .ev = 5);
    IS("EV -1.7r", .ev = -5);
    IS("EV +5r", .ev = 15);
    IS("EV -5r", .ev = -15);
    IS("", .ev = 16);
    IS("", .ev = -128);

    static const char *const drives[] = { "", "DRIVE CLy", "DRIVE CHy", "DRIVE AE BKTy", "DRIVE FILM BKTy", "DRIVE DR BKTy", "DRIVE ISO BKTy", "DRIVE WB BKTy", "DRIVE FOCUS BKTy", "DRIVE MULTIy",
                                          "DRIVE PANORAMAy", "DRIVE ADVy" };
    _Static_assert(sizeof drives / sizeof *drives == FM_StartWarning_DRIVES, "each one");
    for (int k = 0; k < 256; k++)
        CHECK(!strcmp(all(S(.drive = k)), k < FM_StartWarning_DRIVES ? drives[k] : ""));
    static const char *const balances[] = { "", "WB FINEy", "WB SHADEy", "WB FLUO 1y", "WB FLUO 2y", "WB FLUO 3y", "WB TUNGSTENy", "WB WATERy", "WB CUSTOM 1y", "WB CUSTOM 2y", "WB CUSTOM 3y" };
    for (int k = 0; k < 256; k++)
        if (k != FM_StartWarning_KELVIN)
            CHECK(!strcmp(all(S(.balance = k, .kelvin = 5600)), k < FM_StartWarning_KELVIN ? balances[k] : ""));
    IS("WB 5600Ky", .balance = FM_StartWarning_KELVIN, .kelvin = 5600);
    IS("WB 10000Ky", .balance = FM_StartWarning_KELVIN, .kelvin = 10000);
    IS("WB KELVINy", .balance = FM_StartWarning_KELVIN);                    /* it is not on auto, only the number isn't known */
    IS("WB KELVINy", .balance = FM_StartWarning_KELVIN, .kelvin = 4000000);

    IS("FOCUS Mr", .focus_manual = 1);
    IS("OIS OFFr", .ois_off = 1);
    IS("ISO 400y|DRIVE CLy|SS 1/250y|F 5.6y|FOCUS Mr|OIS OFFr|WB SHADEy", .iso = 400, .drive = FM_StartWarning_CL, .shutter = 25000, .ev = -3, .aperture = 560, .focus_manual = 1, .ois_off = 1,
       .balance = FM_StartWarning_SHADE, .all_fixed = 1);
    IS("DRIVE CLy|SS 1/250y|EV -1y|F 5.6y", .drive = FM_StartWarning_CL, .shutter = 25000, .ev = -3, .aperture = 560);
    IS("MOVIE w", .movie = 1, .iso = 400, .drive = FM_StartWarning_CL, .shutter = 25000, .ev = 5, .aperture = 560, .focus_manual = 1, .ois_off = 1, .balance = 2);
}

static void when(uint32_t t)
{
    struct FM_StartWarning s = { 0 };
    struct FM_StartWarning_Clock c = { 0 };
    uint32_t n = 0;
    CHECK(!FM_StartWarning_draw(&s, n, 1, 0, t) && !FM_StartWarning_clock(&c, &s, n, 0, t));        /* no start seen */

    n = FM_StartWarning_next(n, 1);
    CHECK(n & 1);
    CHECK(!FM_StartWarning_draw(&s, n, 0, 0, t) && !FM_StartWarning_clock(&c, &s, n, 0, t));        /* the screen isn't there yet */
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t += 900));
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t + 9999) && !FM_StartWarning_draw(&s, n, 1, 0, t + 10000));      /* ten seconds from the first picture */
    CHECK(!FM_StartWarning_draw(&s, n, 1, 0, t + 10001) && !FM_StartWarning_clock(&c, &s, n, 0, t + 10001) && !FM_StartWarning_draw(&s, n, 1, 0, t + 0x80000000));     /* and never again */

    n = FM_StartWarning_next(n, 1);                                         /* two starts without anything between */
    CHECK(n & 1 && FM_StartWarning_draw(&s, n, 1, 0, t += 5000));
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t + 500) && !FM_StartWarning_draw(&s, n, 1, 1, t + 501) && !FM_StartWarning_draw(&s, n, 1, 0, t + 502));    /* pressed */

    n = FM_StartWarning_next(n, 1);                                         /* asleep, playback or off in the middle */
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t += 5000));
    n = FM_StartWarning_next(n, 0);
    CHECK(!(n & 1) && !FM_StartWarning_draw(&s, n, 1, 0, t + 100) && FM_StartWarning_next(n, 0) != n && !(FM_StartWarning_next(n, 0) & 1));
    n = FM_StartWarning_next(n, 1);
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t + 200) && FM_StartWarning_draw(&s, n, 1, 0, t + 10199) && !FM_StartWarning_draw(&s, n, 1, 0, t + 10200));

    n = FM_StartWarning_next(n, 1);                                         /* woken with the button: it counts once it was let go */
    CHECK(FM_StartWarning_draw(&s, n, 1, 1, t += 5000) && FM_StartWarning_draw(&s, n, 1, 1, t + 300) && FM_StartWarning_draw(&s, n, 1, 0, t + 400) && !FM_StartWarning_draw(&s, n, 1, 1, t + 500));
    n = FM_StartWarning_next(n, 1);                                         /* held all the time */
    CHECK(FM_StartWarning_draw(&s, n, 1, 1, t += 5000) && !FM_StartWarning_draw(&s, n, 1, 1, t + 10000));
    n = FM_StartWarning_next(n, 1);                                         /* pressed before the first picture, as when a press wakes the camera and is seen late: nothing was shown yet, so nothing ends */
    CHECK(!FM_StartWarning_draw(&s, n, 0, 0, t += 5000) && !FM_StartWarning_draw(&s, n, 0, 1, t + 10) && FM_StartWarning_draw(&s, n, 1, 1, t + 500) && FM_StartWarning_draw(&s, n, 1, 0, t + 600)
          && !FM_StartWarning_draw(&s, n, 1, 1, t + 700));
    n = FM_StartWarning_next(n, 1);                                         /* and let go before it */
    CHECK(!FM_StartWarning_draw(&s, n, 0, 1, t += 5000) && !FM_StartWarning_draw(&s, n, 0, 0, t + 10) && FM_StartWarning_draw(&s, n, 1, 0, t + 500) && !FM_StartWarning_draw(&s, n, 1, 1, t + 600));
    n = FM_StartWarning_next(n, 1);                                         /* seen for the first time with the first picture */
    CHECK(!FM_StartWarning_draw(&s, n, 0, 0, t += 5000) && FM_StartWarning_draw(&s, n, 1, 1, t + 500) && !FM_StartWarning_draw(&s, n, 1, 1, t + 10500));

    n = FM_StartWarning_next(n, 1);                                         /* a menu over it: the time goes on */
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t += 5000) && !FM_StartWarning_draw(&s, n, 0, 0, t + 500) && FM_StartWarning_draw(&s, n, 1, 0, t + 1000) && !FM_StartWarning_draw(&s, n, 0, 0, t + 1500)
          && !FM_StartWarning_draw(&s, n, 1, 0, t + 10500));
    n = FM_StartWarning_next(n, 1);                                         /* no live view for long: too late */
    CHECK(!FM_StartWarning_draw(&s, n, 0, 0, t += 5000) && !FM_StartWarning_draw(&s, n, 1, 0, t + 10001) && !FM_StartWarning_draw(&s, n, 1, 0, t + 10002));
    n = FM_StartWarning_next(n, 1);
    CHECK(!FM_StartWarning_draw(&s, n, 0, 0, t += 5000) && FM_StartWarning_draw(&s, n, 1, 0, t + 9999));

    CHECK(FM_StartWarning_next(UINT32_MAX, 1) == 1 && FM_StartWarning_next(UINT32_MAX, 0) == 0 && FM_StartWarning_next(UINT32_MAX - 1, 1) == UINT32_MAX);
}

/* the clock looks each 73 ms: how many drawings are asked for, and the text goes in time if each is made */
static void clock(uint32_t t)
{
    struct FM_StartWarning s = { 0 };
    struct FM_StartWarning_Clock c = { 0 };
    uint32_t n = FM_StartWarning_next(0, 1), start = t, asked = 0, gone = 0;
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t));
    for (; t - start < 20000; t += 73)
        if (FM_StartWarning_clock(&c, &s, n, 0, t)) {
            asked++;
            if (!FM_StartWarning_draw(&s, n, 1, 0, t + 5) && !gone)
                gone = t + 5 - start;
        }
    CHECK(gone >= 10000 && gone <= 10000 + 73 + 5 && asked >= 3 && asked <= 41);

    n = FM_StartWarning_next(n, 1);                                         /* pressed: at the next look, whenever the last wish was */
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t));
    for (int k = 0; k < 5; k++)
        FM_StartWarning_clock(&c, &s, n, 0, t += 73);
    CHECK(FM_StartWarning_clock(&c, &s, n, 1, t += 73));
    CHECK(!FM_StartWarning_clock(&c, &s, n, 1, t + 73));                    /* not again and again */
    CHECK(!FM_StartWarning_draw(&s, n, 1, 1, t + 80) && !FM_StartWarning_clock(&c, &s, n, 1, t + 500));
    n = FM_StartWarning_next(n, 1);                                         /* held from the start on: no reason to ask */
    CHECK(FM_StartWarning_draw(&s, n, 1, 1, t += 5000));
    FM_StartWarning_clock(&c, &s, n, 1, t + 1);
    CHECK(!FM_StartWarning_clock(&c, &s, n, 1, t + 74));

    n = FM_StartWarning_next(n, 1);                                         /* nobody draws: the wishes come to an end */
    CHECK(FM_StartWarning_draw(&s, n, 1, 0, t += 5000));
    asked = 0;
    for (start = t; t - start < 60000; t += 73)
        asked += FM_StartWarning_clock(&c, &s, n, 0, t);
    CHECK(asked >= 8 && asked <= 82);
    n = FM_StartWarning_next(n, 1);                                         /* a new start that was not drawn yet, or another state of the camera */
    CHECK(!FM_StartWarning_clock(&c, &s, n, 0, s.since + 300) && !FM_StartWarning_clock(&c, &s, n, 1, s.since + 600));
}

int main(void)
{
    lines();
    static const uint32_t from[] = { 0, 1, 1000, UINT32_MAX - 6000, UINT32_MAX - 1000, UINT32_MAX, 0x7ffffc00 };
    for (uint32_t k = 0; k < sizeof from / sizeof *from; k++) {
        when(from[k]);
        clock(from[k]);
    }
    printf("%d checks, %d failed\n", tried, failed);
    return !!failed;
}
