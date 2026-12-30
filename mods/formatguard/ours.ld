/* Places in our long file (docs/room.md): code and memory both in the file, in front of menu/page.S (0x22100), as far from the loader's stacks (to 0x210a0) as it goes, so that
   the follower keeps the room behind it. What is not filled is 0 when the camera starts. */
CODE = 0x21cc0;     CODE_END = 0x22100;
STATE = 0x220d0;    STATE_END = 0x22100;
SECTIONS
{
    .text CODE : { *(.text.hooks) *(.text*) *(.rodata*) *(.template) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= STATE, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= STATE_END, "state too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(entry_order)
