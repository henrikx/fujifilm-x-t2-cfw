/* A second tracking entry in the AF MODE lists. The lists know it as value 9 of the AF mode (property 0x232); the rest of the firmware keeps
   getting Wide/Tracking (value 0), and a spare byte of the stored settings says which tracking was chosen: 1 is Fuji's, anything else our own. Offered in AF-C only. docs/menu.md has the whole path. */
    .syntax unified
    .arm
    .equ AF_MODE, 0x232
    .equ WIDE, 0
    .equ OWN, 9
    .equ AF_C, 0x18                     /* the focus switch: 0x17 is S, 0x19 is M */
    .equ REMOTE, 0xf001                 /* senders of a value that are not a list: remote control, the focus switch was turned (0xf002), */
    .equ DIAL_IN_ALL, 0                 /* the dial that goes through the modes within ALL. A list mostly has 0xf000 */
    .equ NOT_SHOWN, 3                   /* the firmware's own state for a row that is left out and skipped */
    .equ TEXT_ID, 0xc61                 /* "LARGE INDICATORS MODE(EVF/OVF)": for cameras with an optical finder, not used here */
    .equ Q_TITLE, 0x3b4                 /* "AF MODE" as the title line of the Q menu */

    .macro address reg, to
    movw    \reg, #:lower16:\to
    movt    \reg, #:upper16:\to
    .endm

    .section .text.hooks, "ax"

/* 0x154b700, a value chosen: (property, value). r2, r3 and ip are free, the original overwrites them.
   Moving the cursor or the dial of the Q menu already gets here, so only what it is on is noted, and only for AF-C and from a list. hook_leave makes it the choice. */
    .global hook_choose
