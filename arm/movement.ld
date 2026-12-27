/* Both places are zero filling at the end of a page that nothing in the image points to. */
CODE = 0x13d4100;   CODE_END = 0x13d5000;       /* page of the segment header, readable and executable */
STATE = 0x1aa9100;  STATE_END = 0x1aaa000;      /* last page of the initialised data, writable */

/* the original code the hooks return to */
search_go_on = 0x189d920;
send_start_done = 0x1892960;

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
ENTRY(hook_search)
