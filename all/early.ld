/* In front of card/starter.S (0x24000): this, the table, menu, af_mode (all/build.sh) and the square (ultratrack/square/square.ld); behind it only the follower (ultratrack/follow/follow.ld).
   The loader's stacks end at 0x210a0 and grow away from here; 4 KB behind them stay empty. With LONG_FILE=1 (docs/room.md): mods/formatguard/ 0x21cc0 (3 KB empty then), menu/page.ld 0x22100, menu 0x22a00, this,
   the table up to 0x23900, af_mode, the square at 0x23b40. */
CODE = 0x22e00;     CODE_END = 0x23100;
TABLE = 0x23100;    TABLE_END = DEFINED(LONG_FILE) ? 0x23900 : 0x23800;
WORK = 0x170000;    WORK_END = 0x1e0000;        /* all that is free, docs/room.md; who has what: ultratrack/follow/follow.ld */
STATE = 0x17ff00;
EMPTY_CACHES = 0xcf20d0;
EMPTY_INSTRUCTIONS = 0x58f9c;
SECTIONS
{
    .text CODE : { *(.text.first) *(.text*) *(.rodata*) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= 0x180000, "state too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(early)
