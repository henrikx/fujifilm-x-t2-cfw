#include "iso.h"

enum { NEAR = 1, FAR };       /* of waiting */

static int fresh(const struct iso *s, uint32_t ms)
{
    return s->number && ms - s->ms + ISO_AHEAD <= ISO_OLD + ISO_AHEAD;
}

int iso_read(struct iso *s, int32_t sensitivity, int held, uint32_t ms, iso_number *number)
{
    const int known = fresh(s, ms);
    const uint32_t was = s->number;
    uint32_t now = number(sensitivity), waiting = 0;

    if (!now)
        return 0;                       /* no reading: the last one grows old by itself */
    if (known && !held && now != was) {
        const int edge = number(sensitivity - ISO_MARGIN) == was || number(sensitivity + ISO_MARGIN) == was;
        if (!s->waiting)
            s->since = ms;
        if (edge ? ms - s->since < ISO_SETTLE : s->waiting != FAR) {
            waiting = edge ? NEAR : FAR;
            now = was;
        }
    }
    s->waiting = waiting;
    s->held = held != 0;
    s->number = now;
    s->ms = ms;
    return !known || now != was;
}

uint32_t iso_show(const struct iso *s, int own, uint32_t ms)
{
    return fresh(s, ms) && !(own && s->held) ? s->number : 0;
}
