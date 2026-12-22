/* Conservative TC36x/TC37x CPU0 development region, no UCB or boot headers. */
ENTRY(_start)
MEMORY {
  PF0 (rx) : ORIGIN = 0x80000000, LENGTH = 2M
  DSPR (rw) : ORIGIN = 0x70000000, LENGTH = 48K
}
SECTIONS {
  .text : { KEEP(*(.start)) *(.text*) *(.rodata*) *(.srodata*) . = ALIGN(4); } > PF0
  .data : { data_begin = .; *(.data*) *(.sdata*) . = ALIGN(4); data_end = .; } > DSPR AT> PF0
  data_load = LOADADDR(.data);
  .bss (NOLOAD) : { bss_begin = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); bss_end = .; } > DSPR
  .runtime (NOLOAD) : {
    . = ALIGN(64); csa_begin = .; . += 8192; csa_end = .;
    . += 4096; stack_top = .;
  } > DSPR
}
