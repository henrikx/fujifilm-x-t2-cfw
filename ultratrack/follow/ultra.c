/* UltraTrack: the order and the rules of a frame, class Tracker in ultratrack/sim/rebuild/anchor.py with its reasons there (ultratrack/docs/ultratrack.md), and its way into choose.c. */
#include "ultra.h"

enum { LOCK_RECENT = 150, LOCK_FIRST = 200, FAR_RECENT = 150, FAR_FIRST = 165, SURE_FIRST = 90, CLEAR = 215, NOTHING = 300, MARGIN = 50, PRIOR = 40, CHANGE = 130, SLIPPED = 50,
       HOLD = 250, HURRY = 45, CALM = 4, RENEW = 110, SEARCH_AFTER = 250, BLURS = 20, CLEAN = 300, BRIEFLY = 200, RECENT_FOR = 300, BLIND = 500, BLACK = 5, WHITE = 245, HALF = 150, AGAIN = 8,
       STANDING = 60 * SUB, LOOSE = 110, BESIDE = 40, FIRST_ONLY = 3000, PRESS_AGAIN = 1000 };              /* as in Tuning */

struct tracker tracker;
#define t tracker
static struct appearance looks[3];

static int apart(int x, int y, int u, int v) { return farther(x - u, y - v); }
int large(const int32_t v[2]) { return farther(v[0], v[1]); }

/* Rounded to the nearest, the same for both signs. */
static int nearest(int a, int b)
{
    const int n = (2 * away_from_zero(a) + b) / (2 * b);
    return a < 0 ? -n : n;
}

static int longer(int v, int dt) { return nearest(v * min(dt, 4 * t.dt), t.dt); }

/* Moved into the picture, or to no more than `beyond` outside of it. Was it outside? */
static int inside(int32_t *x, int32_t *y, int beyond)
{
    const int u = *x, v = *y, side = pyramid.side * SUB - beyond, band = pyramid.band * SUB - beyond;
    *x = clamp(u, side, 640 * SUB - side);
    *y = clamp(v, band, 480 * SUB - band);
    return *x != u || *y != v;
}

void begin_tracker(int x, int y)
{
    for (uint32_t *p = (uint32_t *)&t, n = sizeof t / 4; n; n--)
        *p++ = 0;
    t.at[0] = x;
    t.at[1] = y;
    picture_light = UNLIT;
    begin_scene();
    t.size.total = AS_PRESSED;
    square_side = USUAL / 2 | 1 << 8;               /* no place yet */
}

/* ---- */

static void look_anew(struct appearance **which, const struct appearance *other);

/* The subject's size, and looks of it as large as it is now: they are compared at one size only. */
static void grow(void)
{
    const int spot = max(t.blob.r, t.tones.r);
    if (!size_known(t.at[0], t.at[1], t.state == LOCKED, spot && spot < 8))
        return;
    const int now = t.size.total;
    if (t.state != LOCKED && (!AFTER_BLUR || t.learned || t.gap > 100 || t.gone >= 3 || t.shown[0] != t.at[0] || t.shown[1] != t.at[1])) {              /* perhaps it doesn't look like itself because it has grown */
        int32_t x = t.at[0] + t.size.off[0], y = t.at[1] + t.size.off[1];
        const int again = AFTER_BLUR && blurred.again && blurred.soft < 2 && t.size.steady >= AGAIN;      /* by a look from before a blur: its own are perhaps from behind it */
        if ((!again && ((16 * now <= 17 * t.learned && 17 * now >= 16 * t.learned) || t.size.steady < max(t.unseen, 3))) || t.size.cost > 80 || t.gone >= 3 || inside(&x, &y, 0))           /* left behind, or outside of the picture: that stays so */
            return;
        t.shown[0] = t.at[0] = x;
        t.shown[1] = t.at[1] = y;
        t.state = LOCKED;
        t.unseen = t.learned = 0;
        if (AFTER_BLUR)
            t.size.off[0] = t.size.off[1] = 0;
        t.seen_at = t.sure_at = t.time;
        look_anew(&t.first, 0);
        t.recent = t.first;
        return;                                 /* the rest in the next frame: with a search in this one it would be too much */
    }
    if (t.gap > 100 || t.size.steady < 3 || (AFTER_BLUR && blurred.soft > 1) || (8 * t.learned < 9 * now && 9 * now < 10 * t.learned))
        return;
    look_anew(&t.first, 0);
    t.recent = t.first;
    if (AFTER_BLUR) {                           /* just found again by its size: its spots are as large as before, and not seen */
        t.state = LOCKED;
        t.unseen = 0;
        t.seen_at = t.time;
    }
    if (4 * t.known_at >= 5 * now || 5 * now >= 6 * t.known_at) {       /* else what it looked like at the press is kept, in case this is something else */
        t.origin = t.first;
        t.known_at = now;
    }
    t.renewed = t.time;
    t.changed = 0;
    if (t.blob.r)
        new_blob(&t.blob, t.at[0], t.at[1], LARGEST_SPOT), begin_flock(&t.blob);
    if (t.tones.r)
        new_tones(&t.tones, t.at[0], t.at[1], &t.blob);
    if (now > t.learned) {                      /* as large as a spot can be: its looks are better from now on */
        if (t.blob.r >= LARGEST_SPOT)
            t.blob.r = 0;
        if (t.tones.r >= LARGEST_SPOT)
            t.tones.r = 0;
    }
    t.learned = now;
    if (now > 2 * AS_PRESSED)
        t.grain.r = 0;
}

