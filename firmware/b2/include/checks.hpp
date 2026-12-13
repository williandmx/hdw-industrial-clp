#pragma once
#include <cstdint>

namespace b2 {
/// Tracks a continuously observed level. An interruption restarts the interval.
class Stable {
  bool tracking = false;
  uint64_t since = 0;
 public:
  bool test(bool level, uint64_t now, uint32_t dwell) {
    if (!level) return tracking = false;
    if (!tracking) { tracking = true; since = now; }
    return now >= since && now - since >= dwell;
  }
  void reset() { tracking = false; }
};

/// Require a neutral window before an intentional press. Use one instance per workflow.
class Button {
  Stable released, pressed;
  bool qualified = false;
 public:
  void reset() { qualified = false; released.reset(); pressed.reset(); }
  bool edge(bool down, uint64_t now) {
    if (released.test(!down, now, 50)) qualified = true;
    if (!pressed.test(down, now, 50) || !qualified) return false;
    reset();
    return true;
  }
};

/// No enrollment until RTC cadence is observed. Latch invalid reads until a cold restart.
class Clock {
  const uint32_t reviewed;
  uint64_t firstMs = 0, changeMs = 0, readMs = 0;
  uint32_t first = 0, last = 0;
  bool proven = false, failed = false;
 public:
  explicit Clock(uint32_t reviewedUTC=0) : reviewed(reviewedUTC) {}
  bool bad() const { return failed; }
  uint32_t utc(uint64_t now) const {
    return proven && !failed && now >= readMs && now - readMs < 500 ? last : 0;
  }
  void observe(uint32_t value, uint64_t now, uint32_t durable) {
    if (failed) return;
    if (value < 946684800u || value >= 4102444800u || value < durable ||
        value < last || now < readMs || (last && now - readMs >= 500)) {
      failed = true;
      return;
    }
    if (!first) {
      // Long shutdowns need an independently checked UTC anchor in a local service image.
      if ((durable && value - durable > 43200 && !reviewed) ||
          (reviewed && (value < reviewed || value - reviewed > 300))) {
        failed = true;
        return;
      }
      first = value; firstMs = now;
    }
    if (value != last) changeMs = now;
    const uint64_t elapsed = now - firstMs;
    const uint64_t wall = uint64_t(value - first) * 1000;
    // Reject leaps and a stuck second, even after the 32-bit millis boundary.
    if (value - last > 1 && last) failed = true;
    if (elapsed > wall + 1500 || wall > elapsed + 1500 || now - changeMs > 1500)
      failed = true;
    if (elapsed >= 1500 && value > first) proven = true;
    // Limit dependence on internal oscillator drift, keep the previous second checks.
    if (elapsed >= 30000) { first = value; firstMs = now; }
    last = value;
    readMs = now;
  }
};

/// Reconcile a hardware edge counter with debounced levels. Reject ambiguous events.
class Meter {
  uint32_t previous = 0;
  bool high = false, pending = false, lowQualified = false, seen = false, consumed = false;
  uint64_t transition = 0, last = 0, edge = 0;
 public:
  void prime(uint32_t count, uint64_t now) {
    previous = count;
    high = pending = lowQualified = seen = consumed = false;
    transition = now;
  }
  bool busy() const { return high || pending; }
  // -1 forces a diagnostic veto. Re-arm only on an explicit reset with idle inputs.
  int step(bool raw, uint32_t counter, uint64_t now) {
    const uint32_t delta = counter - previous;
    previous = counter;
    if (delta > 1 || (delta && (!lowQualified || pending || consumed))) return -1;
    if (delta) { pending = true; edge = now; }
    if (raw != high) {
      if (raw && (!lowQualified || (seen && now - last < 80))) return -1;
      if (!raw) {
        if (!consumed) return -1;
        consumed = lowQualified = false;
      }
      transition = now;
      high = raw;
    }
    if (!high) {
      if (pending && now - edge > 4) return -1;
      if (!pending && now - transition >= 10) lowQualified = true;
    } else if (!consumed) {
      // TI1FP1 filtering and GPIO sampling may straddle a tick in either order.
      if (!pending && now - transition > 4) return -1;
      if (pending && now - transition >= 10) {
        pending = false;
        seen = consumed = true;
        last = transition;
        return 1;
      }
    }
    return 0;
  }
};
}  // namespace b2
