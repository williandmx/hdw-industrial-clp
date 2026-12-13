#include "board.hpp"
#include "rtc.hpp"

namespace hw {
volatile uint64_t ticks;
volatile uint32_t edges;
Serial qr, nfc, modem;

uint64_t millis() {
  Critical guard;
  return ticks;
}

void Pin::config(unsigned mode, unsigned pull, unsigned af) const {
  const unsigned offset = (n&7)*4;
  port->AFR[n/8] = (port->AFR[n/8] & ~(15u<<offset)) | (af<<offset);
  port->PUPDR = (port->PUPDR & ~(3u<<(2*n))) | (pull<<(2*n));
  port->OSPEEDR = (port->OSPEEDR & ~(3u<<(2*n))) | ((af == 5 ? 2u : 0u)<<(2*n));
  port->MODER = (port->MODER & ~(3u<<(2*n))) | (mode<<(2*n));
}

void Serial::setup(USART_TypeDef *hw, IRQn_Type irqNum, uint32_t baud) {
  reg = hw;
  reg->CR1 = 0;
  reg->BRR = (hz + baud/2)/baud;
  reg->CR3 = USART_CR3_EIE;
  reg->CR1 = USART_CR1_TE | USART_CR1_RE | USART_CR1_UE | USART_CR1_RXNEIE;
  NVIC_SetPriority(irqNum,4);
  NVIC_EnableIRQ(irqNum);
}

void Serial::irq() {
  const uint32_t flags = reg->ISR;
  if (flags & (USART_ISR_ORE|USART_ISR_NE|USART_ISR_FE|USART_ISR_PE)) {
    bad = true;
    reg->ICR = USART_ICR_ORECF|USART_ICR_NECF|USART_ICR_FECF|USART_ICR_PECF;
  }
  if (flags & USART_ISR_RXNE) {
    uint8_t c = reg->RDR, next = uint8_t(wr + 1);
    if (next == rd || (reg == USART6 && !sent())) bad = true;
    else {
      rx[wr] = c;
      __DMB();
      wr = next;
    }
  }
  if ((flags & USART_ISR_TXE) && (reg->CR1 & USART_CR1_TXEIE)) {
    if (tail != head) { reg->TDR = tx[tail]; tail = uint8_t(tail + 1); }
    if (tail == head) reg->CR1 &= ~USART_CR1_TXEIE;
  }
}

bool Serial::write(const uint8_t *data, size_t bytes) {
  if (!bytes || bytes > 255 || tail != head) return false;
  uint8_t next=head;
  for (size_t i=0; i<bytes; ++i) tx[next++] = data[i];
  Critical guard;
  if ((reg == USART6 || reg == UART4) && (!quiet() || invalid())) return false;
  __DMB();
  head = next;
  reg->CR1 |= USART_CR1_TXEIE;
  return true;
}

// Clock source kept at reset HSI/2 (32 MHz). SPI4 master, mode 0, software CS.
static void initSPI() {
  framCs.output(true); flashCs.output(true);
  sck.alternate(5); mosi.alternate(5); miso.alternate(5);
  SPI4->CFG1 = SPI_CFG1_MBR_0 | 7u;
  SPI4->CFG2 = SPI_CFG2_MASTER | SPI_CFG2_SSM | SPI_CFG2_AFCNTR;
  SPI4->CR2 = 0;
  SPI4->CR1 = SPI_CR1_SSI | SPI_CR1_SPE;
  SPI4->CR1 |= SPI_CR1_CSTART;
}
static bool waitSPI(uint32_t flag) {
  for (unsigned i=0; i<256; ++i) {
    const uint32_t sr = SPI4->SR;
    if (sr & (SPI_SR_MODF|SPI_SR_OVR|SPI_SR_CRCE|SPI_SR_UDR|SPI_SR_TIFRE)) return false;
    if (sr & flag) return true;
  }
  return false;
}
bool Bus::select(bool fram, bool enable) {
  bool pass = enable || waitSPI(SPI_SR_TXC);
  if (enable && (!flashCs.high() || !framCs.high())) return false;
  (fram ? framCs : flashCs).drive(!enable);
  __DSB();
  return pass;
}
bool Bus::transfer(uint8_t tx, uint8_t &rx) {
  if (!waitSPI(SPI_SR_TXP)) return false;
  *reinterpret_cast<volatile uint8_t *>(&SPI4->TXDR) = tx;
  if (!waitSPI(SPI_SR_RXP)) return false;
  rx = *reinterpret_cast<volatile uint8_t *>(&SPI4->RXDR);
  return true;
}

static bool waitI2C(uint32_t mask) {
  for (unsigned i=0; i<3000; ++i) {
    uint32_t sr = I2C2->ISR;
    if (sr & (I2C_ISR_NACKF|I2C_ISR_BERR|I2C_ISR_ARLO|I2C_ISR_OVR|I2C_ISR_TIMEOUT)) return false;
    if (sr & mask) return true;
  }
  return false;
}
uint32_t calendar() {
  constexpr uint32_t address = 0x68u << 1;
  uint8_t data[16];
  if (I2C2->ISR & I2C_ISR_BUSY) return 0;
  I2C2->ICR = I2C_ICR_STOPCF | I2C_ICR_NACKCF;
  I2C2->CR2 = address | I2C_CR2_START | (1u << I2C_CR2_NBYTES_Pos);
  if (!waitI2C(I2C_ISR_TXIS)) return 0;
  I2C2->TXDR = 0;
  if (!waitI2C(I2C_ISR_TC)) return 0;
  I2C2->CR2 = address | I2C_CR2_START | I2C_CR2_RD_WRN | I2C_CR2_AUTOEND |
              (sizeof(data) << I2C_CR2_NBYTES_Pos);
  for (auto &b : data) {
    if (!waitI2C(I2C_ISR_RXNE)) return 0;
    b = I2C2->RXDR;
  }
  if (!waitI2C(I2C_ISR_STOPF)) return 0;
  I2C2->ICR = I2C_ICR_STOPCF;
  return b1::calendar(data, data[15]);
}

static void initCounter(TIM_TypeDef *timer) {
  timer->CR1 = 0;
  timer->ARR = UINT32_MAX;
  timer->PSC = 0;
  timer->CCMR1 = TIM_CCMR1_CC1S_0 | TIM_CCMR1_IC1F; // Filtered direct TI1.
  timer->CCER = 0;                                 // Rising edge only.
  timer->SMCR = TIM_SMCR_SMS_0 | TIM_SMCR_SMS_1 | TIM_SMCR_SMS_2 |
                TIM_SMCR_TS_2 | TIM_SMCR_TS_0;    // 00101 = TI1FP1.
  timer->EGR = TIM_EGR_UG;
  timer->CR1 = TIM_CR1_CEN;
}

static void route(unsigned n, uint32_t port) {
  const unsigned offset=(n%4)*8;
  EXTI->EXTICR[n/4] = (EXTI->EXTICR[n/4] & ~(15u<<offset)) | (port<<offset);
  IRQn_Type irqNum=IRQn_Type(int(EXTI0_IRQn)+int(n));
  NVIC_SetPriority(irqNum,1);
  NVIC_EnableIRQ(irqNum);
}
static void initEdges() {
  EXTI->IMR1 &= ~(risingMask | fallingMask);
  route(1,1); route(2,1); route(4,3); route(7,3); route(8,2);
  route(10,0); route(11,3); route(14,3); route(15,3);
  EXTI->RTSR1 = risingMask;
  EXTI->FTSR1 = fallingMask;
  EXTI->RPR1 = risingMask;
  EXTI->FPR1 = fallingMask;
  EXTI->IMR1 |= risingMask | fallingMask;
}

static void onEdge() {
  uint32_t up = EXTI->RPR1 & risingMask, down = EXTI->FPR1 & fallingMask;
  if (!(up|down)) return;
  drop();
  if (down & railMask) runOk.drive(false);
  edges |= up | down;
  EXTI->RPR1 = up;
  EXTI->FPR1 = down;
  __DSB();
}

uint32_t consume() {
  Critical guard;
  uint32_t saved=edges; edges=0;
  return saved;
}

bool checks() {
  return (RCC->CR & RCC_CR_HSIDIVF) && (FLASH->ACR & FLASH_ACR_LATENCY) &&
      !(RCC->CFGR1 & RCC_CFGR1_SWS) &&
      !(RCC->CFGR2 & (RCC_CFGR2_HPRE|RCC_CFGR2_PPRE1|RCC_CFGR2_PPRE2)) &&
      (RCC->CR & RCC_CR_HSIDIV) == RCC_CR_HSIDIV_0 &&
      !(RAMCFG_SRAM2->ISR & (RAMCFG_ISR_SEDC|RAMCFG_ISR_DED));
}

bool setup() {
  RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOBEN | RCC_AHB2ENR_GPIOCEN |
                  RCC_AHB2ENR_GPIODEN | RCC_AHB2ENR_GPIOEEN;
  RCC->AHB1ENR |= RCC_AHB1ENR_RAMCFGEN;
  RCC->APB1LENR |= RCC_APB1LENR_UART4EN | RCC_APB1LENR_UART5EN | RCC_APB1LENR_USART6EN |
                   RCC_APB1LENR_I2C2EN | RCC_APB1LENR_TIM2EN | RCC_APB1LENR_TIM5EN;
  RCC->APB2ENR |= RCC_APB2ENR_SPI4EN;
  __DSB();
  inhibit();
  permit.output(false); alarm.output(false); runOk.output(false); wd.output(false);
  RCC->CR = (RCC->CR & ~RCC_CR_HSIDIV) | RCC_CR_HSIDIV_0;
  __DSB();
  for (unsigned i=0; !(RCC->CR & RCC_CR_HSIDIVF); ++i) if (i>=10000) return false;
  if (!checks()) return false;
  SCB->CCR |= SCB_CCR_DIV_0_TRP_Msk;
  if (SysTick_Config(hz/1000)) return false;
  NVIC_SetPriority(SysTick_IRQn,2);
  IWDG->KR=0xcccc; IWDG->KR=0x5555;
  IWDG->PR=0; IWDG->RLR=1599;  // About 200 ms at nominal 32 kHz LSI.
  uint64_t start=millis();
  while (IWDG->SR & (IWDG_SR_PVU|IWDG_SR_RVU)) if (millis()-start>10) return false;
  IWDG->KR=0xaaaa; IWDG->KR=0;
  run.input(); ready.input(); fault.input(); holder.input(); arm.input(); end.input();
  coil.input(); field.input(); logic.input(); aux.input(); k1.input(); k2.input(); wdFault.input();
  initEdges();
  piece.alternate(1); reject.alternate(2);
  initCounter(TIM2); initCounter(TIM5);
  qrTx.alternate(8); qrRx.alternate(8,1);
  nfcTx.alternate(7); nfcRx.alternate(7,1);
  modemTx.alternate(8); modemRx.alternate(8,1);
  qr.setup(UART4,UART4_IRQn,9600);
  nfc.setup(USART6,USART6_IRQn,115200);
  modem.setup(UART5,UART5_IRQn,9600);
  GPIOB->OTYPER |= bit(10)|bit(12);
  rtcScl.alternate(4); rtcSda.alternate(4);
  I2C2->TIMINGR=(3u<<28)|(9u<<20)|(2u<<16)|(39u<<8)|39u;
  I2C2->CR1=I2C_CR1_PE;
  initSPI();
  return checks() && !permit.high() && !alarm.high() && !runOk.high() &&
      framCs.high() && flashCs.high();
}
} // namespace hw

extern "C" void SysTick_Handler() { ++hw::ticks; }
extern "C" void UART4_IRQHandler() { hw::qr.irq(); }
extern "C" void USART6_IRQHandler() { hw::nfc.irq(); }
extern "C" void UART5_IRQHandler() { hw::modem.irq(); }
#define VETO_IRQ(N) extern "C" void EXTI##N##_IRQHandler() { hw::onEdge(); }
VETO_IRQ(1) VETO_IRQ(2) VETO_IRQ(4) VETO_IRQ(7) VETO_IRQ(8)
VETO_IRQ(10) VETO_IRQ(11) VETO_IRQ(14) VETO_IRQ(15)
