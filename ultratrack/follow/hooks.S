/* The places where the original calls the added code. */
    .syntax unified
    .arm
    .fpu neon
    .section .text.hooks, "ax"

/* Registers a C function may change, where the code around it expects none to. Which vector registers are in use there is not known. */
.macro  save
    push    {r0, r1, r2, r3, ip, lr}
#if NEON
    vpush   {d0-d7}
    vpush   {d16-d31}
    vmrs    r3, fpscr
    push    {r3, r4}
#endif
.endm
.macro  restore
#if NEON
    pop     {r3, r4}
    vmsr    fpscr, r3
    vpop    {d16-d31}
    vpop    {d0-d7}
#endif
    pop     {r0, r1, r2, r3, ip, lr}
.endm
.macro  function name
    .global \name
    .type \name, %function
\name:
.endm

/* 0x189d91c: "b hook_search" instead of "ldrb r8, [r5]", in the middle of the search function: every register may be in use, the flags are not.
   r4: follower, r5: parameters, r6: areas. The stack is 8 byte aligned at all three places in that function. */
function hook_search
    save
    mov     r0, r4
    mov     r1, r6
    mov     r2, r5
    bl      before_search
    mov     r8, r0                      /* loaded anew on both ways: here, and behind 0x189e1e0 */
    restore
    cmp     r8, #0
    bne     hook_searched
    ldrb    r8, [r5]
    b       search_go_on

