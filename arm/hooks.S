/* The two places where the original follower calls the added code. */
    .syntax unified
    .arm
    .section .text.hooks, "ax"

/* 0x189d91c: "b hook_search" instead of "ldrb r8, [r5]", in the middle of the search function: every register may be in use.
   The flags are not: the next original instruction is a compare, and both ways here come after one. r4: follower state,
   r5: parameters, r6: matched areas. The stack is 8 byte aligned here (0x24 + 0x24c bytes below the entry). */
    .global hook_search
    .type hook_search, %function
hook_search:
    push    {r0, r1, r2, r3, ip, lr}
    mov     r0, r4
    mov     r1, r6
    bl      movement_search
    pop     {r0, r1, r2, r3, ip, lr}
    ldrb    r8, [r5]
    b       search_go_on

/* 0x1893c84: "bl hook_start" instead of "bl 0x1892960", at the end of a start: an ordinary call. */
    .global hook_start
    .type hook_start, %function
hook_start:
    push    {r4, lr}
    bl      movement_start
    pop     {r4, lr}
    b       send_start_done
