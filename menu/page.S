/* The page ULTRATRACK under AF/MF SETTING, with one row, AF-S ON RELEASE (docs/menu.md, "A page of our own"). Only with LONG_FILE=1. Lists and rows are the firmware's own format; the firmware moves the
   cursor, draws and closes them. The value is one byte of the stored settings, +0xd03: 0, as the original firmware leaves it, and anything unknown is MOVE POINT, 2 MOVE + FOCUS,
   4 FOCUS + RETURN. 1 was STAY until version 36 and 3 was meant for MOVE + FOCUS + SHUTTER: neither may get another meaning. ultratrack/follow/single.c reads it. */
    .syntax unified
    .arm
    .equ PROPERTY, 0x303                /* FLICKER_LESS_HDMI_ON, which no list of the X-T2 has and the menus' functions treat as an ordinary one. Its own value is never read or changed here */
    .equ HIGHEST, 4                     /* 2 leaves FOCUS + RETURN out; 0 MOVE + FOCUS too, with FOCUS_AT_RELEASE 0 in ultratrack/follow/single.c. The values are even */
    .equ PAGE_KIND, 0x344               /* how it is drawn: as USER SETTING, whose number is 0x44 */
    .equ USER_SETTING, 0x44
    .equ PAGE_SCREEN, 0xf4              /* the screen of such a page */
    .equ BACK_ASKED, 0x147482c
    .equ TAB_KIND, 0x30                 /* AF/MF SETTING's, and that of the lists in it */
    .equ ROW_IN_TAB, 0xe0               /* our rows' numbers in their lists; the firmware's are lower */
    .equ ROW_IN_PAGE, 0xe1
    .equ END, 0x7ffffffe
    .equ NAME, 0xb56                    /* "FOCUS RANGE SELECTOR", in no list of this camera: the name of the page, in its row and as its title */

    .macro address reg, to
    movw    \reg, #:lower16:\to
    movt    \reg, #:upper16:\to
    .endm

    .section .text, "ax"

/* From hook_choose of menu.S: the cursor is on the value r1. As every change of a setting is made (0xbeb938): read what is kept, change it, keep it. BACK takes the confirmed settings back, as with every other. */
    .global page_choose
page_choose:
    cmp     r1, #HIGHEST
    bxhi    lr
    tst     r1, #1
    bxne    lr
    push    {r1, r4, r5, lr}
    address r4, value
    ldrb    r3, [r4]
    cmp     r3, r1
    popeq   {r1, r4, r5, pc}
    address r0, stored
    bl      read_stored
    ldr     r1, [sp]
    strb    r1, [r4]
    address r0, stored
    bl      write_stored
    pop     {r1, r4, r5, pc}

/* From hook_current: where the cursor starts, and what the row shows. */
    .global page_current
page_current:
    address r0, value
    ldrb    r0, [r0]
    cmp     r0, #HIGHEST
    movhi   r0, #0
    tst     r0, #1
    movne   r0, #0
    bx      lr

/* 0xbf6014, the list of a number. The ui draws a page by its number, and only by those it knows: ours has USER SETTING's, and is meant as long as it is the one that is open. */
    .global hook_list
hook_list:
    cmp     r0, #USER_SETTING
    bne     1f
    address r1, list_node
    ldr     r1, [r1]
    address r2, page
    address r3, leaf
    cmp     r1, r2
    cmpne   r1, r3
    moveq   r0, r2
    bxeq    lr
