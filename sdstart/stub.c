/* The starter's way through the card in slot 1 (docs/sd-start.md): FFAUTO.BIN says that ffboot.bin may be started, and what it must be. Any doubt is a no, and the camera
   starts as always. Every number read from the card is compared with what it may be before it is used, and every wait has an end.
   Runs from flash with MMU and caches off, so there is no variable outside the stack. From flash only whole aligned words are read, so constants are arrays of words, also
   letters; single bytes are read only from BUFFER, in inner memory. */
#include "sd.h"

#define ALL_LIMIT       (3900 * MS)             /* for the whole reading of the card */
#define ANSWER_LIMIT    (100 * MS)              /* a command, a reset, a clock that settles */
#define DATA_LIMIT      (250 * MS)              /* one sector; the specification gives a card 100 ms */
#define INSERT_LIMIT    (500 * MS)              /* until the controller is sure that a card is there */
#define READY_LIMIT     (1000 * MS)             /* until the card has started, as the specification says */
#define SUPPLY_TIME     125000000u              /* the ROM's own wait between supply and first command */

#define LOOK            16u                     /* clock cycles that no look at a register or the counter is faster than: about ten instructions, each fetched from flash */
#define TRIES           25000u                  /* of asking the card whether it has started; each is 192 bits on its line, half a millisecond at least */

#define WORDS           128u                    /* in a sector */
#define NOTHING         0xffffffffu
#define ROOT_LIMIT      4096u                   /* sectors of the root folder that are looked through */
#define SHORTEST        0x20000u                /* of ffboot.bin */
#define LONGEST         0x100000u

struct card {
    uint32_t began;                             /* when, by `ticks` */
    uint32_t by_sector;                         /* 0: an old card, which counts in bytes */
    uint32_t held;                              /* the sector that is in BUFFER, or NOTHING */
    uint32_t exfat, fat, heap, clusters, shift, root;   /* sectors of the card; a cluster is 1 << shift sectors */
};
struct file { uint32_t first, size, in_one_piece; };    /* first is 0 if it was not found */
enum { AUTO, BOOT, FILES };

/* stub.S */
uint32_t ticks(void);
uint32_t crc(uint32_t from, uint32_t bytes);
void to_inner_memory(void);
static void move(uint32_t to, uint32_t from, uint32_t words, uint32_t step)
{
    ((void (*)(uint32_t, uint32_t, uint32_t, uint32_t))FAST)(to, from, words, step);
}

int start_from_card(void);
int card_file(uint32_t to);

/* The counter has stopped: the same number 64 times. A counter that runs has changed by the second. */
static int stopped(uint32_t now)
{
    for (uint32_t k = 0; k < 64; k++)
        if (ticks() != now)
            return 0;
    return 1;
}

/* Has a wait gone on for too long? looks: how many came before this one; the first sets `from`. Without a counter it ends at once; their number is the last way out. */
static int over(const struct card *c, uint32_t *from, uint32_t limit, uint32_t looks)
{
    uint32_t now = ticks();
    if (looks == 0)
        *from = now;
    return now - *from >= limit || now - c->began >= ALL_LIMIT || looks >= limit / LOOK || stopped(now);
}

static int wait(const struct card *c, uint32_t at, uint32_t bits, uint32_t want, uint32_t limit)
{
    uint32_t from;
    for (uint32_t looks = 0; (reg(at) & bits) != want; looks++)
        if (over(c, &from, limit, looks))
            return 0;
    return 1;
}

/* Until the controller reports this event, or an error, which stays in STATUS. */
static int event(const struct card *c, uint32_t bit, uint32_t limit)
{
    uint32_t from;
    for (uint32_t looks = 0;; looks++) {
        uint32_t status = reg(STATUS);
        if (status & STATUS_ERROR)
            return 0;
        if (status & bit) {
            reg(STATUS) = bit;
            return 1;
        }
        if (over(c, &from, limit, looks))
            return 0;
    }
}

static int command(const struct card *c, uint32_t which, uint32_t argument)
{
    if (!wait(c, PRESENT, PRESENT_BUSY, 0, DATA_LIMIT))
        return 0;
    reg(STATUS) = ~0u;
    reg(ARGUMENT) = argument;
    reg(COMMAND) = which;
    return event(c, STATUS_DONE, ANSWER_LIMIT);
}

