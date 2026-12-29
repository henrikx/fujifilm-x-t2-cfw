/* The one square on the screen, ultratrack/sim/rebuild/shown.py: carried by the movement of the picture and the subject's own usual one; only what is left over is smoothed, hardly followed when small, at once when large.
   In a swing it is drawn ahead by the way of LEAD ms, since the screen shows it later; the focus uses the tracker's place, not this one */
#include "ultra.h"

enum { CALM = 3 * SUB, SLOW = 6, AWAY = 24 * SUB, SMALLEST = 24, LARGEST = 360, LEAD = 70, CALM_SPEED = 160, MOST_AHEAD = 40 * 256 };
struct square square;

/* Its side for a subject of this half size, samples of 2 pixels; 0: not known by that. */
int square_size(int spot, int grain)
{
    const int half = 2 * (spot ? spot : grain);
    return half ? max(half * 14 / 5, SMALLEST) : USUAL;
}

void begin_square(int side)
{
    square = (struct square){ .start = 16 * clamp(side, SMALLEST, LARGEST) };
    square.wide = square.start;
    square_side = square.wide >> 5;
}

static uint32_t halves(int v, int most) { return clamp(v >> 7, 1, most); }

static void follow_place(int32_t *place, int32_t *speed, int e, int dt, int share)
{
    *place += e * share >> 8;
    *speed += (floor_div(e * 16, dt) * share >> 8) >> 4;
}

/* Its movement in the picture over the last 30 ms. */
static void pass(int32_t *speed, int way, int dt)
{
    *speed += (floor_div(way * 16, dt) - *speed) * (256 * dt / (dt + 30)) >> 8;
}

/* at: the tracker's place, shift: how far the scene has moved in the picture since the last frame; 1/16 pixel. */
static void move(uint32_t time, const int32_t at[2], const int32_t shift[2], int seen)
{
    struct square *const s = &square;
    const int x = 16 * at[0], y = 16 * at[1], dt = clamp(time - s->time, 1, 100);
    s->time = time;
    if (!s->placed) {
        s->placed = 1;
        s->x = x;
        s->y = y;
        return;
    }
    const int fx = s->x, fy = s->y;
    s->x += 16 * shift[0] + (s->vx * dt >> 4);
    s->y += 16 * shift[1] + (s->vy * dt >> 4);
    const int ex = x - s->x, ey = y - s->y, far = farther(ex, ey);
    if (far > 16 * AWAY) {                      /* found again elsewhere */
        s->x = x;
        s->y = y;
        s->vx = s->vy = s->ux = s->uy = 0;
        return;
    }
    const int share = min(max(far - 16 * CALM, 0) * 256 / (32 * CALM) + 256 * dt / (16 * SLOW), 256);
    follow_place(&s->x, &s->vx, ex, dt, share);
    follow_place(&s->y, &s->vy, ey, dt, share);
    if (!seen) {
        s->vx = s->vx * 7 >> 3;
        s->vy = s->vy * 7 >> 3;
    }
    pass(&s->ux, s->x - fx, dt);
    pass(&s->uy, s->y - fy, dt);
}

/* How far ahead it is drawn, 1/256 pixel: nothing at rest and in slow movements. */
static int ahead(int speed)
{
    const int share = min(max(farther(square.ux, square.uy) - CALM_SPEED, 0) * 256 / CALM_SPEED, 256);
    return clamp(speed * LEAD >> 4, -MOST_AHEAD, MOST_AHEAD) * share >> 8;
}

void move_square(uint32_t time, const int32_t at[2], const int32_t shift[2], int seen, int size)
{
    const int want = clamp(square.start * size >> 12, 16 * SMALLEST, 16 * LARGEST), some = want >> 4;
    square.wide = clamp(square.wide, want - some, want + some);         /* noise doesn't move it, and it does not pump */
    move(time, at, shift, seen);
    square_side = square.wide >> 5 | !seen << 8 | halves(square.x + ahead(square.ux), 1279) << 10 | halves(square.y + ahead(square.uy), 959) << 21;
#if SINGLE
    if (!single() && square_orange())       /* AF-C. In AF-S it is green as long as it follows */
        square_side |= 1 << 9;
#endif
}
