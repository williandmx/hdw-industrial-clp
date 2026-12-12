#pragma once
#include <cstdint>

namespace b1 {
/// DS3231 UTC calendar in 24-hour mode. Zero denotes invalid/unknown time.
inline uint32_t calendar(const uint8_t *registers, uint8_t status) {
  if (status & 0x80) return 0;  // OSF latches oscillator stops.
  unsigned fields[7];
  for (unsigned i = 0; i < 7; ++i) {
    unsigned lo = registers[i] & 15, hi = registers[i] >> 4;
    if (lo > 9 || hi > 9) return 0;
    fields[i] = hi * 10 + lo;
  }
  const auto sec = fields[0], min = fields[1], hour = fields[2], weekday = fields[3];
  const auto day = fields[4], month = fields[5], year = fields[6];
  if (sec > 59 || min > 59 || hour > 23 || !weekday || weekday > 7 ||
      !month || month > 12 || !day) return 0;
  unsigned daysInMonth[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
  if (!(year % 4)) ++daysInMonth[1];
  if (day > daysInMonth[month - 1]) return 0;
  unsigned days = 365 * year + (year + 3) / 4 + day - 1;
  for (unsigned i = 1; i < month; ++i) days += daysInMonth[i - 1];
  return 946684800u + (((days * 24 + hour) * 60 + min) * 60 + sec);
}

/// Reject rollbacks, stopped clocks and readings older than prior committed events.
class Clock {
  uint32_t floor = 0, changed = 0;
public:
  /// Validate a fresh complete DS3231 reading against the durable time floor.
  uint32_t observe(uint32_t utc, uint32_t now, uint32_t durable) {
    if (!utc || utc < durable || utc < floor) return 0;
    if (utc > floor) {
      floor = utc;
      changed = now;
    }
    return now - changed < 2000 ? utc : 0;
  }
};
}  // namespace b1
