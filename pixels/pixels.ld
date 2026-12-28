/* The bad pixels of PIXEL MAPPING in film too (pixels/bad-pixels-in-video.md). Only in the long file (docs/room.md): its last 4 KB, and the part of the
   working memory that UltraTrack leaves over; follow/follow.ld gives way with PIXELS. The start clears the memory (all/patch.c). */
CODE = 0x3f000; CODE_END = 0x3fff8;
STATE = 0x1d2000; STATE_END = 0x1dfc00;

/* the original code the hooks stand in front of */
crop_list = 0x15a54c8;          /* (half, list): cuts it to the picture where the mode wants that, into a copy */
repair_frame = 0x1681d30;       /* (picture, its place in memory, runs): the unit over the frame in memory, once for each list */
FACTORY = 0x1025344;            /* points to the copy of the factory adjustments in memory */
SECTIONS
{
    .text CODE : { *(.text*) *(.rodata*) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= STATE_END, "state too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(on_list)
