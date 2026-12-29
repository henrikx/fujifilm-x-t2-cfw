/* highlight.c on the PC, no firmware: cc -Wall -Wextra -Werror highlight.c test.c -o t && ./t
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "highlight.h"

static int failed, tried;
#define CHECK(x) (tried++, (x) ? (void)0 : (void)(failed++, printf("line %d: %s\n", __LINE__, #x)))
enum { C = FM_Highlight_COLOURS, Z = FM_Highlight_ZONES, F100 = 4095, F400 = 1215 };
static const uint32_t ALL[C] = { 8432, 21080, 8432 };

/* A made-up unit and what the camera would see. The limit written after result n counts from result n + delay on; each point is 0..4095. light: how many points of a zone lie at which value */
struct unit { uint32_t reg, line[64], n, delay; };
struct numbers { uint32_t count[C][Z], sum[C][Z]; };
static uint32_t bright;                                 /* full points in zone 9 of red */
static uint32_t rest = 400;
static uint32_t half;                                   /* a unit that takes the limit in the middle of a picture: the upper zones are still made with the one before */
static void made(const struct unit *u, uint32_t limit, uint32_t before, struct numbers *to)
{
    (void)u;
    for (int c = 0; c < C; c++)
        for (int z = 0; z < Z; z++) {
            const uint32_t l = half && z < 32 ? before : limit;
            const uint32_t full = c == 0 && z == 9 ? bright : 0, value = rest;      /* the rest */
            to->count[c][z] = (l >= value ? ALL[c] - full : 0) + (l >= 4095 ? full : 0);
            to->sum[c][z] = (l >= value ? (ALL[c] - full) * value : 0) + (l >= 4095 ? full * 4095 : 0);
        }
}

struct seen { uint32_t sets, backs, takes, replaced, read_replaced, wrong, read_wrong, tests, taken_missing, taken_limit; };

/* One camera of n results; own: its limit; pattern: which of four results are read. wrong: a result that the readers got with numbers of another limit than the camera's. */
static struct seen play(struct FM_Highlight_Turns *t, struct unit *u, uint32_t n, uint32_t own, uint32_t wanted, uint32_t pattern, uint32_t form, uint32_t *ms)
{
    struct seen s = { 0 };
    static struct numbers now, kept, real;
    for (uint32_t k = 0; k < n; k++) {
        const uint32_t limit = u->line[(u->n - u->delay) % 64], before = u->line[(u->n - u->delay - 1) % 64];
        made(u, limit, before, &now); made(u, own, own, &real);
        uint32_t missing = 0;
        for (int c = 0; c < C; c++)
            for (int z = 0; z < Z; z++)
                missing |= now.count[c][z] != ALL[c];
        const uint32_t read = pattern >> u->n % 4 & 1;
        *ms += 18;
        const struct FM_Highlight_Result r = { form, u->reg, own, wanted, read, missing, (uint32_t)FM_Highlight_dark(now.count[0], now.sum[0]), *ms };
        uint32_t todo = FM_Highlight_turn(t, &r);
        if (todo & FM_Highlight_JUDGE) {
            s.tests++;
            if (FM_Highlight_tested(t, FM_Highlight_judge(kept.count[0], kept.sum[0], now.count[0])))
                todo |= FM_Highlight_REPLACE;
        }
        if (todo & FM_Highlight_TAKE) {
            s.takes++; s.taken_limit = limit; s.taken_missing = ALL[0] - now.count[0][9];
        }
        if (todo & FM_Highlight_REPLACE) {
            s.replaced++; s.read_replaced += read; now = kept;
        }
        if (memcmp(&now, &real, sizeof now)) {
            s.wrong++; s.read_wrong += read;
        }
        if (todo & FM_Highlight_KEEP)
            kept = now;
        if (todo & FM_Highlight_SET) {
            CHECK(!(t->ours & 1) && t->ours <= FM_Highlight_TOP);
            s.sets++; u->reg = t->ours;
        }
        if (todo & FM_Highlight_BACK) {
            CHECK(t->own == own);
            s.backs++; u->reg = t->own;
        }
        u->line[u->n % 64] = u->reg;                    /* what stands there when the next picture begins */
        u->n++;
    }
    return s;
}

