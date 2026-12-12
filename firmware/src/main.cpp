#include "config.hpp"
#include "contact.hpp"
#include "radio.hpp"
#include "readers.hpp"
#include "rtc.hpp"
#include "station.hpp"
#include "store.hpp"
#include <Arduino.h>
#include <Wire.h>
#include <esp_timer.h>
#include <mbedtls/sha256.h>

namespace {
using namespace b1;
constexpr int runPin = 4, readyPin = 5, faultPin = 6, holderPin = 7;
constexpr int piecePin = 15, rejectPin = 16, endPin = 17, armPin = 18;
constexpr int permitPin = 13, alarmPin = 14;
constexpr uint8_t rtcAddress = 0x68;

Station station(stationId, streamEpoch, allowContacts);
FlashStore storage;
Journal<FlashStore> journal(storage);
Scanner scanner;
Badge badge;
Clock rtc;
Radio radio;
bool scannerReady = false, rtcBus = false, bound = false;
volatile uint32_t holderBreaks = 0;

struct Counter {
  volatile uint32_t count = 0, last = 0;
  uint32_t sampled = 0;
  void IRAM_ATTR pulse() {
    uint32_t us = esp_timer_get_time();
    if (us - last >= 5000) {
      last = us;
      ++count;
    }
  }
  uint32_t delta() {
    const uint32_t current = count;
    const uint32_t difference = current - sampled;
    sampled = current;
    return difference;
  }
} pieces, rejects;

void IRAM_ATTR onPiece() { pieces.pulse(); }
void IRAM_ATTR onReject() { rejects.pulse(); }
void IRAM_ATTR onRelease() { ++holderBreaks; }

Contact run, ready, holder, arm;

bool readRegisters(uint8_t reg, uint8_t *out, size_t n) {
  Wire.beginTransmission(rtcAddress);
  Wire.write(reg);
  if (Wire.endTransmission(false) || Wire.requestFrom(rtcAddress, n) != n) return false;
  for (size_t i = 0; i < n; ++i) out[i] = Wire.read();
  return true;
}

uint32_t utcNow(uint32_t now) {
  static uint32_t due = 0, value = 0;
  if (int32_t(now - due) < 0) return value;
  due = now + 250;
  uint8_t regs[7], status;
  value = 0;
  if (rtcBus && readRegisters(0, regs, sizeof(regs)) && readRegisters(15, &status, 1))
    value = rtc.observe(calendar(regs, status), now, journal.state().timeFloor);
  return value;
}

// Native USB clock setup is available exclusively on the stock, unbound bench image.
void serviceClock() {
  static char digits[14];
  static unsigned n = 0;
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') {
      if (n == sizeof(digits)) {
        uint8_t values[7], status;
        for (unsigned i = 0; i < 7; ++i)
          values[i] = (digits[i * 2] - '0') * 16 + digits[i * 2 + 1] - '0';
        if (rtcBus && calendar(values, 0) && readRegisters(15, &status, 1)) {
          Wire.beginTransmission(rtcAddress);
          Wire.write(0);
          Wire.write(values, sizeof(values));
          if (!Wire.endTransmission()) {
            Wire.beginTransmission(rtcAddress);
            Wire.write(15);
            Wire.write(status & 0x7f);
            if (!Wire.endTransmission()) Serial.println("RTC set, verify UTC");
          }
        }
      }
      n = 0;
    } else if (ch >= '0' && ch <= '9' && n < sizeof(digits)) digits[n++] = ch;
    else n = sizeof(digits) + 1;
  }
}

bool digest(const uint8_t *data, size_t size, char *out) {
  uint8_t hash[32];
  if (mbedtls_sha256_ret(data, size, hash, 0)) return false;
  hex(hash, sizeof(hash), out);
  return true;
}

uint32_t identify(const uint8_t *uid, size_t n) {
  char hash[65];
  if (!digest(uid, n, hash)) return 0;
  for (const Rule &r : rules) if (!std::strcmp(hash, r.uidDigest)) return r.person;
  return 0;
}

uint32_t ticket(const char *token) {
  char hash[65];
  if (!digest(reinterpret_cast<const uint8_t *>(token), 36, hash)) return 0;
  for (const Rule &r : rules) if (!std::strcmp(hash, r.ticketDigest)) return r.order;
  return 0;
}

bool permits(uint32_t person, uint32_t order, uint32_t utc) {
  if (!person || !utc) return false;
  for (const Rule &r : rules) {
    if (r.person == person && (!order || order == r.order) && utc >= r.start && utc < r.until)
      return true;
  }
  return false;
}

// GM60 protocol and encoding only. Do not restore vendor defaults.
bool setupScanner() {
  constexpr uint8_t settings[][2] = {{0x0d, 0x3c}, {0x60, 0x80}, {0x1a, 0x40},
                                     {0x03, 0x02}, {0x2c, 0x02}};
  delay(1200);
  for (const auto &setting : settings) {
    while (Serial0.available()) Serial0.read();
    uint8_t cmd[] = {0x7e, 0, 8, 1, 0, setting[0], setting[1], 0xab, 0xcd};
    Serial0.write(cmd, sizeof(cmd));
    const uint32_t start = millis();
    while (Serial0.available() < 7 && millis() - start < 300) delay(2);
    if (Serial0.available() < 7 || Serial0.read() != 2 || Serial0.read() != 2) return false;
    for (unsigned i = 0; i < 5; ++i) Serial0.read();
  }
  return true;
}

