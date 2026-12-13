ENTRY(Reset_Handler)
MEMORY
{
  FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 2048K
  SRAM2 (rw) : ORIGIN = 0x20040000, LENGTH = 64K
}
_estack = ORIGIN(SRAM2) + LENGTH(SRAM2);
_stack_floor = _estack - 24K;
SECTIONS
{
  .isr_vector : { KEEP(*(.isr_vector)) } > FLASH
  .text : { *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .init_array : {
    __init_array_start = .;
    KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array))
    __init_array_end = .;
  } > FLASH
  .data : {
    _sdata = .;
    *(.data*)
    . = ALIGN(4);
    _edata = .;
  } > SRAM2 AT > FLASH
  _sidata = LOADADDR(.data);
  .image_seal : {
    __image_seal = .;
    LONG(0)
    LONG(0)
  } > FLASH
  .bss (NOLOAD) : {
    . = ALIGN(8);
    _sbss = .;
    *(.bss*) *(COMMON)
    . = ALIGN(8);
    _ebss = .;
  } > SRAM2
  ASSERT(_ebss < _stack_floor, "SRAM2 stack collision")
  ASSERT(SIZEOF(.isr_vector) >= 512, "Vector table missing")
}