static void start(struct FM_Highlight_Turns *t, struct unit *u, uint32_t own, uint32_t delay)
{
    memset(t, 0, sizeof *t); memset(u, 0, sizeof *u);
    u->reg = own; u->delay = delay; u->n = 128;
    for (int k = 0; k < 64; k++)
        u->line[k] = own;
}

/* What was found, in short: "R 4% G 12% B <1%", only the colours with full points; "RAW ?1" if nothing can be said, with `why`. */
static void line_of(char *to, const struct FM_Highlight_Full *f)
{
    const char *words = "RAW ?";
    char *const start = to;
    if (f->why != FM_Highlight_SAID) {
        while (*words)
            *to++ = *words++;
        *to++ = (char)('0' + f->why);
    } else
        for (uint32_t c = 0; c < C; c++)
            if (f->zone[c][0] | f->zone[c][1]) {
                const uint32_t part = f->share[c] < 100 ? 0 : (f->share[c] + 50) / 100;
                if (to != start)
                    *to++ = ' ';
                *to++ = "RGB"[c];
                *to++ = ' ';
                if (!part)
                    *to++ = '<';
                if (part >= 100)
                    *to++ = '1';
                if (part >= 10)
                    *to++ = (char)('0' + part / 10 % 10);
                *to++ = part ? (char)('0' + part % 10) : '1';
                *to++ = '%';
            }
    *to = 0;
}

