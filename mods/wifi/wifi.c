#include "wifi.h"

enum FM_Wifi_Do FM_Wifi_asked(struct FM_Wifi *s, enum FM_Wifi_Place now)
{
    s->waiting = now >= FM_Wifi_OPENING;
    switch (now) {
    case FM_Wifi_READY:
    case FM_Wifi_CLOSED:
        return FM_Wifi_PASS;
    case FM_Wifi_HELD:
        return FM_Wifi_LET_GO;
    case FM_Wifi_LOADING:
        if (!s->refusing) {
            s->refusing = 1;
            return FM_Wifi_CANCEL;
        }
        return FM_Wifi_KEEP;
    default:
        return FM_Wifi_KEEP;
    }
}

enum FM_Wifi_Then FM_Wifi_worked(struct FM_Wifi *s, enum FM_Wifi_Place now)
{
    if (s->refusing && now != FM_Wifi_LOADING) {
        s->refusing = 0;
        return FM_Wifi_CANCELLED;
    }
    if (s->waiting && now < FM_Wifi_OPENING) {
        s->waiting = 0;
        if (now == FM_Wifi_READY)
            return FM_Wifi_ASK;
    }
    return FM_Wifi_NOTHING;
}

void FM_Wifi_command(struct FM_Wifi *s)
{
    s->refusing = 0;
}

int FM_Wifi_piece_there(uint32_t from, uint32_t loaded, uint32_t next)
{
    return loaded && from < loaded + next;
}
