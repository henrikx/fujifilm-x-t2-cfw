/* Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include "highlight.h"

enum { C = FM_Highlight_COLOURS, Z = FM_Highlight_ZONES };

uint32_t FM_Highlight_limit(int32_t darker)
{
    if (darker > FM_Highlight_DARKEST)
        return 0;
    int32_t steps = darker < -FM_Highlight_EARLY ? 0 : darker + FM_Highlight_EARLY;
    uint32_t limit = (uint32_t)FM_Highlight_SCALE << 16;
    for (; steps >= 100; steps -= 100)
        limit /= 2;
    for (; steps; steps--)
        limit = (uint32_t)((uint64_t)limit * 65083 >> 16);      /* 1/100 stop */
    limit = limit >> 16 & ~1u;
    return limit < FM_Highlight_TOP ? limit : FM_Highlight_TOP;
}

static uint32_t finish(struct FM_Highlight_Turns *t)
{
    t->open = t->rest = t->waited = 0;
    return 0;
}

uint32_t FM_Highlight_failed(const struct FM_Highlight_Turns *t)
{
    return t->fault ? FM_Highlight_FAULT : t->tries >= FM_Highlight_TRIES ? FM_Highlight_NO_EFFECT : t->away || (t->fails && !t->delay) ? t->why : FM_Highlight_SAID;
}

/* After a failure ours stays away, longer from one to the next; then the delay is found anew. */
static void stay_away(struct FM_Highlight_Turns *t, uint32_t ms)
{
    if (!t->away && (t->fault || t->tries >= FM_Highlight_TRIES)) {
        t->why = FM_Highlight_failed(t);
        t->away = 1;
        t->failed = ms;
        t->fails += t->fails < FM_Highlight_LONGER;
        t->good = 0;
    } else if (t->away && !t->open && !t->late && ms - t->failed >= (uint32_t)FM_Highlight_PAUSE << (t->fails - 1)) {
        t->away = t->fault = t->tries = t->delay = t->odd = 0;
        t->since = ms;                                  /* the test itself comes a little later: whoever calls has not looked for light yet */
    }
}

