/* The addresses and numbers that the starter uses. Where each one was read is in docs/starter-sources.md. For stub.S too, so only #define. */

/* The processor's inner memory. 2 KB at 0xfff0d000 are ours until the camera's loader runs; the ROM's stack is above them. */
#define BUFFER          0xfff0d000              /* one sector */
#define FAST            0xfff0d200              /* the inner loops, copied here because code is fetched slowly from flash */
#define TABLE           0xfff0d300              /* for the CRC-32, two times 16 words */
#define ZERO            0xfff0d380              /* a word that is 0 */
#define TOOK            0xfff0d400              /* clock cycles that the reading of the card took; program.c reads it */
#define SAVED           0xfff0d7c0              /* 15 words, the processor as it came; our stack is below, down to TOOK */

#ifndef __ASSEMBLER__
#include <stdint.h>
#define reg(at) (*(volatile uint32_t *)(at))

#define LOADER          0xf0020000u             /* in flash */
#define LOADER_LEN      0x10000u

#define MS              476190u                 /* clock cycles in 1 ms */

#define KEYS            0xfff0a000u             /* Fn1 and the rear dial, 0 while pressed */
#define KEYS_UP         0x18u
#define GATE            0xfff0a008u             /* clock of the card's controller */
#define GATE_CARD       0x80000u
#define MUX             0xfff0a070u
#define MUX_CARD        0xaa8u
#define PINS            0xfff0c28cu             /* what pins 10-0 to 10-7 are for, two bits each; the upper half says which bits a write changes */
#define PINS_CARD       0x140u                  /* 10-3 and 10-4 belong to the controller */
#define SWITCH          0xfff0c294u             /* the levels of pins 10-0 to 10-15 */
#define SWITCH_EMPTY    0x10u                   /* 10-4: low when a card is in slot 1 */

/* The card's controller: from 0x200 on the registers of the SD Host Controller specification. */
#define CARD(n)         (0xfff92000u + (n))
#define RESET           CARD(0x000)
#define BLOCK           CARD(0x204)
#define ARGUMENT        CARD(0x208)
#define COMMAND         CARD(0x20c)
#define ANSWER          CARD(0x210)
#define DATA            CARD(0x220)
#define PRESENT         CARD(0x224)
#define POWER           CARD(0x228)
#define CLOCK           CARD(0x22c)
#define STATUS          CARD(0x230)
#define STATUS_ON       CARD(0x234)

#define PRESENT_BUSY    3u                      /* the command line, the data lines */
#define PRESENT_CARD    0x30000u                /* a card is there, and that is sure */
#define POWER_3V3       0xe00u
#define POWER_ON        0x100u
#define POWER_4_LINES   2u
#define CLOCK_ON        1u                      /* inside the controller */
#define CLOCK_STABLE    2u
#define CLOCK_TO_CARD   4u
#define CLOCK_SLOW      0xe100u                 /* to find out what card it is; the dividers are the ROM's */
#define CLOCK_FAST      0x500u
#define CLOCK_DIVIDER   0xff00u
#define CLOCK_PATIENCE  0xe0000u                /* the longest time the controller itself waits for data */
#define CLOCK_RESET_CMD 0x2000000u
#define STATUS_DONE     1u
#define STATUS_WHOLE    2u                      /* all data moved, or the card no longer busy */
#define STATUS_READY    0x20u                   /* a sector is there to be fetched */
#define STATUS_ERROR    0x8000u
#define STATUS_NO_REPLY 0x10000u

/* Number of the command, the kind of answer, the checks: as the ROM sends them. */
#define GO_IDLE         0x00000000u             /* CMD0 */
#define ALL_SEND_CID    0x02090000u             /* CMD2 */
#define SEND_ADDRESS    0x031a0000u             /* CMD3 */
#define SET_WIDTH       0x061a0000u             /* ACMD6 */
#define SELECT          0x071b0000u             /* CMD7 */
#define SEND_IF_COND    0x081a0000u             /* CMD8 */
#define SET_BLOCKLEN    0x101a0000u             /* CMD16 */
#define READ_SECTOR     0x113a0010u             /* CMD17, one block from the card, no DMA */
#define SEND_OP_COND    0x29020000u             /* ACMD41 */
#define APP_CMD         0x371a0000u             /* CMD55 */
#define ONE_SECTOR      0x10200u

#define IF_COND         0x1aau                  /* 2.7-3.6 V, and a pattern that comes back */
#define OCR_3V3         0x100000u
#define OCR_LARGE       0x40000000u             /* asked: we know large cards. Answered: this is one, addressed by sectors */
#define OCR_READY       0x80000000u
#define READ_FAILED     0xc0380000u             /* in the answer to CMD17: outside the card, wrong address, ECC, controller, error */
#endif