hook_choose:
    movw    ip, #AF_MODE
    cmp     r0, ip
    bne     1f
    push    {r0, r1, r4, lr}
    mov     r4, #0
    cmp     r1, #WIDE
    cmpne   r1, #OWN
    bne     2f
    address r3, sender
    ldr     r3, [r3]
    cmp     r3, #DIAL_IN_ALL
    beq     2f
    movw    r2, #REMOTE
    sub     r3, r3, r2
    cmp     r3, #1
    bls     2f
    bl      focus_switch
    cmp     r0, #AF_C
    bne     2f
    ldr     r4, [sp, #4]
    cmp     r4, #WIDE
    moveq   r4, #1
    movne   r4, #2
2:  address r3, on_entry
    strb    r4, [r3]
    pop     {r0, r1, r4, lr}
    cmp     r1, #OWN
    moveq   r1, #WIDE
1:  push    {r4, r5, r6, r7, r8, r9, sl, fp, lr}
    b       choose_go_on

/* 0xbbc924, a menu is left: r0 is 0 to keep the settings in use (OK, half press, playback), 1 to take the confirmed ones back (BACK). */
    .global hook_leave
hook_leave:
    push    {r0, r4, r5, lr}
    address r5, on_entry
    ldrb    r4, [r5]
    mov     r3, #0
    strb    r3, [r5]
    cmp     r0, #0
    bne     1f
    rsb     r4, r4, #2                  /* 1 for Wide/Tracking, 0 for our own */
    cmp     r4, #1                      /* the cursor is not on a tracking entry; the byte could be anything at power-on */
    bhi     1f
    bl      focus_switch
    cmp     r0, #AF_C
    bne     1f
    address r5, choice
    ldrb    r3, [r5]
    cmp     r3, r4
    beq     1f
    address r0, stored                  /* as every change of a setting is made (0xbeb938): read what is kept, change it, keep it */
    bl      read_stored
    strb    r4, [r5]
    address r0, stored
    bl      write_stored
1:  pop     {r0, r4, r5, lr}
    push    {r3, r4, fp, lr}
    b       leave_go_on

/* 0x15579ec, is it available now: (property, value). In AF-C as available as Wide/Tracking, otherwise 3: a row that is not shown. */
    .global hook_available
hook_available:
    movw    ip, #AF_MODE
    cmp     r0, ip
    cmpeq   r1, #OWN
    bne     1f
    push    {r4, lr}
    bl      focus_switch
    cmp     r0, #AF_C
    pop     {r4, lr}
    movne   r0, #NOT_SHOWN
    bxne    lr
    movw    r0, #AF_MODE
    mov     r1, #WIDE
1:  push    {r4, r5, r6, r7, r8, r9, sl, fp, lr}
    b       available_go_on

/* 0x1551584, what a chosen value does to the menu: (question, property, value). */
    .global hook_effect
hook_effect:
    movw    ip, #AF_MODE
    cmp     r1, ip
    cmpeq   r2, #OWN
    moveq   r2, #WIDE
    push    {r4, r5, fp, lr}
    b       effect_go_on

/* 0x15568d8, the value a list starts on: r3 is the property. Also asked again while the list is open. */
    .global hook_current
hook_current:
    push    {r3, lr}
    bl      1f
    pop     {r3, lr}
    movw    ip, #AF_MODE
    cmp     r3, ip
    cmpeq   r0, #WIDE
    bxne    lr
    push    {r4, lr}
    bl      focus_switch
    cmp     r0, #AF_C
    mov     r0, #WIDE
    popne   {r4, pc}
    address r1, on_entry
    ldrb    r1, [r1]
    rsb     r1, r1, #2                  /* as the choice is kept: 1 Wide/Tracking, 0 our own */
    cmp     r1, #1
    movwhi  r1, #:lower16:choice
    movthi  r1, #:upper16:choice
    ldrbhi  r1, [r1]
    cmp     r1, #1
    movne   r0, #OWN                    /* so also a camera that has only had the original firmware, whose byte is 0 */
    pop     {r4, pc}
1:  push    {r4, r5, r6, fp, lr}
    b       current_go_on

/* 0x2759098, the text of a message: (number, line). One place for every language; the width is what the language has for that message.
   The function button's list has the picture in a column of its own. The Q menu has only pictures, so there the title line says it. */
    .global hook_text
hook_text:
#if MEASURE                             /* all/build.sh measure: measure/measure.c has other texts for some rows */
    push    {r0, r1, r2, lr}
    ldr     ip, =measured_text      /* Thumb code */
    blx     ip
    mov     ip, r0
    pop     {r0, r1, r2, lr}
    cmp     ip, #0
    movne   r0, ip
    bxne    lr
#endif
    address r3, list_node
    ldr     r3, [r3]
    movw    ip, #TEXT_ID
    cmp     r0, ip
    beq     2f
    movw    ip, #Q_TITLE
    cmp     r0, ip
    bne     1f
    address ip, q_menu
    cmp     r3, ip
    bne     1f
    push    {r0, r1, r4, lr}
    mov     r0, #1
    mov     r1, #1
    mov     r2, #0
    movw    r3, #AF_MODE
    bl      hook_current
    cmp     r0, #OWN
    pop     {r0, r1, r4, lr}
    movweq  r0, #:lower16:text
    movteq  r0, #:upper16:text
    bxeq    lr
1:  push    {r3, r4, fp, lr}
    b       text_go_on
2:  address ip, button_list
    cmp     r3, ip
    address r0, text
    addeq   r0, r0, #2
    bx      lr

    .section .rodata, "a"
    .balign 4
/* all four lists: (value, submenu). The originals (0xec94e0, 0xeb38b8, 0xea8754) have 2, 3, 0 and 7: single point, zone, wide/tracking, all.
   What is shown for each value is changed in place (patches.py). */
    .global values
values:
    .word   2, 0, 3, 0, WIDE, 0, OWN, 0, 7, 0, 0x7ffffffe, 0
#if !LOCKED                            /* else all/early.S has it */
/* UTF-16; 0xf2dc is the picture of the Wide/Tracking frame in the font. */
    .global text
text:
    .short  0xf2dc, 'U', 'L', 'T', 'R', 'A', 'T', 'R', 'A', 'C', 'K', 0
#endif
