#include "startwarn.h"

enum { SLOWEST_GOOD = 60, HIGH_ISO = 3200, RED_FROM = 5 /* thirds */, SMALL_APERTURE = 895 /* f/9 as it is shown: hundredths, rounded to tenths */ };

/* Text into a small field, always ended; what doesn't fit is cut. */
struct text { char *at, *end; };

static void letter(struct text *t, char c)
{
    if (t->at < t->end)
        *t->at++ = c;
    *t->at = 0;
}

static void word(struct text *t, const char *s)
{
    while (*s)
        letter(t, *s++);
}

static void number(struct text *t, uint32_t n)
{
    uint32_t unit = 1;
    while (n / unit >= 10)
        unit *= 10;
    for (; unit; unit /= 10)
        letter(t, (char)('0' + n / unit % 10));
}

/* in hundredths, with one digit behind the point if it isn't a whole one, or always */
static void hundredths(struct text *t, uint32_t n, int always)
{
    n = (n + 5) / 10;
    number(t, n / 10);
    if (always || n % 10) {
        letter(t, '.');
        number(t, n % 10);
    }
}

/* a line with its name; the value goes into what is returned */
static struct text line(struct FM_StartWarning_Line *l, enum FM_StartWarning_Place place, enum FM_StartWarning_Colour colour, const char *name)
{
    struct text t = { l->name, l->name + sizeof l->name - 1 };
    l->place = (uint8_t)place;
    l->colour = (uint8_t)colour;
    word(&t, name);
    l->value[0] = 0;
    return (struct text){ l->value, l->value + sizeof l->value - 1 };
}

/* Is the picture likely to be shaken? 1/60 is the limit, or 1/focal length if that is faster. */
static int too_slow(int32_t shutter, uint32_t focal)
{
    const uint32_t mm = focal >= 500 && focal <= 200000 ? (focal + 50) / 100 : 0;        /* others are no lens */
    return shutter < 0 || (uint32_t)shutter < SLOWEST_GOOD * 100 || (uint32_t)shutter < mm * 100;
}

uint32_t FM_StartWarning_lines(struct FM_StartWarning_Line *out, const struct FM_StartWarning_Settings *s)
{
    static const char drives[][10] = { "", "CL", "CH", "AE BKT", "FILM BKT", "DR BKT", "ISO BKT", "WB BKT", "FOCUS BKT", "MULTI", "PANORAMA", "ADV" };
    static const char balances[][10] = { "", "FINE", "SHADE", "FLUO 1", "FLUO 2", "FLUO 3", "TUNGSTEN", "WATER", "CUSTOM 1", "CUSTOM 2", "CUSTOM 3", "KELVIN" };
    uint32_t n = 0;
    struct text t;
    if (s->movie) {
        line(&out[0], FM_StartWarning_ISO, FM_StartWarning_NAME, "MOVIE");
        return 1;
    }
    if (s->iso && s->iso <= 999999) {
        t = line(&out[n++], FM_StartWarning_ISO, s->iso >= HIGH_ISO ? FM_StartWarning_RED : FM_StartWarning_YELLOW, "ISO");
        number(&t, s->iso);
    }
    if (s->drive && s->drive < FM_StartWarning_DRIVES) {
        t = line(&out[n++], FM_StartWarning_DRIVE, FM_StartWarning_YELLOW, "DRIVE");
        word(&t, drives[s->drive]);
    }
    if (s->shutter == FM_StartWarning_BULB || (s->shutter >= 100 && s->shutter <= 10000000) || (s->shutter <= -100 && s->shutter >= -1000000)) {
        t = line(&out[n++], FM_StartWarning_SHUTTER, too_slow(s->shutter, s->focal) ? FM_StartWarning_RED : FM_StartWarning_YELLOW, "SS");
        if (s->shutter == FM_StartWarning_BULB)
            word(&t, "BULB");
        else if (s->shutter > 0) {
            word(&t, "1/");
            hundredths(&t, (uint32_t)s->shutter, 0);
        } else {
            hundredths(&t, (uint32_t)-s->shutter, 0);
            letter(&t, 's');
        }
    }
    if (s->ev && s->ev >= -15 && s->ev <= 15 && !s->all_fixed) {
        const uint32_t thirds = (uint32_t)(s->ev < 0 ? -s->ev : s->ev);
        t = line(&out[n++], FM_StartWarning_EV, thirds >= RED_FROM ? FM_StartWarning_RED : FM_StartWarning_YELLOW, "EV");
        letter(&t, s->ev < 0 ? '-' : '+');
        hundredths(&t, thirds * 100 / 3, 0);                       /* 33 is .3, 66 is .7 */
    }
    if (s->aperture >= 50 && s->aperture <= 9900) {
        t = line(&out[n++], FM_StartWarning_APERTURE, s->aperture >= SMALL_APERTURE ? FM_StartWarning_RED : FM_StartWarning_YELLOW, "F");
        hundredths(&t, s->aperture, s->aperture < 995);
    }
    if (s->focus_manual) {
        t = line(&out[n++], FM_StartWarning_FOCUS, FM_StartWarning_RED, "FOCUS");
        letter(&t, 'M');
    }
    if (s->ois_off) {
        t = line(&out[n++], FM_StartWarning_OIS, FM_StartWarning_RED, "OIS");
        word(&t, "OFF");
    }
    if (s->balance && s->balance < FM_StartWarning_BALANCES) {
        t = line(&out[n++], FM_StartWarning_WHITE, FM_StartWarning_YELLOW, "WB");
        if (s->balance == FM_StartWarning_KELVIN && s->kelvin >= 1000 && s->kelvin <= 99999) {
            number(&t, s->kelvin);
            letter(&t, 'K');
        } else
            word(&t, balances[s->balance]);
    }
    return n;
}

