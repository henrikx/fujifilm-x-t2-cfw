/* The changes to the firmware: all of them, or none. The table is made and checked by all/files.py; here every old word is compared again, in memory. */
#include <stdint.h>

struct change { uint32_t at, old, new; };
struct table { uint32_t end[3]; struct change change[]; };          /* main part; second code segment; menus. end: index behind the last of each */
extern const struct table TABLE;
extern uint32_t WORK[], WORK_END[];
void EMPTY_CACHES(void);                    /* the firmware's own: each core writes back and empties its data cache */
void EMPTY_INSTRUCTIONS(void);              /* and the instruction caches of both cores */
void changed(uint32_t at, uint32_t word);

static struct { uint32_t undone; } state;   /* a segment was not as expected: everything is the original's again, and stays so */

static int as_expected(uint32_t i, uint32_t end)
{
    for (; i < end; i++) {
        uint32_t now = *(volatile uint32_t *)TABLE.change[i].at;
        if (now != TABLE.change[i].old && now != TABLE.change[i].new)
            return 0;
    }
    return 1;
}

/* MMU off: straight to memory. The cache line is written back all the same, as in card/starter.S. */
void main_loaded(void)
{
    for (volatile uint32_t *p = WORK; p != WORK_END; p++)           /* full of rubbish at a start from the card; 448 KB, some 10 ms */
        *p = 0;
    if (!as_expected(0, TABLE.end[0]))
        return;                                                     /* then the two hooks for the other segments are not there either */
    for (uint32_t i = 0; i < TABLE.end[0]; i++) {
        *(volatile uint32_t *)TABLE.change[i].at = TABLE.change[i].new;
        __asm__ volatile ("mcr p15, 0, %0, c7, c10, 1" : : "r"(TABLE.change[i].at));
    }
    __asm__ volatile ("dsb sy");
}

/* status: the firmware's result of loading it, 0 is good. Our words are in memory that is still writable. If the segment is not the one of 4.41,
   the earlier changes are taken back. No menu is open and no tracking runs yet, and each word is whole at any moment, so the order does not matter. */
void segment_loaded(int status, uint32_t which)
{
    uint32_t first = TABLE.end[which - 1], end = TABLE.end[which];
    if (state.undone)
        return;
    if (!status && as_expected(first, end)) {
        for (uint32_t i = first; i < end; i++)
            *(volatile uint32_t *)TABLE.change[i].at = TABLE.change[i].new;
    } else {
        state.undone = 1;
        for (uint32_t i = first; i-- > 0; )
            changed(TABLE.change[i].at, TABLE.change[i].old);
    }
    EMPTY_CACHES();
    EMPTY_INSTRUCTIONS();
    __asm__ volatile ("dsb sy\n isb sy");
}
