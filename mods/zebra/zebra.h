/* Zebra stripes over what is blown out in the live picture. Logic only: no address, no register and no camera is known here; the layer around it (ours.c) knows them.

The stripes stand on the layer of the texts and icons, which the screen mixes over the picture by itself: a point of that layer has colour and cover. The picture is only read, so nothing can be
mixed twice and nobody else who reads it sees a stripe. A stripe is laid only on a point of the layer that is empty, and only a point that holds exactly one of our two inks is made empty again.

Stripes run at 45 degrees and stand still. The screen is divided into pairs of rows; each stripe is there two blocks wide in a row, then as much is left free. A block is what is decided at once.
   Copyright (c) 2026 henrikx. SPDX-License-Identifier: MIT */
#ifndef FM_ZEBRA_H
#define FM_ZEBRA_H
#include <stdint.h>

enum {
    FM_Zebra_FROM = 253,        /* brightness, 0 to 255, from which on a block is striped */
    FM_Zebra_UNTIL = 250,       /* and below which it no longer is: noise at the limit does not make the stripes flicker */
    FM_Zebra_PAIRS = 384,       /* rows of the highest screen / 2 */
    FM_Zebra_WORDS = 5,         /* blocks of the widest screen, 32 to a word */
    FM_Zebra_ROW = 160,         /* the most that one pair of rows can take: each block by itself */
    FM_Zebra_THINNEST = 4       /* only each 16th stripe is there */
};

#define FM_Zebra_FAINT (1u << 31)        /* in the last word of a pair of rows for FM_Zebra_paint(): its stripes have the second ink. No screen has a block there */

struct FM_Zebra_Screen {
    int32_t wide, high;                         /* points of the screen */
    int32_t left, top, right, bottom;           /* where the picture is on it: from, up to but not with */
};

/* Points of a block in a row. A stripe is two of them, measured along the row: 6 of 720 or 8 of 1024, 4 and 6 across. */
int32_t FM_Zebra_block(int32_t wide);

/* The blocks of one pair of rows that are to be striped, from one row of the picture, two bytes a point, brightness first of each four (Y Y Cb Cr); `picture` is its point at `left`.
   `want` has what was decided last time. */
void FM_Zebra_look(uint32_t want[FM_Zebra_WORDS], const uint8_t *picture, const struct FM_Zebra_Screen *screen, int32_t pair);

/* What the sensor counted, for 8 x 8 zones in rows from the top left: the share of the green points that will be full in the raw file, 0 to 65535, and by how much red or blue, the one with more,
   goes beyond the others. Red and blue are counted too high beside full green, so that only what they have more is taken. */
struct FM_Zebra_Counts { uint16_t green[64], second[64]; uint32_t red[2]; };           /* red: a bit for each zone where `second` is red, else it is blue */
void FM_Zebra_counts(struct FM_Zebra_Counts *to, const uint16_t share[3][64]);         /* red, green, blue */

enum { FM_Zebra_NONE = 255, FM_Zebra_LEAST = 65,        /* no level; the least share that gets stripes, 0.1 % */
       FM_Zebra_BELOW = 25,                             /* no stripe on what is so much darker than the brightest of its zone */
       FM_Zebra_TILE = 20, FM_Zebra_TALL = 44, FM_Zebra_BINS = 176 };
struct FM_Zebra_Work { uint8_t value[FM_Zebra_TALL][FM_Zebra_TILE]; uint16_t bin[FM_Zebra_BINS]; };

/* One zone, 0 to 63: as many of its blocks as were counted, and a tenth more, are striped, the brightest first; where all is white those in the brighter surroundings; all that are alike together.
   `picture` is the point at left, top of the screen's picture, `pitch` its bytes from row to row; want: of all pairs of rows. level: [0] green's, [1] the second colour's of last time, FM_Zebra_NONE at the start:
   kept as long as it fits the count in the picture that is looked at now, so that noise moves nothing. Gives how many blocks it had to look at. */
uint32_t FM_Zebra_full(uint32_t (*want)[FM_Zebra_WORDS], uint8_t level[2], struct FM_Zebra_Work *work, const uint8_t *picture, uint32_t pitch, const struct FM_Zebra_Screen *screen,
                       const struct FM_Zebra_Counts *counts, uint32_t zone);
/* The pairs of rows of a row of zones: from *begin up to but not with what it gives. */
int32_t FM_Zebra_zone_rows(const struct FM_Zebra_Screen *screen, uint32_t row, int32_t *begin);
/* The points of the picture, counted from its left, in which a column of zones lies: the same way. FM_Zebra_full() reads nothing outside of them, but for the other half of a pair of points. */
int32_t FM_Zebra_zone_columns(const struct FM_Zebra_Screen *screen, uint32_t column, int32_t *begin);

/* A large white area has fewer stripes: only each 2nd, 4th, 8th or 16th (thin 1 to 4), so that all of them can be laid at once each time the layer is drawn anew. The stripes that are left stay where
   they are. thin 0: all. How many stripes a pair of rows has without that, and what follows from the number of a whole screen: a little less than what would do before there are more again. */
void FM_Zebra_thinned(uint32_t lay[FM_Zebra_WORDS], const uint32_t want[FM_Zebra_WORDS], const struct FM_Zebra_Screen *screen, int32_t pair, uint32_t thin);
uint32_t FM_Zebra_stripes(const uint32_t want[FM_Zebra_WORDS]);
uint32_t FM_Zebra_thin(uint32_t thin, uint32_t stripes, uint32_t most);

/* Lays and takes away what differs between `lay` and `have` in one pair of rows, and notes it in `have`; `layer` is the first point of the whole layer. If the ink is another one (FM_Zebra_FAINT), each
   stripe that stays goes from the old to the new at once. Gives how many stripes it was at. */
uint32_t FM_Zebra_paint(uint32_t *layer, const struct FM_Zebra_Screen *screen, int32_t pair, const uint32_t lay[FM_Zebra_WORDS], uint32_t have[FM_Zebra_WORDS], const uint32_t ink[2]);

#endif