uint32_t FM_Highlight_turn(struct FM_Highlight_Turns *t, const struct FM_Highlight_Result *r)
{
    const uint32_t gone = r->ms - t->last > FM_Highlight_GAP;
    uint32_t todo = 0;

    stay_away(t, r->ms);
    t->last = r->ms;
    t->calm = !gone && r->form == t->seen && r->own == t->before && (r->limit == r->own || (t->open && r->limit == t->ours)) ? t->calm + 1 : 0;
    t->before = r->own;
    t->seen = r->form;
    t->odd -= t->odd != 0;
    /* The camera did something else, and has written its own limit when it began again: after a long gap, or if ours was gone before we took it back. Without that a result of ours may
       still be on its way in another mode, and is replaced as in the same one */
    if (t->kept && (r->form != t->kept || gone) && !(t->open && (r->limit == t->ours || (t->age && !gone)))) {
        finish(t);
        t->kept = t->late = 0;
    } else if (t->open) {
        t->age++;
        if (r->limit == t->ours)
            todo |= FM_Highlight_BACK;                  /* with the first result; again if that did not help */
        else if (t->age == 1)
            t->spoiled = 1;                             /* the camera has written there itself */
        if (gone || r->form != t->kept)
            t->spoiled = 1;
        if (t->own != FM_Highlight_SCALE || r->missing) /* where the camera counts everything, one with nothing missing is as it would be without us */
            todo |= FM_Highlight_REPLACE;
        if (t->test && !t->delay && !t->spoiled)
            todo |= FM_Highlight_JUDGE;
        else if (!t->test && !t->spoiled && t->age == t->delay)
            todo |= FM_Highlight_TAKE;
        if (t->age >= (t->delay ? t->delay + 1 : FM_Highlight_LATEST)) {       /* one more than needed, should the limit have come back in the middle of a picture */
            t->late = t->delay ? 0 : FM_Highlight_LATE;
            t->good += !t->test && !t->spoiled;
            if (t->good >= FM_Highlight_GOOD)
                t->fails = 0;
            finish(t);
        }
    } else if (t->delay && r->own == FM_Highlight_SCALE && r->limit == r->own && r->missing) {
        todo = FM_Highlight_ODD;                        /* a half made one after a change of mode, or ours is at work longer than was found */
        if (t->kept && t->calm > FM_Highlight_LATEST && r->ms - t->since < FM_Highlight_REACH) {
            todo |= FM_Highlight_REPLACE;
            t->fault |= t->odd != 0;                    /* one alone is none */
            t->odd = FM_Highlight_LATE + 1;
            t->good = 0;
        }
    } else if (t->late) {
        if (--t->late)
            todo = FM_Highlight_JUDGE;
    }

    t->unread = r->read ? 0 : t->unread + 1;
    if (t->open || todo)
        return todo;
    t->rest += t->rest < FM_Highlight_REST;
    if (t->away || t->fault || !r->form || !r->wanted || !(r->own & 1) || r->limit != r->own || t->rest < FM_Highlight_REST || t->calm < FM_Highlight_LATEST || r->ms - t->since < FM_Highlight_EVERY)
        return 0;
    if (t->unread != 1 && t->unread < 4 && ++t->waited < FM_Highlight_WAIT)    /* the first one that nobody reads: the next one is not read, either */
        return 0;
    if (t->form != r->form) {
        t->form = r->form;
        t->delay = 0;                                   /* not the tries: else a camera that goes from mode to mode would never have used them up */
    }
    if (t->tries >= FM_Highlight_TRIES)
        return 0;
    t->dark = !t->delay && r->dark;
    if (t->dark) {                                      /* the test would tell nothing */
        t->since = r->ms;
        return 0;
    }
    t->open = 1;
    t->age = t->spoiled = 0;
    t->test = !t->delay;
    t->own = r->own;
    t->ours = t->test ? 0 : r->wanted;
    t->since = r->ms;
    t->kept = r->form;
    return FM_Highlight_KEEP | FM_Highlight_SET;
}

int FM_Highlight_asks_light(const struct FM_Highlight_Turns *t, uint32_t ms)
{
    return !t->open && !t->late && !t->away && !t->fault && !t->delay && t->tries < FM_Highlight_TRIES && ms - t->since >= FM_Highlight_EVERY;
}

static int lit(uint32_t count, uint32_t sum)
{
    return count && sum / count >= FM_Highlight_LIT;
}

int FM_Highlight_dark(const uint32_t *count, const uint32_t *sum)
{
    uint32_t n = 0;
    for (uint32_t k = 0; k < C * Z; k++)
        n += lit(count[k], sum[k]);
    return n < FM_Highlight_LIT_ZONES;
}

int FM_Highlight_judge(const uint32_t *before, const uint32_t *sum, const uint32_t *now)
{
    uint32_t all = 0, gone = 0;
    for (uint32_t k = 0; k < C * Z; k++)
        if (lit(before[k], sum[k])) {
            all++;
            gone += now[k] < before[k] / 2;
        }
    return all < FM_Highlight_LIT_ZONES ? -2 : gone == all ? 1 : gone ? -1 : 0;
}

int FM_Highlight_tested(struct FM_Highlight_Turns *t, int said)
{
    if (t->late && t->late < FM_Highlight_LATE) {       /* a later one: what is missing now is our work, much too late, and no other test is made */
        if (said != 1 && (said != -1 || t->own != FM_Highlight_SCALE))
            return 0;
        t->late = 0;
        t->tries = FM_Highlight_TRIES;
        return 1;
    }
    if (said == 1) {
        t->late = 0;
        t->delay = t->open ? t->age : FM_Highlight_LATEST;
        t->tries = 0;
    } else if (!t->open && said != -2)
        t->tries++;                                     /* the last result of the test, and still nothing */
    return said == 1;
}

