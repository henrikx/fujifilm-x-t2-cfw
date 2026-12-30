/* A short warning when the camera is switched on or wakes: what is not on auto, with its value and the place of its control. Pure logic: no address, no drawing, no clock of its own.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#ifndef FM_STARTWARN_H
#define FM_STARTWARN_H
#include <stdint.h>

/* ---- what is shown */

enum FM_StartWarning_Place { FM_StartWarning_ISO, FM_StartWarning_DRIVE, FM_StartWarning_SHUTTER, FM_StartWarning_EV, FM_StartWarning_APERTURE, FM_StartWarning_FOCUS, FM_StartWarning_OIS,
                             FM_StartWarning_WHITE, FM_StartWarning_PLACES };
enum FM_StartWarning_Colour { FM_StartWarning_NAME, FM_StartWarning_YELLOW, FM_StartWarning_RED };        /* NAME: white */
enum FM_StartWarning_Drive { FM_StartWarning_SINGLE, FM_StartWarning_CL, FM_StartWarning_CH, FM_StartWarning_AE_BKT, FM_StartWarning_FILM_BKT, FM_StartWarning_DR_BKT, FM_StartWarning_ISO_BKT,
                             FM_StartWarning_WB_BKT, FM_StartWarning_FOCUS_BKT, FM_StartWarning_MULTI, FM_StartWarning_PANORAMA, FM_StartWarning_FILTER, FM_StartWarning_DRIVES };
enum FM_StartWarning_Balance { FM_StartWarning_AUTO, FM_StartWarning_FINE, FM_StartWarning_SHADE, FM_StartWarning_FLUO_1, FM_StartWarning_FLUO_2, FM_StartWarning_FLUO_3, FM_StartWarning_TUNGSTEN,
                               FM_StartWarning_WATER, FM_StartWarning_CUSTOM_1, FM_StartWarning_CUSTOM_2, FM_StartWarning_CUSTOM_3, FM_StartWarning_KELVIN, FM_StartWarning_BALANCES };
#define FM_StartWarning_BULB INT32_MIN

/* The settings now. All 0 is "on auto or not known": what can't be read for certain stays 0 and is left out. */
struct FM_StartWarning_Settings {
    int32_t shutter;            /* fixed: above 0 1/x of a second, x in hundredths; below 0 seconds in hundredths; FM_StartWarning_BULB */
    uint32_t aperture;          /* fixed: in hundredths */
    uint32_t iso;               /* fixed */
    int32_t ev;                 /* thirds of a stop */
    uint32_t focal;             /* the lens now, in hundredths of a millimetre */
    uint32_t kelvin;            /* with FM_StartWarning_KELVIN */
    uint8_t drive, balance;     /* enum above; one that isn't there is left out */
    uint8_t movie, focus_manual, ois_off;
    uint8_t all_fixed;          /* shutter, aperture and sensitivity: the compensation has no effect, also if one of the values can't be read */
};

struct FM_StartWarning_Line {
    uint8_t place, colour;      /* of the value */
    char name[8], value[12];    /* value may be empty */
};

/* How many lines, at most FM_StartWarning_PLACES, in the order of the places. */
uint32_t FM_StartWarning_lines(struct FM_StartWarning_Line *out, const struct FM_StartWarning_Settings *s);

/* ---- when it is shown */

enum { FM_StartWarning_SHOWN_MS = 10000, FM_StartWarning_LATEST_MS = 10000 /* from the start to the first picture; later it is no start any more */, FM_StartWarning_ASK_MS = 250 };

/* One number per start: odd while there is one to warn at, even when the camera has gone on to something else. For the task that changes the camera's state, the only one that writes the number. */
uint32_t FM_StartWarning_next(uint32_t number, int starts);

enum { FM_StartWarning_OVER, FM_StartWarning_WAITING, FM_StartWarning_ON };
struct FM_StartWarning {        /* of the task that draws; others may read it */
    volatile uint32_t number, since, state, held;
};
/* At each drawing of the screen. possible: live view is drawn and the warning is wanted. pressed: shutter button or AF-ON. 1: draw it.
   What was already pressed at the start, to wake the camera, doesn't count until it was let go. */
int FM_StartWarning_draw(struct FM_StartWarning *s, uint32_t number, int possible, int pressed, uint32_t ms);

struct FM_StartWarning_Clock {  /* of the task that looks at the clock */
    uint32_t asked, pressed;
};
/* Now and then. 1: ask for a new drawing, so that the text goes away in time. One each FM_StartWarning_ASK_MS, and at once when something is
   pressed or let go; none long after the end: then nothing is drawn at all. */
int FM_StartWarning_clock(struct FM_StartWarning_Clock *c, const struct FM_StartWarning *s, uint32_t number, int pressed, uint32_t ms);
#endif
