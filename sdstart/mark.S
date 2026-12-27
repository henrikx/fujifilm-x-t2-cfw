/* The rescue card's mark (rescue.py): where the English texts have AF MODE and FIRMWARE UPGRADE it says RESCUE, so that nobody takes a start from flash for this one.
   Runs in place of the first instruction of 0x14da7ac, with which the ui's task fetches its next event. Changes these texts in memory and nothing else. */
    .syntax unified
    .arm
    .section .text, "ax"
    .globl on_ui
on_ui:
    push {r0, r1, r2, r3, ip, lr}
    adr ip, texts
1:  ldr r0, [ip], #4                        /* where */
    cmp r0, #0
    beq 4f
    mov r1, #0
2:  ldrh r2, [r0, r1]                       /* the whole old text, with its end, or nothing */
    ldrh r3, [ip, r1]
    cmp r2, r3
    bne 3f
    add r1, r1, #2
    cmp r1, #LEN
    cmpne r3, #0
    bne 2b
    add r2, ip, #LEN
    mov r1, #0
5:  ldrh r3, [r2, r1]
    strh r3, [r0, r1]
    add r1, r1, #2
    cmp r3, #0
    bne 5b
3:  add ip, ip, #2 * LEN
    b 1b
4:  pop {r0, r1, r2, r3, ip, lr}
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    b 0x14da7b0
    .equ LEN, 36
    .macro text at, old, new
    .word \at
    .string16 "\old"
    .org texts + LEN + 4 + (. - texts) / (2 * LEN + 4) * (2 * LEN + 4)
    .string16 "\new"
    .org texts + ((. - texts) / (2 * LEN + 4) + 1) * (2 * LEN + 4)
    .endm
    .balign 4
texts:
    text 0x64fbd4, "AF MODE", "RESCUE"
    text 0x633cd8, "FIRMWARE UPGRADE", "RESCUE UPGRADE"
    text 0x651a54, "FIRMWARE UPGRADE", "RESCUE UPGRADE"
    .word 0
