/* A highlight warning from the sensor's own statistics: how many points of red, green and blue are full in the photo to come, and in which of 8 x 8 zones.
   The statistics count the points that are not above a limit. The camera's own readers use the same numbers, so a limit of ours stands for one picture at a time, and what comes of it
   is never handed to them. Plain C, no camera in it: the caller owns the states, brings each result and does what it is told.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#ifndef FM_HIGHLIGHT_H
#define FM_HIGHLIGHT_H
#include <stdint.h>

enum {
    FM_Highlight_COLOURS = 3, FM_Highlight_SIDE = 8, FM_Highlight_ZONES = 64,   /* red, green, blue; zones in rows from the top left */
    FM_Highlight_EARLY = 5,         /* 1/100 stop: a point so close below full counts as full. The two exposures agree to about 3 */
    FM_Highlight_DARKEST = 500,     /* 1/100 stop: live view so much darker than the photo says too little: a limit near the noise */
    FM_Highlight_TOP = 4032,        /* no limit of ours is above it: near the end of the scale it would tell nothing */
    FM_Highlight_SCALE = 4095,      /* the end of the scale of a point; 0 is black */
    FM_Highlight_EVERY = 300,       /* ms between two limits of ours */
    FM_Highlight_REST = 6,          /* results in between, at least */
    FM_Highlight_WAIT = 32,         /* results that we wait for a moment at which nobody reads the next one */
    FM_Highlight_STEADY = 3,        /* results with the same exposure before one of ours counts */
    FM_Highlight_GAP = 500,         /* ms without a result: the camera did something else in between */
    FM_Highlight_LATEST = 6,        /* results: a limit that did nothing by then does nothing at all */
    FM_Highlight_TRIES = 3,         /* so many times in light, before that is said */
    FM_Highlight_LATE = 32,         /* results after a test without effect in which it may still come; no other test before */
    FM_Highlight_LIT = 32, FM_Highlight_LIT_ZONES = 16,     /* mean of the points of a zone, and how many such zones a test needs */
    FM_Highlight_OLD = 2000, FM_Highlight_AHEAD = 1000,     /* ms: as in iso.h */
    FM_Highlight_LEAST = 10         /* points: a zone with fewer is never marked, whatever its size */
};

/* What can't be said, and why. FM_Highlight_SAID: it can */
enum {
    FM_Highlight_SAID,
    FM_Highlight_BRIGHTER,          /* live view is brighter than the photo, and has full points */
    FM_Highlight_NO_EFFECT,         /* our limit does nothing, or too late */
    FM_Highlight_RANGE,             /* the camera chooses the dynamic range itself */
    FM_Highlight_APERTURE,          /* the aperture of the photo can't be compared with live view's */
    FM_Highlight_FAULT,             /* something was not as it has to be */
    FM_Highlight_DARKER,            /* live view is more than FM_Highlight_DARKEST darker than the photo */
    FM_Highlight_SENSITIVITY,       /* one at which we don't know how the raw file is exposed */
    FM_Highlight_NO_COUNT,          /* no count for FM_Highlight_OLD: no exposure for the photo, light that changes all the time, zones that we don't know */
    FM_Highlight_DARK               /* too dark to try our limit */
};

/* ---- The limit. darker: how much darker live view is than the raw file to come, 1/100 stop; below 0 it is brighter. Even, for the camera's own are odd; 0: none is of use. */
uint32_t FM_Highlight_limit(int32_t darker);

/* ---- The turns: when the limit is ours, and which results may be made with it. Called for each result, before anyone else sees it. All 0 at the start. */
struct FM_Highlight_Turns {
    uint32_t open, age;             /* a turn is going on, since `age` results */
    uint32_t own, ours;             /* the camera's limit and ours of this turn */
    uint32_t delay, form;           /* after how many results ours is seen, 0: not known yet; and for which kind of result that was found */
    uint32_t tries, rest, waited;
    uint32_t unread;                /* results in a row that nobody read */
    uint32_t since, last;           /* ms: when ours was set last, and of the last result */
    uint32_t test, spoiled;         /* this turn is a test; the camera wrote its own limit in between */
    uint32_t kept;                  /* the form of the kept numbers, 0: none */
    uint32_t calm, before;          /* results in a row for which the camera's limit was the same, and stood there but for ours; that limit */
    uint32_t late;                  /* results left in which the limit of a test may still come */
    uint32_t dark;                  /* a test waits for more light */
    uint32_t fault;                 /* something was not as it has to be: never again until the camera is started anew. The caller may set it */
};

struct FM_Highlight_Result {
    uint32_t form;                  /* which kind of result: another number for another mode or size of zones. 0: one without use, such as dummy zones */
    uint32_t limit;                 /* that stands in the unit now */
    uint32_t own;                   /* the camera's, that has to stand there now; 0: not known */
    uint32_t wanted;                /* ours, 0: none */
    uint32_t read;                  /* the camera's own readers want this one */
    uint32_t missing;               /* 1: points are missing somewhere */
    uint32_t dark;                  /* FM_Highlight_dark(); needed only while FM_Highlight_asks_light() */
    uint32_t ms;
};

