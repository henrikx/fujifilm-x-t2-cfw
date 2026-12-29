/* Places as in the common build (all/, docs/port.md): behind the starter, and memory it clears. */
CODE = 0x24200; BUILD_SUM = DEFINED(LONG_FILE) ? 0x3fff8 : 0x30ff8;        /* the sum of our code, only in the build that measures, and behind it that of the file. LONG_FILE, PIXELS: link.sh */
CODE_END = DEFINED(PIXELS) ? 0x3f500 : BUILD_SUM;                          /* pixels/pixels.ld has the end of the long file */
STATE = 0x170000; STATE_END = 0x17ff00;         /* both trackings: which one, the last two pictures, tables for searching. Behind it all/early.ld */
OURS = 0x180000; OURS_END = 0x184000;           /* the improved Wide/Tracking's own */
ULTRA = 0x184000; ULTRA_END = DEFINED(PIXELS) ? 0x1d2000 : 0x1dfc00;      /* UltraTrack's own, 367 KB; the last 55 are pixels/pixels.ld's */
MEASURE = 0x1dfc00; MEASURE_END = 0x1e0000;     /* only in the build that measures (measure/) */
MARK_1 = STATE_END - 4; MARK_2 = OURS_END - 4; MARK_3 = ULTRA_END - 4; MARK_4 = MEASURE_END - 4;       /* the last word of each part, kept free */
TABLE = 0x23100; UNDONE = 0x17ff00;             /* all/early.ld */
square_side = DEFINED(LONG_FILE) ? 0x23b40 : 0x23d80;      /* the word in front of the square's hook, ultratrack/square/square.ld */
SQUARE_WORD = square_side;
one_box = MARK_1 - 4;       /* ultratrack/square/square.S reads it too */
ALL_CODE = DEFINED(LONG_FILE) ? 0x22a00 : 0x22e00; ALL_CODE_END = BUILD_SUM + 4;      /* from all/early.ld on (with LONG_FILE: menu/ in front of it), with the starter in it */

/* the original code the hooks return to */
search_go_on = 0x189d920;
search_over = 0x189e1e4;
choose_go_on = 0x18b14d8;
send_message = 0xcef910;

SECTIONS
{
    .text CODE : { KEEP(*hooks.o(.text*)) KEEP(*choose.o(.text*)) KEEP(*wait.o(.text*)) KEEP(*measure.o(.text*)) KEEP(*focus_log.o(.text*)) KEEP(*/ultra*.o(.text*)) *(.text*) *(.rodata*) }
    .ours OURS (NOLOAD) : { *follow.o(.bss* COMMON) *(.bss.later) }
    .ultra ULTRA (NOLOAD) : { */ultra*.o(.bss* COMMON) ULTRA_LAST = .; }
    .measure MEASURE (NOLOAD) : { *measure.o(.bss* COMMON) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= one_box, "state too long")
    ASSERT(ADDR(.ours) + SIZEOF(.ours) <= MARK_2 && ADDR(.ultra) + SIZEOF(.ultra) <= MARK_3 && ADDR(.measure) + SIZEOF(.measure) <= MARK_4, "own memory too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(hook_search)