1:  str     fp, [sp, #-4]!
    b       list_go_on

/* 0x1534050, where every change of what the camera shows (r5: 2 is out of the menu, r4: where to) asks which list it comes from. By USER SETTING's number, which the shooting menu never has, the menus would
   neither ask the recording side to be ready nor go on: PLAY from our page hung them until the battery was out. So out of the menu our page is one of AF/MF SETTING's own lists.
   BACK is another matter: with a list of property 6, which the firmware takes for a tab, it goes out of the menu too (0x1474828: 2, 0x25). From our page it goes back to the tab (0x17, 0x22), as from USER SETTING.
   One hook for both, as the table of changes is full. fp points to the return address of who asked for the change. */
    .global hook_from
hook_from:
    cmp     r5, #2
    bne     list_number
    address r0, list_node
    ldr     r0, [r0]
    address r1, page
    address r2, leaf
    cmp     r0, r2
    beq     1f
    cmp     r0, r1
    bne     list_number
    ldr     r0, [fp]
    address r1, BACK_ASKED
    cmp     r0, r1
    moveq   r5, #0x17
    moveq   r4, #0x22
    beq     list_number
1:  mov     r0, #TAB_KIND
    bx      lr

/* 0x13dd5ec, the ui: the value of the property r0, for the text beside its row. */
    .global hook_shown
hook_shown:
    movw    ip, #PROPERTY
    cmp     r0, ip
    beq     page_current
    b       value_shown

/* From hook_text: r0 the number of a message, r3 the list on screen, or the last one: left with a half press list_node still points to ours, so the screen that is up has to be the menu's page too. r0: our text, or 0. ip may change, r0 is kept in r1's place by who calls. */
    .global page_text
page_text:
    movw    ip, #NAME
    cmp     r0, ip
    addeq   r0, pc, #name - . - 8
    bxeq    lr
    push    {r4, r5}
    address r4, screen
    ldrh    r4, [r4]
    cmp     r4, #PAGE_SCREEN
    bne     3f
    address r4, page
    address r5, leaf
    cmp     r3, r4
    cmpne   r3, r5
    bne     3f
    add     r4, pc, #messages - . - 8
2:  ldrh    r5, [r4], #4
    cmp     r5, #0
    beq     3f
    cmp     r5, r0
    bne     2b
    ldrh    r5, [r4, #-2]               /* how far the text is behind the table */
    add     r4, pc, #messages - . - 8
    add     r0, r4, r5
    pop     {r4, r5}
    bx      lr
3:  mov     r0, #0
    pop     {r4, r5}
    bx      lr

/* Messages of the firmware's other lists, ours only while the page or its values are open. Theirs is the width: in the list 340 units, for 22 letters; beside the row 120, for ten and nine. */
    .macro  message number, text
    .short  \number, \text - messages
    .endm
    .equ ITEM, 0xc4f
    .equ L_RETURN, 0xb39
    .equ L_MOVE, 0xbdd
    .equ L_FOCUS, 0xc43
    .equ R_RETURN, 0xb37
    .equ R_MOVE, 0x762
    .equ R_FOCUS, 0x763
messages:
    message ITEM, item
    message L_MOVE, move
    .if HIGHEST >= 2
    message L_FOCUS, focus
    .endif
    message R_MOVE, move
    .if HIGHEST >= 2
    message R_FOCUS, focus_short
    .endif
    .if HIGHEST >= 4
    message L_RETURN, return
    message R_RETURN, return_short
    .endif
    .word   0
/* UTF-16 */
name:
    .short  'U', 'L', 'T', 'R', 'A', 'T', 'R', 'A', 'C', 'K', 0
item:
    .short  'A', 'F', '-', 'S', ' ', 'O', 'N', ' ', 'R', 'E', 'L', 'E', 'A', 'S', 'E', 0
move:
    .short  'M', 'O', 'V', 'E', ' ', 'P', 'O', 'I', 'N', 'T', 0
    .if HIGHEST >= 2
focus:
    .short  'M', 'O', 'V', 'E', ' ', '+', ' ', 'F', 'O', 'C', 'U', 'S', 0
focus_short:
    .short  'M', 'O', 'V', 'E', '+', 'F', 'O', 'C', 'U', 'S', 0
    .endif
    .if HIGHEST >= 4
return:
    .short  'F', 'O', 'C', 'U', 'S', ' ', '+', ' ', 'R', 'E', 'T', 'U', 'R', 'N', 0
return_short:
    .short  'F', 'O', 'C', 'U', 'S', '+', 'R', 'E', 'T', 0
    .endif

/* A list: (kind, property), rows on a page, 0, the list it is in, values, rows of 12 words. */
    .balign 4
page:
    .short  PAGE_KIND, 6                /* as USER SETTING: its rows open lists */
    .word   8, 0, af_mf_setting, page_values, page_rows
leaf:
    .short  PAGE_KIND, PROPERTY
    .word   8, 0, page, leaf_values, leaf_rows
page_values:
    .word   ROW_IN_PAGE, leaf, END, 0
leaf_values:
    .word   0, 0
    .if HIGHEST >= 2
    .word   2, 0
    .endif
    .if HIGHEST >= 4
    .word   4, 0
    .endif
    .word   END, 0
page_rows:                              /* the title, 0, the row's text */
    .word   NAME, 0, ITEM, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .fill   12, 4, 0xffffffff
leaf_rows:                              /* 0, beside the row, in the list */
    .word   0, R_MOVE, L_MOVE, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .if HIGHEST >= 2
    .word   0, R_FOCUS, L_FOCUS, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .endif
    .if HIGHEST >= 4
    .word   0, R_RETURN, L_RETURN, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .endif
    .fill   12, 4, 0xffffffff

/* AF/MF SETTING itself: its 16 rows and ours. menu/patches.py fills in the firmware's own, read from the official file, and compares. */
    .global tab_values, tab_rows
tab_values:
    .fill   32, 4, 0
    .word   ROW_IN_TAB, page, END, 0
tab_rows:
    .fill   192, 4, 0
    .word   0x60f, NAME, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .fill   12, 4, 0xffffffff
