/* The three programs around the starter in flash block 0 (docs/sd-start.md): PROGRAM 1 check, 2 install, 3 remove, 4 backup. Each is a file of its own, started from the card
   with the buttons. The camera's firmware starts from its flash as always; when the shooting screen is there, `turn` does its work once, in the ui's task.
   The steps, first the starter, then the one word that leads to it, each read back, are those of FujiMod's SD boot. Here nothing is ever erased, only the pages that have to change are sent, and all other writing of flash is shut (cards.py).
   check and backup have no code that writes flash: `program_page` is not in them. */
#include <stdint.h>
#include "wanted.h"                         /* from cards.py: BLOCK0, the first 0xba0 bytes of flash 4.41; STARTER, the starter */

#define CHECK 1
#define INSTALL 2
#define REMOVE 3
#define BACKUP 4
#define WRITES_FLASH (PROGRAM == INSTALL || PROGRAM == REMOVE)
#if PROGRAM != CHECK && PROGRAM != INSTALL && PROGRAM != REMOVE && PROGRAM != BACKUP
#error which program?
#endif
enum { STOCK, INSTALLED, REMOVED, HALF, UNKNOWN, UNREADABLE, OTHER_ROM };      /* block 0; HALF: interrupted, and `install` can finish it by clearing bits */
enum { GOOD = 1, REFUSED, BATTERY, FAILED };

#define FLASH 0xf0000000u
#define PIECE 0x1000u                       /* smallest part of flash that can be erased */
#define PAGE 0x100u                         /* largest part that one command writes */
#define LOADER 0x20000u                     /* block 0, empty from 0xba0; then the camera's loader, 64 KB, which we don't look at */
#define START 0x30000u                      /* our starter, in 64 KB that are empty */
#define END 0x40000u
#define REDIRECT 0x38u                      /* last: one bit, both ways a start (stub.S) */
#define REDIRECT_STOCK 0xe3a0e000u
#define REDIRECT_NEW 0xe1a0e000u
#define ENTRY_REMOVED 0xea000000u
#define OUT 0x10u                           /* so many bytes of the starter run after `remove`: the first word leads to the third and fourth */
#define GREEN 0xa000cu                      /* pin 10-12 and 10-11: rear lamp */
#define RED 0xa000bu
#define SHOOTING 3

/* Of the firmware 4.41 (docs/sd-start.md has where each is used by Fujifilm itself). */
#define word(at) (*(volatile uint32_t *)(at))
#define byte(at) (*(volatile uint8_t *)(at))
#define UI_MODE byte(0x1218a70)
#define FLASH_READY (word(0x1000220) == 0x77666555)
#define PAGE_LEN word(0x1000230)
#define PIECE_LEN word(0x1000234)
static int (*const read_flash)(void *to, uint32_t from, uint32_t bytes, uint32_t mode) = (void *)0xc5aea8;
static void (*const set_pin)(uint32_t pin, int high) = (void *)0xc57580;
static uint32_t (*const time_since)(uint32_t) = (void *)0xcefe34;       /* 10 ms ticks since power-on in, milliseconds out; with 0 the time */

struct { uint32_t since, block, result, wrote, done, waiting, busy, missing; } told;           /* read by the tests. since: when the shooting screen came, 0 while it is away */

#if PROGRAM == CHECK || PROGRAM == INSTALL
#define ROM 0xfff00000u
#define ROM_LEN 0x8000u
#define DRY 0x40800000u                     /* memory that nobody uses before the loader has run */
#define TOOK word(0xfff0d400)               /* stub.c */
extern struct { uint32_t ran, control, sum, again, accepted, took, maker; } seen;      /* program.S */

/* From before_loader. The boot ROM's sum, twice, by the starter's own function. The way by 0x38 is right only with the ROM that we know: in block 0 core 1 has a way
   over 0x38 too, and only the ROM keeps it from there (docs/sd-start.md). `control` says whether the MMU or a cache could have shown something else than the ROM.
   `check` then runs the starter's reading of the card, the same bytes as go to flash, up to `may be started`. Starts nothing, writes nothing but memory. */
