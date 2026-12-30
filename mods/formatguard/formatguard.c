/* See formatguard.h.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include "formatguard.h"

int FM_FormatGuard_ours(const struct FM_FormatGuard *g, uint32_t now)
{
    return g->known && g->card == now && !g->formatted;
}

int FM_FormatGuard_press(struct FM_FormatGuard *g, uint32_t now, uint32_t ms)
{
    if (!FM_FormatGuard_ours(g, now))
        return 0;
    if (g->warned == g->over) {
        g->when = ms;                               /* before the number: the other task may look in between */
        g->warned = g->warned + 1;
        return 1;
    }
    if (g->seen != g->warned || ms - g->when < FM_FormatGuard_APART_MS)
        return 1;
    g->opened = g->warned;
    return 0;
}

int FM_FormatGuard_drawn(struct FM_FormatGuard *g, uint32_t now, int place)
{
    if (!g->known) {                                /* twice the same: it may be caught while it is being written */
        if (g->card == now)
            g->known = now;
        g->card = now;
        return 0;
    }
    if (place == FM_FormatGuard_QUESTION)
        g->asked = g->opened;
    else if (place != FM_FormatGuard_WORKING && g->asked == g->opened)
        g->closed = g->opened;
    if (place == FM_FormatGuard_CHOICE && FM_FormatGuard_ours(g, now)) {
        g->seen = g->warned;
        return g->warned != g->over;
    }
    g->over = g->warned;
    return 0;
}

int FM_FormatGuard_order(struct FM_FormatGuard *g, uint32_t now)
{
    if (!FM_FormatGuard_ours(g, now))
        return 0;
    if (g->opened == g->closed)
        return 1;
    g->formatted = 1;
    return 0;
}
