/* The starter as it goes to flash. It runs from any address, `check` has it in its own memory; the one here is for the names. */
SECTIONS
{
    .text 0xf0030000 : { *(.text.first) *(.text*) *(.rodata*) . = ALIGN(4); }
    .none : { *(.data*) *(.bss*) *(COMMON) *(.got*) }
    ASSERT(SIZEOF(.none) == 0, "no variables: there is no memory for them")
    ASSERT(SIZEOF(.text) <= 0x2000, "too long")
    ASSERT(entry == 0xf0030000, "the first word must be the first")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(entry)
