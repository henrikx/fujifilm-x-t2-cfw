/* The part of program.c that needs to be written by hand: where the running firmware comes to us. Used with all/early.S and all/patch.c, which put the
   changed words of the firmware in place in memory (cards.py). */
    .syntax unified
    .arm
    .section .text, "ax"
    .globl on_ui, on_tick, refused, nothing, before_loader, before_main, seen, control_read
/* `check` and `install`: in place of the last instruction but one of `start` in card/starter.S, the first of our code that runs after the ROM's jump to address 0. The file is
   whole; MMU and caches are off, memory and card are as the ROM left them, and nothing of the camera's loader has run. Own stack where the starter has it. */
before_loader:
    mrc p15, 0, ip, c0, c0, 5
    tst ip, #3                              /* core 1 comes this way later */
    bne 1f
    mov r4, sp
    ldr sp, =0xfff0d800
    mrc p15, 0, r0, c1, c0, 0
control_read:
    bl first_look
    mov sp, r4
1:  mov lr, #0x104
    mov pc, #0x180
/* `check`: in place of the call of `early` at 0x69c. There the loader still has the maker of the flash chip in its own frame, as it asked for it at 0x484. */
before_main:
    ldr r1, [fp, #-0x18]
    ldr r2, =seen
    str r1, [r2, #24]
    b early
    .weak first_look, early
    .balign 4
seen:                                       /* as in program.c; zeros in the file */
    .word 0, 0, 0, 0, 0, 0, 0
    .ltorg
/* In place of the first instruction of the function with which the ui's task fetches its next event, 0x14da7ac. */
on_ui:
    push {r0, r1, r2, r3, ip, lr}
    bl turn
    pop {r0, r1, r2, r3, ip, lr}
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    b 0x14da7b0
/* In place of the first instruction of 0xc82d44, with which a task looks at the battery all the time. */
on_tick:
    push {r0, r1, r2, r3, ip, lr}
    bl tick
    pop {r0, r1, r2, r3, ip, lr}
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    b 0xc82d48
/* In place of the firmware's functions that write and erase flash. The four that everybody else calls: nothing done, all went well (as in all/early.S). */
nothing:
    mov r0, #0
    bx lr
/* The two below them, and the two that send an erase command: failed. Nobody gets here, and with these no way to an erase is left. */
refused:
    mvn r0, #0
    bx lr
