#include "board.hpp"

extern "C" {
extern uint32_t _stack_floor;
extern const volatile uint32_t __image_seal[2];

// Detect incidental bit flips. This is not authentication of firmware origin.
bool image_ok() {
  const uintptr_t end = reinterpret_cast<uintptr_t>(__image_seal);
  if (end < 0x08000400 || end > 0x081ffff8u || (end & 3)) return false;
  uint32_t crc = ~0u;
  for (uintptr_t addr=0x08000000; addr<end; ++addr) {
    crc ^= *reinterpret_cast<const volatile uint8_t *>(addr);
    for (unsigned b=0; b<8; ++b) crc = (crc >> 1) ^ (0xedb88320u & (0u-(crc&1u)));
  }
  return __image_seal[0] == ~crc && __image_seal[1] == crc;
}
using Initializer = void (*)();
extern Initializer __init_array_start[], __init_array_end[];

// Startup enters with MSP already installed and no frames. Initialize all ECC words
// before the first stack access, even across warm reset. TZEN=0, flash base 0x08000000.
__attribute__((naked,no_stack_protector)) void SystemInit() {
  asm volatile(
    "ldr r0, =0x20040000\n"
    "ldr r1, =0x20050000\n"
    "movs r2, #0\n"
    "1: str r2, [r0], #4\n"
    "cmp r0,r1\n"
    "bne 1b\n"
    "ldr r0, =_stack_floor\n"
    "msr msplim,r0\n"
    "ldr r0, =0xe000ed08\n"
    "ldr r1, =0x08000000\n"
    "str r1,[r0]\n"
    "dsb\n"
    "isb\n"
    "bx lr\n");
}

void __libc_init_array() {
  if (!image_ok()) {
    __disable_irq();
    for (;;) __WFI();
  }
  for (auto fn = __init_array_start; fn != __init_array_end; ++fn) (*fn)();
}
uintptr_t __stack_chk_guard=0x5a414c00u;
[[noreturn]] __attribute__((no_stack_protector)) void __stack_chk_fail() {
  __disable_irq();
  hw::inhibit();
  __DSB();
  NVIC_SystemReset();
}
void HardFault_Handler() { __stack_chk_fail(); }
void NMI_Handler() { __stack_chk_fail(); }
void UsageFault_Handler() { __stack_chk_fail(); }
void MemManage_Handler() { __stack_chk_fail(); }
void BusFault_Handler() { __stack_chk_fail(); }

void *memset(void *dst,int c,size_t n) {
  auto b=static_cast<uint8_t *>(dst);
  while(n--) *b++=uint8_t(c);
  return dst;
}
void *memcpy(void *dst,const void *src,size_t n) {
  auto a=static_cast<const uint8_t *>(src); auto b=static_cast<uint8_t *>(dst);
  while(n--) *b++=*a++;
  return dst;
}
int memcmp(const void *a,const void *b,size_t n) {
  auto x=static_cast<const uint8_t *>(a); auto y=static_cast<const uint8_t *>(b);
  while(n--) { int d=*x++ - *y++; if(d) return d; }
  return 0;
}
size_t strlen(const char *s) { size_t n=0; while(s[n]) ++n; return n; }
int strncmp(const char *x,const char *y,size_t n) {
  for (size_t i=0; i<n; ++i) {
    int d=uint8_t(x[i])-uint8_t(y[i]);
    if (d || !x[i]) return d;
  }
  return 0;
}
int strcmp(const char *x,const char *y) { return strncmp(x,y,SIZE_MAX); }
}
