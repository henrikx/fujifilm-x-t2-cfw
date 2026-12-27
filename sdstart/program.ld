/* Behind card/starter.S. all/early.S and all/patch.c first, as in all/early.ld, then program.c. */
CODE = 0x24200;     CODE_END = 0x24460;
TABLE = 0x24460;    TABLE_END = 0x24600;
PROGRAM = 0x24600;  PROGRAM_END = 0x28000;
WORK = 0x170000;    WORK_END = 0x1e0000;
STATE = 0x17ff00;
EMPTY_CACHES = 0xcf20d0;
EMPTY_INSTRUCTIONS = 0x58f9c;
SECTIONS
{
    .text CODE : { *(.text.first) *patch.o(.text*) . = PROGRAM - CODE; *(.text*) *(.rodata*) . = ALIGN(4); }
    .state STATE (NOLOAD) : { *patch.o(.bss*) }
    .data_ WORK (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(refused < PROGRAM_END && ADDR(.text) + SIZEOF(.text) <= PROGRAM_END, "too long")
    ASSERT(ADDR(.data_) + SIZEOF(.data_) <= STATE, "too much memory")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(early)
