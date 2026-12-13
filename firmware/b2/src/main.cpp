#include "authority.hpp"
#include "board.hpp"
#include "data/data.hpp"
#include "policy.hpp"
#include "readers2.hpp"

namespace {
using namespace b2;
#ifdef B2_LOAD_FIXTURE
constexpr bool contacts = true;
#else
constexpr bool contacts = false;
#endif
#ifdef B2_TEST_NETWORK
constexpr bool radio = true;
#else
constexpr bool radio = false;
#endif
static_assert(!(radio || contacts) || !synthetic, "A private fixture profile is required");

static_assert(!reviewedUTC || (!contacts && !radio), "Service clock build must remain offline and inert");

/// SWD observability only. No remote register can issue an operational request.
struct Counters {
  uint32_t reset, phase, scans, slowest, clock, state, produced, rejected;
  uint32_t stored, sent, retired, lastEdge, coalesced, recognizedTickets, durableUTC;
};
} // namespace
extern "C" {
volatile Counters b2_diagnostics{};
}

namespace {
hw::Bus bus;
Data<hw::Bus> data(bus,radio);
Station station(stationId,streamEpoch);
Clock rtc(reviewedUTC);
Ticket scanner;
Credential badge;
ScannerProfile gm60;
Meter total, scrap;
bool started=false, identified=false;

struct Outputs {
  Stable delayed1, delayed2;
  uint64_t now() const { return hw::millis(); }
  void drop() { hw::drop(); }
  bool healthy() const { return data.healthy(); }
  bool admitting() const { return started && data.admitting() && hw::runOk.high(); }
  bool append(const b1::Packet &p) { return data.append(p); }
  bool retain(const b1::Packet &p) { return data.retain(p); }
  bool feedback(uint64_t ms) {
    const bool a = delayed1.test(hw::permit.high() != hw::k1.high(),ms,45);
    const bool b = delayed2.test(hw::alarm.high() != hw::k2.high(),ms,45);
    return !(a || b);
  }
  bool apply(bool p, bool a, const Scan &s, bool running) {
    hw::Critical guard;
    const bool ok = hw::contactOK() && hw::runOk.high() && !hw::latched();
    if (p && (!ok || hw::end.high() || !hw::holder.high() || !hw::ready.high() ||
        hw::fault.high() || (!running && hw::run.high()) || hw::k2.high() ||
        (contacts && !hw::permit.high() && hw::k1.high()) ||
        hw::nfc.invalid() || hw::qr.invalid() || !rtc.utc(now()) ||
        now() - s.now > Station::maxGap || now() - s.evidenceAt >= Station::maxEvidence))
      return false;
    if constexpr (contacts) {
      hw::permit.drive(p && ok);
      hw::alarm.drive(a && !p && ok && !hw::k1.high());
      if (p && (!hw::permit.high() || hw::latched())) return false;
    } else {
      (void)a;
      drop();
    }
    return true;
  }
} io;

uint32_t person(const uint8_t *uid, size_t n) { return lookup(uid,n,false); }
uint32_t ticket(const char *text) {
  return lookup(reinterpret_cast<const uint8_t *>(text),36,true);
}

Scan acquire(uint64_t ms) {
  Scan s;
  s.now=ms;
  uint32_t edges = hw::consume();
  if (edges) b2_diagnostics.lastEdge = edges;
  s.power=hw::powered() && !(edges & hw::railMask);
  s.trip=hw::wdFault.high() || (edges & hw::bit(7));
  s.run=hw::run.high();
  s.held=hw::holder.high() && !(edges & hw::bit(8));
  s.ready=hw::ready.high() && !(edges & hw::bit(1));
  s.fault=hw::fault.high() || (edges & hw::bit(10));
  s.arm=hw::arm.high();
  s.end=hw::end.high() || (edges & hw::bit(2));
  const int p=total.step(hw::piece.high(),TIM2->CNT,ms);
  const int r=scrap.step(hw::reject.high(),TIM5->CNT,ms);
  s.measuring=total.busy() || scrap.busy();
  s.piece=p>0; s.reject=r>0; s.meterFault=p<0 || r<0;
  b2_diagnostics.produced+=s.piece;
  b2_diagnostics.rejected+=s.reject;
  static uint64_t nextRTC=0;
  if (!rtc.bad() && ms>=nextRTC) {
    nextRTC=ms+200;
    rtc.observe(hw::calendar(),ms,data.floor());
  }
  s.utc=rtc.utc(ms);
  gm60.service(hw::qr,ms);
  // The synthetic ID check is possible with JP1 absent. No policy or output
  // action may consume this evidence because storage initialization is excluded.
  const bool cardPower = synthetic
      ? hw::field.high() && hw::logic.high() && hw::aux.high()
      : s.power && !s.trip;
  badge.step(hw::nfc,s.held && cardPower,ms,person);
  s.person=badge.current();
  s.evidenceAt=badge.stamp();
  s.readers=gm60.ready();
  if (s.readers) {
    bool accept=s.person && (synthetic ||
                  (station.wantsQR() && station.operatorId()==s.person));
    s.ticket=scanner.step(hw::qr,accept,ms,ticket);
    if (s.ticket) ++b2_diagnostics.recognizedTickets;
  }
  s.policy=permits(s.person,s.ticket?s.ticket:station.workOrder(),s.utc);
  return s;
}

bool late=false;
bool mismatch=false;
bool signal=false;
uint64_t toggle=0;

void verify(const Scan &s, bool afterDecision=true) {
  const uint64_t now=hw::millis();
  mismatch |= !io.feedback(now);
  late |= now-s.now > Station::maxGap;
  const bool eccOff=FLASH->OPTSR2_CUR & FLASH_OPTSR2_SRAM2_ECC;
  if (late || mismatch || !hw::checks() || (contacts && eccOff) ||
      (started && !data.healthy()) ||
      (afterDecision && station.granted() && (hw::latched() || !hw::contactOK() || !rtc.utc(now)))) {
    station.inhibit(io);
    hw::inhibit();
  }
}

void supervise(const Scan &s) {
  verify(s);
  const uint64_t after=hw::millis();
  const uint32_t elapsed=uint32_t(after-s.now);
  if (elapsed>b2_diagnostics.slowest) b2_diagnostics.slowest=elapsed;
  const bool ecc=!(FLASH->OPTSR2_CUR & FLASH_OPTSR2_SRAM2_ECC);
  const bool valid=!reviewedUTC && hw::checks() && (!contacts || ecc) && !late && !mismatch &&
       !station.locked() && started && data.healthy() && s.power && s.readers && s.utc &&
       !s.meterFault;
  // The interlock fault cannot suppress heartbeat, otherwise manual recovery deadlocks.
  {
    hw::Critical guard;
    if (valid && hw::powered() && !(hw::latched() & hw::railMask)) {
      if (after-toggle>=50) {
        toggle=after; signal=!signal;
        hw::wd.drive(signal);
      }
      hw::runOk.drive(true);
    } else {
      hw::inhibit();
      hw::wd.drive(false); signal=false; toggle=after;
    }
  }
  b2_diagnostics.scans++;
  b2_diagnostics.phase=uint32_t(station.phase());
  b2_diagnostics.clock=s.utc;
  b2_diagnostics.durableUTC=data.floor();
  b2_diagnostics.stored=data.last();
  b2_diagnostics.sent=data.sent();
  b2_diagnostics.retired=data.retired();
  b2_diagnostics.coalesced=data.coalesced();
  b2_diagnostics.state=unsigned(started) | (unsigned(s.power)<<1) | (unsigned(s.trip)<<2) |
      (unsigned(s.readers)<<3) | (unsigned(hw::runOk.high())<<4) | (unsigned(ecc)<<5) |
      (unsigned(station.locked())<<6) | (unsigned(mismatch)<<7) | (unsigned(late)<<8) |
      (unsigned(rtc.bad())<<9) | (unsigned(gm60.failed())<<10) | (unsigned(s.held)<<11) |
      (unsigned(station.granted())<<12) | (unsigned(data.healthy())<<13) |
      (unsigned(identified)<<14) | (unsigned(s.person!=0)<<15);
  // An explicit inhibit may be serviced for diagnostics and read-only queue drain.
  // Only the safety-independent external latch receives the qualified scan signal.
  IWDG->KR=0xaaaa;
}
} // namespace

