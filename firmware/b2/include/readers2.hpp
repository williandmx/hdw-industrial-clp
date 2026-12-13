#pragma once
#include "readers.hpp"   // B1 PN532 framing only. No B1 authority or polling code.
#include <cstdint>

namespace b2 {
/// Require silence at both frame boundaries, including after the last expected byte.
class Ticket {
  char data[37]{};
  uint64_t first = 0, last = 0;
  unsigned n = 0;
  bool enabled = false, discard = true;

  void acceptByte(uint8_t c, uint64_t now) {
    if (discard) return;
    if (!n) first = now;
    constexpr uint8_t head[] = {4,0,36,'W','O','1','-'};
    if (n >= 39 || now - first > 500 || (n && now - last > 100) ||
        (n < sizeof head ? c != head[n] : !((c >= '0' && c <= '9') ||
                                            (c >= 'A' && c <= 'F')))) {
      discard = true;
      return;
    }
    if (n >= 3) data[n-3] = char(c);
    ++n;
  }
 public:
  template<class Port, class Lookup>
  uint32_t step(Port &port, bool accepting, uint64_t now, Lookup lookup) {
    if (!accepting || !enabled || port.error()) {
      enabled = accepting;
      last = now;
      discard = true;
      n = 0;
    }
    unsigned budget = 96;
    while (budget-- && port.available()) {
      const int c = port.read();
      if (c < 0) discard = true;
      else acceptByte(uint8_t(c), now);
      last = now;
    }
    if (port.available() || port.error()) { discard = true; last = now; }
    if (!enabled || !port.quiet() || now - last <= 100) return 0;
    const bool complete = !discard && n == 39;
    discard = false;
    n = 0;
    if (!complete) return 0;
    last = now;
    discard = true;
    return lookup(data);
  }
};

/// Bounded start-up script for the GM60 binary 0x04 packet profile.
class ScannerProfile {
  uint8_t index = 0, bytes = 0;
  bool waiting = false, bad = false;
  uint64_t issued = 0;
 public:
  bool failed() const { return bad; }
  bool ready() const { return !bad && index == 5; }
  template<class Port>
  void service(Port &port, uint64_t now) {
    if (bad || ready()) return;
    if (port.error()) { bad = true; return; }
    for (unsigned i=0; i<16 && port.available(); ++i) {
      int b = port.read();
      if (!waiting || b < 0 || bytes >= 7 || (bytes < 2 && b != 2)) {
        bad = true; return;
      }
      ++bytes;
    }
    if (waiting && now - issued > 300) { bad = true; return; }
    if (waiting && bytes == 7 && now - issued > 40 && port.quiet()) {
      ++index; waiting = false;
    }
    if (ready() || waiting || !port.quiet() || now < 1200) return;
    constexpr uint8_t settings[][2] = {{0x0d,0x3c},{0x60,0x80},{0x1a,0x40},
                                       {0x03,0x02},{0x2c,0x02}};
    uint8_t cmd[] = {0x7e,0,8,1,0,settings[index][0],settings[index][1],0xab,0xcd};
    if (!port.write(cmd, sizeof(cmd))) bad = true;
    waiting = true; bytes = 0; issued = now;
  }
};

/// Poll only after a drained port and a quiet interval. Unsolicited bytes are never carried over.
class Credential {
  enum Phase { Wake, Sam, Retry, Poll } phase = Wake;
  b1::PnFrame parser;
  bool held = false, ack = false, waiting = false, complete = false;
  uint8_t frameBytes = 0, bodySize = 0;
  uint64_t issued = 0, quietSince = 0, due = 0, checked = 0;
  uint32_t person = 0;

  void clear(uint64_t now) {
    person = 0;
    phase = Wake; parser.reset();
    ack = waiting = complete = false;
    due = now + 250;
    quietSince = now;
  }
  template<class Port>
  void send(Port &port, uint64_t now, const uint8_t *cmd, unsigned n) {
    uint8_t tx[24]{0,0,255,uint8_t(n),uint8_t(-n)};
    if (n > sizeof(tx)-7 || !port.quiet()) { clear(now); return; }
    for (unsigned i=0; i<n; ++i) { tx[5+i] = cmd[i]; tx[5+n] -= cmd[i]; }
    if (!port.write(tx,n+7)) { clear(now); return; }
    parser.reset(); ack = complete = false; frameBytes = 0;
    waiting = true; issued = now;
  }
 public:
  uint64_t stamp() const { return checked; }
  uint32_t current() const { return person; }
  template<class Port, class Lookup>
  void step(Port &port, bool present, uint64_t now, Lookup lookup) {
    if (present != held || !present || port.error() || (waiting && now - issued >= 220)) {
      held = present;
      clear(now);
    }
    if (now - checked >= 500) person = 0;
    for (unsigned budget = 96; budget && port.available(); --budget) {
      int c = port.read();
      quietSince = now;
      if (c < 0 || !waiting || complete || !port.sent()) { clear(now); continue; }
      if (ack && ++frameBytes == 4) bodySize=uint8_t(c);
      auto result = parser.feed(uint8_t(c));
      if (result == b1::PnFrame::More) continue;
      if (result == b1::PnFrame::Acknowledged && !ack) { ack = true; continue; }
      if (result != b1::PnFrame::Response || !ack) { clear(now); continue; }
      complete = true;
    }
    if (port.error() || port.available()) { clear(now); return; }
    if (!held || !port.quiet() || now - quietSince < 10) return;
    if (waiting && complete) {
      waiting = complete = false;
      due = now;
      if (phase == Sam && bodySize == 2 && parser.code() == 0x15) phase = Retry;
      else if (phase == Retry && bodySize == 2 && parser.code() == 0x33) phase = Poll;
      else if (phase == Poll && parser.code() == 0x4b) {
        uint8_t uid[10];
        size_t n = parser.uid(uid);
        // UID-only, single-target Type A profile. Reject any optional ATS or surplus data.
        person = n && bodySize == 8+n ? lookup(uid,n) : 0;
        checked = issued;  // Age the evidence from the query, not the parser's completion.
        due = issued + 250;
      } else clear(now);
    }
    if (waiting || now < due) return;
    constexpr uint8_t wake[] = {0x55,0x55,0,0,0};
    constexpr uint8_t sam[] = {0xd4,0x14,1,0x14,0};
    constexpr uint8_t retry[] = {0xd4,0x32,0x05,0xff,1,0};
    constexpr uint8_t poll[] = {0xd4,0x4a,2,0};
    switch (phase) {
      case Wake:
        if (!port.write(wake, sizeof wake)) { clear(now); return; }
        phase = Sam; due = now + 20; break;
      case Sam: send(port, now, sam, sizeof sam); break;
      case Retry: send(port, now, retry, sizeof retry); break;
      case Poll: send(port, now, poll, sizeof poll); break;
    }
  }
};
}  // namespace b2