/* shows: else nothing is learned from this picture. */
static void finish(int shows)
{
    if (t.state == LOCKED && !t.blob.r) {
        t.gone = left_behind(t.origin, t.at[0], t.at[1]) ? min(t.gone + 1, 6) : max(t.gone - 1, 0);
        if (t.gone >= 3)
            t.state = ANCHORED;
    }
    inside(&t.at[0], &t.at[1], 320 * SUB);      /* a swing may take it out and bring it back */
    t.shown[0] = t.at[0];
    t.shown[1] = t.at[1];
    if (inside(&t.shown[0], &t.shown[1], 0) && t.state == LOCKED)
        t.state = ANCHORED;
    if (shows)
        grow();
    move_square(t.time, t.shown, t.shift, t.state == LOCKED, t.size.total);
}

static void seen_there(int x, int y)
{
    t.at[0] = x;
    t.at[1] = y;
    t.unseen = 0;
    t.seen_at = t.time;
    t.state = LOCKED;
}

static void look_anew(struct appearance **which, const struct appearance *other)
{
    struct appearance *l = looks;
    while (l == t.origin || l == other)
        l++;
    *which = l;
    take_look(l, t.at[0], t.at[1], picture_light);
}

/* Best place near (x, y), and what it costs with the distance from the expected one. */
static void around(int x, int y, int reach, struct place_seen *out)
{
    expected.vx = t.v[0];
    expected.vy = t.v[1];
    expected.prior = t.gap < 80 || t.tones.r ? PRIOR : PRIOR / 2;
    look_around(t.first, t.recent, x, y, reach, out);
}

/* The same if something else than the scene says that it is there. */
static void look_there(int x, int y, int reach, struct place_seen *out)
{
    const int u = expected.x, v = expected.y;
    expected.x = x;
    expected.y = y;
    around(x, y, reach, out);
    expected.x = u;
    expected.y = v;
}

static int before(const struct place_seen *a, const struct place_seen *b)
{
    for (int i = 0; i < 5; i++) {
        const int d = ((const int32_t *)a)[i] - ((const int32_t *)b)[i];
        if (d)
            return d < 0;
    }
    return 0;
}

static int looks_like(const struct place_seen *p) { return (p->first + p->recent) >> 1; }

/* Is places[k] the subject? places[0]: near the expected place, the others far from it. */
static int fits(const struct place_seen *places, int n, int k, int first, int recent, int margin)
{
    const struct place_seen *const o = &places[k];
    const int cost = looks_like(o);
    int rival = !k && t.gap <= 120 ? 512 : NOTHING, least = NOTHING;
    for (const struct place_seen *p = places; p < places + n; p++)
        if (apart(p->x, p->y, o->x, o->y) > 16 * SUB) {
            rival = min(rival, looks_like(p));
            least = min(least, p->first);
        }
    if (cost + margin >= rival + (margin < 0 ? 512 - NOTHING : 0))
        return 0;
    if (o->first <= SURE_FIRST && (5 * o->first <= 2 * least || o->recent <= CLEAR))            /* the recent look may have been taken in a blur */
        return 1;
    return (o->first <= first && o->recent <= recent) || (cost <= CLEAR && 2 * cost <= rival);
}

