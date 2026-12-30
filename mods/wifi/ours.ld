/* Places in our long file (docs/room.md): code and memory both in the file, between the follower's code and mods/startwarn/. What is not filled is 0 when the camera starts. */
CODE = 0x33b00;     CODE_END = 0x33f00;
STATE = 0x33ef0;    STATE_END = 0x33f00;
SECTIONS
{
    .text CODE : { *(.text.hooks) *(.text*) *(.rodata*) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= STATE, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= STATE_END, "state too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(on_work)
