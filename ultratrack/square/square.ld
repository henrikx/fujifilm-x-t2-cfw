/* In the empty part of our ffboot.bin, right in front of card/starter.S (docs/room.md; all/early.ld has the parts in front of it). */
CODE = DEFINED(LONG_FILE) ? 0x23b40 : 0x23d80;   CODE_END = 0x24000;       /* LONG_FILE: all/build.sh */
SECTIONS
{
    .text CODE : { *(.text*) }
    ASSERT(square_side == CODE, "UltraTrack writes the size there")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(hook_square)
