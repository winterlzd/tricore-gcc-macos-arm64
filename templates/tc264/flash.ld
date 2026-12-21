ENTRY(_start)
MEMORY {
  PF0 (rx) : ORIGIN = 0x80000000, LENGTH = 1M
  RAM0 (rw) : ORIGIN = 0x70000000, LENGTH = 72K
  RAM1 (rw) : ORIGIN = 0x60000000, LENGTH = 120K
}
SECTIONS {
  .boot : { KEEP(*(.bmhd)) KEEP(*(.start)) } > PF0
  ASSERT(_start == 0x80000020, "Invalid BMHD entry")
  .vectors 0x80002000 : { KEEP(*(.vectors)) } > PF0
  .text : { *(.text*) *(.rodata*) *(.srodata*) . = ALIGN(4); } > PF0
  .data : { data_begin = .; *(.data*) *(.sdata*) . = ALIGN(4); data_end = .; } > RAM0 AT> PF0
  data_load = LOADADDR(.data);
  .bss (NOLOAD) : { bss_begin = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); bss_end = .; } > RAM0
  .runtime0 (NOLOAD) : {
    . = ALIGN(64); csa0 = .; . += 8192; end0 = .;
    . += 4096; stack0 = .; . += 2048; isp0 = .;
  } > RAM0
  .runtime1 (NOLOAD) : {
    csa1 = .; . += 8192; end1 = .;
    . += 4096; stack1 = .; . += 2048; isp1 = .;
  } > RAM1
}
