#pragma once
#include "wire.hpp"

namespace b1 {
/// Local integrity check only. Radio authenticity is supplied by the OTAA session.
inline uint32_t crc32(const uint8_t *p, size_t size) {
  uint32_t value = ~0u;
  for (size_t i = 0; i < size; ++i) {
    value ^= p[i];
    for (unsigned j = 0; j < 8; ++j)
      value = (value >> 1) ^ ((value & 1) ? 0xedb88320u : 0);
  }
  return ~value;
}

struct Cursor {
  uint32_t version = 2, station = 0, epoch = 0, last = 0, sent = 0, retired = 0;
  uint32_t active = 0, timeFloor = 0;
};

struct Slot {
  Packet packet;
  uint32_t check;
  uint8_t reserved[20];
  uint32_t commit;
};
static_assert(sizeof(Slot) == 64, "Flash geometry mismatch");

/// Circular journal. Store persists a checksummed NVS blob independently of data sectors.
template<class Store, uint32_t capacity = 65536>
class Journal {
  static constexpr uint32_t marker = 0xb1c0a117;
  static constexpr uint32_t sectorSlots = 64;
  static_assert(capacity > sectorSlots && capacity % sectorSlots == 0);
  Store &flash;
  Cursor c;
  bool ok = false;

  static uint32_t address(uint32_t seq) { return ((seq - 1) % capacity) * sizeof(Slot); }
  bool save() {
    if (!flash.sync(c)) ok = false;
    return ok;
  }
  bool valid(const Slot &s, uint32_t seq) const {
    const auto &p = s.packet;
    return s.commit == marker && p[0] == 2 && p[3] == c.station &&
           word(&p[4]) == c.epoch && word(&p[8]) == seq &&
           crc32(p.data(), p.size()) == s.check;
  }
  bool advance(const Packet &p) {
    c.last = word(&p[8]);
    if (p[1] == Open) c.active = 1;
    if (p[1] == End || p[1] == Boot) c.active = 0;
    if (word(&p[12]) > c.timeFloor) c.timeFloor = word(&p[12]);
    return save();
  }

public:
  explicit Journal(Store &store) : flash(store) {}

  /// Bind only virgin flash. Recover a committed record after a torn cursor update.
  bool begin(uint8_t station, uint32_t epoch) {
    ok = false;
    if (!station || station > 25 || !epoch) return false;
    if (!flash.load(c)) {
      if (!flash.virgin()) return false;
      c = Cursor{};
      c.station = station;
      c.epoch = epoch;
      if (!flash.sync(c)) return false;
    }
    if (c.version != 2 || c.station != station || c.epoch != epoch ||
        c.retired > c.sent || c.sent > c.last || c.last - c.retired > capacity - sectorSlots)
      return false;
    Slot s{};
    if (c.last && (!flash.read(address(c.last), s) || !valid(s, c.last))) return false;
    if (c.last == UINT32_MAX || !flash.read(address(c.last + 1), s)) return false;
    ok = true;
    if (valid(s, c.last + 1)) return advance(s.packet);
    // A torn body in a partly filled sector requires manual reconciliation.
    // At a sector boundary the old slot is re-erasable only after retirement.
    if (c.last % sectorSlots) {
      for (auto b : s.packet) if (b != 0xff) return ok = false;
      if (s.check != UINT32_MAX || s.commit != UINT32_MAX) return ok = false;
    }
    return true;
  }

  /// Report whether continued logging is possible.
  bool healthy() const { return ok && c.last < UINT32_MAX; }
  /// Reserve a complete future erase block plus an emergency close allowance.
  bool admitting() const { return healthy() && c.last - c.retired < (capacity - sectorSlots) * 9 / 10; }
  /// Read the durable stream metadata.
  const Cursor &state() const { return c; }

  /// Commit body, CRC, marker and cursor in that order. Never erase pending records.
  bool append(Packet p) {
    if (!healthy() || c.last - c.retired >= capacity - sectorSlots ||
        p[0] != 2 || !p[1] || p[3] != c.station || word(&p[4]) != c.epoch)
      return ok = false;
    const uint32_t seq = c.last + 1;
    put(&p[8], seq);
    const uint32_t offset = address(seq);
    if (!(c.last % sectorSlots) && !flash.erase(offset)) return ok = false;
    Slot s{};
    s.packet = p;
    s.check = crc32(p.data(), p.size());
    s.commit = marker;
    constexpr size_t body = sizeof(Slot) - sizeof(s.commit);
    if (!flash.write(offset, &s, body) ||
        !flash.write(offset + body, &s.commit, sizeof(s.commit)) ||
        !flash.read(offset, s) || !valid(s, seq) || p != s.packet)
      return ok = false;
    return advance(p);
  }

  /// Select the next pending packet. Invalid slots stop further grants.
  bool read(uint32_t seq, Packet &p) {
    if (!ok || seq <= c.retired || seq > c.last) return false;
    Slot s{};
    if (!flash.read(address(seq), s) || !valid(s, seq)) return ok = false;
    p = s.packet;
    return true;
  }
  /// Advance only after an actual successful modem exchange.
  bool transmitted(uint32_t seq) {
    if (!ok || !seq || seq > c.last || seq > c.sent + 1) return false;
    if (seq <= c.sent) return true;
    c.sent = seq;
    return save();
  }
  /// Retire only a previously transmitted contiguous prefix of the enrolled stream.
  bool retire(uint32_t through) {
    if (!ok || through <= c.retired || through > c.sent) return false;
    c.retired = through;
    return save();
  }
};
}  // namespace b1
