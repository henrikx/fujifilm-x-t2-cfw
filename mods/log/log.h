/* A log for the memory card: what a camera function saw and decided lately, as a block of text. The caller samples its values some times a second and says when something happened (a photo, a press of a
   button); this keeps a short history and writes the text. Plain C, no camera in it: the caller owns the state, gives the clock, and does what has to do with the card.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#ifndef FM_CARDLOG_H
#define FM_CARDLOG_H
#include <stdint.h>

enum {
    FM_CardLog_REST = 32, FM_CardLog_BUSY = 16,     /* looks that are kept: with nothing pressed and no menu; and all others. Apart, so that a long press doesn't push out what was before it */
    FM_CardLog_STILL = 250,         /* ms: a look like the one before is kept only so often */
    FM_CardLog_SPANS = 6, FM_CardLog_SPAN = 10000,  /* counts of the last minute, in parts of ten seconds */
    FM_CardLog_REASONS = 10, FM_CardLog_MODES = 4,
    FM_CardLog_EVENTS = 24,
    FM_CardLog_NONE = -32768,       /* a number that is not known */
    FM_CardLog_CALM = 300,          /* ms without anything to disturb before the card is asked */
    FM_CardLog_TRIES = 3, FM_CardLog_PAUSE = 1000   /* a text that could not be written, and ms between two tries */
};

struct FM_CardLog_Look {
    uint32_t ms, counted;           /* now; and of the last count that was made */
    int16_t darker;                 /* live view against the photo to come, 1/100 stop; below 0 it is brighter */
    int16_t photo_sensitivity, photo_shutter, live_sensitivity, live_shutter;       /* 1/100 stop */
    uint8_t photo_aperture, live_aperture;          /* places in the lens's list */
    uint8_t why;                    /* why nothing can be said, 0: it can */
    uint8_t mode, state;            /* the sensor's mode; what live view does */
    uint8_t flags;                  /* the caller's own */
};

enum { FM_CardLog_PHOTO = 1, FM_CardLog_ASKED = 2 };                                /* kinds of event */
struct FM_CardLog_Event {
    uint32_t ms;
    uint16_t folder, file;          /* the photo's numbers */
    uint8_t kind, files;            /* files: a bit for each kind of file and card, the caller's own */
    struct FM_CardLog_Look look;    /* the last one at rest; of a photo: before it, so before the press */
};

struct FM_CardLog_Span { uint32_t since; uint16_t looks, why[FM_CardLog_REASONS], live, photo, modes[FM_CardLog_MODES]; int16_t least, most; uint8_t mode[FM_CardLog_MODES]; };

struct FM_CardLog {                 /* all 0 at the start */
    struct FM_CardLog_Look rest[FM_CardLog_REST], busy[FM_CardLog_BUSY], last, before;     /* the last one at rest, and the last one of the rest before this, if it was long enough */
    uint32_t rests, busies;         /* so many since the start */
    uint32_t since, resting;        /* when this rest began */
    struct FM_CardLog_Span span[FM_CardLog_SPANS];
    uint32_t spans;
    struct FM_CardLog_Event event[FM_CardLog_EVENTS];
    uint32_t events, more;          /* more: those that had no place */
};

/* A look. rest: nothing is pressed, no menu, no photo. */
void FM_CardLog_look(struct FM_CardLog *l, const struct FM_CardLog_Look *now, int rest);
/* Something happened. The files of one photo come one by one: they are one event. */
void FM_CardLog_event(struct FM_CardLog *l, uint32_t kind, uint32_t ms, uint32_t folder, uint32_t file, uint32_t files);

/* ---- The text. It stops at the end of its place, whatever is in it. */
struct FM_CardLog_Text { char *at, *end, *start; uint32_t made; };       /* made: ms, when the first part was begun */
struct FM_CardLog_Value { char name[8]; int32_t value; };
void FM_CardLog_text(struct FM_CardLog_Text *t, const char *words);
void FM_CardLog_number(struct FM_CardLog_Text *t, int32_t value);       /* FM_CardLog_NONE is a dash */
void FM_CardLog_unsigned(struct FM_CardLog_Text *t, uint32_t value);
void FM_CardLog_values(struct FM_CardLog_Text *t, const char *title, const struct FM_CardLog_Value *v, uint32_t n);      /* a line */
void FM_CardLog_zones(struct FM_CardLog_Text *t, const char *title, const uint16_t zone[64]);                           /* 8 rows of 8; one word if all are 0 */
/* The first part, when it happens, with the history until then; the last one when it goes to the card, with all that happened in between and how long ago the first part was made: its numbers belong to what happened then. That empties the events. Gives the bytes. */
void FM_CardLog_begin(struct FM_CardLog_Text *t, char *start, uint32_t room, uint32_t number, uint32_t ms, uint32_t build);
void FM_CardLog_history(struct FM_CardLog_Text *t, const struct FM_CardLog *l, uint32_t ms);
uint32_t FM_CardLog_finish(struct FM_CardLog_Text *t, struct FM_CardLog *l, uint32_t ms);

/* ---- When to write */
enum { FM_CardLog_IDLE, FM_CardLog_READY, FM_CardLog_AT_CARD, FM_CardLog_WRITTEN, FM_CardLog_FAILED };
enum { FM_CardLog_NOTHING, FM_CardLog_MAKE, FM_CardLog_WRITE };        /* what to do now: make the first part; finish the text if that is not done, and hand it to the card */
struct FM_CardLog_Turn { uint32_t disturbed, tries, tried, written, lost; };        /* all 0 at the start */
/* state: where the text is, IDLE to FAILED; the caller sets it to what comes of it. disturb: the camera is busy with photos, a press or a film. */
uint32_t FM_CardLog_turn(struct FM_CardLog_Turn *t, volatile uint32_t *state, uint32_t events, int disturb, uint32_t ms);
#endif
