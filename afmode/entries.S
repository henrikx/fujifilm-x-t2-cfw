@ The entries for the firmware's two jump tables, one per setting (k as in OLD, af_mode.c).
@ get: r1 bank, r2 = 1 asks for the default; {r3, r4, fp, lr} are on the stack. set: r4 value, r5 bank, r7 = 1 for the default.
    .syntax unified
    .section .text.entries, "ax"
    .irp k, 0, 1, 2, 3, 4, 5, 6, 7, 8
    .global get_\k, set_\k
get_\k:
    mov r0, #\k
    b get_any
set_\k:
    mov r0, #\k
    b set_any
    .endr

get_any:
    bl get
    pop {r3, r4, fp, pc}
set_any:
    mov r1, r4
    mov r2, r5
    mov r3, r7
    bl set
    b setting_changed