uint32_t FM_StartWarning_next(uint32_t number, int starts)
{
    return number + ((number & 1) == (uint32_t)(starts != 0) ? 2 : 1);
}

int FM_StartWarning_draw(struct FM_StartWarning *s, uint32_t number, int possible, int pressed, uint32_t ms)
{
    if (s->number != number) {
        s->state = FM_StartWarning_OVER;
        s->since = ms;
        s->held = pressed != 0;
        s->number = number;
        if (number & 1)
            s->state = FM_StartWarning_WAITING;
    }
    if (s->state == FM_StartWarning_OVER)
        return 0;
    if (!pressed)
        s->held = 0;
    else if (s->state == FM_StartWarning_WAITING)               /* the press that woke the camera, or one before there was anything to see */
        s->held = 1;
    if ((pressed && !s->held) || ms - s->since >= (s->state == FM_StartWarning_ON ? (uint32_t)FM_StartWarning_SHOWN_MS : (uint32_t)FM_StartWarning_LATEST_MS)) {
        s->state = FM_StartWarning_OVER;
        return 0;
    }
    if (!possible)
        return 0;
    if (s->state == FM_StartWarning_WAITING) {
        s->since = ms;
        s->state = FM_StartWarning_ON;
    }
    return 1;
}

int FM_StartWarning_clock(struct FM_StartWarning_Clock *c, const struct FM_StartWarning *s, uint32_t number, int pressed, uint32_t ms)
{
    if (s->state != FM_StartWarning_ON || s->number != number)
        return 0;
    const uint32_t gone = ms - s->since, since_asked = ms - c->asked;
    const int changed = !c->pressed != !pressed;
    if (gone >= 2 * FM_StartWarning_SHOWN_MS)                   /* nobody has drawn for so long: no live view any more */
        return 0;
    c->pressed = pressed != 0;
    if (!changed && since_asked < FM_StartWarning_ASK_MS && !(gone >= FM_StartWarning_SHOWN_MS && c->asked - s->since < FM_StartWarning_SHOWN_MS))
        return 0;
    c->asked = ms;
    return 1;
}
