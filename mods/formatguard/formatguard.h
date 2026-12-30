/* FORMAT stops once at the card that our program was started from. Pure logic: no address, no drawing, no clock of its own.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#ifndef FM_FORMATGUARD_H
#define FM_FORMATGUARD_H
#include <stdint.h>

enum { FM_FormatGuard_APART_MS = 400 };     /* a second press sooner than this is the first one that bounces */

/* What is on the screen: the choice of the card, on the slot we started from; the camera's own question; the camera at work after it; anything else */
enum { FM_FormatGuard_CHOICE, FM_FormatGuard_QUESTION, FM_FormatGuard_WORKING, FM_FormatGuard_ELSEWHERE };

/* All 0 at the start. Each word is written by one task only. The numbers count first presses. */
struct FM_FormatGuard {
    volatile uint32_t warned, when, opened;         /* of the task of the keys: the last first press and its time, and the last one with a second press after it */
    volatile uint32_t card, known;                  /* of the task that draws: the card we started from, 0 is not known yet; */
    volatile uint32_t seen, over, asked, closed;    /* the press whose text was drawn, the one that is forgotten, the one whose question was drawn, and is gone again */
    volatile uint32_t formatted;                    /* of the task that formats: our files are gone */
};

/* now: a number for the card in our slot, another one for each card; 0: none was read */
int FM_FormatGuard_ours(const struct FM_FormatGuard *g, uint32_t now);
/* The key that opens the camera's question for our slot. 1: not now, show the text. */
int FM_FormatGuard_press(struct FM_FormatGuard *g, uint32_t now, uint32_t ms);
/* At each drawing of the screen. 1: with the text. */
int FM_FormatGuard_drawn(struct FM_FormatGuard *g, uint32_t now, int place);
/* The order to format our slot, from anywhere. 1: no. */
int FM_FormatGuard_order(struct FM_FormatGuard *g, uint32_t now);
#endif