void first_look(uint32_t control);
void first_look(uint32_t control)
{
    uint32_t (*crc)(uint32_t, uint32_t) = (void *)((uint32_t)STARTER + CRC_AT);
    seen.control = control;
    seen.sum = crc(ROM, ROM_LEN);
    seen.again = crc(ROM, ROM_LEN);
#if PROGRAM == CHECK
    TOOK = 0;
    seen.accepted = ((int (*)(uint32_t))((uint32_t)STARTER + CARD_FILE_AT + 1))(DRY);
    seen.took = TOOK;
#endif
    seen.ran = RAN;
}

static int rom_known(void)
{
    return seen.ran == RAN && !(seen.control & 5) && seen.sum == ROM_SUM && seen.again == ROM_SUM;
}
#elif PROGRAM == REMOVE
static int rom_known(void)
{
    return 1;                                                           /* `remove` has to work whatever is there */
}
#endif

#if PROGRAM != BACKUP
static uint32_t buffer[2][PIECE / 4] __attribute__((aligned(64)));

static int changeable(uint32_t at)
{
    return at == REDIRECT || at - START < sizeof STARTER;
}

static uint32_t wanted(uint32_t at)
{
    return at == REDIRECT ? REDIRECT_NEW : at < sizeof BLOCK0 ? BLOCK0[at / 4] : at - START < sizeof STARTER ? STARTER[(at - START) / 4] : ~0u;
}

/* One piece of flash to buffer[0]. 0 if it can't be trusted: every word has to read the same each time, 8 times in the pieces that we write to. Only a word of ours may differ,
   when it is half written; a bit of it counts as written if it was never read as 1.
   A reading that left a word alone is noticed: before each one the word is made the opposite, in every bit, of what it was read as before. The first reading has none before it. If it did
   nothing, the word is still BLANK, and the next one says otherwise: then no difference is forgiven. */
#define BLANK 0x5ac3963cu
static int piece(uint32_t at)
{
    uint32_t times = !at || at - START < sizeof STARTER ? 8 : 2, *all = buffer[0], *again = buffer[1];
    for (uint32_t i = 0; i < PIECE / 4; i++)
        all[i] = BLANK;
    if (read_flash(all, FLASH + at, PIECE, 0))
        return 0;
    for (uint32_t k = 1; k < times; k++) {
        for (uint32_t i = 0; i < PIECE / 4; i++)
            again[i] = ~all[i];
        if (read_flash(again, FLASH + at, PIECE, 0))
            return 0;
        for (uint32_t i = 0; i < PIECE / 4; i++) {
            uint32_t differs = again[i] ^ all[i];
            if (differs && (!changeable(at + 4 * i) || differs == ~0u || (k == 1 && all[i] == BLANK)))
                return 0;
            all[i] |= again[i];
        }
    }
    return 1;
}

/* told.missing: 1 something of the starter, 2 the last bit, 4 the way out for `removed`. */
static uint32_t look(void)
{
    uint32_t entry = 0, there = 0, missing = 0;
    for (uint32_t at = 0; at < END; at += PIECE) {
        if (at == LOADER)
            at = START;
        if (!piece(at))
            return UNREADABLE;
        for (uint32_t i = 0; i < PIECE / 4; i++) {
            uint32_t here = at + 4 * i, now = buffer[0][i], want = wanted(here);
            if (here == START)
                entry = now;
            else if (now != want) {
                if (!changeable(here) || (now & want) != want || (here == REDIRECT && now != REDIRECT_STOCK))
                    return UNKNOWN;                                     /* not ours, or it would have to be erased */
                missing |= here == REDIRECT ? 2 : here < START + OUT ? 5 : 1;
            }
            if (here == REDIRECT ? now != REDIRECT_STOCK : changeable(here) && now != ~0u)
                there = 1;
        }
    }
    told.missing = missing;
    if (!(missing & 4) && entry == ENTRY_REMOVED)                       /* the rest of the starter does not matter then, nor does the bit */
        return REMOVED;
    if ((entry & STARTER[0]) != STARTER[0])
        return UNKNOWN;
    told.missing |= entry != STARTER[0];
    return !there ? STOCK : told.missing ? HALF : INSTALLED;
}

#if WRITES_FLASH
static uint32_t page[PAGE / 4] __attribute__((aligned(64)));

