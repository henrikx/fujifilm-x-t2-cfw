/* Behind the code of card/starter.S (up to 0x24200), in front of the sum at the end of ffboot.bin */
CODE = 0x24200;   CODE_END = 0x30ffc;
CODE_LOADED = 0xcf7514;                     /* the second code segment (0x13d4000) is loaded; also a place of xt2-fx-secondary-menu */
PLACE = 0x1893c84;                          /* follower, end of the start handler; the place of hook_start of arm/ */
START_HANDLER = 0x1892960;
code_loaded_word = 0xea000000 | (((code_loaded - CODE_LOADED - 8) >> 2) & 0xffffff);
place_old = 0xeb000000 | (((START_HANDLER - PLACE - 8) >> 2) & 0xffffff);
place_new = 0xeb000000 | (((pressed - PLACE - 8) >> 2) & 0xffffff);
SECTIONS
{
    .text CODE : { *(.text) }
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(early)
