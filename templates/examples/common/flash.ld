/* Conservative shared subset of PF0 and CPU0 DSPR. No UCB writes. */
ENTRY(_start)
MEMORY {
  PF0 (rx) : ORIGIN = 0x80000000, LENGTH = 512K
  DSPR (rw) : ORIGIN = 0x70000000, LENGTH = 48K
}
SECTIONS {
  .boot : { KEEP(*(.bmhd)) KEEP(*(.start)) } > PF0
  ASSERT(_start == 0x80000000 || _start == 0x80000020, "Invalid boot entry")
  .vectors 0x80002000 : { KEEP(*(.vectors)) } > PF0
  ASSERT(traps == 0x80004000, "Interrupt table must contain 256 32-byte slots")
  .text : { *(.text*) *(.rodata*) *(.srodata*) . = ALIGN(8); } > PF0
  .data : { data_begin = .; *(.data*) *(.sdata*) . = ALIGN(8); data_end = .; } > DSPR AT> PF0
  data_load = LOADADDR(.data);
  .bss (NOLOAD) : { bss_begin = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(8); bss_end = .; } > DSPR
  .runtime (NOLOAD) : {
    . = ALIGN(64); csa0 = .; . += 8192; end0 = .;
    . += 4096; stack0 = .; . += 2048; isp0 = .;
    csa1 = .; . += DEFINED(start1) ? 8192 : 0; end1 = .;
    . += DEFINED(start1) ? 4096 : 0; stack1 = .;
    . += DEFINED(start1) ? 2048 : 0; isp1 = .;
  } > DSPR
}