/* `page` to flash. One page, by Fujifilm's own function for a run of pages (0xc59ee4), which writes as many bytes as the word PIECE_LEN says. Around it what 0xc5a63c does,
   its only caller, but without that one's own decision to erase. Only here: the pages of the starter, and the first of block 0; in them only our own words, as they are
   wanted or as `remove` leaves the first one. */
static int program_page(uint32_t at)
{
    uint32_t mode, bad;
    if (at % PAGE || (at && at - START >= sizeof STARTER))
        return 0;
    for (uint32_t i = 0; i < PAGE / 4; i++)
        if (page[i] != ~0u && !(changeable(at + 4 * i) && (page[i] == wanted(at + 4 * i) || (at + 4 * i == START && page[i] == ENTRY_REMOVED))))
            return 0;
    if (!FLASH_READY || PAGE_LEN != PAGE || PIECE_LEN != PIECE)
        return 0;
    if (((int (*)(int, int))0xcef4ac)(0x7a, -1))                        /* the lock around all use of the flash */
        return 0;
    mode = byte(0x100021d);
    byte(0x100021d) = 0;
    ((void (*)(int, int))0xc739a0)(0, 0x150003);
    bad = ((uint32_t (*)(int))0xc5956c)(0x15);
    if (!bad) {
        PIECE_LEN = PAGE;
        told.wrote++;
        bad = ((uint32_t (*)(uint32_t, const void *, int, int, int))0xc59ee4)(FLASH + at, page, 0, 1, 1);
        PIECE_LEN = PIECE;
        bad |= ((uint32_t (*)(uint32_t))0xc5f2f0)(word(0x1000224));
        word(0x1000224) = 0;
    }
    ((void (*)(int, int))0xc739a0)(0, 0x150000);
    byte(0x100021d) = mode;
    ((int (*)(int))0xcef4f8)(0x7a);
    return !bad;
}

/* These words to flash, all within one page. Only words that are not there yet are sent, the others as ones, which change nothing. 1 when all are read back right. */
static int put(uint32_t at, const uint32_t *words, uint32_t n)
{
    uint32_t start = at & ~(PAGE - 1), first = (at - start) / 4;
    if (at % 4 || first + n > PAGE / 4)
        return 0;
    for (uint32_t sent = 0;; sent++) {
        const uint32_t *now = buffer[0] + at % PIECE / 4;
        uint32_t left = 0;
        if (!piece(at & ~(PIECE - 1)))
            return 0;
        for (uint32_t i = 0; i < PAGE / 4; i++)
            page[i] = ~0u;
        for (uint32_t i = 0; i < n; i++) {
            if (words[i] & ~now[i])
                return 0;                                               /* a bit that only an erase brings back */
            if (now[i] != words[i]) {
                page[first + i] = words[i];
                left++;
            }
        }
        if (!left)
            return 1;
        if (sent == 2 || !program_page(start))
            return 0;
    }
}

/* What the program would write to: only then does it ask for the battery. */
static int will_write(void)
{
    return told.block == HALF || told.block == (PROGRAM == INSTALL ? STOCK : INSTALLED);
}

static uint32_t change(void)
{
#if PROGRAM == INSTALL
    static const uint32_t redirect = REDIRECT_NEW;
    if (told.block == INSTALLED)
        return GOOD;
    if (told.block != STOCK && told.block != HALF)
        return REFUSED;
    for (uint32_t at = 0; at < sizeof STARTER; at += PAGE)
        if (!put(START + at, STARTER + at / 4, sizeof STARTER - at < PAGE ? (sizeof STARTER - at) / 4 : PAGE / 4))
            return FAILED;
    told.block = look();                                                /* the last bit only when all before is read back whole and right */
    if ((told.block != HALF && told.block != INSTALLED) || told.missing & 1)
        return FAILED;
    if (!put(REDIRECT, &redirect, 1))
        return FAILED;
    told.block = look();
    return told.block == INSTALLED ? GOOD : FAILED;
#else
    uint32_t way_out[OUT / 4] = {ENTRY_REMOVED, STARTER[1], STARTER[2], STARTER[3]};       /* all but the first are there already, unless `half` */
    if (told.block == STOCK || told.block == REMOVED)
        return GOOD;
    if (told.block != INSTALLED && told.block != HALF)
        return REFUSED;
    if (!put(START, way_out, OUT / 4))
        return FAILED;
    told.block = look();
    return told.block == REMOVED ? GOOD : FAILED;
#endif
}

