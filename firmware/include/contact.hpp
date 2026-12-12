#pragma once
#include <cstdint>

namespace b1 {
/// Debounce in asserted-signal space. Immediate release is available for veto inputs.
class Contact {
  bool previous = false, stable = false;
  uint32_t changed = 0;
public:
  /// Retain an asserted RUN observed on reset until a stable stop is observed.
  void prime(bool raw, uint32_t now) {
    previous = stable = raw;
    changed = now;
  }
  /// Provide the raw asserted value separately to decisions requiring physical clearance.
  bool sample(bool raw, uint32_t now, bool immediateOff = false) {
    if (raw != previous) {
      previous = raw;
      changed = now;
    }
    if ((!raw && immediateOff) || now - changed >= 10) stable = raw;
    return stable;
  }
};
}  // namespace b1