/* Where a subject that is not seen would be by now if it went on as before. */
static void follow_on(void)
{
    if (!t.ahead.set)
        return;
    for (int i = 0; i < 2; i++) {
        const int64_t v = (int64_t)t.course[i] * t.dt + (t.ahead.at[i] + t.shift[i]) * 1024;
        t.ahead.at[i] = (v + (v < 0 ? 1023 : 0)) >> 10;
    }
    int32_t x = t.ahead.at[0], y = t.ahead.at[1];
    t.ahead.set = !t.adrift && !inside(&x, &y, 0);
}

static int walks(void) { return t.walked >= 4 && large(t.course) > STANDING; }

/* Has it stood in a scene whose movement is clear, as far as is known? */
static int stood_still(int sure)
{
    return sure && scene.rich && scene.quality >= CLEAN && t.own <= 4 * SUB && large(t.steady) <= 4 * SUB && large(t.v) <= 4 * SUB && !walks();
}

/* A fast turn blurs the subject so much that it does not look like itself. If it stood in the scene until now, it still does. */
static int in_the_blur(int sure)
{
    return stood_still(sure) && !t.plain && t.time - t.sure_at <= BRIEFLY && t.time - t.turned <= BRIEFLY / 2;
}

/* Fine leaves and grass look different in every frame. Does it look like itself where the scene puts it once this is allowed for, but not all around? */
static int stands(int sure)
{
    enum { N = 13 };
    if (!sure || t.plain || t.blob.r || t.adrift || walks())
        return 0;
    if (t.tones.r && !(scene.rich && large(t.steady) <= 3 * SUB / 2 && large(t.v) <= 2 * SUB))
        return 0;
    const uint16_t *c = scratch.look.first;
    int32_t corner[2];
    joint(t.first, expected.x, expected.y, 6, 1, scratch.look.first, corner);
    int rim = 0, here = 1 << 16;
    for (int j = 0; j < N; j++)
        for (int i = 0; i < N; i++, c++) {
            const int away = max(away_from_zero(i - N / 2), away_from_zero(j - N / 2));
            if (away == N / 2)
                rim += *c;
            else if (away <= 2)
                here = min(here, *c);
        }
    return here <= (t.gap <= SEARCH_AFTER ? LOOSE : LOOSE / 2) && rim / (4 * (N - 1)) - here >= BESIDE;
}

/* A subject that moved through the scene is not a spot of its tone that stands still in it (a dark gap in the leaves). So a spot away from where it should be
   has to move on like the subject first, and one that stands still is let go again. */
static int believed(int x, int y)
{
    const int wx = t.steady[0], wy = t.steady[1], speed = large(t.steady), trial = t.trial.set;
    const int mx = x - t.trial.at[0] - t.shift[0], my = y - t.trial.at[1] - t.shift[1];         /* its movement against the scene since the last frame */
    const int off = apart(x - t.v[0], y - t.v[1], expected.x, expected.y);
    t.trial.at[0] = x;
    t.trial.at[1] = y;
    t.trial.set = 1;
    if (speed < 5 * SUB / 2) {                  /* it stood still: elsewhere there is another thing of its tone, unless it looks like the subject */
        if (t.blob.r || off <= max(16 * SUB, t.tones.r * CELL) || !t.known)
            return 1;
        struct place_seen p;
        around(x, y, 4, &p);
        return p.first <= LOCK_FIRST;
    }
    if (trial)
        t.still = 4 * ((int64_t)mx * wx + (int64_t)my * wy) < (int64_t)wx * wx + (int64_t)wy * wy ? min(t.still + 1, 6) : max(t.still - 1, 0);
    if (t.still >= 3) {
        if (t.still == 3 && t.ghost.set) {      /* go on from where it was last seen moving */
            expected.x = t.ghost.at[0] - wx;
            expected.y = t.ghost.at[1] - wy;
        }
        t.v[0] = wx;
        t.v[1] = wy;
        return 0;
    }
    if (t.gap <= 100 && off <= max(6 * SUB, t.tones.r * CELL / 2) + speed / 2)
        return 1;
    t.agreed = trial && apart(mx, my, wx, wy) <= 3 * speed / 4 ? t.agreed + 1 : 0;
    return t.agreed >= 2;
}

