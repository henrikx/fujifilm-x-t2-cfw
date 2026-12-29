/* Places in our long file (docs/room.md): in front of pixels/, at the end of the follower's region and of UltraTrack's memory, both free. all/files.py checks that they still are. */
CODE = 0x3f100;     CODE_END = 0x3f500;
STATE = 0x1d1f00;   STATE_END = 0x1d1f40;       /* the start clears it (all/patch.c) */
SECTIONS
{
    .text CODE : { *(.text.hooks) *(.text*) *(.rodata*) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= STATE_END, "state too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(entry_text)
