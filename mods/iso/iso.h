/* The ISO in use: with AUTO ISO, the number to show is the sensitivity that the automatic exposure would use now, not its upper limit.
   Plain C, no camera in it: docs/mods.md. The caller owns the state, asks once for each reading, and does the drawing. */
#ifndef ISO_H
#define ISO_H
#include <stdint.h>

enum {
    ISO_MARGIN = 5,             /* 1/100 stop: so far over the edge between two numbers it is still the old one, */
    ISO_SETTLE = 500,           /* ms: unless the readings have asked for another one for so long */
    ISO_OLD = 2000,             /* ms: a reading older than this says nothing any more */
    ISO_AHEAD = 1000            /* ms: one that is newer than the time given by up to so much is fresh: it came after the look at the clock */
};

struct iso {                    /* all 0 at the start */
    uint32_t number, ms;        /* what to show, 0: nothing yet; when it was last read */
    uint32_t waiting, since;    /* the last reading asked for another number, which is not shown yet; since when. One reading alone changes nothing: some are off */
    uint32_t held;              /* the camera has fixed the exposure and knows the number itself */
};

/* The number that the camera shows for a sensitivity in 1/100 stop, 0 if there is none. */
typedef uint32_t iso_number(int32_t sensitivity);

/* A reading of the automatic exposure. held: the camera has fixed it. ms: any clock, it may run over.
   Returns 1 if what is shown has to be drawn again. */
int iso_read(struct iso *s, int32_t sensitivity, int held, uint32_t ms, iso_number *number);

/* The number to show, or 0: what the camera would show without us. own: the camera would show the number of its fixed exposure, not the limit. */
uint32_t iso_show(const struct iso *s, int own, uint32_t ms);
#endif