/* 0x189e1e0: "b hook_searched" instead of "ldr r9, [fp, #8]". Only r4, r5, r6 and fp are used behind it. */
function hook_searched
    save
    mov     r0, r4
    mov     r1, r6
    mov     r2, r5
    bl      after_search
    restore
    ldr     r9, [fp, #8]
    b       search_over

/* 0x1894648: "bl hook_result" instead of "bl 0xcef910" (send): r0 task, r1 message, whose +8 points to the search's code. */
function hook_result
    push    {r0, r1, r4, lr}
    ldr     r0, [r1, #8]
    bl      after_frame
    pop     {r0, r1, r4, lr}
    b       send_message

/* 0x1885260: "bl on_press" instead of "bl 0x1875228"; 0x18936b8: "bl on_start" instead of "bl 0x18928b0": ordinary calls.
   0x18853bc: "bl hook_rescan" instead of "bl 0x1875228", right after "push {fp, lr}": may leave its caller. */
function hook_rescan
    push    {r4, lr}
    bl      on_rescan
    cmp     r0, #0
    pop     {r4, lr}
    bxne    lr
    pop     {fp, pc}

/* 0x18b14d4: "b hook_choose" instead of "push {r4 to fp, lr}", the first word of the choice of the focus point: r0 the record, r1 the one before. */
function hook_choose
    push    {r0, r1, r2, r3, ip, lr}
    bl      on_choose
    pop     {r0, r1, r2, r3, ip, lr}
    push    {r4, r5, r6, r7, r8, r9, sl, fp, lr}
    b       choose_go_on

/* 0x18ae18c: "bl on_track" instead of "bl 0x18b8918"; 0x17aee20: "bl on_window" instead of "bl 0x17be840";
   0x17728a4, 0x176db0c: "bl on_result" instead of "bl 0x1769a44"; 0x17b72f0: "bl on_plan" instead of "bl 0x1808f58": ordinary calls. */

/* The five places that ask for byte 0x1650d of the factory adjustments, one box or a group: "bl hook_one_box" instead of "bl 0xce35e4". */
function hook_one_box
    movw    r0, #:lower16:one_box
    movt    r0, #:upper16:one_box
    ldrb    r0, [r0]
    bx      lr

/* Out of the menus and the ui our code is too far for a jump, so both come through the two words at 0x13d4f00 (BRIDGE, all/files.py), told apart by who calls: the texts
   go on to hook_text of menu/, 0x24f772c to hook_moving. Only ip is changed for the texts. */
function hook_bridge
    movw    ip, #:lower16:0x24f7730
    movt    ip, #:upper16:0x24f7730
    cmp     lr, ip
    ldrne   pc, text_hook
/* 0x24f772c, a call at the start of the ui's "do the boxes move?" (0x24f76e4): is this a view without them. At half press the original moves them whatever the focus does,
   with AF-ON alone only once its status is "in focus"; until then it draws a still box at the start. With UltraTrack they move while the follower is on and the square has
   a place in this press. Else the still box: after AF-ON has been let go during a half press the original would leave its last boxes there. r4: the ui's AF mode. */
hook_moving:
    push    {r4, lr}
    ldr     ip, =0x2500cf8              /* the call that was replaced */
    blx     ip
    cmp     r0, #1
    beq     1f
    movw    r3, #:lower16:one_box
    movt    r3, #:upper16:one_box
    ldrb    r3, [r3]
    cmp     r3, #1
    cmpeq   r4, #5                      /* Wide/Tracking in AF-C; one_box stays from the last press */
    bne     1f
    bl      follower_runs
    cmp     r0, #1
    movne   r0, #0
    ldreq   r3, =square_side
    ldreq   r3, [r3]
    lsrseq  r3, r3, #10
    movweq  r0, #0
    add     sp, sp, #8
    pop     {r3, r4, r5, r6, r7, r8, fp, pc}        /* what 0x24f76e4 has pushed: back to its caller */
1:  pop     {r4, pc}
    .global text_hook
text_hook:
    .word   0                           /* all/files.py puts the place there */
    .ltorg

/* The original's functions that C calls. They are ARM code and too far for a call from Thumb code. */
.macro  original name, at
function \name
    b       \at
.endm
    original copy_chase_message, 0x18928b0
    original copy_frame_message, 0x1875228
    original clock_ms, 0xd19570
    original flush_cache, 0x58f84
    original track, 0x18b8918
    original follower_runs, 0x1887b70
    original record_at, 0x18b4ff8
    original clamp_window, 0x17be840
    original give_result, 0x1769a44
    original make_plan, 0x1808f58
    original lens_now, 0xd489e8
    original request_kind, 0x1731c44
    original in_lens_units, 0xd1f0b0
    original slowest, 0xd1d608
    original keep_in_range, 0x180119c
    original plan_movement, 0x18013a4
#if BOTH_SIDES
    original count_pictures, 0x17b74a8
    original copy_bytes, 0xd18818
#endif

/* The vector unit is off in a task until its first use (0x59200 of the original turns it on then). That has to happen in ARM code: seen in the emulator, not
   known of the camera, that a first use in Thumb code ends in a crash. So this comes before anything of either tracking. */
function wake_vectors
#if NEON
    vmrs    ip, fpscr
#endif
    bx      lr

#if SINGLE
    original start_follower, 0x18879d0
    original stop_follower, 0x1887a4c
    original end_follower, 0x17b059c
    original setting, 0xb510b8
    original all_points, 0xc1d6ac
    original send_event, 0xbf9df4
    original way_of_point, 0xc1d8b0
    original picture_settings, 0xc198b0
    original picture_places, 0xcfb518
    original picture_points, 0xc19924
    original within, 0xc199ac
    original send_half, 0x15c69d4
    original send_button, 0x15c723c
    original send_let_go, 0x15c6a30
    original event_begins, 0x15299f8
    original one_point, 0xc19dd8
    original may_move_point, 0x14dc5c8
    original half_press_how, 0x14e2af4
#if !MEASURE
    original sleep_ms, 0xceed9c
#endif
    original pass_on, 0x15f28b4
    original tell_focus, 0x1634290
    original send_request, 0x1731234
/* 0x178dfb0, 0x1754364: "bl on_end" instead of "bl 0x17b059c"; 0x144de5c: "bl on_lever" instead of "bl 0xb510b8"; 0x154f9d8: "bl on_place" instead of "bl 0xc1d8b0";
   0x163fe00: "bl on_ask" instead of "bl 0x15f28b4"; 0x1640004: "bl on_no_focus" instead of "bl 0x1634290";
   0x1730030: "bl on_send" instead of "bl 0x1731234"; 0x14e2d24: "bl on_half" instead of "bl 0x15c69d4"; 0x14fca00: "bl on_button" instead of "bl 0x15c723c"; 0xd322c0: "bl on_shutter_af" instead of "bl 0xd3a398": ordinary calls. */

/* 0x144de5c. MOVE_NOW: go on where the firmware moves the point (0x144de78, 0x18 further on), past its question, which AF-L or AE-L would answer with no. */
function on_lever
    push    {r4, lr}
    bl      lever_is_on
    pop     {r4, lr}
    movw    ip, #0x5afe
    cmp     r0, ip
    addeq   lr, lr, #0x18
    bx      lr

/* 0x24c0378, a jump over two words instead of "blx r0; cmp r0, #1", where the ui draws a screen: r0 its function, r4 its number. */
function hook_screen
    push    {r0, r1, r2, r3, ip, lr}
    mov     r0, r4
    bl      single_screen
    pop     {r0, r1, r2, r3, ip, lr}
    blx     r0
    cmp     r0, #1
    ldr     pc, =0x24c0380
    .ltorg
#endif

#if MEASURE
    original may_use_phase, 0x176874c
    original open_file, 0xced3e0
    original write_file, 0xced504
    original close_file, 0xced554
    original drop_file, 0xced664
    original sleep_ms, 0xceed9c

/* 0x1893230: "bl hook_handler" instead of "blx r3", the follower's task, the handler of a message. */
function hook_handler
    push    {r0, r1, r2, r3, r4, lr}
    bl      handler_begins
    pop     {r0, r1, r2, r3, r4, lr}
    push    {r4, lr}
    blx     r3
    push    {r0, r1}
    bl      handler_ended
    pop     {r0, r1}
    pop     {r4, pc}

/* 0x188422c: "bl hook_event" instead of "blx r3", the frame task: r0 event, r3 its handler. */
function hook_event
    push    {r0, r1, r2, r3, ip, lr}
    bl      event_comes
    pop     {r0, r1, r2, r3, ip, lr}
    bx      r3
#endif