Inputs sample(uint32_t now, uint32_t breaks) {
  static bool wasHeld = false;
  static uint32_t observed = 0;
  Inputs in;
  in.run = run.sample(digitalRead(runPin) == LOW, now);
  in.ready = ready.sample(digitalRead(readyPin) == LOW, now, true);
  in.fault = digitalRead(faultPin) == LOW;
  in.end = digitalRead(endPin) == LOW;
  in.armRaw = digitalRead(armPin) == LOW;
  in.holderRaw = digitalRead(holderPin) == LOW;
  in.arm = arm.sample(in.armRaw, now, true);
  in.holder = holder.sample(in.holderRaw, now, true) && observed == breaks;
  observed = breaks;
  if (wasHeld != in.holder) {
    badge.invalidate(now);
    scanner.reset();
    wasHeld = in.holder;
  }
  in.pieces = pieces.delta();
  in.rejects = rejects.delta();
  in.utc = utcNow(now);
  const uint32_t uid = badge.tick(Serial1, now, identify);
  in.person = in.holder ? uid : 0;
  const bool accepting = scannerReady && in.person && station.operatorId() == in.person &&
                         !station.workOrder();
  if (!accepting) scanner.reset();
  for (int i = 0; i < 96 && Serial0.available(); ++i) {
    uint8_t b = Serial0.read();
    if (accepting && scanner.feed(b, now)) in.scan = ticket(scanner.token);
  }
  in.policy = permits(in.person, in.scan ? in.scan : station.workOrder(), in.utc);
  return in;
}

void showStatus(uint32_t now, const Inputs &in) {
  static uint32_t next = 0;
  if (!Serial || int32_t(now - next) < 0) return;
  next = now + 5000;
  Serial.printf("B1 station=%u utc=%lu gm60=%u badge=%u order=%u grant=%u journal=%u pending=%lu\n",
                unsigned(stationId), static_cast<unsigned long>(in.utc), unsigned(scannerReady),
                unsigned(in.person != 0), unsigned(station.workOrder() != 0),
                unsigned(station.permission()), unsigned(journal.healthy()),
                static_cast<unsigned long>(journal.state().last - journal.state().retired));
}
}  // namespace

/// Bring up the station with both contacts open, even during peripheral initialization.
void setup() {
  using namespace b1;
  for (int pin : {permitPin, alarmPin}) {
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  for (int pin : {runPin, readyPin, faultPin, holderPin, piecePin, rejectPin, endPin, armPin})
    pinMode(pin, INPUT);
  attachInterrupt(piecePin, onPiece, FALLING);
  attachInterrupt(rejectPin, onReject, FALLING);
  attachInterrupt(holderPin, onRelease, RISING);
  Serial.begin(115200);  // Native USB CDC. No diagnostic traffic on any reader UART.
  Serial0.begin(9600, SERIAL_8N1, 2, 1);
  Serial1.begin(115200, SERIAL_8N1, 41, 42);
  if (allowRadio) Serial2.begin(9600, SERIAL_8N1, 39, 40);
  rtcBus = Wire.begin(47, 21, 100000);
  Wire.setTimeOut(5);
  scannerReady = setupScanner();
  if (stationId && storage.begin() && journal.begin(stationId, streamEpoch)) {
    Inputs in = sample(millis(), holderBreaks);
    in.run = digitalRead(runPin) == LOW;
    run.prime(in.run, millis());
    in.holder = digitalRead(holderPin) == LOW;
    in.ready = digitalRead(readyPin) == LOW;
    station.captureBoot(in);
    bound = journal.append(station.packet(Boot, in, 0, journal.state().active != 0));
    if (allowRadio && bound) radio.begin(millis(), esp_random());
  }
  enableLoopWDT();
}

/// Keep field logic independent of radio availability and the USB console.
void loop() {
  using namespace b1;
  if (!stationId) serviceClock();
  const uint32_t now = millis(), breaks = holderBreaks;
  static bool lateVeto = false;
  Inputs in = sample(now, breaks);
  in.fault = in.fault || lateVeto;
  lateVeto = false;
  auto emit = [](const Packet &p) { return bound && journal.append(p); };
  const bool permittedBefore = station.permission();
  auto drive = [breaks, permittedBefore](bool high) {
    if (high && ((!permittedBefore && !digitalRead(runPin)) || holderBreaks != breaks ||
                 digitalRead(holderPin) || digitalRead(readyPin) ||
                 !digitalRead(faultPin) || !digitalRead(endPin))) {
      high = false;
      lateVeto = true;  // Prevent a permissive from returning after a transient during a write.
    }
    digitalWrite(permitPin, high && allowContacts ? HIGH : LOW);
  };
  if (bound) station.tick(in, now, journal.admitting(), emit, drive);
  else drive(false);
  digitalWrite(alarmPin, allowContacts && (!bound || !scannerReady || !in.utc ||
               !journal.admitting() || station.attention()) ? HIGH : LOW);
  if (allowRadio && bound)
    radio.tick(Serial2, now, journal, station.packet(Heartbeat, in, journal.state().last));
  showStatus(now, in);
  delay(1);
}
