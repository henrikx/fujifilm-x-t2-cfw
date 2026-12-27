/* How arm/, afmode/ and menu/ get into the running firmware, started from the memory card (docs/port.md). All of our code stays where the ROM has
   loaded ffboot.bin; only single words of the firmware are changed, listed in the table that all/files.py writes at TABLE. */
    .syntax unified
    .arm
    .equ TEXT_HOOK, 0xce515c                /* where `loaded` of card/starter.S puts its jump for AF TEST */

    .section .text.first, "ax"
    .globl early, code_loaded, ui_loaded, changed, all_right
/* In the loader at 0x69c, where card/make.py calls `loaded` of card/starter.S: that checks the sum of the main part and stops the camera if it is
   wrong. MMU and data cache still off. Only core 0 is here. r0 to r3 are free, as for the starter. */
early:
    push {r4, r5, ip, lr}
    bl loaded
    cmp r0, #0
    bne 1f
    ldr r1, =TEXT_HOOK                      /* not wanted here: AF MODE stays AF MODE */
    ldr r3, =0xe8bd8830                     /* pop {r4, r5, fp, pc} */
    str r3, [r1]
    mcr p15, 0, r1, c7, c10, 1
    dsb sy
    bl main_loaded
    mov r0, #0
1:  pop {r4, r5, ip, pc}

/* In place of "mov sb, r0", when the firmware has loaded its second code segment (0xcf7514) and the one of the menus (0xcf75bc), before it runs
   anything in them. r0: 0 is good. It is a place behind a call, so r1 to r3, ip and lr are free. */
code_loaded:
    mov sb, r0
    mov r1, #1
    bl segment_loaded
    mov r0, sb
    b 0xcf7518
ui_loaded:
    mov sb, r0
    mov r1, #2
    bl segment_loaded
    mov r0, sb
    b 0xcf75c0

/* (address, word): one word where the page table says read only. This core ignores the rights for a moment (domain access control). */
changed:
    mrs ip, cpsr
    cpsid if
    mrc p15, 0, r2, c3, c0, 0
    mvn r3, #0
    mcr p15, 0, r3, c3, c0, 0
    isb sy
    str r1, [r0]
    mcr p15, 0, r0, c7, c10, 1
    dsb sy
    mcr p15, 0, r2, c3, c0, 0
    isb sy
    msr cpsr_c, ip
    bx lr
    .ltorg

#if LOCKED
/* In place of the four functions that erase and write flash (files.py): nothing done, all went well. */
    .globl locked, text
locked:
    mov r0, #0
    bx lr
/* The entry of the menu in place of the one in menu/menu.S, so that the camera shows that it is locked. There is no room for it there. */
text:
    .short 0xf2dc, 'U', 'L', 'T', 'R', 'A', 'T', 'R', 'A', 'C', 'K', ' ', 'T', 'E', 'S', 'T', 0
    .balign 4
#endif