/* As Fujifilm's own update asks before it writes (0x14dab90). */
static int battery(void)
{
    if (byte(0x1226188) & 0x80)
        return byte(0x1218d74) == 1;
    return ((uint32_t (*)(uint32_t))0x14da744)(0x162) > ((uint32_t (*)(uint32_t))0x14dab68)(0x3b7);
}
#endif
#endif

#if PROGRAM == BACKUP || PROGRAM == CHECK
static char name[16];                                                   /* the firmware puts the drive's letter in */
/* A file on the card, as the ui's own log is written (0x1565390): how 1 new, 2 more at its end. 0: good. The card and its file system are Fujifilm's code. */
static int (*const file)(char *name, int how, void *data, uint32_t bytes) = (void *)0x15640e0;
#endif

#if PROGRAM == CHECK
static char report[256];

static uint32_t say(uint32_t at, const char *text)
{
    while (*text)
        report[at++] = *text++;
    return at;
}
static uint32_t hex(uint32_t at, uint32_t value)
{
    for (uint32_t k = 32; k; k -= 4)
        report[at++] = "0123456789ABCDEF"[value >> (k - 4) & 15];
    return at;
}

/* RESULT.TXT on the card, after the lamp has its answer: if this fails, nothing else is lost. */
static void write_report(const char *block)
{
    static const char to[16] = "A:\\RESULT.TXT";
    uint32_t n = say(0, "FLASH: "), left = seen.took;
    n = say(n, block);
    n = say(n, rom_known() ? "\r\nBOOT ROM: KNOWN, " : "\r\nBOOT ROM: NOT KNOWN, STOP, ");
    n = say(hex(n, seen.sum), " ");
    n = say(hex(n, seen.again), " ");
    n = say(hex(n, seen.control), seen.accepted ? "\r\nCARD: FILE ACCEPTED, " : "\r\nCARD: FILE NOT ACCEPTED, ");
    for (uint32_t one = 476190000; one > 476; one = one == 476190000 ? 47619000 : one == 47619000 ? 4761900 : one == 4761900 ? 476190 : 0) {     /* by the ROM's time limit of 1 s; no division here */
        report[n] = '0';
        for (; left >= one; left -= one)
            report[n]++;
        n++;
    }
    n = say(n, " MS\r\nFLASH CHIP, MAKER: ");
    n = say(hex(n, seen.maker), "\r\n");
    for (uint32_t i = 0; i < 16; i++)
        name[i] = to[i];
    file(name, 1, report, n);
}
#endif

#if PROGRAM == BACKUP
#define PART 0x8000u                        /* what is free in memory here */
static uint32_t part[PART / 4] __attribute__((aligned(64)));
/* `file` answers with what closing the file said and forgets what writing said; a full card is seen only here, where that is reported (0x1564414). */
static volatile uint32_t not_written;
void written(uint32_t error, uint32_t bytes);
void written(uint32_t error, uint32_t bytes)
{
    not_written |= error | (bytes ^ PART);
}
__attribute__((naked)) void on_written(void)
{
    __asm__ ("push {r0, r1, r2, r3, ip, lr}\n bl written\n pop {r0, r1, r2, r3, ip, lr}\n push {fp, lr}\n b 0x1564418");
}

/* All 64 MB of flash twice into two files, each from its own reading; whether they are the same is seen on the computer (backup.py). */
static uint32_t copy(void)
{
    static const char files[2][16] = {"A:\\FLASH1.BIN", "A:\\FLASH2.BIN"};
    for (uint32_t k = 0; k < 2; k++) {
        for (uint32_t i = 0; i < 16; i++)
            name[i] = files[k][i];
        for (uint32_t at = 0; at < 0x4000000; at += PART) {
            for (uint32_t i = 0; i < PART / 4; i++)                     /* what is not read stays its own address, in the second file with every bit the other way */
                part[i] = (FLASH + at + 4 * i) ^ (k ? ~0u : 0);
            if (read_flash(part, FLASH + at, PART, 0) || file(name, at ? 2 : 1, part, PART) || not_written)
                return FAILED;
            told.wrote++;                                               /* parts on the card */
        }
    }
    return GOOD;
}
#endif