/* Seen as a spot before plain surroundings: the looks are not needed. */
static void accept(int x, int y)
{
    const int32_t to[2] = { x, y }, from[2] = { expected.x, expected.y };
    const int n = max(t.unseen + 1, 2);         /* a place found again after a gap says little about the last frame's movement */
    for (int i = 0; i < 2; i++) {
        t.v[i] += floor_div(to[i] - from[i] - t.v[i], n);
        t.u[i] += floor_div(to[i] - t.at[i] - t.u[i], n);
    }
    t.sure_at = t.time;
    t.own = t.changed = t.kept_for = 0;
    seen_there(x, y);
    finish(1);
}

static void no_trial(void) { t.trial.set = t.still = 0; }

/* Looks for the spot, and by its tones. The frame is done if it was found: 1. was: the place in the last frame; turns: too much for one frame, so they take turns;
   crowd: there are others like it */
static int by_spot(const int32_t was[2], const int32_t put[2], int turns, int crowd, int sure)
{
    for (int toned = 0; toned < 2; toned++) {
        struct blob *const cue = toned ? &t.tones : &t.blob;
        if (toned && ((turns && t.unseen & 1) || crowd))
            continue;
        struct spot spot;
        if (!find_spot(cue, was[0] + t.u[0], was[1] + t.u[1], min(24 + max(t.gap - 20, 0) * 3 / 8, 320), expected.x + t.v[0], expected.y + t.v[1], t.time, &spot))
            continue;
        int x = spot.core[0] - cue->dx, y = spot.core[1] - cue->dy;
        if (t.gap <= BRIEFLY && apart(x, y, put[0], put[1]) > max(16 * SUB, cue->r * CELL) && stood_still(sure))
            continue;                           /* what stood in the scene until now has not jumped: that is another thing of its tone */
        if (toned && !believed(x, y))
            return 0;
        took_spot(cue, &spot);
        if (!toned)
            no_trial();
        if (!cue->even) {                       /* it has a pattern of its own: that says more exactly where it is */
            struct place_seen fine;
            look_there(x, y, 6, &fine);
            if (fine.first <= CHANGE)
                x = fine.x, y = fine.y;
        }
        learn_tones(&t.tones, x, y, !toned);
        if (t.still && t.ghost.set) {
            t.ghost.at[0] += t.shift[0] + t.steady[0];
            t.ghost.at[1] += t.shift[1] + t.steady[1];
        } else {
            t.ghost.at[0] = x;
            t.ghost.at[1] = y;
            t.ghost.set = 1;
        }
        accept(x, y);
        if (toned && !t.blob.r && t.time - t.tried >= 100) {            /* pressed before leaves, perhaps in the open by now */
            struct blob new;
            t.tried = t.time;
            new_blob(&new, t.at[0], t.at[1], LARGEST_SPOT);
            if (new.r && t.tones.r / 2 <= new.r && new.r <= 3 * t.tones.r) {
                t.blob = new;
                begin_flock(&new);
                scene.places = PLACES;
            }
        }
        const int any = t.steady[0] || t.steady[1];
        for (int i = 0; i < 2; i++)
            if (t.known < 4)
                t.steady[i] = 0;
            else if (!t.still)
                t.steady[i] = any ? t.steady[i] + nearest(t.v[i] - t.steady[i], 6) : t.v[i];
        return 1;
    }
    if (!turns || !(t.unseen & 1))
        no_trial();
    return 0;
}

