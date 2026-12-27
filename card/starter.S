/* Our part of ffboot.bin (docs/card-test.md). In front of it is the camera's own loader, unchanged but for the words listed in card/make.py.
   Memory only: no register of the chip is written, no function of the firmware is called, nothing goes to flash. */
    .syntax unified
    .arm
#if LONG_FILE                               /* card/build.sh */
    .equ IMAGE_SUM, 0x3fffc                 /* last word of ffboot.bin: sum of all words in front of it */
#else
    .equ IMAGE_SUM, 0x30ffc
#endif
    .equ STARTED, 0x4b4f4b4f
    .equ RELEASED, 0xe974
    .equ CODE, 0x24000
    .equ WHOLE, 0x1fc
    .equ RESET, 0x100                       /* the loader's first instruction: bl 0x180 */
    .equ MAIN, 0xb51000                     /* main part of the firmware, as the loader has unpacked it */
    .equ MAIN_END, MAIN + 0x45f35c
    .equ MAIN_SUM, 0x045f12d1               /* of version 4.41; make.py compares it with the official file */
    .equ HOOK, 0xce515c                     /* last instruction of the function that loads the texts of a language, 0xce50a0 */
    .equ TEXT, 0x64fbd4                     /* English texts: "AF MODE" of the shooting menu */

/* sum = 31 * sum + word: any change of a single word changes it */
.macro sum end
1:  ldr r3, [r1], #4
    rsb r0, r0, r0, lsl #5
    add r0, r0, r3
    cmp r1, \end
    bne 1b
.endm

/* From the reset vector, in sixteen unused bytes in front of the loader's first instruction. The file is read from the start, so if this word
   from the end of our code is there, the code is too; if the file was cut short, there is rubbish in its place. */
    .section .first, "ax"
first:
    mov r0, #CODE
    ldr r1, [r0, #WHOLE]
    cmp r1, r0
    bne 0x4c                                /* a loop of the loader's own: dark camera until the battery is out */
    b start                                 /* in place of the loader's first instruction, "bl 0x180" */

    .section .text, "ax"
    .globl whole, first, started, start, second, loaded, language_loaded
/* Both cores come here. The loader expects the ROM to hold the second one back; `second` makes sure. */
start:
    cpsid if                                /* the loader does this only after its first instructions; with the sum in front that would be late */
    mrc p15, 0, r0, c0, c0, 5
    tst r0, #3
    bne second
    adr ip, started                         /* only once: the loader changes its own data, and if the camera should ever start */
    ldr r3, [ip]                            /* again from what is in memory, the sum would be wrong and the screen dark */
    movw r4, #:lower16:STARTED
    movt r4, #:upper16:STARTED
    cmp r3, r4
    beq 2f
    mov r0, #0
    mov r1, #0
    movw r2, #:lower16:IMAGE_SUM            /* no constants from behind the code: a file cut there must be noticed too */
    movt r2, #:upper16:IMAGE_SUM
    sum r2
    ldr r3, [r2]
    cmp r0, r3
    bne stop
    str r4, [ip]
    mcr p15, 0, ip, c7, c10, 1              /* to memory: see below */
    dsb sy
2:  mov lr, #RESET + 4
    mov pc, #RESET + 0x80
/* Not into the loader before core 0 is ready for it. Too early, and core 0 wipes the start reason that core 1 has read (0x1bc18): the firmware then
   resets the settings in flash. RELEASED is the loader's own sign for this, 1 in the file: core 0 always makes it 0 (0x550), after the wiping (0x144)
   and before it wakes core 1 (0x584). The loader's own wait for core 1 (0x35c), not used at this kind of start, reads the same word. It is read like
   the words with which the two cores wait for each other later (0x744, 0xa74). If core 0 finds the file damaged, core 1 stays here. */
second:
    movw r1, #RELEASED
4:  ldr r0, [r1]
    cmp r0, #0
    bne 4b
    dsb sy
    b 2b
stop:                                       /* damaged file or firmware: dark camera until the battery is out */
    cpsid aif
3:  wfi
    b 3b

/* From the loader at 0x69c, in place of "mov r6, r0", when all parts are unpacked and before any of them runs. MMU still off.
   A main part that is not the one of 4.41 is not started: core 0 stops. Core 1 is still in the loader then and stays there, interrupts off: its part
   ends in a wait (0xa74) for core 0 to make 0xe984 0 (0x720, after this). It has no way to the loader's flash code. */
loaded:
    mov r6, r0
    cmp r0, #0
    bxne lr
    ldr r1, =MAIN
    ldr r2, =MAIN_END
    sum r2
    ldr r3, =MAIN_SUM
    cmp r0, r3
    bne stop                                /* misread, or another version: see above */
    ldr r1, =HOOK
    ldr r3, =hook_word
    str r3, [r1]
    mcr p15, 0, r1, c7, c10, 1              /* out of the data cache: the firmware drops its contents when it starts, and clears */
    dsb sy                                  /* the instruction cache of each core itself (0x49004) */
    mov r0, r6
    bx lr

/* From HOOK, in place of "pop {r4, r5, fp, pc}", each time the texts of a language are loaded. r0: result of the load, 0 is good.
   Other bytes than expected mean another language: nothing is written, and the firmware goes on with its own text, as without us. */
language_loaded:
    cmp r0, #0
    bne 3f
    ldr r1, =TEXT
    adr r2, old
1:  ldr r3, [r2], #4
    ldr ip, [r1], #4
    cmp r3, ip
    bne 3f
    tst r2, #15
    bne 1b
    sub r1, r1, #16
2:  ldr r3, [r2], #4                        /* r2 is at `new` */
    str r3, [r1], #4
    tst r2, #15
    bne 2b
3:  pop {r4, r5, fp, pc}
started: .word 0
    .balign 16
old: .hword 'A', 'F', ' ', 'M', 'O', 'D', 'E', 0
new: .hword 'A', 'F', ' ', 'T', 'E', 'S', 'T', 0
    .ltorg
    .org WHOLE
whole: .word CODE
