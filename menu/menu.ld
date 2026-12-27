/* The end of the page that arm/ also uses, behind its code (arm/movement.ld). Nothing needs to be writable: the choice is in the settings. */
CODE = 0x13d4c80;   CODE_END = 0x13d5000;

/* the original code the hooks return to */
choose_go_on = 0x154b704;
leave_go_on = 0xbbc928;
available_go_on = 0x15579f0;
effect_go_on = 0x1551588;
current_go_on = 0x15568dc;
text_go_on = 0x275909c;

read_stored = 0xbbc870;                  /* settings in use from the copy that goes to flash, (address of the first) */
write_stored = 0xbbc700;                 /* and back */
focus_switch = 0xc1b8c8;                 /* its position; knows the focus lock setting and remote control too */

list_node = 0x11802c0;                  /* the list on screen, or the last one */
button_list = 0xee5a10;                 /* the AF MODE list of the function button */
q_menu = 0xf9c4e0;                      /* the Q menu, its 16 fields as one list */
stored = 0x119287c + 0x10;              /* settings in use, without their head */
sender = 0x1217d78;                     /* of the message being handled */
choice = 0x119287c + 0xd00;             /* settings in use, spare byte: 1 Fuji's tracking was chosen, anything else our own; 0 as long as nothing was */
on_entry = 0x119287c + 0x1724 + 0xd01;  /* settings as confirmed, spare byte, never goes to flash: the cursor is on 1 Wide/Tracking, 2 our own, 0 neither */

SECTIONS
{
    .text CODE : { *(.text.hooks) *(.text*) *(.rodata*) }
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(hook_choose)