/* Not known as a spot, or not found as one: by its looks. Returns the place, 0 if it is not seen; cost: at the best place near the expected one. */
static const struct place_seen *by_looks(int sure, int turns, struct place_seen *cost)
{
    static struct place_seen places[4], other;
    struct place_seen *const near = places, was, *p;
    const struct place_seen *seen = 0;
    const int away = t.gap > 120;               /* what covers it may look a little like it */
    around(expected.x, expected.y, t.gap < 100 ? 8 : 12, near);
    if (large(t.v) > 6 * SUB) {                 /* and where it runs to */
        around(expected.x + t.v[0], expected.y + t.v[1], 4, &other);
        if (before(&other, near))
            *near = other;
    }
    int n = 1;
    if (!turns || t.unseen & 1) {
        int32_t far[3][2];
        expected.vx = t.v[0];
        expected.vy = t.v[1];
        n += far_places(t.first, t.recent, t.gap < 80 ? 16 : 32, t.gap < 80 ? 13 : 20, t.gap >= SEARCH_AFTER || t.adrift ? t.unseen % 3 : 0, t.adrift, far);
        for (int k = 1; k < n; k++)
            around(far[k - 1][0], far[k - 1][1], 4, &places[k]);
    }
    was = *near;
    for (p = places + 1; p < places + n; p++)   /* just outside the window around the expected place */
        if (apart(p->x, p->y, was.x, was.y) <= 16 * SUB && before(p, near))
            *near = *p;
    int m = 1, best = 1;
    for (p = places + 1; p < places + n; p++)
        if (apart(p->x, p->y, near->x, near->y) > 16 * SUB) {
            places[m] = *p;
            if (looks_like(p) < looks_like(&places[best]))
                best = m;
            m++;
        }
    *cost = *near;
    if (near->first <= CHANGE || fits(places, m, 0, away ? FAR_FIRST : LOCK_FIRST, LOCK_RECENT, -512)
        || (t.changed && t.gap < 100 && near->recent <= RENEW / 2))     /* it has been turning round for some frames, and is about to get a second look */
        seen = near;
    if (m > 1 && fits(places, m, best, FAR_FIRST, FAR_RECENT, MARGIN))  /* a runner is far off within a frame: only how alike it is counts */
        seen = &places[best];
    if (seen && t.tones.r && !spot_there(&t.tones, seen->x, seen->y))
        seen = 0;
    int32_t x = expected.x, y = expected.y;
    if (t.plain && (!sure || inside(&x, &y, 0)))        /* any place looks like nothing, and only the scene could say which it is */
        seen = 0;
    if (t.grain.r) {                            /* small and detailed: only a place with that much detail can be the subject */
        const struct place_seen *const kept = seen;
        int32_t to[2], none[2];
        seen = 0;
        if (find_grain(&t.grain, expected.x + t.v[0], expected.y + t.v[1], min(12 + max(t.gap - 40, 0) / 8, 40), 5, to)) {
            look_there(to[0], to[1], 2, &other);
            if (other.first <= FAR_FIRST || (other.recent <= LOCK_RECENT && !away))
                seen = &other;
            if (kept && kept->first + MARGIN / 2 < other.first && find_grain(&t.grain, kept->x, kept->y, 2, 4, none))
                seen = kept;
        }
    }
    follow_on();
    t.part = 0;
    if (!seen && t.ahead.set && t.walked >= 4 && !t.plain && !t.tones.r && !t.grain.r) {
        struct side_seen s;
        const int brief = t.time - t.whole <= BRIEFLY;
        partly(t.first, t.ahead.at[0], t.ahead.at[1], 12, 1, t.course[0], t.course[1], brief, &s);
        t.part = s.cost <= HALF && 8 * s.cost <= 5 * s.rest && (!brief || apart(s.x, s.y, t.ahead.at[0], t.ahead.at[1]) <= 6 * SUB);
        if (t.part) {
            other = (struct place_seen){ s.cost, s.cost, s.cost, s.x, s.y };
            seen = &other;
        }
    }
    t.slow = near->first > SLIPPED ? t.slow + 1 : 0;
    if (t.slow && !(t.slow & 3) && slipped(t.first, near->first, near->x, near->y, seen == near, &other))
        seen = &other;
    return seen;
}

