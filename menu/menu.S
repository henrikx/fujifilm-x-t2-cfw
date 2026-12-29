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

    .equ AF_S, 0x17
    .equ SINGLE_POINT, 2
#ifndef SINGLE                          /* 1: ULTRATRACK is in the list of AF-S too (ultratrack/docs/ultratrack-af-s.md). There it is kept as single point, and byte +0xd02 says that it was chosen: 1, anything
                                           else is plain single point, so nothing changes for a camera on which nothing was chosen */
#define SINGLE 0
#endif
    .equ PAGE_PROPERTY, 0x303           /* page.S: the page ULTRATRACK, with SINGLE too */
    .equ PRE_AF, 0xc4

    .section .text.hooks, "ax"

/* 0x154b700, a value chosen: (property, value). r2, r3 and ip are free, the original overwrites them.
   Moving the cursor or the dial of the Q menu already gets here, so only what it is on is noted, and only for AF-C and from a list. hook_leave makes it the choice. */
    .global hook_choose
hook_choose:
#if SINGLE
    movw    ip, #PAGE_PROPERTY
    cmp     r0, ip
    beq     page_choose
#endif
    movw    ip, #AF_MODE
    cmp     r0, ip
    bne     1f
#if SINGLE
    push    {r0, r1, r4, lr}
    bl      plain
    ldr     r1, [sp, #4]
    mov     r4, #0
    cmp     r2, #1                      /* manual focus */
    bhi     2f
    cmp     r1, r3
    moveq   r4, #1
    cmp     r1, #OWN
    moveq   r4, #2
    address r0, sender
    ldr     r0, [r0]
    cmp     r0, #DIAL_IN_ALL
    moveq   r4, #0
    movw    r2, #REMOTE
    sub     r0, r0, r2
    cmp     r0, #1
    movls   r4, #0
2:  cmp     r1, #OWN
    streq   r3, [sp, #4]
    address r3, on_entry
    strb    r4, [r3]
    pop     {r0, r1, r4, lr}
#else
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
#endif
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
#if SINGLE
    bl      plain
    cmp     r2, #1
    bhi     1f
    address r5, choice
    eorne   r4, r4, #1                  /* in AF-S 1 is our own */
    addne   r5, r5, #2
#else
    bl      focus_switch
    cmp     r0, #AF_C
    bne     1f
    address r5, choice
#endif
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
#if SINGLE
    push    {r4, lr}
    bl      plain
    pop     {r4, lr}
    cmp     r2, #1
    movhi   r0, #NOT_SHOWN
    bxhi    lr
    movw    r0, #AF_MODE
    mov     r1, r3
#else
    push    {r4, lr}
    bl      focus_switch
    cmp     r0, #AF_C
    pop     {r4, lr}
    movne   r0, #NOT_SHOWN
    bxne    lr
    movw    r0, #AF_MODE
    mov     r1, #WIDE
#endif
1:  push    {r4, r5, r6, r7, r8, r9, sl, fp, lr}
    b       available_go_on

/* 0x1551584, what a chosen value does to the menu: (question, property, value). */
    .global hook_effect
hook_effect:
#if SINGLE                              /* page.S: as of any setting with a list of values. Its own number has no table of values in the firmware */
    movw    ip, #PAGE_PROPERTY
    cmp     r1, ip
    moveq   r1, #PRE_AF
    moveq   r2, #0
#endif
    movw    ip, #AF_MODE
    cmp     r1, ip
    cmpeq   r2, #OWN
#if SINGLE
    bne     1f
    push    {r0, r1, r3, lr}
    bl      plain
    mov     r2, r3
    pop     {r0, r1, r3, lr}
1:
#else
    moveq   r2, #WIDE
#endif
    push    {r4, r5, fp, lr}
    b       effect_go_on

/* 0x15568d8, the value a list starts on: r3 is the property. Also asked again while the list is open. */
    .global hook_current
hook_current:
#if SINGLE
    movw    ip, #PAGE_PROPERTY
    cmp     r3, ip
    beq     page_current
#endif
    push    {r3, lr}
    bl      1f
    pop     {r3, lr}
    movw    ip, #AF_MODE
    cmp     r3, ip
#if SINGLE
    bxne    lr
    push    {r4, lr}
    mov     r4, r0
    bl      plain
    mov     r0, r4
    cmp     r2, #1
    popgt   {r4, pc}
    cmp     r4, r3
    popne   {r4, pc}
    address r3, on_entry
    ldrb    r1, [r3]
    rsb     r1, r1, #2                  /* 1 the plain mode, 0 our own */
    cmp     r1, #1
    bls     2f
    address r3, choice
    cmp     r2, #1
    ldrbne  r1, [r3, #2]
    eorne   r1, r1, #1
    ldrbeq  r1, [r3]
    bne     3f
2:  cmp     r1, #1
    movne   r0, #OWN
    pop     {r4, pc}
3:  cmp     r1, #0                      /* AF-S: the byte was 1 */
    moveq   r0, #OWN
    pop     {r4, pc}
#else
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
#endif
1:  push    {r4, r5, r6, fp, lr}
    b       current_go_on

#if SINGLE
/* r2: the focus switch, 0 S, 1 C, more M; r3: the mode as which ours is kept there. r0, r1 and ip may change, r4 not. */
plain:
    push    {r4, lr}
    bl      focus_switch
    subs    r2, r0, #AF_S
    mov     r3, #WIDE
    moveq   r3, #SINGLE_POINT
    pop     {r4, pc}
#endif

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
#if SINGLE
    beq     own_text
#else
    movweq  r0, #:lower16:text
    movteq  r0, #:upper16:text
    bxeq    lr
#endif
1:
#if SINGLE                              /* r3 is the list on screen */
    push    {r0, lr}
    bl      page_text
    cmp     r0, #0
    popeq   {r0, lr}
    addne   sp, sp, #4
    popne   {pc}
#endif
    push    {r3, r4, fp, lr}
    b       text_go_on
2:
#if SINGLE
own_text:                               /* r3: the list on screen */
    push    {r3, lr}
    bl      plain
    cmp     r2, #0
    address r0, text
    addeq   r0, pc, #text_s - . - 8
    pop     {r3, lr}
#endif
    address ip, button_list
    cmp     r3, ip
#if !SINGLE
    address r0, text
#endif
    addeq   r0, r0, #2
    bx      lr
#if SINGLE
text_s:                                 /* the name in AF-S */
    .short  0xf2dc, 'U', 'L', 'T', 'R', 'A', 'T', 'R', 'A', 'C', 'K', ' ', '(', 'A', 'F', '-', 'S', ')', 0
    .balign 4
#endif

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
