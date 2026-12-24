#if GENERATION == 2
    .section .bmhd,"a"
    .long 0, 0xb3590070, 0, 0, 0, 0, 0x791eb864, 0x86e1479b
#endif
    .section .start,"ax"
    .global _start
_start:
    disable
    movh.a %a10, hi:stack0
    lea %a10, [%a10]lo:stack0
    j boot0
#ifdef EXAMPLE_multicore
    .balign 4
    .global start1
start1:
    disable
    movh.a %a10, hi:stack1
    lea %a10, [%a10]lo:stack1
    j boot1
#endif

    .section .vectors,"ax"
    .global interrupts, traps, fault
interrupts:
    j fault
    .balign 32
#ifdef EXAMPLE_stm
    /* STM0 SR0, priority 1. Preserve lower registers before calling C. */
    svlcx
    call timer_tick
    rslcx
    rfe
#else
    j fault
#endif
    .balign 32
    .rept 254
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
