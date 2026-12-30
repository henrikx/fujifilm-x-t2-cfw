/* formatguard.c on the PC, no firmware: cc -Wall -Wextra -Werror formatguard.c test.c -o t && ./t
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <string.h>
#include "formatguard.h"

static int failed, tried;
#define CHECK(x) (tried++, (x) ? (void)0 : (void)(failed++, printf("line %d: %s\n", __LINE__, #x)))
#define press(at) FM_FormatGuard_press(&g, now, at)
#define drawn(place) FM_FormatGuard_drawn(&g, now, FM_FormatGuard_##place)
#define order() FM_FormatGuard_order(&g, now)
static struct FM_FormatGuard g;
static uint32_t now;
enum { OURS = 0x12345678, OTHER = 0x12345679, HALF = 7 };

static void start(void)
{
    memset(&g, 0, sizeof g);
    now = OURS;
    CHECK(!drawn(ELSEWHERE) && !drawn(ELSEWHERE));
}

static void two_presses(uint32_t t)
{
    start();
    CHECK(!drawn(CHOICE));                          /* nothing before the first press */
    CHECK(press(t) && order());
    CHECK(drawn(CHOICE) && drawn(CHOICE) && order());
    CHECK(!press(t + 1000));
    CHECK(drawn(CHOICE));                           /* a drawing from before the question */
    CHECK(!drawn(QUESTION) && !drawn(QUESTION) && !drawn(WORKING));
    CHECK(!order());
    CHECK(!drawn(WORKING) && !drawn(QUESTION) && !drawn(CHOICE));
    CHECK(!press(t + 9000) && !order());            /* our files are gone: nothing is stopped any more */
}

static void one_press_only(void)
{
    start();
    CHECK(press(1000) && press(1030) && press(1001 + FM_FormatGuard_APART_MS));      /* bounces; and the text was not drawn yet */
    CHECK(drawn(CHOICE) && press(1000 + FM_FormatGuard_APART_MS - 1) && order());
    CHECK(!press(1000 + FM_FormatGuard_APART_MS));
}

static void forgotten(void)
{
    for (int k = 0; k < 2; k++) {
        start();
        CHECK(press(1000) && drawn(CHOICE));
        CHECK(!drawn(ELSEWHERE) && !drawn(CHOICE));
        CHECK(press(5000) && order() && drawn(CHOICE) && !press(6000));
    }
    start();                                        /* the question left without an answer */
    CHECK(press(1000) && drawn(CHOICE) && !press(2000) && !drawn(QUESTION) && !drawn(CHOICE) && order());
    CHECK(press(3000) && drawn(CHOICE) && order() && !press(4000) && !drawn(QUESTION) && !drawn(ELSEWHERE) && order());
}

static void another_card(void)
{
    start();
    now = OTHER;
    CHECK(!press(1000) && !drawn(CHOICE) && !order());
    now = OURS;                                     /* ours again */
    CHECK(press(2000) && order());
    CHECK(drawn(CHOICE));
    now = OTHER;                                    /* changed with the text on the screen */
    CHECK(!drawn(CHOICE) && !press(3000) && !order());
    now = OURS;
    CHECK(press(4000) && order());
}

static void the_card_is_noted(void)
{
    memset(&g, 0, sizeof g);
    now = 0;
    CHECK(!drawn(ELSEWHERE) && !drawn(ELSEWHERE) && !press(1000) && !order());        /* none read yet */
    now = HALF;                             /* caught while it is being written */
    CHECK(!drawn(ELSEWHERE));
    now = OURS;
    CHECK(!drawn(ELSEWHERE) && !press(1100) && !drawn(ELSEWHERE) && press(1200));
    now = OTHER;
    CHECK(!drawn(ELSEWHERE) && !drawn(ELSEWHERE) && !press(1300));                    /* the first one stays */
}

int main(void)
{
    two_presses(1000);
    two_presses(0xffffff00u);                       /* the clock begins again at 0 */
    two_presses(0);
    one_press_only();
    forgotten();
    another_card();
    the_card_is_noted();
    printf("%d checks, %d failed\n", tried, failed);
    return failed != 0;
}