extern "C" int main() {
  if (!hw::setup()) { hw::inhibit(); for (;;) __WFI(); }
  b2_diagnostics.reset=RCC->RSR;
  RCC->RSR |= RCC_RSR_RMVF;
  while (hw::millis()<550) { IWDG->KR=0xaaaa; __WFI(); }
  // The synthetic image must never enroll or overwrite real media.
  bool mounted=false;
  if constexpr (synthetic) {
    Memory<hw::Bus> probe(bus);
    identified=probe.recognize();
  } else {
    mounted=data.begin(stationId,streamEpoch);
    identified=mounted;
  }
  bool attempted=false;
  uint64_t previous=hw::millis();
  total.prime(TIM2->CNT,previous); scrap.prime(TIM5->CNT,previous);
  for (;;) {
    uint64_t ms=hw::millis();
    if (ms==previous) { __WFI(); continue; }
    if (ms-previous>Station::maxGap) { late=true; hw::inhibit(); }
    previous=ms;
    Scan s=acquire(ms);
    verify(s,false);
    // A heartbeat cannot advance the durable UTC floor. Wait for a proven
    // UTC before BOOT, or preserve the interruption with an uncertain date.
    if (mounted && !attempted && (s.utc || rtc.bad())) {
      attempted=true;
      started=data.append(station.packet(b1::Boot,s,data.recovered()));
    }
    if (started && !reviewedUTC && !station.locked()) station.step(s,io);
    else hw::inhibit();
    verify(s);
    if (attempted) data.tick(ms,station.packet(b1::Heartbeat,s));
    supervise(s);
  }
}
