/* iso.c on the PC, no firmware: cc -Wall -Wextra -Werror mods/iso/iso.c mods/iso/test.c -o /tmp/t && /tmp/t. tests/test_iso.py runs it. */
#include <stdio.h>
#include "iso.h"

static int failed, tried;
#define CHECK(x) (tried++, (x) ? (void)0 : (void)(failed++, printf("line %d: %s\n", __LINE__, #x)))

/* thirds of a stop from ISO 100 at 0; nothing outside of 12 stops */
static uint32_t number(int32_t s)
{
    static const uint16_t third[] = { 100, 125, 160 };
    if (s < 0 || s >= 1200)
        return 0;
    const int32_t k = (s % 100) * 3 / 100;
    return (uint32_t)third[k] << s / 100;
}

/* readings of a list, every 73 ms; how often a new number was shown */
static int feed(struct iso *s, uint32_t *ms, const int32_t *list, int n, int times)
{
    int drawn = 0;
    for (int i = 0; i < n * times; i++)
        drawn += iso_read(s, list[i % n], 0, *ms += 73, number);
    return drawn;
}

int main(void)
{
    struct iso s = { 0 };
    uint32_t ms = 1000;

    /* nothing read yet; no reading */
    CHECK(iso_show(&s, 0, 0) == 0 && iso_show(&s, 1, ms) == 0);
    CHECK(iso_read(&s, -1, 0, ms, number) == 0 && iso_show(&s, 0, ms) == 0);
    CHECK(iso_read(&s, 5000, 1, ms, number) == 0 && iso_show(&s, 0, ms) == 0);

    /* the first one is shown at once and drawn once */
    CHECK(iso_read(&s, 310, 0, ms, number) == 1 && iso_show(&s, 0, ms) == 800);
    CHECK(iso_read(&s, 312, 0, ms + 73, number) == 0);
    /* another light: with the second reading */
    CHECK(iso_read(&s, 610, 0, ms += 146, number) == 0 && iso_show(&s, 0, ms) == 800);
    CHECK(iso_read(&s, 640, 0, ms += 73, number) == 1 && iso_show(&s, 0, ms) == 8000);
    /* every step, up and down, is the camera's own number in the end */
    for (int32_t v = 0; v < 1200; v += 7) {
        const int32_t one[] = { v };
        feed(&s, &ms, one, 1, 9);
        CHECK(iso_show(&s, 0, ms) == number(v));
    }

    /* steady light that trembles over an edge: 1/3 stop is at 334 */
    const int32_t still[] = { 320 }, tremble[] = { 331, 335, 332, 336, 333 }, coarse[] = { 325, 345 };
    feed(&s, &ms, still, 1, 9);
    CHECK(feed(&s, &ms, tremble, 5, 40) == 0 && iso_show(&s, 0, ms) == 800);
    CHECK(feed(&s, &ms, coarse, 2, 50) == 0 && iso_show(&s, 0, ms) == 800);        /* one reading that is off, again and again */
    CHECK(feed(&s, &ms, coarse + 1, 1, 2) == 1 && iso_show(&s, 0, ms) == 1000);     /* a real change is not held back */
    const int32_t both[] = { 331, 336, 380, 332, 380, 336 };
    feed(&s, &ms, still, 1, 9);
    CHECK(feed(&s, &ms, both, 6, 20) == 0 && iso_show(&s, 0, ms) == 800);     /* one that is off right behind one over the edge */
    /* just over the edge for good: after half a second, and drawn once */
    const int32_t over[] = { 336 };
    feed(&s, &ms, still, 1, 9);
    CHECK(feed(&s, &ms, over, 1, 6) == 0 && iso_show(&s, 0, ms) == 800);
    CHECK(feed(&s, &ms, over, 1, 20) == 1 && iso_show(&s, 0, ms) == 1000);
    /* a wait that was broken off starts anew */
    feed(&s, &ms, still, 1, 9);
    feed(&s, &ms, over, 1, 6); feed(&s, &ms, still, 1, 1);
    CHECK(feed(&s, &ms, over, 1, 6) == 0 && iso_show(&s, 0, ms) == 800);
    /* the same just below the first number: 300 is the edge */
    const int32_t below[] = { 298 };
    feed(&s, &ms, still, 1, 9);
    CHECK(feed(&s, &ms, below, 1, 6) == 0 && feed(&s, &ms, below, 1, 9) == 1 && iso_show(&s, 0, ms) == 640);

    /* fixed: exact at once; the camera's own number if it shows it */
    feed(&s, &ms, still, 1, 9);
    CHECK(iso_read(&s, 335, 1, ms += 73, number) == 1 && iso_show(&s, 0, ms) == 1000 && iso_show(&s, 1, ms) == 0);
    /* the camera says fixed, the last reading is from before: still ours */
    CHECK(iso_read(&s, 335, 0, ms += 73, number) == 0 && iso_show(&s, 1, ms) == 1000);

    /* old: nothing; readings again: drawn, also with the same number */
    CHECK(iso_show(&s, 0, ms + ISO_OLD) == 1000 && iso_show(&s, 0, ms + ISO_OLD + 1) == 0);
    CHECK(iso_read(&s, 335, 0, ms += ISO_OLD + 1, number) == 1 && iso_show(&s, 0, ms) == 1000);
    /* no reading in between does not keep it young */
    CHECK(iso_read(&s, -1, 0, ms + 1500, number) == 0 && iso_show(&s, 0, ms + 2100) == 0);

    /* a newer reading came between the clock and the look at the state: its time is ahead of ours */
    CHECK(iso_show(&s, 0, s.ms - 1) == 1000 && iso_show(&s, 0, s.ms - 73) == 1000 && iso_show(&s, 0, s.ms - ISO_AHEAD) == 1000);
    CHECK(iso_show(&s, 0, s.ms - ISO_AHEAD - 1) == 0);

    /* the clock runs over */
    ms = 0xffffff00u;
    CHECK(iso_read(&s, 110, 0, ms, number) == 1 && iso_show(&s, 0, ms + 1000) == 200);
    CHECK(iso_read(&s, 110, 0, ms + 1000, number) == 0 && iso_show(&s, 0, ms + 1000 + ISO_OLD + 1) == 0);

    s.ms = 5;
    CHECK(iso_show(&s, 0, 0xfffffffeu) == 200);

    printf("%d checks, %d failed\n", tried, failed);
    return failed != 0;
}
