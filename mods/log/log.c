/* What this is: log.h.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#include "log.h"

enum { LAST = 24 };                 /* bytes of the last line at most */
enum { NOT_FOR = 5000 };             /* ms at rest: a photo that comes now has nothing to do with the press before that */

static int same(const struct FM_CardLog_Look *a, const struct FM_CardLog_Look *b)
{
    return a->darker == b->darker && a->photo_sensitivity == b->photo_sensitivity && a->photo_shutter == b->photo_shutter && a->live_sensitivity == b->live_sensitivity
        && a->live_shutter == b->live_shutter && a->photo_aperture == b->photo_aperture && a->live_aperture == b->live_aperture && a->why == b->why && a->mode == b->mode
        && a->state == b->state && a->flags == b->flags;
}

static void count(struct FM_CardLog *l, const struct FM_CardLog_Look *now)
{
    struct FM_CardLog_Span *s = &l->span[(l->spans - 1) % FM_CardLog_SPANS];
    if (!l->spans || now->ms - s->since >= FM_CardLog_SPAN) {
        s = &l->span[l->spans++ % FM_CardLog_SPANS];
        *s = (struct FM_CardLog_Span){ .since = now->ms, .least = FM_CardLog_NONE, .most = FM_CardLog_NONE };
    }
    s->looks++;
    if (now->why < FM_CardLog_REASONS)
        s->why[now->why]++;
    if (l->rests) {
        s->live += now->live_sensitivity != l->last.live_sensitivity || now->live_shutter != l->last.live_shutter || now->live_aperture != l->last.live_aperture;
        s->photo += now->photo_sensitivity != l->last.photo_sensitivity || now->photo_shutter != l->last.photo_shutter || now->photo_aperture != l->last.photo_aperture;
    }
    if (now->darker != FM_CardLog_NONE) {
        if (s->least == FM_CardLog_NONE || now->darker < s->least)
            s->least = now->darker;
        if (s->most == FM_CardLog_NONE || now->darker > s->most)
            s->most = now->darker;
    }
    for (uint32_t k = 0; k < FM_CardLog_MODES; k++)
        if (!s->modes[k] || s->mode[k] == now->mode) {
            s->mode[k] = now->mode;
            s->modes[k]++;
            break;
        }
}

void FM_CardLog_look(struct FM_CardLog *l, const struct FM_CardLog_Look *now, int rest)
{
    const uint32_t before = rest ? l->rests : l->busies;
    struct FM_CardLog_Look *const ring = rest ? l->rest : l->busy, *const last = &ring[(before - 1) % (rest ? FM_CardLog_REST : FM_CardLog_BUSY)];
    if (rest)
        count(l, now);
    if (!before || !same(last, now) || now->ms - last->ms >= FM_CardLog_STILL) {
        ring[before % (rest ? FM_CardLog_REST : FM_CardLog_BUSY)] = *now;
        if (rest)
            l->rests++;
        else
            l->busies++;
    }
    if (!rest && l->resting && l->last.ms - l->since >= FM_CardLog_CALM)
        l->before = l->last;
    if (rest && !l->resting)
        l->since = now->ms;
    if (rest)
        l->last = *now;
    l->resting = rest;
}

void FM_CardLog_event(struct FM_CardLog *l, uint32_t kind, uint32_t ms, uint32_t folder, uint32_t file, uint32_t files)
{
    if (kind == FM_CardLog_PHOTO)
        for (uint32_t k = 0; k < l->events; k++)
            if (l->event[k].kind == kind && l->event[k].folder == folder && l->event[k].file == file) {
                l->event[k].files |= files;
                return;
            }
    if (l->events == FM_CardLog_EVENTS) {
        l->more++;
        return;
    }
    const int pressed = kind == FM_CardLog_PHOTO && l->before.ms && (!l->resting || l->last.ms - l->since < NOT_FOR);
    l->event[l->events++] = (struct FM_CardLog_Event){ ms, folder, file, kind, files, pressed ? l->before : l->last };
}

