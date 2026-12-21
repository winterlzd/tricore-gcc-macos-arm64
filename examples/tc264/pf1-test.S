/* Debugger entry at 0xa0100000. No boot header, stack, GPIO or library calls. */
    .text
    .global _start
_start:
    disable
    movh.a %a2, 0x7000
    mov %d2, 0
    mov %d3, 100
1:  add %d2, %d2, %d3
    add %d3, %d3, -1
    jne %d3, 0, 1b
    st.w [%a2]0, %d2
    movh %d4, 0x264d
    addi %d4, %d4, 0x600d
    st.w [%a2]4, %d4
    dsync
    debug
2:  j 2b
    .org 256, 0
