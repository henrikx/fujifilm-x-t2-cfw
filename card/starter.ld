/* Behind the loader's stacks (they end at 0x210a0) and in front of the next part (0x40000). */
CODE = 0x24000;
hook_word = 0xea000000 | (((language_loaded - 0xce515c - 8) >> 2) & 0xffffff);      /* b language_loaded, at 0xce515c */
SECTIONS
{
    .first 0xf0 : { *(.first) }
    .text CODE : { *(.text) }
    ASSERT(SIZEOF(.text) <= 0x400, "too long")
    /DISCARD/ : { *(.ARM.ex*) *(.comment) *(.note*) }
}
ENTRY(first)
