/* The starter in flash at 0x30000 (docs/sd-start.md). Block 0 jumps here when it has copied the camera's loader to address 0. MMU and caches are off, the stack is the ROM's.
   lr leads here and is not used. Out: always at address 0, with the registers as they came and lr 0, as block 0 itself would have gone there. */
#include "sd.h"
    .syntax unified
    .arm
    .section .text.first, "ax"
    .globl entry, ticks, crc, to_inner_memory
    .type ticks, %function                  /* so that the linker changes to ARM code in calls from stub.c */
    .type crc, %function
    .type to_inner_memory, %function
entry:
    b start                                 /* `remove` clears the one bit of the distance: this then leads to `leave` */
    .word 0xffffffff
leave:                                      /* with the first word all that runs then */
    mov lr, #0
    bx lr

/* uint32_t ticks(void): the processor's own cycle counter. */
ticks:
    mrc p15, 0, r0, c9, c13, 0
    bx lr
    .org entry + 0x48, 0xff

start:
    mrc p15, 0, lr, c0, c0, 5               /* which core; no register and no flag may change before that is known */
    and lr, lr, #3
    add pc, pc, lr, lsl #2
    nop
    b 1f
    b leave
    b leave
    b leave
1:  movw lr, #:lower16:SAVED
    movt lr, #:upper16:SAVED
    stm lr, {r0-r12}
    str sp, [lr, #52]
    mrs r0, cpsr
    str r0, [lr, #56]
    mov sp, lr
    bl start_from_card
    mov r0, #0
    dsb sy
    mcr p15, 0, r0, c7, c5, 0               /* what is at address 0 may be new: nothing fetched before may be left */
    mcr p15, 0, r0, c7, c5, 6
    dsb sy
    isb sy
    movw lr, #:lower16:SAVED
    movt lr, #:upper16:SAVED
    ldr r0, [lr, #56]
    msr cpsr_f, r0
    ldr sp, [lr, #52]
    ldm lr, {r0-r12}
    b leave

/* The two loops that run for every word of the file. They run at FAST, and from any place. */
    .balign 4
fast:
/* move(to, from, words, step): word by word; step is 4, or 0 to read the same address each time. */
    subs r2, r2, #1
    bxlo lr
    ldr ip, [r1], r3
    str ip, [r0], #4
    b fast
/* The CRC-32 over the words from r1 up to r2, a byte a step. r0: the sum so far. The lowest byte leaves, and what it does to the rest comes from two tables, one for each
   half of it: r3 for the lower, r4 for the upper. Changes r5 and r6. */
sum:
    ldr ip, [r1], #4
    eor r0, r0, ip
    .rept 4
    and r5, r0, #0x0f
    and r6, r0, #0xf0
    ldr r5, [r3, r5, lsl #2]
    ldr r6, [r4, r6, lsr #2]
    eor r0, r5, r0, lsr #8
    eor r0, r0, r6
    .endr
    cmp r1, r2
    bne sum
    bx lr
fast_end:
    .if fast_end - fast > TABLE - FAST
    .error "the loops are too long"
    .endif

/* void to_inner_memory(void): the loops to FAST. */
to_inner_memory:
    adr r0, fast
    movw r1, #:lower16:FAST
    movt r1, #:upper16:FAST
    mov r2, #(fast_end - fast) / 4
1:  ldr r3, [r0], #4
    str r3, [r1], #4
    subs r2, r2, #1
    bne 1b
    dsb sy
    mcr p15, 0, r2, c7, c5, 0
    dsb sy
    isb sy
    bx lr

/* uint32_t crc(uint32_t from, uint32_t bytes): the CRC-32 of zlib, over whole words, at least one. Needs nothing prepared: `check` and `install` call it by itself.
   The tables: a number of four bits, moved out bit by bit, gives the entry for the upper half of a byte, and after four more bits that for the lower half. */
crc:
    push {r4, r5, r6, r7, r8, lr}
    mov r7, r0
    bic r8, r1, #3
    bl to_inner_memory
    movw r3, #:lower16:TABLE
    movt r3, #:upper16:TABLE
    add r4, r3, #64
    movw r2, #0x8320
    movt r2, #0xedb8                        /* the polynomial, lowest bit first */
    mov r1, #15
1:  mov r0, r1
    mov r5, #8
2:  lsrs r0, r0, #1
    eorcs r0, r0, r2
    sub r5, r5, #1
    cmp r5, #4
    streq r0, [r4, r1, lsl #2]
    cmp r5, #0
    bne 2b
    str r0, [r3, r1, lsl #2]
    subs r1, r1, #1
    bpl 1b
    mvn r0, #0
    mov r1, r7
    add r2, r7, r8
    movw ip, #:lower16:(FAST + sum - fast)
    movt ip, #:upper16:(FAST + sum - fast)
    blx ip
    mvn r0, r0
    pop {r4, r5, r6, r7, r8, pc}