static int changed(struct FM_Highlight_Marks *m, int yes)
{
    m->now.number += yes != 0;
    return yes != 0;
}

int FM_Highlight_nothing(struct FM_Highlight_Marks *m, uint32_t why, uint32_t ms)
{
    const int yes = m->now.why != why || m->now.any != (why != FM_Highlight_SAID);
    m->ms = ms;
    m->now.why = why;
    m->now.any = why != FM_Highlight_SAID;
    for (uint32_t c = 0; c < C; c++) {
        m->now.share[c] = 0;
        for (uint32_t k = 0; k < 2; k++)
            m->now.zone[c][k] = m->fewer[c][k] = 0;
    }
    return changed(m, yes);
}

int FM_Highlight_count(struct FM_Highlight_Marks *m, const uint32_t count[C][Z], const uint32_t all[C], int brighter, uint32_t ms)
{
    int yes = m->now.why != FM_Highlight_SAID && !brighter;
    uint32_t any = 0;

    for (uint32_t c = 0; c < C; c++) {
        uint32_t sum = 0, marked = 0;
        for (uint32_t z = 0; z < Z; z++) {
            const uint32_t bit = 1u << z % 32, k = z / 32, missing = count[c][z] < all[c] ? all[c] - count[c][z] : 0, was = m->now.zone[c][k] & bit;
            uint32_t is = was;
            sum += missing;
            if (missing >= FM_Highlight_LEAST && missing * 1000 >= all[c])
                is = bit;
            if (missing >= FM_Highlight_LEAST / 2 && missing * 2000 >= all[c])
                m->fewer[c][k] &= ~bit;
            else if (m->fewer[c][k] & bit)
                is = 0;
            else
                m->fewer[c][k] |= bit;
            if (brighter)
                is = missing >= FM_Highlight_LEAST && missing * 1000 >= all[c] ? bit : 0;
            else if (is != was) {
                m->now.zone[c][k] ^= bit;
                yes = 1;
            }
            marked |= is;
        }
        any |= marked;
        if (!brighter) {
            const uint32_t share = marked && all[c] ? sum / 64 * 10000 / all[c] : 0, old = m->now.share[c], apart = share > old ? share - old : old - share;
            if (apart > 30 + old / 8 || !share != !old) {
                m->now.share[c] = share;
                yes = 1;
            }
        }
    }
    if (brighter)
        return FM_Highlight_nothing(m, any ? FM_Highlight_BRIGHTER : FM_Highlight_SAID, ms);
    m->ms = ms;
    m->now.why = FM_Highlight_SAID;
    m->now.any = any != 0;
    return changed(m, yes);
}

int FM_Highlight_old(const struct FM_Highlight_Marks *m, uint32_t ms)
{
    return ms - m->ms + FM_Highlight_AHEAD > FM_Highlight_OLD + FM_Highlight_AHEAD;
}

void FM_Highlight_shares(uint16_t share[C][Z], const struct FM_Highlight_Full *f, const uint32_t count[C][Z], const uint32_t all[C])
{
    enum { WHOLE = 65535, LEAST = WHOLE / 1000 + 1 };
    for (uint32_t c = 0; c < C; c++) {
        const uint32_t each = all[c] ? ((uint32_t)WHOLE << 16) / all[c] : 0;               /* one division for the 64 zones */
        for (uint32_t z = 0; z < Z; z++) {
            const uint32_t missing = count[c][z] < all[c] ? all[c] - count[c][z] : 0, part = (uint32_t)((uint64_t)missing * each >> 16);
            share[c][z] = (uint16_t)(!(f->zone[c][z / 32] >> z % 32 & 1) ? 0 : part < LEAST ? LEAST : part);
        }
    }
}
