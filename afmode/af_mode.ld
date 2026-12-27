/* In place of the firmware's own code that writes AF mode for the three ways to hold the camera, which this replaces. It is in the main
 * segment on purpose: the settings are read before the other segments can be relied on. */
CODE = 0xbce864;  CODE_END = 0xbceb08;
focus_switch = 0xc1b8c8;
setting_changed = 0xbeb928;
SECTIONS
{
    .text CODE : { *(.text*) *(.rodata*) }
    .none : { *(.data*) *(.bss*) *(COMMON) *(.got*) *(.plt*) *(.igot*) *(.iplt*) *(.rel*) }
    ASSERT(SIZEOF(.none) == 0, "only code is possible here")
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "code too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(get_0)
