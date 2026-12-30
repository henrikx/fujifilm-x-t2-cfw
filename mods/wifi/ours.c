/* The layer for our own build (docs/mods.md): the firmware drops the request when a picture is asked for over Wi-Fi while another one is still held, and stays busy (docs/wifi-freeze.md). facts.h and the hooks are made from xt2-441.json.
   on_work: the task of the menus and screens (0x1d), at each of its messages; the only one that writes `wifi`. on_piece: the task of PTP (0x65); only reads. Nothing waits, and nothing is written outside of
   the firmware's own two words for "cancelled", as it does itself. Without Wi-Fi no such message comes, and on_work is a comparison. */
#include "wifi.h"
#include "facts.h"

#define AT(type, at) (*(volatile type *)(at))
#define HOOK __attribute__((used))                      /* called from hooks.S and a table: kept when the files are made into one (-flto) */
#define CALL(at, back, ...) ((back (*)(__VA_ARGS__))(at))

struct message { uint16_t kind; uint8_t from, to; uint32_t size, data; };
/* What the two functions below get on the stack, behind the first four: as one piece it stays where it lies when the firmware's function is called */
struct piece_rest { uint32_t more, size, kind; };
struct window_rest { uint32_t from, part, kind, small, small_size, wide, high; };
typedef void answer(uint32_t data, uint32_t size, uint32_t error);

static struct FM_Wifi wifi;

static enum FM_Wifi_Place place(void)
{
    const uint32_t outer = AT(uint16_t, OUTER), parent = AT(uint16_t, PARENT), viewer = AT(uint16_t, VIEWER);
    if (outer == OUTER_IDLE && parent == PARENT_IDLE)
        return viewer == VIEWER_READY ? FM_Wifi_READY : FM_Wifi_CLOSED;
    if (outer != OUTER_BUSY || parent != PARENT_VIEWER)
        return FM_Wifi_ELSEWHERE;
    return viewer >= VIEWER_HOLDS ? FM_Wifi_HELD : viewer > VIEWER_OPENS ? FM_Wifi_LOADING : viewer == VIEWER_OPENS ? FM_Wifi_OPENING : FM_Wifi_ELSEWHERE;         /* 10 and VIEWER_WINDOWS, 11, are the last ones */
}

/* Fujifilm's own way to give up a picture: what PTP says at the next GetDevicePropValue (0x2b71e8c). Once PTP has said anything, a second time does nothing: 0x2b64d44 */
static void let_go(void) { CALL(FINISHED, void, int32_t)(GIVEN_UP); }

/* As 0x2a9bf18 does: the picture's name still lies there */
static void ask_again(void)
{
    static const struct message m = { ASKED, PTP_TASK, SCREENS_TASK, WANTED_SIZE, WANTED };
    CALL(POST, int32_t, uint32_t, const struct message *)(SCREENS_TASK, &m);
}

HOOK int on_work(void)
{
    static uint8_t inside;
    if (inside)                                         /* our own call below: to the original */
        return 0;
    const uint32_t kind = AT(uint16_t, MESSAGE);
    if (kind == ASKED) {
        AT(uint32_t, LOADED_SIZE) = 0;                  /* the number is the new picture's already, but what lies there is the old one's, also if the load fails */
        switch (FM_Wifi_asked(&wifi, place())) {
        case FM_Wifi_PASS:
            return 0;
        case FM_Wifi_LET_GO:
            let_go();
            return 1;
        case FM_Wifi_CANCEL:
            if (AT(uint8_t, CANCEL)) {                  /* it is already, by the camera */
                FM_Wifi_command(&wifi);
                return 1;
            }
            AT(uint8_t, CANCEL) = CANCEL_LOAD;
            AT(uint8_t, CANCEL_ANSWERS) = 1;
            return 1;
        default:
            return 1;
        }
    } else if (kind >> 8 == COMMANDS)
        FM_Wifi_command(&wifi);
    if (!wifi.waiting && !wifi.refusing)
        return 0;
    inside = 1;
    CALL(WORK, void, void)();
    inside = 0;
    switch (FM_Wifi_worked(&wifi, place())) {
    case FM_Wifi_ASK:
        ask_again();
        break;
    case FM_Wifi_CANCELLED:
        AT(uint8_t, CANCEL) = 0;
        AT(uint8_t, CANCEL_ANSWERS) = 0;
        break;
    default:
        break;
    }
    return 1;
}