/* ---- the text */

static void letter(struct FM_CardLog_Text *t, char c)
{
    if (t->at < t->end)
        *t->at++ = c;
}

void FM_CardLog_text(struct FM_CardLog_Text *t, const char *words)
{
    while (*words)
        letter(t, *words++);
}

void FM_CardLog_unsigned(struct FM_CardLog_Text *t, uint32_t value)
{
    char digit[10];
    uint32_t n = 0;
    do
        digit[n++] = '0' + value % 10;
    while (value /= 10);
    while (n)
        letter(t, digit[--n]);
}

void FM_CardLog_number(struct FM_CardLog_Text *t, int32_t value)
{
    if (value < 0)
        letter(t, '-');
    if (value != FM_CardLog_NONE)
        FM_CardLog_unsigned(t, value < 0 ? -(uint32_t)value : (uint32_t)value);
}

static void next(struct FM_CardLog_Text *t, int32_t value)
{
    letter(t, ' ');
    FM_CardLog_number(t, value);
}

static void line(struct FM_CardLog_Text *t) { FM_CardLog_text(t, "\r\n"); }

void FM_CardLog_values(struct FM_CardLog_Text *t, const char *title, const struct FM_CardLog_Value *v, uint32_t n)
{
    FM_CardLog_text(t, title);
    for (; n--; v++) {
        letter(t, ' ');
        for (uint32_t k = 0; k < sizeof v->name && v->name[k]; k++)
            letter(t, v->name[k]);
        letter(t, '=');
        FM_CardLog_number(t, v->value);
    }
    line(t);
}

void FM_CardLog_zones(struct FM_CardLog_Text *t, const char *title, const uint16_t zone[64])
{
    uint32_t any = 0;
    for (uint32_t k = 0; k < 64; k++)
        any |= zone[k];
    FM_CardLog_text(t, title);
    if (!any)
        FM_CardLog_text(t, " 0");
    line(t);
    for (uint32_t k = 0; k < 64 && any; k++) {
        FM_CardLog_unsigned(t, zone[k]);
        if (k % 8 < 7)
            letter(t, ' ');
        else
            line(t);
    }
}

void FM_CardLog_begin(struct FM_CardLog_Text *t, char *start, uint32_t room, uint32_t number, uint32_t ms, uint32_t build)
{
    *t = (struct FM_CardLog_Text){ start, start + room - LAST, start, ms };      /* the last line always has its place */
    FM_CardLog_text(t, "XT2 STATE ");
    FM_CardLog_unsigned(t, number);
    FM_CardLog_text(t, " MS ");
    FM_CardLog_unsigned(t, ms);
    FM_CardLog_text(t, " BUILD ");
    FM_CardLog_unsigned(t, build);
    line(t);
}

static void look(struct FM_CardLog_Text *t, const struct FM_CardLog_Look *k, uint32_t ms)
{
    const uint32_t old = k->ms - k->counted;
    next(t, -(int32_t)(ms - k->ms));
    next(t, k->why);
    next(t, k->darker);
    next(t, k->counted && old < 1000000 ? (int32_t)old : FM_CardLog_NONE);
    next(t, k->photo_sensitivity);
    next(t, k->photo_shutter);
    next(t, k->photo_aperture);
    next(t, k->live_sensitivity);
    next(t, k->live_shutter);
    next(t, k->live_aperture);
    next(t, k->mode);
    next(t, k->state);
    next(t, k->flags);
    line(t);
}

static void looks(struct FM_CardLog_Text *t, const char *title, const struct FM_CardLog_Look *ring, uint32_t size, uint32_t n, uint32_t ms)
{
    FM_CardLog_text(t, title);
    FM_CardLog_unsigned(t, n < size ? n : size);
    line(t);
    for (uint32_t k = n < size ? 0 : n - size; k < n; k++) {
        letter(t, 'L');
        look(t, &ring[k % size], ms);
    }
}