/* Seen there by its looks: its movement, and whether they are taken anew. put: where the scene had put it. */
static void learn(const struct place_seen *seen, const int32_t put[2])
{
    const int a = seen->first, b = seen->recent, whole = a <= CHANGE && !t.part;                /* else something begins to cover it, and the place is wrong */
    const int32_t to[2] = { seen->x, seen->y }, m[2] = { to[0] - put[0], to[1] - put[1] };
    const int near = large(m) < 12 * SUB;
    if (whole && !t.unseen)
        t.walked = min(t.walked + 1, 8);
    for (int i = 0; i < 2; i++) {
        if (whole) {
            if (!t.unseen)
                t.course[i] += (floor_div(clamp(m[i], -40 * SUB, 40 * SUB) * 1024, t.dt) - t.course[i]) / t.walked;
            t.ahead.at[i] = to[i];
            t.ahead.set = 1;
        }
        t.v[i] = near ? (t.v[i] + m[i]) >> 1 : floor_div(m[i], t.unseen + 1);
        t.u[i] = (t.u[i] + to[i] - t.at[i]) >> 1;
    }
    if (!t.part)
        t.whole = t.time;
    seen_there(to[0], to[1]);
    t.sure_at = t.time;
    t.own = large(t.v);
    if (t.time - t.turned > BRIEFLY / 2)        /* else it is blurred, and does not look like itself */
        t.changed = a > CHANGE && b <= RENEW ? t.changed + t.dt : 0;
    if (t.changed >= 130) {                     /* it looks different by now, gradually: compare with this look from here on; but if a half of it looks as before, it only goes behind something */
        struct side_seen s;
        t.changed = 0;
        if (!t.plain && large(t.course) > STANDING)
            partly(t.first, to[0], to[1], 4, 0, t.course[0], t.course[1], t.time - t.whole <= BRIEFLY, &s);
        else
            s.cost = 1 << 16;
        if (5 * s.cost > 4 * a)
            look_anew(&t.first, t.recent);
    }
    t.kept_for = expected.doubt && t.kept_for < 200 ? t.kept_for + t.dt : 0;
    if (b <= RENEW && a <= LOCK_FIRST && !t.kept_for && (t.time - t.renewed >= HOLD || large(t.shift) > CALM * SUB || b > HURRY)) {
        look_anew(&t.recent, t.first);
        t.renewed = t.time;
    }
}

/* It isn't seen: it is carried by the scene, or by its own flight. */
static void wait_for_it(void)
{
    const int slow = t.tones.r ? 128 : 8;
    t.at[0] = expected.x;
    t.at[1] = expected.y;
    for (int i = 0; i < 2; i++) {
        t.v[i] = nearest(t.v[i] * (slow - 1), slow);
        t.u[i] = nearest(t.u[i] * 7, 8);
    }
    t.unseen++;
    if (t.gap > RECENT_FOR)
        t.recent = t.first;
    if (t.gap > FIRST_ONLY) {                   /* it can be anywhere: look around the place in the picture that is nearest */
        t.first = t.recent = t.origin;
        inside(&t.at[0], &t.at[1], 0);
    }
}

/* The subject at the press; t.blob, t.grain and t.at say what it means. */
static void meet(void)
{
    begin_flock(&t.blob);
    t.first = t.recent = 0;
    look_anew(&t.origin, 0);
    t.first = t.recent = t.origin;
    const struct appearance *const l = t.first;
    t.plain = max(l->scale[INNER][0], l->scale[OUTER][0]) <= 2 && l->scale[INNER][1] <= 6;
    if (!t.blob.r && t.plain && scene.sparse)   /* there is nothing, and next to nothing in the picture: perhaps a bird, and it does not say how the camera moves */
        t.state = ANCHORED;
    else if (!t.blob.r)
        scene.places = 0;                       /* no bird: what little detail there is, is the scene's */
    new_tones(&t.tones, t.at[0], t.at[1], &t.blob);
    if (t.grain.r)                              /* that says more than its tones, of which there are some all around */
        t.tones.r = 0;
    t.seen_at = t.renewed = t.sure_at = t.time;
    begin_square(square_size(t.blob.r ? t.blob.r : t.tones.r, t.grain.r));
    t.learned = t.known_at = AS_PRESSED;
    begin_size();
}