int main(void)
{
    struct FM_Highlight_Turns t; struct unit u; struct seen s;
    uint32_t ms = 1000;

    /* the limit: 4095 / 2^stops, a little below; even; nothing for the noise */
    CHECK(FM_Highlight_limit(0) >= 3940 && FM_Highlight_limit(0) <= 3960);
    CHECK(FM_Highlight_limit(95) >= 2044 && FM_Highlight_limit(95) <= 2048 && FM_Highlight_limit(195) >= 1022 && FM_Highlight_limit(195) <= 1024);
    CHECK(FM_Highlight_limit(45) >= 2890 && FM_Highlight_limit(45) <= 2900);
    CHECK(FM_Highlight_limit(500) >= 122 && FM_Highlight_limit(500) <= 128 && FM_Highlight_limit(501) == 0 && FM_Highlight_limit(100000) == 0);
    CHECK(FM_Highlight_limit(-1) <= FM_Highlight_TOP && FM_Highlight_limit(-300) == FM_Highlight_TOP && FM_Highlight_limit(-100000) == FM_Highlight_TOP);
    for (int32_t d = -400; d <= 500; d++)
        CHECK(!(FM_Highlight_limit(d) & 1) && FM_Highlight_limit(d) >= 100 && FM_Highlight_limit(d) <= FM_Highlight_limit(d - 1));

    /* units that take a limit from the next picture, the one after, or later; the camera's limit counts everything or not; every way to read. The readers never get a number of ours, and we get ours */
    const uint32_t patterns[] = { 3, 0, 15, 5, 1 };
    for (uint32_t delay = 1; delay <= 5; delay++)
        for (int o = 0; o < 2; o++)
            for (int p = 0; p < 5; p++)
                for (bright = 0; bright <= 300; bright += 300) {
                    const uint32_t own = o ? F400 : F100, wanted = 2894;
                    start(&t, &u, own, delay);
                    s = play(&t, &u, 600, own, wanted, patterns[p], 7, &ms);
                    CHECK(!s.wrong && !t.fault);
                    CHECK(t.delay == delay && s.takes >= 8 && s.taken_limit == wanted && s.taken_missing == bright);
                    CHECK(s.sets == s.backs + (u.reg != own) && s.sets - s.takes <= 2 && s.sets <= 600 * 18 / 300 + 1);
                    if (patterns[p] == 3 && delay == 1 && !o)       /* idle live view: after the test nobody ever gets a kept number */
                        CHECK(s.read_replaced <= FM_Highlight_LATEST);
                    s = play(&t, &u, 600, own, wanted, patterns[p], 7, &ms);
                    CHECK(!s.wrong && s.tests == 0);
                    if (patterns[p] == 3 && delay == 1 && !o)
                        CHECK(s.read_replaced == 0);
                    /* off: the camera's limit is back at once, and stays */
                    play(&t, &u, 1, own, 0, patterns[p], 7, &ms); s = play(&t, &u, 100, own, 0, patterns[p], 7, &ms);
                    CHECK(u.reg == own && !s.wrong && !s.sets && s.takes <= (delay > 1));       /* one under way may still come, its reader drops it */
                }
    bright = 300;
    /* a unit without effect: no result of ours, and after some tests a rest; longer from time to time, 64 s at most */
    start(&t, &u, F100, 1);
    { struct seen all = { 0 }; uint32_t set[64], sets = 0; const uint32_t begin = ms;
      while (ms - begin < 400000) { for (int q = 0; q < 64; q++) u.line[q] = F100; s = play(&t, &u, 1, F100, 2894, 3, 7, &ms); all.takes += s.takes; all.wrong += s.wrong; if (s.sets && sets < 64) set[sets++] = ms - begin; }
      CHECK(all.takes == 0 && !all.wrong && sets >= 9 * FM_Highlight_TRIES && sets <= 10 * FM_Highlight_TRIES);         /* pauses of 2, 4, 8, 16, 32, 64, 64 ... */
      for (uint32_t k = 1; k < 9; k++) {
          const uint32_t pause = set[3 * k] - set[3 * k - 1], least = 2000u << (k < 6 ? k - 1 : 5);
          CHECK(pause >= least && pause < least + 1500);
      }
      CHECK(FM_Highlight_failed(&t) == FM_Highlight_NO_EFFECT);
      /* then it works after all: found again, and after some good turns the next pause is the first one */
      ms += 64000; start(&t, &u, F100, 1); t.fails = 6; t.why = FM_Highlight_NO_EFFECT; CHECK(FM_Highlight_failed(&t) == FM_Highlight_NO_EFFECT);
      s = play(&t, &u, 100, F100, 2894, 3, 7, &ms); CHECK(s.takes && !FM_Highlight_failed(&t) && t.fails == 6);
      s = play(&t, &u, 300, F100, 2894, 3, 7, &ms); CHECK(s.takes && !t.fails && !s.wrong); }
    /* going from mode to mode does not give it more tests */
    start(&t, &u, F100, 1);
    { uint32_t sets = 0; const uint32_t begin = ms;
      while (ms - begin < 200000) { for (int q = 0; q < 64; q++) u.line[q] = F100; s = play(&t, &u, 1, F100, 2894, 3, 7 + (ms - begin) / 900 % 2, &ms); sets += s.sets; CHECK(!s.wrong && !s.takes); }
      CHECK(sets >= 12 && sets <= 24); }
    /* one that takes it in the middle of a picture: no word from it either */
    half = 1; start(&t, &u, F100, 1); s = play(&t, &u, 1200, F100, 2894, 3, 7, &ms); half = 0;
    CHECK(s.takes == 0 && FM_Highlight_failed(&t) == FM_Highlight_NO_EFFECT && !s.wrong);
    /* one that is slower than a test waits: nothing of it gets through, and no other test before the pause is over */
    for (uint32_t delay = 7; delay < 32; delay++) {
        start(&t, &u, F100, delay); s = play(&t, &u, 100, F100, 2894, 3, 7, &ms); CHECK(!s.wrong && s.sets == 1 && !s.takes && t.tries == FM_Highlight_TRIES);
        s = play(&t, &u, 11000, F100, 2894, 3, 7, &ms); CHECK(!s.wrong && s.sets <= 8 && !s.takes && FM_Highlight_failed(&t) == FM_Highlight_NO_EFFECT);
    }
    /* too dark: no test, however long; then light */
    for (uint32_t own = F400; own <= F100; own += F100 - F400) {
        rest = FM_Highlight_LIT - 1; start(&t, &u, own, 1); s = play(&t, &u, 2000, own, 2894, 3, 7, &ms);
        CHECK(!s.sets && !s.replaced && t.dark && !t.tries);
        rest = 400; s = play(&t, &u, 200, own, 2894, 3, 7, &ms); CHECK(s.takes && !t.dark && !s.wrong);
    }
    /* another mode, but the unit was not started anew and still works off our limit: nothing of it gets through, in a test or later, at any moment */
    for (uint32_t delay = 1; delay <= 6; delay++)
        for (uint32_t own = F400; own <= F100; own += F100 - F400)
            for (int known = 0; known < 2; known++)
                for (uint32_t moment = 0; moment < 9; moment++)
                    for (uint32_t form = 0; form < 9; form += 8) {
                        start(&t, &u, own, delay);
                        if (known) play(&t, &u, 300, own, 2894, 3, 7, &ms);
                        while (!play(&t, &u, 1, own, 2894, 3, 7, &ms).sets) ;
                        s = play(&t, &u, moment, own, 2894, 3, 7, &ms); CHECK(!s.wrong);
                        s = play(&t, &u, 60, own, 2894, 3, form, &ms); CHECK(!s.wrong && !t.fault && (form || u.reg == own));
                    }
    /* the camera's limit is another one than it has to be, unknown, or even: hands off */
    start(&t, &u, F100, 1); u.reg = 2175; s = play(&t, &u, 200, F100, 2894, 3, 7, &ms); CHECK(!s.sets && !s.backs);
    start(&t, &u, 1214, 1); s = play(&t, &u, 200, 1214, 2894, 3, 7, &ms); CHECK(!s.sets);
    start(&t, &u, F100, 1); s = play(&t, &u, 200, F100, 2894, 3, 0, &ms); CHECK(!s.sets);      /* dummy zones */
    /* another mode in the middle of a turn: the camera has written its own limit; ours is not written over it, the kept numbers of the old one are not used, and the test begins anew */
    for (uint32_t own = F400; own <= F100; own += F100 - F400) {
        start(&t, &u, own, 1); play(&t, &u, 100, own, 2894, 3, 7, &ms);
        while (!play(&t, &u, 1, own, 2894, 3, 7, &ms).sets) ;
        u.reg = own; for (int k = 0; k < 64; k++) u.line[k] = own;
        s = play(&t, &u, 1, own, 2894, 3, 0, &ms); CHECK(!s.backs && !s.replaced && !s.wrong && u.reg == own);
        s = play(&t, &u, 40, own, 2894, 3, 8, &ms); CHECK(!s.wrong && s.tests);
        /* and should it have left ours there, ours goes */
        while (!play(&t, &u, 1, own, 2894, 3, 8, &ms).sets) ;
        s = play(&t, &u, 1, own, 2894, 3, 0, &ms); CHECK(s.backs == 1 && u.reg == own);
        /* a long rest in the middle of one: as another mode */
        play(&t, &u, 100, own, 2894, 3, 7, &ms);
        while (!play(&t, &u, 1, own, 2894, 3, 7, &ms).sets) ;
        u.reg = own; for (int k = 0; k < 64; k++) u.line[k] = own;
        ms += 60000; s = play(&t, &u, 1, own, 2894, 3, 7, &ms); CHECK(!s.replaced && !s.backs);
    }
    /* the camera writes its own limit in the middle of a turn (another dynamic range): not written over, and no result from that turn */
    start(&t, &u, F100, 2); play(&t, &u, 200, F100, 2894, 3, 7, &ms);
    while (!play(&t, &u, 1, F100, 2894, 3, 7, &ms).sets) ;
    u.reg = 2175; s = play(&t, &u, 4, 2175, 2894, 3, 7, &ms); CHECK(!s.backs && !s.takes && u.reg == 2175);
    /* with everything counted a point can't be missing outside of a turn. One such result: handed on as it was kept, and no fault; two of them: ours stays away for a while, then all is found anew */
#define AT_REST() do { start(&t, &u, F100, 1); play(&t, &u, 200, F100, 2894, 3, 7, &ms); while (play(&t, &u, 1, F100, 2894, 3, 7, &ms), t.open || !t.rest) ; } while (0)
#define ODD_ONE() do { for (int k = 0; k < 64; k++) u.line[k] = 2894; s = play(&t, &u, 1, F100, 2894, 3, 7, &ms); for (int k = 0; k < 64; k++) u.line[k] = F100; } while (0)
    AT_REST(); ODD_ONE(); CHECK(s.replaced == 1 && !s.wrong && !t.fault);
    s = play(&t, &u, 300, F100, 2894, 3, 7, &ms); CHECK(s.takes > 8 && !s.tests && !t.fault);
    ODD_ONE(); CHECK(!t.fault);
    AT_REST(); ODD_ONE(); play(&t, &u, 20, F100, 2894, 3, 7, &ms); while (t.open) play(&t, &u, 1, F100, 2894, 3, 7, &ms);
    ODD_ONE(); CHECK(s.replaced == 1 && !s.wrong && t.fault && FM_Highlight_failed(&t) == FM_Highlight_FAULT);
    s = play(&t, &u, 2000 / 18, F100, 2894, 3, 7, &ms); CHECK(!s.sets && !s.wrong);
    s = play(&t, &u, 60, F100, 2894, 3, 7, &ms); CHECK(s.tests == 1 && !s.wrong && t.delay == 1 && !FM_Highlight_failed(&t) && s.takes);
    s = play(&t, &u, 300, F100, 2894, 3, 7, &ms); CHECK(s.takes > 8 && !t.fails);
    /* a fault that comes back each time: the pauses grow, and hardly anything is written. What is missing for good is not ours: after a second nothing is replaced any more */
    AT_REST();
    { uint32_t sets = 0, replaced = 0; const uint32_t begin = ms;
      while (ms - begin < 300000) {
          if (!t.open && t.delay) { ODD_ONE(); replaced += s.replaced; } else s = play(&t, &u, 1, F100, 2894, 3, 7, &ms);
          sets += s.sets;
      }
      CHECK(t.fails == FM_Highlight_LONGER && sets <= 20 && replaced <= 10 * 60); }
    /* the first results after a press, a menu or another mode are half made ones: no fault, however many, and as they are without us */
    for (int what = 0; what < 3; what++)
        for (int n = 1; n <= FM_Highlight_LATEST; n++) {
            AT_REST(); const uint32_t form = what == 2 ? 8 : 7;
            if (what == 0) ms += 3000;
            if (what == 1) { ms += 200; t.calm = 0; }           /* a short one: whoever calls has left out results without use */
            for (int k = 0; k < n; k++) { for (int q = 0; q < 64; q++) u.line[q] = 2894; s = play(&t, &u, 1, F100, 2894, 3, form, &ms); CHECK(!s.replaced && !s.sets); }
            for (int q = 0; q < 64; q++) u.line[q] = F100;
            s = play(&t, &u, 100, F100, 2894, 3, form, &ms); CHECK(!t.fault && !s.wrong && s.takes);
        }

    /* the test: too dark; only some zones */
    static struct numbers a, b;
    made(&u, 4095, 4095, &a); made(&u, 0, 0, &b);
    CHECK(FM_Highlight_judge(a.count[0], a.sum[0], b.count[0]) == 1 && FM_Highlight_judge(a.count[0], a.sum[0], a.count[0]) == 0);
    memcpy(b.count[1], a.count[1], sizeof b.count[1]); CHECK(FM_Highlight_judge(a.count[0], a.sum[0], b.count[0]) == -1);
    for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) a.sum[c][z] = ALL[c] * 3;
    CHECK(FM_Highlight_judge(a.count[0], a.sum[0], b.count[0]) == -2);

    /* what is full */
    struct FM_Highlight_Marks m = { 0 };
    static uint32_t count[C][Z];
    char line[32];
