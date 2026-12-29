/* Places in our long file (docs/room.md): code and memory both in the file, in front of mods/zebra/, near the end of the follower's region. The working memory is full; this part of the file is written and
   read as that is (the same rights and caches), and what is not filled is 0 when the camera starts. */
CODE = 0x35c00;     CODE_END = 0x3b600;
STATE = 0x38600;    STATE_END = 0x3b600;
BUILD_SUM = 0x3fffc;                            /* the last word of the long file, which makes its sum right (all/files.py): another one in each build. Only read */
SECTIONS
{
    .text CODE : { *(.text.first) *(.text.hooks) *(.text*) *(.rodata*) }
    .state STATE (NOLOAD) : { *(.bss*) *(COMMON) }
    .none : { *(.data*) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "initialised data is not possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= STATE, "code too long")
    ASSERT(ADDR(.state) + SIZEOF(.state) <= STATE_END, "state too long")
    ASSERT(log_receive == CODE, "mods/zebra/ calls it there")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(log_receive)