/* The next frame; the pictures are open. */
void step_tracker(uint32_t time)
{
    uint8_t *const now = bright[!bright_kept];
    const int size = columns(W40) * (pyramid.end[W40] - pyramid.top[W40]);
    int mean = 0;
    take_brightness(now);
    for (int i = 0; i < size; i++)
        mean += now[i];
    mean /= size;
    t.gap = time - t.seen_at;
    t.state = t.gap >= SEARCH_AFTER ? SEARCHING : ANCHORED;     /* unless it is seen */
    if (!t.first) {                             /* a press on a black or white picture waits for one that shows something */
        if (!t.started)
            t.pressed = time;
        t.started = 1;
        t.state = ANCHORED;
        t.shown[0] = t.at[0];
        t.shown[1] = t.at[1];
        if ((mean < BLACK || mean > WHITE) && (int)time - t.pressed <= BLIND)
            return;
        t.state = LOCKED;
        t.whole = t.tried = time;
        t.turned = time - 1000;
    } else {
        if ((int)time - t.time <= BLIND && ((mean < BLACK && t.mean >= 3 * BLACK) || (mean > WHITE && t.mean < WHITE - 25))) {          /* nothing is touched, so the next
                                                                                                   picture is compared with the last one that showed something */
            t.shift[0] = t.shift[1] = 0;
            finish(0);
            return;
        }
        const int dt = time - t.time;           /* movements are per frame: after a longer one they are larger */
        if (dt > 0) {
            if (t.dt && dt != t.dt)
                for (int i = 0; i < 2; i++) {
                    t.v[i] = longer(t.v[i], dt);
                    t.u[i] = longer(t.u[i], dt);
                    t.steady[i] = longer(t.steady[i], dt);
                }
            t.dt = dt;
        }
        const int k = mean * UNLIT / max(t.mean, 1);
        if (k < UNLIT / 2 || k > 2 * UNLIT)
            relight_scene(k);
    }
    t.time = time;
    t.mean = mean;
    struct shift shift;
    PART(SCENE);
    move_scene(t.at, t.unseen > 0, &shift);
    PART(REST);
    const int sure = shift.sure;
    t.shift[0] = sure ? shift.x : 0;            /* else perhaps only the subject has detail */
    t.shift[1] = sure ? shift.y : 0;
    t.adrift = scene.torn || (t.adrift && t.unseen > 0);
    if (t.dt && large(t.shift) * 33 >= BLURS * SUB * t.dt)
        t.turned = time;
    if (!t.first) {
        t.middle = now[clamp((t.at[1] >> 8) - pyramid.top[W40], 0, rows_of(W40) - 1) * columns(W40) + clamp((t.at[0] >> 8) - pyramid.left[W40], 0, columns(W40) - 1)];
        keep_light();
        press_spot(&t.blob, &t.grain, t.at);
        meet();
        finish(1);
        return;
    }
    measure_light();
    const int32_t was[2] = { t.at[0], t.at[1] }, put[2] = { was[0] + t.shift[0], was[1] + t.shift[1] };         /* where the scene puts it */
    expected.x = put[0];
    expected.y = put[1];
    if (FLOCK && t.unseen % 3 == 2 && (int)time - t.pressed <= PRESS_AGAIN && t.plain && scene.sparse && !t.blob.r && !t.tones.r) {
        struct blob b;                          /* nothing at the press and nothing around it: perhaps a bird that showed its wings from the edge just then */
        struct grain g;
        int32_t at[2] = { put[0], put[1] };
        press_spot(&b, &g, at);
        if (b.r) {
            t.blob = b;
            t.grain = g;
            t.at[0] = at[0];
            t.at[1] = at[1];
            t.state = LOCKED;
            t.unseen = 0;
            meet();
        } else {
            wait_for_it();
        }
        finish(1);
        return;
    }
    expected.doubt = 0;
    for (int i = 0; i < 3; i++)
        carry_look(&looks[i], t.shift[0], t.shift[1]);
    t.known = !sure ? 0 : t.unseen ? t.known : min(t.known + 1, 8);
    const int turns = t.gap > BRIEFLY && t.blob.r && t.tones.r;         /* not seen for a while, both are looked for all over the picture, and the looks far away */
    const int crowd = t.blob.r && t.gap <= 400 && in_flock(time);       /* then its tones and its look say nothing: the others have the same */
    PART(SPOT);
    const int there = by_spot(was, put, turns, crowd, sure);
    PART(REST);
    if (there)
        return;
    if (t.tones.r) {                            /* where a bird goes on to; the scene says it only after a few frames */
        if (t.known >= 4) {
            if (!t.unseen && large(t.steady) >= 2 * SUB) {              /* without the last wing beat */
                t.v[0] = t.steady[0];
                t.v[1] = t.steady[1];
            }
            expected.x += t.v[0];
            expected.y += t.v[1];
        } else {                                /* it flew, or it stands in the scene */
            const int x = was[0] + t.u[0], y = was[1] + t.u[1];
            if (!(sure && scene.rich && unlike_look(t.first, expected.x, expected.y) <= unlike_look(t.first, x, y)))
                expected.x = x, expected.y = y;
        }
        inside(&expected.x, &expected.y, 0);    /* the photographer turns after it */
        learn_tones(&t.tones, expected.x, expected.y, 0);
    }
    if (crowd) {
        wait_for_it();
        finish(1);
        return;
    }
    struct place_seen near;
    PART(LOOKS);
    const struct place_seen *const seen = by_looks(sure, turns, &near);
    PART(REST);
    if (seen) {
        learn(seen, put);
    } else {
        const int blurred = in_the_blur(sure);
        if (blurred)
            expected.x = put[0], expected.y = put[1];
        if (blurred || stands(sure)) {
            seen_there(expected.x, expected.y);
        } else {
            wait_for_it();
        }
    }
    finish(1);
}

