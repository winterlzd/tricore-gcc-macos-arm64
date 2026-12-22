    .section .start,"ax"
    .global _start
_start:
    disable
    movh.a %a10, hi:stack_top
    lea %a10, [%a10]lo:stack_top
    mov %d0, 0
    mtcr $pcxi, %d0
    mov %d0, 0x980
    mtcr $psw, %d0
    isync
    j boot_cpu0
