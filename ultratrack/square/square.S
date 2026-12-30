@ The one tracking box (one_box = 1) at the follower's own place and in a given size instead of on its focus point.
@ Hook at 0x24f8df0 in the drawing of the green boxes (0x24f88b4), where the box is a rectangle on the screen and not drawn yet. Two
@ instructions are replaced: a branch does not reach from the ui to here. The second is a call, so r0-r3, ip, lr and the flags are free;
@ r5 to r9 are too, the drawing loads them anew before it uses them. Rear screen and every view of the viewfinder: asks the firmware where its own boxes are
@ and puts the square between them. Mirroring and turning come after the hook. While UltraTrack is not sure of the subject the square is white instead of green;
@ with the long file it is orange while it is seen but not in focus, and red where a search of ours has found nothing (ultratrack/docs/ultratrack-af-s.md, "The colours").
        .syntax unified
        .arm
        .text
        .global hook_square, square_side
        .equ GO_ON, 0x24f8df8
        .equ FRAME_ON, 0x24f8f98
        .equ ASKED, 0xce323c            @ the call that was replaced
        .global one_box
        .equ one_box, 0x17fef8          @ ultratrack/follow/follow.ld: 1 while UltraTrack follows
        .equ NEWEST, 0x10c2fe0          @ which of the two copies of the settings counts, 0 or 1. They take turns: after power-on the first one is empty until something is set
        .equ SETTINGS, 0x10cd5e0        @ the first copy, 0x1fa0 long; +0xa5: AF area mode, 5 = Wide/Tracking
        .equ BOXES, 0x10c62b4           @ pointer to what the boxes are drawn from; +0x38e: how many
        .equ AREA, 0x1c75c74            @ the follower's area: left, top, right, bottom in the 640x480 working picture
        .equ SHAPE, 0x1c75c0c           @ of the picture: 1 = 16:9, 2 = 3:2, 3 = 1:1
        .equ PLACE, 0x24f6770           @ (kind, two flags, column, row; x, y, width, height out): a focus point's box on the screen
        .equ TRACKED, 20                @ kind of box

square_side:                            @ at a fixed place, one word that UltraTrack writes (ultratrack/follow/ultra_square.c), pixels of the working picture. Bits 0 to 7: half of the side, 0: the
        .word   0                       @ firmware's own; 8: not sure, 9: not in focus; 10 to 20 and 21 to 30: twice the middle, both 0: that of the follower's area; 31: nothing found, only of single_tick()

