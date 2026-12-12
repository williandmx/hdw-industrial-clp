#pragma once
#include <cstdint>

namespace b1 {
struct Rule {
  const char *uidDigest;
  const char *ticketDigest;
  uint32_t person, order, start, until;
};

#ifdef B1_COMMISSIONED
#include "config.local.h"
#else
constexpr uint8_t stationId = 0;
constexpr uint32_t streamEpoch = 0;
constexpr bool allowContacts = false;
constexpr bool allowRadio = false;
constexpr Rule rules[] = {{"", "", 0, 0, 0, 0}};
#endif
}  // namespace b1
