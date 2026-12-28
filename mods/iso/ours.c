/* The layer for our own build (docs/mods.md): from the firmware's readings to iso.c, and from there to the text on the screen. facts.h and the two hooks are made from
   xt2-441.json by mods/hooks.py. Both run on core 0, on_exposure in task 3 (about 14 times a second), on_text in the ui's task 0x2e. */
#include "iso.h"
#include "facts.h"

static struct iso iso;                                  /* written by on_exposure only. The number is written before its time; read in between, the old one is shown until the next text.
                                                           It may also run after on_text's look at the clock: ISO_AHEAD */

static uint32_t shown_number(int32_t sensitivity)
{
    return sensitivity < LEAST || sensitivity > MOST ? 0 : ((uint32_t (*)(int32_t))SHOWN_NUMBER)(sensitivity);
}

static uint32_t clock_ms(void)
{
    return ((uint32_t (*)(void))CLOCK_MS)();
}

void on_exposure(const uint8_t *reading)
{
    int32_t sensitivity = 0;                            /* none */
    int held = 0;
    if (reading && reading[READING_HELD] <= 1) {
        const int16_t *part = (const int16_t *)(reading + READING_PARTS);
        held = reading[READING_HELD];
        sensitivity = part[0] + part[1] + part[2] + part[3];
    }
    ((void (*)(const uint8_t *))EXPOSURE)(reading);
    if (iso_read(&iso, sensitivity, held, clock_ms(), shown_number))
        ((int (*)(uint32_t, uint32_t))DRAW_AGAIN)(EXPOSURE_CHANGED, 0);
}

/* 0: go on with the original */
int on_text(char *out)
{
    if (!out || ((uint64_t (*)(uint32_t))PROPERTY)(ISO_SETTING) > AUTO_LAST)
        return 0;
    const uint32_t number = iso_show(&iso, ((int (*)(void))SHOWS_FIXED)() == 1, clock_ms());
    if (!number)
        return 0;
    uint32_t digits = 1;
    for (uint32_t n = number; n >= 10; n /= 10)
        digits++;
    out[digits] = 0;
    for (uint32_t n = number; digits; n /= 10)
        out[--digits] = '0' + n % 10;
    return 1;
}