hook_square:                            @ right behind that word
        ldrb    r0, [fp, #-0xc0]
        cmp     r0, #TRACKED
#if SINGLE
        bne     other                   @ out asks for the kind to know which hook it was
#else
        bne     out
#endif
        movw    r0, #:lower16:one_box
        movt    r0, #:upper16:one_box
        ldrb    r0, [r0]
        cmp     r0, #1
        bne     out
        movw    r2, #:lower16:NEWEST
        movt    r2, #:upper16:NEWEST
        ldr     r0, [r2]
        movw    r1, #0x1fa0
        mla     r0, r0, r1, r2
        add     r0, r0, #SETTINGS - NEWEST
        ldrb    r0, [r0, #0xa5]
        cmp     r0, #5
        bne     out
        add     r2, r2, #0x3000
        ldr     r0, [r2, #BOXES - NEWEST - 0x3000]
        ldrb    r0, [r0, #0x38e]
        cmp     r0, #1
        bne     out
        ldr     ip, square_side
        ubfx    r0, ip, #10, #11
        lsrs    r1, ip, #21
        cmpeq   r0, #0
        bne     placed
        movw    r0, #:lower16:AREA
        movt    r0, #:upper16:AREA
        ldm     r0, {r0, r1, r2, r3}
        cmp     r2, r0                  @ no area yet
        ble     out
        add     r0, r0, r2
        add     r1, r1, r3
        cmp     r0, #2 * 640            @ something else there: seen once, before the first area of a press
        cmple   r1, #2 * 480
        bgt     out
#if SINGLE
placed: movs    r2, ip, lsr #31         @ the colour of the line, three bytes: red, green, blue
        movne   r2, #0x0000e6           @ our search found nothing: red
        bne     colour
        tst     ip, #3 << 8             @ neither: green, the firmware's own
        beq     coloured
        tst     ip, #1 << 8             @ not seen is white, whatever else
        mvnne   r2, #0
        ldreq   r2, =0x0096ff           @ seen but not in focus: orange
colour:
        strh    r2, [fp, #-0xb4]
        lsr     r2, #16
        strb    r2, [fp, #-0xb2]
coloured:
#else
placed: tst     ip, #1 << 8
        mvnne   r2, #0                  @ the colour of the line, three bytes
        strhne  r2, [fp, #-0xb4]
        strbne  r2, [fp, #-0xb2]
#endif
        mov     r5, r0
        mov     r6, r1
        and     r7, ip, #0xff
        ldr     r8, [fp, #-0x38]        @ the size as the firmware has it
        mvn     r0, #2
        bl      point
        mov     r9, r0
        mov     r0, #3
        bl      point
        sub     r9, r9, r0              @ six rows: that is how large the picture is here
        mov     r0, #0
        bl      point
        cmp     r9, #0                  @ a view without boxes: not known on this camera
        ble     out
        movw    r2, #:lower16:SHAPE
        movt    r2, #:upper16:SHAPE
        ldrb    r2, [r2]
        cmp     r2, #3
        movhi   r2, #0
        movw    r3, #1954               @ 65536 x 9/16 by six rows on the rear screen, 302 pixels
        mul     r9, r9, r3
        lsr     r9, r9, #4
        cmp     r7, #0
        moveq   r7, r8
        mulne   r7, r7, r9
        lsrne   r7, r7, #14
        adr     r8, shapes
        add     r8, r8, r2, lsl #2
        sub     r0, r5, #640
        ldrh    r1, [r8]
        sub     ip, fp, #0x30
        bl      axis
        sub     r0, r6, #480
        ldrh    r1, [r8, #2]
        sub     ip, fp, #0x34
        bl      axis
out:    movw    r0, #0x5928             @ the two replaced instructions
        bl      ASKED
#if SINGLE
        ldrb    r1, [fp, #-0xc0]
        sub     r1, r1, #2
        cmp     r1, #1
        ldrls   pc, =FRAME_ON
#endif
        ldr     pc, =GO_ON

#if SINGLE
other:  movw    r0, #0x5928
        bl      ASKED
        ldr     pc, =GO_ON

/* 0x24f8f90, all other kinds of frame, the same two instructions: the focus point's in AF-S, 2 as it is focused and 3, is our square while UltraTrack follows there (ultratrack/follow/single.c). r4 is in use. */
        .global hook_frame
hook_frame:
        ldrb    r0, [fp, #-0xc0]
        sub     r0, r0, #2
        cmp     r0, #1
        bhi     framed
        ldr     ip, =single_tick        @ Thumb code
        blx     ip
        cmp     r0, #1
        bhi     tinted                  @ the firmware's frame where it is, in this colour
        bne     framed
        ldr     ip, square_side
        ubfx    r0, ip, #10, #11
        ubfx    r1, ip, #21, #10
        orrs    r2, r0, r1
        bne     placed
framed: movw    r0, #0x5928
        bl      ASKED
        ldr     pc, =FRAME_ON
tinted: strh    r0, [fp, #-0xb4]
        lsr     r0, #16
        strb    r0, [fp, #-0xb2]
        b       framed
#endif

@ One axis of the square. r0: twice its middle from the middle of the working picture, r1: twice from there to the edge of the picture, r7: side, r9: pixels of
@ the screen for one of these halves x 65536, ip: where the box's start is; its length is 8 before. Both are still those of the firmware's box in the middle
axis:   mul     r0, r0, r9
        add     r0, r0, #0x8000
        asr     r0, r0, #16
        mul     r1, r1, r9
        lsr     r1, r1, #16
        cmp     r0, r1
        subge   r0, r1, #1
        cmn     r0, r1
        rsblt   r0, r1, #0
        sub     r2, r0, r7, lsr #1
        add     r3, r2, r7
        cmp     r3, r1                  @ what is beyond the picture is cut off
        subge   r3, r1, #1
        cmn     r2, r1
        rsblt   r2, r1, #0
        sub     r3, r3, r2
        ldr     r0, [ip]
        ldr     r1, [ip, #-8]
        add     r0, r0, r1, lsr #1
        add     r0, r0, r2
        str     r0, [ip]
        str     r3, [ip, #-8]
        bx      lr

@ Where the firmware draws its own box on the focus point r0 rows above the middle, in this view of the screen or the viewfinder. r0: its y
point:  str     lr, [sp, #0x14]         @ sp: room of the caller for what it hands over, unused between its calls
#if SINGLE
        ldrb    r1, [fp, #-0xc0]
        cmp     r1, #TRACKED
        lslne   r0, r0, #1              @ the rows of the frame of AF-S are half as far apart
#endif
        str     r0, [sp]
        sub     r0, fp, #0x30
        sub     r1, fp, #0x34
        sub     r2, fp, #0x38
        sub     r3, fp, #0x3c
        add     ip, sp, #4
        stm     ip, {r0, r1, r2, r3}
        ldr     r0, [fp, #-0xc0]
        ldr     r1, [fp, #-0xc8]
        ldr     r2, [fp, #-0xc4]
        mov     r3, #0
        ldr     ip, =PLACE
        blx     ip
        ldr     r0, [fp, #-0x34]
        ldr     pc, [sp, #0x14]

shapes: .hword  640, 427                @ by the picture's shape: twice from its middle to the right and lower edge in the working picture
        .hword  640, 360
        .hword  640, 427
        .hword  427, 425                @ 427 would be a row above the viewfinder, where this picture fills its height
        .ltorg