/* Supply, clock, and the card as far as it can be read. The order and the values are the ROM's. */
static int card_on(struct card *c)
{
    reg(MUX) |= MUX_CARD;
    reg(GATE) |= GATE_CARD;
    reg(PINS) = PINS_CARD << 16 | PINS_CARD;
    reg(RESET) = 1;
    if (!wait(c, RESET, 1, 0, ANSWER_LIMIT) || !wait(c, PRESENT, PRESENT_CARD, PRESENT_CARD, INSERT_LIMIT))
        return 0;
    reg(CLOCK) = CLOCK_ON;
    if (!wait(c, CLOCK, CLOCK_STABLE, CLOCK_STABLE, ANSWER_LIMIT))
        return 0;
    reg(CLOCK) = CLOCK_SLOW | CLOCK_STABLE | CLOCK_ON;
    reg(CLOCK) = CLOCK_SLOW | CLOCK_TO_CARD | CLOCK_STABLE | CLOCK_ON;
    reg(POWER) = POWER_3V3;
    reg(POWER) = POWER_3V3 | POWER_ON;
    uint32_t from;
    for (uint32_t looks = 0; !over(c, &from, SUPPLY_TIME, looks); looks++)
        ;
    reg(CLOCK) |= CLOCK_PATIENCE;
    reg(STATUS_ON) = ~0u;

    uint32_t large = OCR_LARGE, answer, address;
    if (!command(c, GO_IDLE, 0))
        return 0;
    if (command(c, SEND_IF_COND, IF_COND)) {
        if ((reg(ANSWER) & 0xfff) != IF_COND)
            return 0;
    } else {                                    /* cards of the first version don't know this command and say nothing */
        if ((reg(STATUS) >> 16) != STATUS_NO_REPLY >> 16)
            return 0;
        large = 0;
        reg(CLOCK) |= CLOCK_RESET_CMD;
        if (!wait(c, CLOCK, CLOCK_RESET_CMD, 0, ANSWER_LIMIT))
            return 0;
    }
    uint32_t tries = 0;
    from = ticks();
    do {
        if (ticks() - from >= READY_LIMIT || tries++ >= TRIES || !command(c, APP_CMD, 0) || !command(c, SEND_OP_COND, large | OCR_3V3))
            return 0;
        answer = reg(ANSWER);
    } while (!(answer & OCR_READY));
    c->by_sector = answer & large;
    if (!command(c, ALL_SEND_CID, 0) || !command(c, SEND_ADDRESS, 0))
        return 0;
    address = reg(ANSWER) & 0xffff0000;
    if (!command(c, SELECT, address) || !event(c, STATUS_WHOLE, DATA_LIMIT) || !command(c, SET_BLOCKLEN, 4 * WORDS)
            || !command(c, APP_CMD, address) || !command(c, SET_WIDTH, 2))
        return 0;
    reg(POWER) = POWER_3V3 | POWER_ON | POWER_4_LINES;
    reg(CLOCK) &= ~CLOCK_TO_CARD;
    reg(CLOCK) = (reg(CLOCK) & ~CLOCK_DIVIDER) | CLOCK_FAST;
    if (!wait(c, CLOCK, CLOCK_STABLE, CLOCK_STABLE, ANSWER_LIMIT))
        return 0;
    reg(CLOCK) |= CLOCK_TO_CARD;
    return 1;
}

/* One sector, or the first words of it. */
static int read(struct card *c, uint32_t sector, uint32_t to, uint32_t words)
{
    if (ticks() - c->began >= ALL_LIMIT)
        return 0;
    if (!c->by_sector) {
        if (sector >> 23)
            return 0;
        sector <<= 9;
    }
    if (words != WORDS)
        c->held = NOTHING;
    reg(BLOCK) = ONE_SECTOR;
    if (!command(c, READ_SECTOR, sector) || reg(ANSWER) & READ_FAILED || !event(c, STATUS_READY, DATA_LIMIT))
        return 0;
    move(words == WORDS ? to : BUFFER, DATA, WORDS, 0);
    if (!event(c, STATUS_WHOLE, DATA_LIMIT))
        return 0;
    if (words != WORDS)
        move(to, BUFFER, words, 4);
    return 1;
}

static int to_buffer(struct card *c, uint32_t sector)
{
    if (c->held == sector)
        return 1;
    c->held = NOTHING;
    if (!read(c, sector, BUFFER, WORDS))
        return 0;
    c->held = sector;
    return 1;
}

/* From BUFFER. What the card holds is not always aligned. */
static uint32_t byte(uint32_t at)
{
    return *(volatile uint8_t *)(BUFFER + at);
}
static uint32_t half(uint32_t at)
{
    return byte(at) | byte(at + 1) << 8;
}
static uint32_t word(uint32_t at)
{
    return half(at) | half(at + 2) << 16;
}

static int inside(const struct card *c, uint32_t cluster)
{
    return cluster - 2 < c->clusters;           /* the first cluster has the number 2 */
}