/* What to do, in this order */
enum {
    FM_Highlight_JUDGE = 1,         /* it may show whether the test works: ask FM_Highlight_judge() and tell it to FM_Highlight_tested() */
    FM_Highlight_TAKE = 2,          /* it was made with our limit: here are the points to count */
    FM_Highlight_REPLACE = 4,       /* hand the kept numbers on instead of these; if the zones have another size now, scaled to it */
    FM_Highlight_KEEP = 8,          /* keep these numbers, made with the camera's own limit */
    FM_Highlight_SET = 16,          /* write turns.ours into the unit */
    FM_Highlight_BACK = 32          /* write turns.own into the unit */
};
int FM_Highlight_asks_light(const struct FM_Highlight_Turns *t, uint32_t ms);
uint32_t FM_Highlight_turn(struct FM_Highlight_Turns *t, const struct FM_Highlight_Result *r);

/* 1: too few zones have light for a test */
int FM_Highlight_dark(const uint32_t *count, const uint32_t *sum);
/* A test writes the limit 0: every point with light is missing then. before, now: the counts of a result, sum: the sums of the first. 1: made with the test's limit, whole; 0: with the camera's;
   -1: neither; -2: too dark to tell */
int FM_Highlight_judge(const uint32_t *before, const uint32_t *sum, const uint32_t *now);
/* What it said. Returns 1 if this result was made with the test's limit: the kept numbers have to be handed on, and the rest of it looked at, whether the limit changes more than it should. */
int FM_Highlight_tested(struct FM_Highlight_Turns *t, int said);

/* ---- What is full. Nothing here knows how it is shown. */
struct FM_Highlight_Full {
    uint32_t number;                /* changes with everything below; 0 at the start */
    uint32_t why;                   /* FM_Highlight_SAID, or why nothing can be said: then no zone is marked and no share given */
    uint32_t any;                   /* 1: something is full, or nothing can be said */
    uint32_t zone[FM_Highlight_COLOURS][2];                     /* a bit for each zone, 0 to 31 and 32 to 63 */
    uint32_t share[FM_Highlight_COLOURS];                       /* of all points of the colour, in 1/100 per cent */
};
struct FM_Highlight_Marks {         /* all 0 at the start; all but `now` is its own */
    struct FM_Highlight_Full now;
    uint32_t fewer[FM_Highlight_COLOURS][2];                    /* marked zones that were below the lower limit last time */
    uint32_t ms;
};

/* Counts made with our limit: missing = all - count. all: points of each colour in a zone. brighter: live view is brighter than the photo, so full points say nothing but none says all.
   Returns 1 if what is to be shown has changed. */
int FM_Highlight_count(struct FM_Highlight_Marks *m, const uint32_t count[FM_Highlight_COLOURS][FM_Highlight_ZONES], const uint32_t all[FM_Highlight_COLOURS], int brighter, uint32_t ms);
/* Nothing can be said (why), or nothing is known (FM_Highlight_SAID). Returns 1 as above. */
int FM_Highlight_nothing(struct FM_Highlight_Marks *m, uint32_t why, uint32_t ms);
/* 1 if the last word is too old. */
int FM_Highlight_old(const struct FM_Highlight_Marks *m, uint32_t ms);

static inline int FM_Highlight_full(const struct FM_Highlight_Full *f, uint32_t colour, uint32_t column, uint32_t row)
{
    const uint32_t k = row * FM_Highlight_SIDE + column;
    return f->zone[colour][k / 32] >> k % 32 & 1;
}

/* ---- What others get, such as mods/zebra/: the share of full points of each zone, for each colour, in 1/65535 of its points. 0 where the zone is not marked, and in a marked one never below
   0.1 %, so that what trembles at the limit stays. */
struct FM_Highlight_Given {
    uint32_t number;                /* odd while it is written; a reader takes what has the same even number before and after */
    uint32_t ms;                    /* when it was counted; 0: nothing can be said */
    uint16_t share[FM_Highlight_COLOURS][FM_Highlight_ZONES];
    uint32_t brighter;              /* when it was seen last that live view is brighter than the photo, and has full points (FM_Highlight_BRIGHTER), or that its aperture can't be compared (FM_Highlight_APERTURE): the raw file can't be judged; 0: not, or nothing can be said. One word, it needs no number */
};
void FM_Highlight_shares(uint16_t share[FM_Highlight_COLOURS][FM_Highlight_ZONES], const struct FM_Highlight_Full *f, const uint32_t count[FM_Highlight_COLOURS][FM_Highlight_ZONES], const uint32_t all[FM_Highlight_COLOURS]);
#endif