/* In place of LOAD in PTP's table, whose two callers (0x2b708e8, 0x2b73f94) always give a function, a place in the picture, and 0 to 3 as kind: (function for the answer, card, picture, from, -, size, kind). For the first piece the picture is loaded, for others it lies in memory, and the firmware doesn't look which one.
   The small picture (from SMALL, kind 0) is taken from memory too, when PTP remembers from the picture's information that it has one. If another picture was loaded since, READ does what PTP does when it remembers nothing: it loads the picture and then comes here again */
HOOK void on_piece(answer *to, uint32_t card, uint32_t picture, uint32_t from, struct piece_rest rest)
{
    uint32_t loaded = (picture ^ AT(uint32_t, LOADED_PICTURE)) | (card ^ AT(uint32_t, LOADED_CARD)) ? 0 : AT(uint32_t, LOADED_SIZE), next = 0;
    if (from == SMALL) {
        if (!loaded) {
            CALL(READ, void, uint32_t, uint32_t)(card, picture);
            return;
        }
    } else if (rest.kind < LATER_PIECE)
        AT(uint32_t, LOADED_SIZE) = 0;                  /* on_work does it too, for ObjectInfo; here so that on_window sees at once that its window is no longer wanted */
    else {
        /* A file above 16 MB, or of type 8, is loaded in windows: at a piece behind the loaded one LOAD says that it is no longer needed, and when the next one lies there the firmware answers, by the function that LOAD
           kept. After ObjectInfo they go by without anybody asking, each over the one before the last: what is loaded can't be used then.
           Not held: LOAD's word does nothing. Either the file was given up, or PTP has said itself that it is done with this window, as it does behind a request up to the end of the file and behind ObjectInfo: then the
           next one is on its way, and answers */
        const int held = AT(uint8_t, GIVEN) != GIVEN_NOTHING;
        if (AT(uint16_t, VIEWER) == VIEWER_WINDOWS) {
            const int information = !AT(uint32_t, ASKED_KIND);
            if (rest.kind != NEXT_PIECE) {
                if (information)
                    loaded = 0;
            } else if (held || information || AT(uint32_t, ASKED_FROM) + AT(uint32_t, ASKED_SIZE) >= AT(uint32_t, FILE_SIZE))
                next = WINDOW;
        }
        if (!FM_Wifi_piece_there(from - AT(uint32_t, LOADED_FROM), loaded, next)) {
            let_go();                                   /* PTP says "finished" after an error, which would mean the next window for a file in windows */
            to(0, 0, NOT_THERE);
            return;
        }
        if (held) {                                     /* LOAD writes them for the other kinds only */
            AT(uint32_t, ASKED_FROM) = from;
            AT(uint32_t, ASKED_SIZE) = rest.size;
        }
    }
    CALL(LOAD, void, answer *, uint32_t, uint32_t, uint32_t, struct piece_rest)(to, card, picture, from, rest);
}

/* In place of HERE in the table of what PTP does with a loaded part. The firmware gives it to the last request, whatever that was; for a window that begins behind the place asked for the bytes would be taken from 12 MB in
   front of the memory. Three cases. Another picture was asked for since (on_piece or on_work saw it: nothing counts as loaded), or only information was wanted: nobody reads this file any more, and since the card already
   reads the next window over the one before this, nothing of it counts as loaded either. Else it was read to the end of the window before, by a request for more than that: kept for the next piece, but it is no answer to
   anything. If a new request is on its way to on_work, that one finds a held file. (The result is used by nobody: 0x2b63060, 0x2b63084) */
HOOK void on_window(uint32_t name, uint32_t data, uint32_t size, uint32_t date, struct window_rest rest)
{
    if (rest.from > AT(uint32_t, ASKED_FROM)) {
        if (!AT(uint32_t, LOADED_SIZE) || !AT(uint32_t, ASKED_KIND)) {
            AT(uint32_t, LOADED_SIZE) = 0;
            let_go();
            return;
        }
        AT(uint32_t, ASKED_SIZE) = 0;                   /* what PTP said behind that request has been done */
        AT(uint32_t, ANSWER) = 0;                       /* that request was answered long ago; LOAD writes it again for the next one, and nobody else reads it */
    }
    CALL(HERE, void, uint32_t, uint32_t, uint32_t, uint32_t, struct window_rest)(name, data, size, date, rest);
}
