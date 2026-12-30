/* In front of menu/menu.ld's long-file place (all/build.sh), in the 7,424 bytes proven free (docs/room.md): 4 KB to the loader's stacks stay empty, or mods/formatguard/ has the last 1,088 bytes of them. */
CODE = 0x22100;     CODE_END = 0x22a00;

list_go_on = 0xbf6018;
value_shown = 0x1552764;
list_number = 0xb520f0;
read_stored = 0xbbc870;
write_stored = 0xbbc700;
list_node = 0x11802c0;                  /* as in menu.ld */
screen = 0x22e75ec;                     /* the number of the one that is drawn, 0x24c0378 */
af_mf_setting = 0xecdd44;
stored = 0x119287c + 0x10;
value = 0x119287c + 0xd03;              /* settings in use, spare byte behind the choices of menu.S */

SECTIONS
{
    .text CODE : { *(.text*) }
    ASSERT(ADDR(.text) + SIZEOF(.text) <= CODE_END, "too long")
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
ENTRY(page_choose)