#define LINE(want) (line_of(line, &m.now), !strcmp(line, want))
#define ALL_THERE() do { for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) count[c][z] = ALL[c]; } while (0)
    ALL_THERE();
    CHECK(LINE("") && FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 0 && !m.now.any && LINE(""));
    count[0][9] = ALL[0] - 9;                   /* 0.107 %, but too few */
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 0);
    count[0][9] = ALL[0] - 10; count[1][63] = ALL[1] - 21;             /* 21 of 21080 is just below 0.1 % */
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && m.now.any && FM_Highlight_full(&m.now, 0, 1, 1) && !FM_Highlight_full(&m.now, 1, 7, 7) && LINE("R <1%"));
    count[1][63] = ALL[1] - 22;
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && FM_Highlight_full(&m.now, 1, 7, 7) && LINE("R <1% G <1%"));
    /* trembling at the limit changes nothing; gone for good after the second time below the lower one */
    uint32_t number = m.now.number;
    for (int k = 0; k < 50; k++) {
        count[0][9] = ALL[0] - (k & 1 ? 12 : 6); count[1][63] = ALL[1] - (k & 1 ? 25 : 12);
        CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 0 && m.now.number == number);
    }
    count[0][9] = ALL[0] - 1; CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 0);
    count[0][9] = ALL[0] - 6; CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 0);
    count[0][9] = ALL[0]; CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 0);
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && !FM_Highlight_full(&m.now, 0, 1, 1) && LINE("G <1%") && m.now.number != number);
    /* shares of the whole picture; small changes are not shown */
    ALL_THERE();
    for (int z = 0; z < 8; z++) { count[0][z] = 0; count[1][z] = ALL[1] / 2; count[2][z] = ALL[2] - 100; }
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && LINE("R 13% G 6% B <1%"));
    count[0][8] = ALL[0] - 1000; number = m.now.number; FM_Highlight_count(&m, (const void *)count, ALL, 0, ms); CHECK(LINE("R 13% G 6% B <1%"));
    for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) count[c][z] = 0;
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && LINE("R 100% G 100% B 100%"));
    for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) count[c][z] = ALL[c] + 5;        /* more than there are: none missing */
    FM_Highlight_count(&m, (const void *)count, ALL, 0, ms); CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && !m.now.any);
    /* live view brighter than the photo: something full says nothing about the photo, nothing full says that nothing is */
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 1, ms) == 0 && m.now.why == FM_Highlight_SAID && LINE(""));
    count[2][40] = 100;
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 1, ms) == 1 && m.now.why == FM_Highlight_BRIGHTER && m.now.any && !m.now.zone[2][1] && !m.now.share[2] && LINE("RAW ?1"));
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 1, ms) == 0);
    CHECK(FM_Highlight_count(&m, (const void *)count, ALL, 0, ms) == 1 && LINE("B 2%"));
    CHECK(FM_Highlight_nothing(&m, FM_Highlight_RANGE, ms) == 1 && LINE("RAW ?3") && FM_Highlight_nothing(&m, FM_Highlight_RANGE, ms) == 0);
    CHECK(FM_Highlight_nothing(&m, FM_Highlight_SAID, ms) == 1 && LINE("") && !m.now.any);
    /* what others get: 0 where nothing is marked, however much is missing; never less than 0.1 % where it is; no overflow in the largest zone there can be */
    static uint16_t share[C][Z];
    const uint32_t large[C] = { 4000 * 4000 / 36 * 8, 4000 * 4000 / 36 * 20, 0 };
    ALL_THERE(); memset(&m.now, 0, sizeof m.now);
    for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) count[c][z] = ALL[c] - (uint32_t)z * ALL[c] / 63, m.now.zone[c][z / 32] |= (uint32_t)(z != 40) << z % 32;
    count[2][63] = ALL[2] + 9;
    FM_Highlight_shares(share, &m.now, (const void *)count, ALL);
    for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) CHECK(z == 40 ? !share[c][z] : !z || (c == 2 && z == 63) ? share[c][z] == 66 : abs(share[c][z] - z * 65535 / 63) < 16);
    for (int c = 0; c < C; c++) for (int z = 0; z < Z; z++) count[c][z] = large[c] / 2;
    FM_Highlight_shares(share, &m.now, (const void *)count, large);
    CHECK(abs(share[0][5] - 32767) < 80 && abs(share[1][5] - 32767) < 200 && share[2][5] == 66);
    memset(count, 0, sizeof count); FM_Highlight_shares(share, &m.now, (const void *)count, ALL); CHECK(share[1][0] >= 65530 && !share[1][40]);

    /* old; the clock runs over; a newer word than the look at the clock */
    m.ms = 0xffffff00u;
    CHECK(!FM_Highlight_old(&m, 0) && !FM_Highlight_old(&m, m.ms + FM_Highlight_OLD) && FM_Highlight_old(&m, m.ms + FM_Highlight_OLD + 1));
    CHECK(!FM_Highlight_old(&m, m.ms - FM_Highlight_AHEAD) && FM_Highlight_old(&m, m.ms - FM_Highlight_AHEAD - 1));

    printf("%d checks, %d failed\n", tried, failed);
    return failed != 0;
}
