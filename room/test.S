/* A harmless test of the way our code would get onto the camera (docs/room.md), for the emulator only. It lies in the unused part of ffboot.bin behind
   card/starter.S, 30 KB long, and stays where it was loaded. At the start of a tracking it counts, runs through all of itself and fills the working memory. */
    .syntax unified
    .arm
    .equ EMPTY_CACHES, 0xcf20d0             /* the firmware's own: each core writes back and empties its data cache */
    .equ WORK, 0x170000
    .equ WORK_LEN, 0x1e000
    .equ ADDS, 7500

    .section .text, "ax"
    .globl early, code_loaded, pressed, ADDS, WORK, WORK_LEN
/* In the loader at 0x69c, where card/make.py calls `loaded` of starter.S. MMU still off. Now the main part is checked and in memory. */
early:
    push {r7, lr}
    bl loaded
    cmp r0, #0
    popne {r7, pc}
    ldr r1, =CODE_LOADED
    ldr r3, =code_loaded_word
    str r3, [r1]
    mcr p15, 0, r1, c7, c10, 1
    dsb sy
    pop {r7, pc}

/* In place of "mov sb, r0" at CODE_LOADED: the firmware has just loaded its second code segment and not yet made it read-only. r0: 0 is good. */
code_loaded:
    mov sb, r0
    cmp r0, #0
    bne 1f
    ldr r1, =PLACE
    ldr r2, =place_old
    ldr r3, [r1]
    cmp r3, r2
    bne 1f                                  /* other bytes: nothing is changed */
    ldr r3, =place_new
    str r3, [r1]
    bl EMPTY_CACHES                         /* to memory. The instruction caches are emptied when the firmware makes the segment read-only (0x58844) */
1:  b CODE_LOADED + 4
    .ltorg

/* In place of "bl 0x1892960" at PLACE, in the follower's task on core 1 */
pressed:
    push {r0-r3, ip, lr}
    ldr r1, =WORK
    ldr r2, [r1]
    add r2, r2, #1                          /* the memory is full of rubbish at first; try.py looks at the difference */
    str r2, [r1]
    mov r0, #0
    .rept ADDS
    add r0, r0, #1
    .endr
    str r0, [r1, #4]
    ldr r3, =WORK_LEN
    add r3, r3, r1
    add r1, r1, #8
2:  str r2, [r1], #4
    cmp r1, r3
    bne 2b
    pop {r0-r3, ip, lr}
    b START_HANDLER
    .ltorg