/* ---- the way into choose.c */

enum { NO_MATCH = 10000000, TAKEN = 50000, EDGE = 20 };                 /* scores, as in follow.c; the original's template needs so much around it */

static void press(int x, int y)
{
    begin_tracker(clamp(x, pyramid.side, 639 - pyramid.side) * SUB, clamp(y, pyramid.band, 479 - pyramid.band) * SUB);
}

static int open_pictures(void)
{
    const volatile struct message *const m = MESSAGE;
    const uint8_t *const at[LEVELS] = { m->wide, m->small, m->half, m->quarter };
    t.running = 0;
    wake_vectors();
    for (int k = 0; k < LEVELS; k++) {
        if (!at[k])
            return 0;
        if (k)                                  /* the largest one the original has emptied from the cache */
            flush_cache(at[k], (320 >> k) * (240 >> k) * 2);
    }
    const int band = pyramid.band, side = pyramid.side;
    open_pyramid(at, picture_shape());
    if (t.started && (pyramid.band != band || pyramid.side != side))
        press(t.at[0] / SUB, t.at[1] / SUB);    /* another shape: nothing kept fits */
    return 1;
}

static void tell(void)
{
    shared.sure = t.state == LOCKED;            /* else the focus stays (wait.c), and the square says so */
    shared.missed = !shared.sure;
    shared.size = t.size.total;
}

/* A new press. Any other start, as the one after a focus scan, is one more picture: the subject is where it was followed to. */
static int start(int new, int32_t at[2])
{
    if (!open_pictures())
        return 0;
    if (new)
        press(at[0], at[1]);
    step_tracker(MESSAGE->time);
    at[0] = clamp(t.shown[0] / SUB, EDGE, 639 - EDGE);
    at[1] = clamp(t.shown[1] / SUB, EDGE, 479 - EDGE);
    tell();
    return 1;
}

/* The original's search is left out always. It has to be: a frame of ours alone takes up to 13.5 million instructions, of 16. */
static int before_original(struct follower *f, struct areas *a, uint8_t *parameters)
{
    (void)a, (void)parameters;
    if (f->size[0] != 320 || !open_pictures())
        return 0;
    step_tracker(MESSAGE->time);
    size_signal(MESSAGE->time);
    t.running = 1;
    return 1;
}

static void after_original(struct follower *f, struct areas *a, uint8_t *parameters)
{
    (void)parameters;
    if (!t.running)
        return;
    f->score = t.state == LOCKED ? TAKEN : NO_MATCH;
    if (t.state == LOCKED)
        for (int i = 0; i < 2; i++)
            a->last[i] = clamp(((t.shown[i] + SUB) >> 5) - 8, 2, f->size[i] - 18);
}

static void result(uint8_t *code)
{
    if (!t.running)
        return;
    t.running = 0;
    const int x = clamp(t.shown[0] / SUB, pyramid.side + 16, 639 - pyramid.side - 16), y = clamp(t.shown[1] / SUB, pyramid.band + 16, 479 - pyramid.band - 16);
    for (int i = 0; i < 8; i++)                 /* all of the box in the picture: the original scales it without a sign */
        AREAS->shown[i] = (i & 1 ? y : x) + (i & 2 ? 15 : -15);
    tell();
    keep_following(code);
}

const struct tracking ultratrack = { start, before_original, after_original, result, &tracker, sizeof tracker };
