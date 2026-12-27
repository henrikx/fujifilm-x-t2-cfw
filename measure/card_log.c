/* Only in the test build that measures: all pages of measure.c as text at the end of XT2LOG.TXT on the card in slot 1, when the AF MODE list is opened for the first time after
   a press (README.md here). The menu's task makes the text and asks for the file; opening, writing and closing are done by the original's own task for all files, one after the other
   with the pictures, and the answers to it come there, as those for the pictures do (0x951958, 0x9519ec). Nothing waits for the card but the menu, MOST ms at most. */
#include "follow.h"

#define PICTURES_FIRST  (*(const volatile uint32_t *)0x9ae7c0)      /* the pictures to be saved, a ring: the next one, and behind the last (0x951390) */
#define PICTURES_LAST   (*(const volatile uint32_t *)0x9ae7c4)
/* 1, a new file, as the pictures' files are made. Not by the function that open_file() is: that one takes the number and the folder of the next picture from the name of a new file (0xced3e0) */
#define NEW_FILE        (*(uint32_t (**)(void (*)(uint32_t, uint32_t), char *, uint32_t))(*(const volatile uint32_t *)0x11892a4 + 0x8c))
extern const uint32_t BUILD_SUM;                                    /* the word that makes the sum of our code 0, all/files.py: another one in each build */
enum { SIZE = 2048, MOST = 700, STEP = 10, NO_SUCH_FILE = 6 };
enum { NOTHING, READY, ASKED, WRITTEN, FAILED };

static struct {
    char text[SIZE] __attribute__((aligned(64)));
    char name[32];
    uint32_t bytes, file, new, count, press;    /* count: texts written since the start of the camera; the press of the last one */
    volatile uint32_t state;
} c;

static void closed(uint32_t error)
{
    c.count += !error;
    c.state = error ? FAILED : WRITTEN;
}

static void dropped(uint32_t error)
{
    (void)error;
    c.state = FAILED;
}

static void written(uint32_t error, uint32_t bytes)
{
    if (error || bytes != c.bytes)
        drop_file(dropped, c.file);
    else
        close_file(closed, c.file, 0, 0);
}

static void opened(uint32_t error, uint32_t file)
{
    c.file = file;
    if (error == NO_SUCH_FILE && !c.new) {
        c.new = 1;
        NEW_FILE(opened, c.name, 1);
    } else if (error || !file)
        c.state = FAILED;
    else
        write_file(written, file, c.bytes, c.text);
}

/* The list is opened. */
int to_card(void)
{
    static const char name[] = "A:\\XT2LOG.TXT";
    if (c.state == ASKED || !shared.pressed || (c.state == WRITTEN && c.press == shared.pressed))
        return 0;                           /* the text still belongs to the card; or there is nothing new */
    c.press = shared.pressed;
    const uint32_t head[] = { c.count + 1, clock_ms(), BUILD_SUM };
    char *const end = line_text(pages_text(line_text(c.text, "XT2 LOG # MS # BUILD #", head)), "", 0);
    c.bytes = end - c.text;
    for (uint32_t i = 0; i < sizeof name; i++)
        c.name[i] = name[i];
    flush_cache(c.text, SIZE);
    c.state = READY;
    const uint32_t from = clock_ms();
    for (uint32_t ms = 0; ms < MOST && clock_ms() - from < MOST && (c.state == READY || c.state == ASKED); ms += STEP) {     /* a sleep can take twice as long */
        if (c.state == READY && PICTURES_FIRST == PICTURES_LAST) {
            c.state = ASKED;
            c.new = 0;
            open_file(opened, c.name, 2);
        } else
            sleep_ms(STEP);
    }
    return c.state == WRITTEN;
}

uint32_t card_file(void)
{
    return c.state == NOTHING ? 0 : c.state == WRITTEN ? c.count : NO_FILE;
}