/* BUFFER holds sector `at`: the first one of a FAT32 or exFAT volume, with room for all it says? */
static int volume(struct card *c, uint32_t at)
{
    uint32_t size, table, reserved;
    if (half(510) != 0xaa55)
        return 0;
    c->exfat = word(3) == 0x41465845 && word(7) == 0x20202054;      /* "EXFAT   " */
    if (c->exfat) {
        size = word(72);
        reserved = word(80);
        table = word(84);
        c->heap = word(88);
        c->clusters = word(92);
        c->root = word(96);
        c->shift = byte(109);
        if (word(76) || byte(108) != 9 || byte(110) != 1 || c->shift > 16)
            return 0;
        if (reserved == 0 || reserved >= size || table > size - reserved || c->heap < reserved + table)
            return 0;
    } else {
        uint32_t per = byte(13), copies = byte(16), flags = half(40);
        size = word(32);
        reserved = half(14);
        table = word(36);
        c->root = word(44) & 0x0fffffff;
        if (half(11) != 512 || per == 0 || per & (per - 1) || half(17) || half(19) || half(22) || half(42))
            return 0;                           /* also FAT12 and FAT16, which have numbers where FAT32 has zeros */
        if (reserved == 0 || copies == 0 || copies > 2 || table == 0 || table > 0x200000)
            return 0;
        c->shift = 0;
        while (per >> c->shift != 1)
            c->shift++;
        c->heap = reserved + copies * table;
        if (flags & 0x80) {                     /* only one of the tables is kept, this one */
            if ((flags & 15) >= copies)
                return 0;
            reserved += (flags & 15) * table;
        }
    }
    if (c->heap >= size || size > ~at)
        return 0;
    if (c->exfat) {
        if (c->clusters > (size - c->heap) >> c->shift)
            return 0;
    } else
        c->clusters = (size - c->heap) >> c->shift;
    if ((c->clusters + 1) >> 7 >= table)        /* 128 clusters in a sector of the table */
        return 0;
    c->fat = at + reserved;
    c->heap += at;
    return inside(c, c->root);
}

/* With or without a partition table; only the first partition, as the ROM does it. */
static int find_volume(struct card *c)
{
    if (!to_buffer(c, 0))
        return 0;
    if (volume(c, 0))
        return 1;
    uint32_t at = word(454);
    return half(510) == 0xaa55 && byte(450) && at && to_buffer(c, at) && volume(c, at);
}

/* The cluster behind this one, or a number that is not `inside`: the end, or not readable. */
static uint32_t next(struct card *c, uint32_t cluster)
{
    if (!to_buffer(c, c->fat + (cluster >> 7)))
        return 0;
    uint32_t to = word((cluster & 127) * 4);
    return c->exfat ? to : to & 0x0fffffff;
}

/* The same name, large or small letters? step: bytes from letter to letter. */
static int named(uint32_t at, const uint32_t *name, uint32_t length, uint32_t step)
{
    for (uint32_t i = 0; i < length; i++, at += step) {
        uint32_t letter = step == 1 ? byte(at) : half(at);
        if (letter >= 'a' && letter <= 'z')
            letter -= 'a' - 'A';
        if (letter != name[i])
            return 0;
    }
    return 1;
}

/* The two files in the root folder. */
static int find_files(struct card *c, struct file files[FILES])
{
    static const uint32_t old_names[FILES][11] = {
        { 'F', 'F', 'A', 'U', 'T', 'O', ' ', ' ', 'B', 'I', 'N' },
        { 'F', 'F', 'B', 'O', 'O', 'T', ' ', ' ', 'B', 'I', 'N' } };
    static const uint32_t names[FILES][10] = {
        { 'F', 'F', 'A', 'U', 'T', 'O', '.', 'B', 'I', 'N' },
        { 'F', 'F', 'B', 'O', 'O', 'T', '.', 'B', 'I', 'N' } };
    struct file f = { 0, 0, 0 };
    uint32_t cluster = c->root, sectors = 0, want = 0;      /* want: the kind of entry that must come next on exFAT, or 0 */
    files[AUTO] = files[BOOT] = f;
    for (; inside(c, cluster); cluster = next(c, cluster))
        for (uint32_t i = 0; i < 1u << c->shift; i++) {
            if (sectors++ >= ROOT_LIMIT || !to_buffer(c, c->heap + ((cluster - 2) << c->shift) + i))
                return 0;
            for (uint32_t at = 0; at < 512; at += 32) {
                uint32_t kind = byte(at), found = 0;
                if (kind == 0)
                    return 0;                   /* the end of the folder, and not both seen */
                if (!c->exfat) {
                    f.first = (half(at + 20) << 16 | half(at + 26)) & 0x0fffffff;
                    f.size = word(at + 28);
                    found = !(byte(at + 11) & 0x18);        /* not a folder, a card's name or a part of a long name */
                } else if (kind == 0x85)        /* a file has three entries here: this, 0xc0 with place and length, 0xc1 with the name */
                    want = half(at + 4) & 0x10 ? 0 : 0xc0;
                else if (kind != want)
                    want = 0;
                else if (kind == 0xc0) {
                    f.first = word(at + 20);
                    f.size = word(at + 24);
                    f.in_one_piece = byte(at + 1) & 2;
                    want = byte(at + 1) & 1 && byte(at + 3) == 10 && word(at + 28) == 0 && word(at + 12) == 0 && word(at + 8) == f.size ? 0xc1 : 0;
                } else {
                    want = 0;
                    found = 1;
                }
                for (uint32_t k = 0; found && k < FILES; k++)
                    if (!files[k].first && (c->exfat ? named(at + 2, names[k], 10, 2) : named(at, old_names[k], 11, 1)))
                        files[k] = f;
                if (files[AUTO].first && files[BOOT].first)
                    return 1;
            }
        }
    return 0;
}