/* In the menu, where the English texts have AF MODE: the program's letter and what it found. */
static void show(const char *text)
{
    volatile uint16_t *to = (volatile uint16_t *)0x64fbd4;
    static const char old[8] = "AF MODE";
    if (to[1] != ':')
        for (uint32_t i = 0; i < 8; i++)
            if (to[i] != old[i])
                return;
    for (uint32_t i = 0; i < 8; i++)
        to[i] = text[i];
}

static void lamp(int green, int red)
{
    set_pin(GREEN, !!green);                                            /* only 1 is on */
    set_pin(RED, !!red);
}

/* From on_ui, every time the ui's task is about to wait for its next event: the work, once, when the shooting screen has been there for half a second. While `told.waiting`
   runs, for the battery, each call looks at everything again. */
void turn(void)
{
    static const char texts[][8] = {"C:STOCK", "C:SD-ON", "C:SDOFF", "C:HALF ", "C:OTHER", "C:READ?", "C:ROM? "}, ends[][8] = {"-:GOOD ", "-:NO   ", "-:BATT ", "-:ERROR"};
    char text[8];
    if (told.done)
        return;
    if (UI_MODE != SHOOTING) {
        told.since = 0;
        return;
    }
    if (!told.since)
        told.since = time_since(0);
    if (!FLASH_READY || time_since(0) - told.since < 500)
        return;
    told.busy = 1;
#if PROGRAM == BACKUP
    told.result = copy();
#else
    told.block = rom_known() ? look() : OTHER_ROM;
#endif
#if WRITES_FLASH
    if (will_write() && !battery()) {                                   /* the camera reads the level some seconds after its start */
        if (!told.waiting)
            told.waiting = time_since(0);
        if (time_since(0) - told.waiting < 10000)
            return;
        told.result = BATTERY;
    } else
        told.result = change();
#endif
    told.done = 1;
    for (uint32_t step = 0; step < 8; step++)
        text[step] = PROGRAM == CHECK ? texts[told.block][step] : ends[told.result - 1][step];
    if (PROGRAM != CHECK && told.block == OTHER_ROM)
        for (uint32_t i = 0; i < 8; i++)
            text[i] = texts[OTHER_ROM][i];
    if (PROGRAM != CHECK)
        text[0] = PROGRAM == INSTALL ? 'I' : PROGRAM == REMOVE ? 'R' : 'B';
    show(text);
#if PROGRAM == CHECK
    write_report(texts[told.block] + 2);
#endif
}

/* From on_tick, about 140 times a second for as long as the camera is on, in the task that watches the battery. The ui's task sleeps when nothing happens. */
void tick(void)
{
    uint32_t step = time_since(0) / 250;                                /* quarters of a second */
#if PROGRAM == BACKUP
    static uint32_t parts, since;
    if (!told.busy || told.wrote != parts) {
        parts = told.wrote;
        since = time_since(0);
    }
    if (!told.done && time_since(0) - since > 30000) {                  /* the firmware's own function never comes back, e.g. the card is out. Red, fast */
        lamp(0, step & 1);
        return;
    }
#endif
    if (!told.done) {
        if (PROGRAM != CHECK && told.busy)
            lamp(PROGRAM != BACKUP || step & 2, PROGRAM != BACKUP || step & 2);   /* orange: at work; `backup`, which takes minutes, blinks */
        return;
    }
    if (PROGRAM == CHECK) {                                             /* blinks, never steady: 1 stock, 2 on, 3 off, 4 half; red and fast: not known; red, one second on and one off: another boot ROM */
        uint32_t good = told.block <= HALF, on = good ? step % 16 < 2 * (told.block + 1) && !(step & 1) : step & (told.block == OTHER_ROM ? 4 : 1);
        lamp(good && on, !good && on);
    } else if (told.result == GOOD)                                    /* steady green; `remove`: with a short gap every two seconds; `backup`: one second on, one off */
        lamp(PROGRAM == INSTALL || (PROGRAM == REMOVE ? step % 8 : step & 4), 0);
    else if (told.result == BATTERY)                                    /* green and red in turn, a second each */
        lamp(!(step & 4), step & 4);
    else                                                                /* red. Steady: nothing was written. Blinking: it was */
        lamp(0, told.result == FAILED && told.wrote ? step & 1 : 1);
}
