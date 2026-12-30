#include "wifi.h"
#include <stdio.h>

static int failed, all;
#define IS(a, b) do { const long x = (long)(a), y = (long)(b); all++; if (x != y) { failed++; printf("line %d: %s is %ld, not %ld\n", __LINE__, #a, x, y); } } while (0)

int main(void)
{
    struct FM_Wifi s = { 0, 0 };
    /* as always */
    IS(FM_Wifi_asked(&s, FM_Wifi_READY), FM_Wifi_PASS);
    for (int p = FM_Wifi_READY; p <= FM_Wifi_ELSEWHERE; p++)
        IS(FM_Wifi_worked(&s, p), FM_Wifi_NOTHING);
    IS(FM_Wifi_asked(&s, FM_Wifi_CLOSED), FM_Wifi_PASS);
    /* the one that is held goes first, then once the kept one */
    IS(FM_Wifi_asked(&s, FM_Wifi_HELD), FM_Wifi_LET_GO);
    IS(FM_Wifi_worked(&s, FM_Wifi_HELD), FM_Wifi_NOTHING);
    IS(FM_Wifi_worked(&s, FM_Wifi_READY), FM_Wifi_ASK);
    IS(FM_Wifi_worked(&s, FM_Wifi_READY), FM_Wifi_NOTHING);
    /* not opened yet */
    IS(FM_Wifi_asked(&s, FM_Wifi_OPENING), FM_Wifi_KEEP);
    IS(FM_Wifi_worked(&s, FM_Wifi_OPENING), FM_Wifi_NOTHING);
    IS(FM_Wifi_worked(&s, FM_Wifi_READY), FM_Wifi_ASK);
    /* the end comes between: forgotten */
    for (int end = FM_Wifi_CLOSED; end <= FM_Wifi_ELSEWHERE; end++) {
        if (end == FM_Wifi_HELD || end == FM_Wifi_OPENING)
            continue;
        IS(FM_Wifi_asked(&s, FM_Wifi_HELD), FM_Wifi_LET_GO);
        IS(FM_Wifi_worked(&s, end), FM_Wifi_NOTHING);
        IS(FM_Wifi_worked(&s, FM_Wifi_READY), FM_Wifi_NOTHING);
    }
    /* shut down */
    IS(FM_Wifi_asked(&s, FM_Wifi_ELSEWHERE), FM_Wifi_KEEP);
    IS(FM_Wifi_worked(&s, FM_Wifi_READY), FM_Wifi_NOTHING);
    /* two at once: one cancel, taken back once */
    IS(FM_Wifi_asked(&s, FM_Wifi_LOADING), FM_Wifi_CANCEL);
    IS(FM_Wifi_asked(&s, FM_Wifi_LOADING), FM_Wifi_KEEP);
    IS(FM_Wifi_worked(&s, FM_Wifi_LOADING), FM_Wifi_NOTHING);
    IS(FM_Wifi_worked(&s, FM_Wifi_HELD), FM_Wifi_CANCELLED);
    IS(FM_Wifi_worked(&s, FM_Wifi_HELD), FM_Wifi_NOTHING);
    IS(FM_Wifi_worked(&s, FM_Wifi_READY), FM_Wifi_NOTHING);
    /* the camera's own command cancels too: that stays */
    IS(FM_Wifi_asked(&s, FM_Wifi_LOADING), FM_Wifi_CANCEL);
    FM_Wifi_command(&s);
    IS(FM_Wifi_worked(&s, FM_Wifi_HELD), FM_Wifi_NOTHING);
    /* pieces */
    IS(FM_Wifi_piece_there(0, 100, 0), 1);
    IS(FM_Wifi_piece_there(99, 100, 0), 1);
    IS(FM_Wifi_piece_there(100, 100, 0), 0);
    IS(FM_Wifi_piece_there((uint32_t)-1, 100, 0), 0);
    IS(FM_Wifi_piece_there(50, 100, 0), 1);
    IS(FM_Wifi_piece_there(0xffffffff, 0xfffffffe, 0), 0);
    IS(FM_Wifi_piece_there(100, 100, 50), 1);
    IS(FM_Wifi_piece_there(149, 100, 50), 1);
    IS(FM_Wifi_piece_there(150, 100, 50), 0);
    IS(FM_Wifi_piece_there((uint32_t)-1, 100, 50), 0);
    IS(FM_Wifi_piece_there(0, 0, 0), 0);
    IS(FM_Wifi_piece_there(0, 0, 50), 0);
    printf("%d checks, %d failed\n", all, failed);
    return failed != 0;
}