static int load(struct card *c, const struct file *f, uint32_t to)
{
    uint32_t left = f->size / 4, cluster = f->first;
    while (left) {
        if (!inside(c, cluster))
            return 0;
        for (uint32_t i = 0; left && i < 1u << c->shift; i++) {
            uint32_t words = left < WORDS ? left : WORDS;
            if (!read(c, c->heap + ((cluster - 2) << c->shift) + i, to, words))
                return 0;
            to += 4 * words;
            left -= words;
        }
        if (left)
            cluster = f->in_one_piece ? cluster + 1 : next(c, cluster);
    }
    return 1;
}

/* ffboot.bin to this place, whole and right? *touched: so many bytes there may have been written. */
static int fetch(struct card *c, uint32_t to, uint32_t *touched)
{
    struct file files[FILES];
    uint32_t yes[4];                            /* FFAUTO.BIN: "FMAS", 1, length, CRC-32 of ffboot.bin */
    if (!card_on(c) || !find_volume(c) || !find_files(c, files) || files[AUTO].size != sizeof yes || !load(c, &files[AUTO], (uint32_t)yes))
        return 0;
    if (yes[0] != 0x53414d46 || yes[1] != 1 || yes[2] < SHORTEST || yes[2] > LONGEST || yes[2] % 4 || files[BOOT].size != yes[2])
        return 0;
    *touched = yes[2];
    return load(c, &files[BOOT], to) && crc(to, yes[2]) == yes[3];
}

/* If the answer is yes, card and controller stay on, as the ROM leaves them. Else they are as they were found. */
__attribute__((noinline)) static int try_card(uint32_t to, uint32_t *touched)
{
    struct card c;
    reg(TOOK) = 0;
    if (reg(SWITCH) & SWITCH_EMPTY)
        return 0;
    __asm__ volatile("mcr p15, 0, %0, c9, c12, 0" :: "r"(7));               /* the cycle counter from 0, as the ROM does it */
    __asm__ volatile("mcr p15, 0, %0, c9, c12, 1; isb sy" :: "r"(0x80000000));
    uint32_t mux = reg(MUX), gate = reg(GATE), pins = reg(PINS);
    int good = 0;
    uint32_t from = c.began = ticks();
    c.held = NOTHING;
    if (ticks() != from) {                      /* without a clock no wait would end */
        to_inner_memory();
        reg(ZERO) = 0;
        good = fetch(&c, to, touched);
        if (!good) {
            reg(CLOCK) = 0;
            reg(POWER) = 0;
            reg(RESET) = 1;
            c.began = ticks();
            wait(&c, RESET, 1, 0, 50 * MS);
            reg(PINS) = PINS_CARD << 16 | (pins & PINS_CARD);
            reg(GATE) = gate;
            reg(MUX) = mux;
        }
        reg(TOOK) = ticks() - from;
    }
    __asm__ volatile("mcr p15, 0, %0, c9, c12, 2" :: "r"(0x80000000));
    __asm__ volatile("mcr p15, 0, %0, c9, c12, 0" :: "r"(6));
    return good;
}

/* From `entry`, on core 0. Afterwards our file is at address 0, or the camera's loader is there, as before. */
int start_from_card(void)
{
    uint32_t touched = 0;
    if ((reg(KEYS) & KEYS_UP) != KEYS_UP)
        return 0;
    if (try_card(0, &touched))
        return 1;
    if (touched) {
        move(0, LOADER, LOADER_LEN / 4, 4);
        move(LOADER_LEN, ZERO, (touched - LOADER_LEN) / 4, 0);
    }
    return 0;
}

/* For `check`: would this card be started? The file is read to `to`, nothing is started. */
int card_file(uint32_t to)
{
    uint32_t touched;
    return try_card(to, &touched);
}
