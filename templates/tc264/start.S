    .section .bmhd,"a"
    /* TC26B internal start, CRC32 over the six big-endian words. */
    .long 0, 0xb3590070, 0, 0, 0, 0, 0x791eb864, 0x86e1479b
    .section .start,"ax"
    .global _start, start1
_start:
    disable
    movh.a %a10, hi:stack0
    lea %a10, [%a10]lo:stack0
    j boot0
    .balign 4
start1:
    disable
    movh.a %a10, hi:stack1
    lea %a10, [%a10]lo:stack1
    j boot1

    /* Fail closed until the application supplies interrupt handlers. */
    .section .vectors,"ax"
    .global interrupts, traps, fault
interrupts:
    .rept 256
    j fault
    .balign 32
    .endr
traps:
    .rept 8
    j fault
    .balign 32
    .endr
fault:
    disable
    debug
    j fault
