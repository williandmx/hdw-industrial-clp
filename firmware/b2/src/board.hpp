#pragma once
#include <stm32h563xx.h>
#include <cstdint>
#include <cstddef>

namespace hw {
constexpr uint32_t hz = 32000000;
constexpr uint32_t bit(unsigned n) { return uint32_t(1) << n; }

struct Critical {
  uint32_t saved;
  Critical() : saved(__get_PRIMASK()) { __disable_irq(); }
  ~Critical() { __set_PRIMASK(saved); }
};
struct Pin {
  GPIO_TypeDef *port;
  unsigned n;
  bool high() const { return port->IDR & bit(n); }
  void drive(bool value) const { port->BSRR = bit(n + (value ? 0 : 16)); }
  void config(unsigned mode, unsigned pull = 0, unsigned af = 0) const;
  void input() const { config(0); }
  void output(bool value) const { drive(value); config(1); }
  void alternate(unsigned af, unsigned pull = 0) const { config(2, pull, af); }
};
// Names and ports are mirrored in the board contract and checked in tests.
inline const Pin run{GPIOD,6}, ready{GPIOB,1}, fault{GPIOA,10}, holder{GPIOC,8};
inline const Pin end{GPIOB,2}, arm{GPIOD,3}, piece{GPIOA,5}, reject{GPIOA,0};
inline const Pin qrTx{GPIOC,10}, qrRx{GPIOC,11}, nfcTx{GPIOC,6}, nfcRx{GPIOC,7};
inline const Pin modemTx{GPIOC,12}, modemRx{GPIOD,2};
inline const Pin rtcScl{GPIOB,10}, rtcSda{GPIOB,12};
inline const Pin sck{GPIOE,12}, miso{GPIOE,13}, mosi{GPIOE,14};
inline const Pin framCs{GPIOB,8}, flashCs{GPIOB,9};
inline const Pin permit{GPIOC,2}, alarm{GPIOC,3}, runOk{GPIOC,1};
inline const Pin coil{GPIOD,4}, field{GPIOD,11}, logic{GPIOD,14}, aux{GPIOD,15};
inline const Pin k1{GPIOD,12}, k2{GPIOD,13}, wd{GPIOE,7}, wdFault{GPIOD,7};
constexpr uint32_t railMask = bit(4)|bit(11)|bit(14)|bit(15);
constexpr uint32_t fallingMask = railMask | bit(1) | bit(8);
constexpr uint32_t risingMask = bit(2) | bit(7) | bit(10);
inline void drop() { GPIOC->BSRR = (bit(2) | bit(3)) << 16; }
inline void inhibit() { GPIOC->BSRR = (bit(1) | bit(2) | bit(3)) << 16; }
inline bool powered() { return (GPIOD->IDR & railMask) == railMask; }
inline bool contactOK() { return powered() && !wdFault.high(); }
extern volatile uint32_t edges;
inline uint32_t latched() {
  return edges | (EXTI->RPR1 & risingMask) | (EXTI->FPR1 & fallingMask);
}
uint32_t consume();
uint64_t millis();
bool setup();
bool checks();
uint32_t calendar();

/// One bounded full duplex interrupt port. Overflow rejects a whole transaction.
class Serial {
  USART_TypeDef *reg = nullptr;
  uint8_t rx[256]{}, tx[256]{};
  volatile uint8_t rd=0, wr=0, tail=0, head=0;
  volatile bool bad=false;
 public:
  void setup(USART_TypeDef *hw, IRQn_Type irq, uint32_t baud);
  void irq();
  bool available() const { return rd != wr; }
  bool sent() const { return head == tail && (reg->ISR & USART_ISR_TC); }
  bool quiet() const { return !available() && sent() && !(reg->ISR & (USART_ISR_RXNE|USART_ISR_BUSY)); }
  bool invalid() const { return bad || (reg->ISR & (USART_ISR_ORE|USART_ISR_NE|USART_ISR_FE|USART_ISR_PE)); }
  bool error() {
    Critical guard;
    bool observed=invalid();
    if (observed) rd=wr;
    bad=false;
    return observed;
  }
  int read() {
    if (!available()) return -1;
    __DMB();
    uint8_t c = rx[rd]; rd = uint8_t(rd + 1);
    return c;
  }
  bool write(const uint8_t *data, size_t bytes);
};
extern Serial qr, nfc, modem;

struct Bus {
  bool select(bool fram, bool enable);
  bool transfer(uint8_t in, uint8_t &out);
  bool available() const { return modem.available(); }
  int read() { return modem.read(); }
  bool write(const uint8_t *bytes, size_t n) { return modem.write(bytes, n); }
  bool error() { return modem.error(); }
  uint64_t now() const { return millis(); }
};
} // namespace hw
