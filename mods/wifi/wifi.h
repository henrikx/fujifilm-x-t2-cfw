/* A phone that asks for the next picture before it has read the last one to its end: what to do with the request, which the firmware itself drops for good. Pure logic: no address, no message, no waiting.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#ifndef FM_WIFI_H
#define FM_WIFI_H
#include <stdint.h>

/* What the part of the firmware that loads pictures is doing */
enum FM_Wifi_Place {
    FM_Wifi_READY,              /* it can take a request */
    FM_Wifi_CLOSED,             /* it can, but answers that there is nothing */
    FM_Wifi_LOADING,            /* a picture is on its way */
    FM_Wifi_ELSEWHERE,          /* busy with something else, or shut down */
    FM_Wifi_OPENING,            /* ready soon, by itself. From here on a request is worth keeping */
    FM_Wifi_HELD                /* a picture is loaded and is kept until somebody says that it is no longer needed */
};

struct FM_Wifi {                /* all 0 at the start; one task only */
    uint8_t waiting;            /* a request is kept until there is room for it */
    uint8_t refusing;           /* the load under way was cancelled, so that the request gets an error */
};

enum FM_Wifi_Do { FM_Wifi_PASS /* the firmware does its work as always */, FM_Wifi_KEEP /* don't show the request to the firmware */, FM_Wifi_LET_GO /* nor this one, and say that the held picture is no longer needed */,
                  FM_Wifi_CANCEL /* nor this one, and cancel the load under way */ };
/* A picture is asked for. */
enum FM_Wifi_Do FM_Wifi_asked(struct FM_Wifi *s, enum FM_Wifi_Place now);

enum FM_Wifi_Then { FM_Wifi_NOTHING, FM_Wifi_ASK /* ask again for the picture that was kept */, FM_Wifi_CANCELLED /* take back what CANCEL did */ };
/* After each message that the firmware has worked on, with the place it is in then. */
enum FM_Wifi_Then FM_Wifi_worked(struct FM_Wifi *s, enum FM_Wifi_Place now);

/* A command of the camera's own (the end, an abort): it may cancel too, and that is not ours to take back. */
void FM_Wifi_command(struct FM_Wifi *s);

/* Is this later piece of a picture in memory? Not if another picture was loaded since, or only the start of this one. `from`: counted from where the loaded part begins (in front of it: a very large number). `loaded`: its size, 0 for nothing, or another picture. `next`: how much the firmware loads by itself when a piece behind the loaded part is asked for, else 0. */
int FM_Wifi_piece_there(uint32_t from, uint32_t loaded, uint32_t next);
#endif
