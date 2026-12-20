ENTRY(_start)
PHDRS {
  code PT_LOAD FLAGS(5);
  ram PT_LOAD FLAGS(6);
}
MEMORY {
  PSPR (rx) : ORIGIN = 0x70100000, LENGTH = 16K
  DSPR (rw) : ORIGIN = 0x70000000, LENGTH = 72K
}
SECTIONS {
  .text : { KEEP(*(.start)) *(.text*) *(.rodata*) } > PSPR :code
  .data : { *(.data*) *(.sdata*) } > DSPR :ram
  .bss (NOLOAD) : { . = ALIGN(4); bss_begin = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); bss_end = .; } > DSPR :ram
  .runtime (NOLOAD) : {
    . = ALIGN(64); csa_begin = .; . += 8192; csa_end = .;
    . += 4096; stack_top = .;
  } > DSPR :ram
}
