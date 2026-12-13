#pragma once
#include "journal.hpp"
#include "modem.hpp"

namespace b2 {
/// Persistent local production telemetry. Disabled RF is the shipping default.
template<class Bus, uint32_t Slots = 131008, uint32_t Stage = 4096>
class Data : public Journal<Bus, Slots, Stage> {
  using Log = Journal<Bus, Slots, Stage>;
  Bus &io;
  const bool rf;
  Modem<Bus> modem;
  bool inhibited = false, pendingBoot = false;
  b1::Packet delayed{};

public:
  explicit Data(Bus &bus, bool rfEnabled = false)
    : Log(bus), io(bus), rf(rfEnabled), modem(bus) {}

  /// Drain an intact queue at boot, even if no space remains for a BOOT event.
  bool begin(uint8_t station, uint32_t epoch) {
    inhibited = pendingBoot = false;
    if (!Log::begin(station, epoch)) return false;
    const auto start = io.now();
    if (rf) modem.begin(start, uint32_t(start) ^ epoch ^ station * 137771u);
    return true;
  }

  /// A full queue must not suppress receipt processing or hide an interruption.
  bool append(const b1::Packet &p) {
    if (inhibited) return false;
    if (Log::append(p)) return true;
    if (Log::healthy() && p[1] == b1::Boot) {
      delayed = p;
      delayed[2] |= b1::Uncertain | b1::FaultFlag;
      b1::put(&delayed[12], 0);
      inhibited = pendingBoot = true;
    }
    return false;
  }
  bool admitting() const { return !inhibited && Log::admitting(); }

  /// Call on every scan, including during an application inhibit or a full queue.
  void tick(uint64_t ms, const b1::Packet &heartbeat) {
    if (!Log::healthy()) return;
    if (pendingBoot && Log::append(delayed)) pendingBoot = false;
    if (rf && Log::healthy()) {
      b1::Packet live = heartbeat;
      if (inhibited) live[2] = uint8_t((live[2] | b1::FaultFlag | b1::Recovery) & ~b1::Permission);
      modem.poll(ms, *this, live);
    }
    Log::service(ms);
  }
};
} // namespace b2
