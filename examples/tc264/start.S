    .section .start,"ax"
    .global _start
_start:
    disable
    movh.a %a10, hi:stack_top
    lea %a10, [%a10]lo:stack_top
    j ram_start