void FM_CardLog_history(struct FM_CardLog_Text *t, const struct FM_CardLog *l, uint32_t ms)
{
    FM_CardLog_text(t, "COLUMNS MS WHY DARKER COUNTED-AGO PHOTO-ISO PHOTO-TIME PHOTO-APERTURE LIVE-ISO LIVE-TIME LIVE-APERTURE MODE LIVE FLAGS\r\n");
    looks(t, "REST ", l->rest, FM_CardLog_REST, l->rests, ms);
    looks(t, "OTHER ", l->busy, FM_CardLog_BUSY, l->busies, ms);
    for (uint32_t k = l->spans < FM_CardLog_SPANS ? 0 : l->spans - FM_CardLog_SPANS; k < l->spans; k++) {
        const struct FM_CardLog_Span *const s = &l->span[k % FM_CardLog_SPANS];
        FM_CardLog_text(t, "SPAN");
        next(t, -(int32_t)(ms - s->since));
        FM_CardLog_text(t, " LOOKS");
        next(t, s->looks);
        FM_CardLog_text(t, " WHY");
        for (uint32_t w = 0; w < FM_CardLog_REASONS; w++)
            next(t, s->why[w]);
        FM_CardLog_text(t, " DARKER");
        next(t, s->least);
        next(t, s->most);
        FM_CardLog_text(t, " CHANGES");
        next(t, s->live);
        next(t, s->photo);
        FM_CardLog_text(t, " MODES");
        for (uint32_t m = 0; m < FM_CardLog_MODES && s->modes[m]; m++) {
            next(t, s->mode[m]);
            letter(t, ':');
            FM_CardLog_unsigned(t, s->modes[m]);
        }
        line(t);
    }
}

uint32_t FM_CardLog_finish(struct FM_CardLog_Text *t, struct FM_CardLog *l, uint32_t ms)
{
    for (uint32_t k = 0; k < l->events; k++) {
        const struct FM_CardLog_Event *const e = &l->event[k];
        FM_CardLog_text(t, e->kind == FM_CardLog_PHOTO ? "PHOTO" : "ASKED");
        next(t, e->folder);
        next(t, e->file);
        next(t, e->files);
        next(t, -(int32_t)(ms - e->ms));
        FM_CardLog_text(t, " LOOK");
        look(t, &e->look, ms);
    }
    FM_CardLog_text(t, "MORE ");
    FM_CardLog_unsigned(t, l->more);
    FM_CardLog_text(t, " MADE");
    next(t, -(int32_t)(ms - t->made));
    line(t);
    l->events = l->more = 0;
    uint32_t sum = 0;
    for (const char *p = t->start; p < t->at; p++)
        sum = sum * 31 + (uint8_t)*p;
    t->end += LAST;
    FM_CardLog_text(t, "END ");
    FM_CardLog_unsigned(t, sum);
    line(t);
    return t->at - t->start;
}

/* ---- when */

uint32_t FM_CardLog_turn(struct FM_CardLog_Turn *t, volatile uint32_t *state, uint32_t events, int disturb, uint32_t ms)
{
    if (disturb || !t->disturbed)
        t->disturbed = ms | 1;
    switch (*state) {
    case FM_CardLog_WRITTEN:
        t->written++;
        t->tries = t->lost = 0;
        *state = FM_CardLog_IDLE;
        break;
    case FM_CardLog_FAILED:
        t->tried = ms;
        if (++t->tries < FM_CardLog_TRIES)
            *state = FM_CardLog_READY;
        else {
            t->tries = 0;
            t->lost++;
            *state = FM_CardLog_IDLE;
        }
        return FM_CardLog_NOTHING;
    }
    if (*state == FM_CardLog_IDLE)
        return events ? FM_CardLog_MAKE : FM_CardLog_NOTHING;
    if (*state != FM_CardLog_READY || ms - t->disturbed + 1 < FM_CardLog_CALM || (t->tries && ms - t->tried < FM_CardLog_PAUSE))
        return FM_CardLog_NOTHING;
    return FM_CardLog_WRITE;
}
