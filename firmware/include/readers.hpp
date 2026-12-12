#pragma once
#include <cstdint>
#include <cstring>

namespace b1 {
/// One GM60 binary response. Desynchronize on bad/truncated frames until a quiet gap.
class Scanner {
  uint8_t n = 0;
  uint32_t first = 0, last = 0;
  bool discard = false;
public:
  char token[37]{};
  /// Drop any partial record when identity or contact state changes.
  void reset() { n = 0; discard = false; }
  /// Accept WO1- and exactly 32 uppercase hex digits in a 04 00 24 frame.
  bool feed(uint8_t b, uint32_t now) {
    if (now - last > 100) reset();
    last = now;
    if (discard) return false;
    if (!n) first = now;
    constexpr uint8_t prefix[] = {4, 0, 36, 'W', 'O', '1', '-'};
    if (now - first > 500 || (n < sizeof(prefix) ? b != prefix[n] :
        !((b >= '0' && b <= '9') || (b >= 'A' && b <= 'F')))) {
      discard = true;
      return false;
    }
    if (n >= 3) token[n - 3] = char(b);
    if (++n != 39) return false;
    discard = true;
    return true;
  }
};

/// PN532 UART normal frames. Reject extended frames, NACKs and invalid checksums.
class PnFrame {
  uint8_t buf[96]{};
  unsigned n = 0;
public:
  enum Result { More, Acknowledged, Response, Invalid };
  /// Reset framing before a new request.
  void reset() { n = 0; }
  /// Read one byte. Call only while an issued command is pending.
  Result feed(uint8_t b) {
    if (n >= sizeof(buf)) return Invalid;
    buf[n++] = b;
    if (n <= 3) return b == (n == 3 ? 0xff : 0) ? More : Invalid;
    if (n < 5) return More;
    const unsigned len = buf[3];
    if (!len && buf[4] == 0xff) {
      if (n < 6) return More;
      n = 0;
      return b ? Invalid : Acknowledged;
    }
    if (len < 2 || len + 7 > sizeof(buf) || uint8_t(len + buf[4])) return Invalid;
    if (n < len + 7) return More;
    uint8_t sum = 0;
    for (unsigned i = 5; i < n - 1; ++i) sum += buf[i];
    return !sum && !b && buf[5] == 0xd5 ? Response : Invalid;
  }
  /// Return the echoed response code after Response.
  uint8_t code() const { return buf[6]; }
  /// Extract exactly one Type A UID. A second target is ambiguous.
  size_t uid(uint8_t *out) const {
    if (code() != 0x4b || buf[3] < 12 || buf[7] != 1 || buf[8] != 1) return 0;
    const unsigned len = buf[12];
    if ((len != 4 && len != 7 && len != 10) || buf[3] < len + 8) return 0;
    std::memcpy(out, buf + 13, len);
    return len;
  }
};

/// Nonblocking HSU initiator. Only an acknowledged poll supplies live evidence.
class Badge {
  enum Phase { Wake, Sam, Retry, Poll } phase = Wake;
  PnFrame frame;
  bool waiting = false, ack = false;
  uint32_t due = 0, issued = 0, verified = 0;
  uint32_t person = 0;

  void restart(uint32_t now) {
    person = 0;
    waiting = false;
    phase = Wake;
    due = now + 300;
  }

  template<class Port>
  void issue(Port &port, const uint8_t *body, uint8_t len, uint32_t now) {
    uint8_t buf[24]{0, 0, 0xff, len, uint8_t(0 - len)};
    uint8_t sum = 0;
    for (unsigned i = 0; i < len; ++i) {
      buf[i + 5] = body[i];
      sum += body[i];
    }
    buf[5 + len] = uint8_t(0 - sum);
    frame.reset();
    ack = false;
    waiting = true;
    issued = now;
    port.write(buf, len + 7);
  }

public:
  /// Clear prior evidence and any outstanding poll on removal/insertion.
  void invalidate(uint32_t now) { restart(now); }
  /// Service bounded UART work. The lookup resolves a physical UID locally.
  template<class Port, class Lookup>
  uint32_t tick(Port &port, uint32_t now, Lookup lookup) {
    if (waiting && now - issued >= 220) restart(now);
    for (int budget = 96; budget && port.available(); --budget) {
      uint8_t b = port.read();
      if (!waiting) continue;
      auto result = frame.feed(b);
      if (result == PnFrame::More) continue;
      if (result == PnFrame::Acknowledged && !ack) { ack = true; continue; }
      if (result != PnFrame::Response || !ack) { restart(now); continue; }
      waiting = false;
      due = now;
      if (phase == Sam && frame.code() == 0x15) phase = Retry;
      else if (phase == Retry && frame.code() == 0x33) phase = Poll;
      else if (phase == Poll && frame.code() == 0x4b) {
        uint8_t uid[10];
        const size_t size = frame.uid(uid);
        person = size ? lookup(uid, size) : 0;
        verified = now;
        due = issued + 250;
      } else restart(now);
    }
    if (!waiting && int32_t(now - due) >= 0) {
      constexpr uint8_t wake[] = {0x55, 0x55, 0, 0, 0};
      constexpr uint8_t sam[] = {0xd4, 0x14, 1, 0x14, 0};
      constexpr uint8_t retry[] = {0xd4, 0x32, 0x05, 0xff, 1, 0};
      constexpr uint8_t poll[] = {0xd4, 0x4a, 2, 0};
      switch (phase) {
        case Wake: port.write(wake, sizeof(wake)); phase = Sam; due = now + 20; break;
        case Sam: issue(port, sam, sizeof(sam), now); break;
        case Retry: issue(port, retry, sizeof(retry), now); break;
        case Poll: issue(port, poll, sizeof(poll), now); break;
      }
    }
    if (now - verified >= 750) person = 0;
    return person;
  }
};
}  // namespace b1
