#pragma once
#include "memory.hpp"
#include "wire.hpp"

namespace b2 {
namespace detail {
/// Detect accidental corruption of a stored byte sequence.
inline uint32_t checksum(const void *buf, size_t n) {
  auto p = static_cast<const uint8_t *>(buf);
  static constexpr uint32_t step[] = {
      0x00000000, 0x1db71064, 0x3b6e20c8, 0x26d930ac,
      0x76dc4190, 0x6b6b51f4, 0x4db26158, 0x5005713c,
      0xedb88320, 0xf00f9344, 0xd6d6a3e8, 0xcb61b38c,
      0x9b64c2b0, 0x86d3d2d4, 0xa00ae278, 0xbdbdf21c};
  uint32_t c = ~0u;
  while (n--) {
    c ^= *p++;
    c = (c >> 4) ^ step[c & 15];
    c = (c >> 4) ^ step[c & 15];
  }
  return ~c;
}

inline bool erased(const void *buf, size_t n) {
  auto p = static_cast<const uint8_t *>(buf);
  while (n--) if (*p++ != 0xff) return false;
  return true;
}

struct Binding {
  uint32_t magic, station, epoch, slots, stage, crc;
};
struct Head {
  uint64_t generation;
  uint32_t station, epoch, last, sent, retired, archive, floor, active;
  uint32_t coalesced, lastDuplicateUtc;
  b1::Packet snapshot;
  uint32_t crc, seal, complement;
};
struct Record {
  b1::Packet packet;
  uint32_t crc;
};
static_assert(sizeof(Head) == 96 && offsetof(Head, crc) == 84);
static_assert(sizeof(Record) == 40 && sizeof(Binding) == 24);
} // namespace detail

/// FRAM write-ahead queue with two independently sealed cursor copies.
/// Full groups of 64 are copied to a NOR sector, then atomically published.
/// Until publication, even a partially erased NOR sector is disposable.
template<class Bus, uint32_t Slots, uint32_t Stage> class Journal {
  using Head = detail::Head;
  using Record = detail::Record;
  using Binding = detail::Binding;
  static constexpr uint32_t sector = 64, stride = 64, mark = 0xb25ea14f;
  static_assert(Slots >= 128 && Slots <= 131008 && !(Slots % sector));
  static_assert(Stage >= 128 && Stage <= 4096 && !(Stage % sector));
  Memory<Bus> mem;
  Bus &bus;
  Head h{};
  bool valid = false, started = false;
  enum Phase { Idle, Erasing, Writing } phase = Idle;
  uint32_t offset = 0;
  uint64_t deadline = 0, suppressUntil = 0;
  uint8_t faultFlags = 0;

  static uint32_t framAddr(uint32_t seq) { return 4096 + ((seq - 1) % Stage) * stride; }
  static uint32_t norAddr(uint32_t seq) { return 4096 + ((seq - 1) % Slots) * stride; }
  static uint32_t bank(uint64_t generation) { return generation & 1 ? 256 : 0; }

  bool stop() { valid = false; return false; }

  static bool sealed(const Head &x) {
    return x.seal == mark && x.complement == ~mark;
  }

  // A torn seal is a byte prefix of an invalidate or commit transfer. Quarantine
  // arbitrary marker damage instead of rolling the stream back on a bit flip.
  static bool interrupted(const Head &x) {
    if (detail::erased(&x, sizeof(x))) return true;
    const uint32_t seal[] = {mark, ~mark};
    auto expected = reinterpret_cast<const uint8_t *>(seal);
    auto actual = reinterpret_cast<const uint8_t *>(&x) + offsetof(Head, seal);
    for (unsigned cut = 0; cut <= sizeof(seal); ++cut) {
      bool clearing = true, committing = true, virgin = true;
      for (unsigned i = 0; i < sizeof(seal); ++i) {
        clearing &= actual[i] == (i < cut ? 0 : expected[i]);
        committing &= actual[i] == (i < cut ? expected[i] : 0);
        virgin &= actual[i] == (i < cut ? 0 : 0xff);
      }
      if (clearing || committing || virgin) return true;
    }
    return false;
  }

  bool admissible(const Head &x, unsigned slot, uint8_t station, uint32_t epoch) const {
    return sealed(x) && x.generation && bank(x.generation) == slot &&
           x.crc == detail::checksum(&x, offsetof(Head, crc)) &&
           x.station == station && x.epoch == epoch && x.active <= 1 &&
           x.retired <= x.sent && x.sent <= x.last &&
           x.last - x.retired <= Slots && x.archive <= x.last &&
           x.last - x.archive <= Stage && !(x.archive % sector);
  }

  // Invalidate the obsolete bank first. A missing final seal leaves the previous bank authoritative.
  bool save() {
    if (!valid || h.generation == UINT64_MAX) return stop();
    ++h.generation;
    h.crc = detail::checksum(&h, offsetof(Head, crc));
    h.seal = mark;
    h.complement = ~mark;
    const uint32_t addr = bank(h.generation);
    const uint32_t end = addr + offsetof(Head, seal);
    const uint32_t invalid[] = {0, 0};
    Head check{};
    uint32_t observed[2]{};
    if (!mem.write(true, end, invalid, sizeof(invalid)) ||
        !mem.read(true, end, observed, sizeof(observed)) || observed[0] || observed[1] ||
        !mem.write(true, addr, &h, offsetof(Head, seal)) ||
        !mem.read(true, addr, &check, offsetof(Head, seal)) ||
        std::memcmp(&check, &h, offsetof(Head, seal)) ||
        !mem.write(true, end, reinterpret_cast<const uint8_t *>(&h) + offsetof(Head, seal), 8) ||
        !mem.read(true, addr, &check, sizeof(check)) || std::memcmp(&check, &h, sizeof(h)))
      return stop();
    return true;
  }

  static bool matches(const Record &r, uint32_t seq, uint32_t station, uint32_t epoch) {
    return r.packet[0] == 2 && r.packet[3] == station &&
           b1::word(&r.packet[4]) == epoch && b1::word(&r.packet[8]) == seq &&
           r.crc == detail::checksum(r.packet.data(), r.packet.size());
  }

  bool advances(const b1::Packet &p) const {
    if (!h.active || std::memcmp(&p[16], &h.snapshot[16], 8)) return false;
    for (unsigned i = 24; i < 36; i += 4)
      if (b1::word(&p[i]) < b1::word(&h.snapshot[i])) return false;
    return true;
  }

  bool fetch(uint32_t seq, bool fram, Record &r) {
    if (!mem.read(fram, fram ? framAddr(seq) : norAddr(seq), &r, sizeof(r)) ||
        !matches(r, seq, h.station, h.epoch)) return stop();
    return true;
  }

  // Only blank, fixture-erased media are eligible for first enrollment. A
  // binding left without a cursor is quarantined, never silently reset to seq 1.
  bool enroll(const Binding &binding) {
    if (!mem.write(false, 0, &binding, sizeof(binding))) return false;
    uint64_t start = bus.now();
    for (unsigned tries = 0; tries < 4096 && bus.now() - start <= 5; ++tries) {
      bool pending;
      if (!mem.busy(pending)) return false;
      if (!pending) {
        Binding verify{};
        return mem.read(false, 0, &verify, sizeof(verify)) &&
               !std::memcmp(&verify, &binding, sizeof(binding));
      }
    }
    return false;
  }

public:
  explicit Journal(Bus &io) : mem(io), bus(io) {}

  /// Select the newest complete cursor and verify the bound installation.
  bool begin(uint8_t station, uint32_t epoch) {
    valid = started = false;
    phase = Idle;
    h = {};
    suppressUntil = 0;
    if (!station || station > 25 || !epoch || !mem.recognize()) return false;
    Head a{}, b{};
    Binding stored{}, expected{0x42320201, station, epoch, Slots, Stage, 0};
    expected.crc = detail::checksum(&expected, offsetof(Binding, crc));
    if (!mem.read(true, 0, &a, sizeof(a)) || !mem.read(true, 256, &b, sizeof(b)) ||
        !mem.read(false, 0, &stored, sizeof(stored))) return false;
    if (detail::erased(&a, sizeof(a)) && detail::erased(&b, sizeof(b)) &&
        detail::erased(&stored, sizeof(stored))) {
      if (!enroll(expected)) return false;
      valid = true;
      h.station = station;
      h.epoch = epoch;
      return save();
    }
    if (std::memcmp(&expected, &stored, sizeof(stored))) return false;
    if ((sealed(a) && !admissible(a, 0, station, epoch)) ||
        (sealed(b) && !admissible(b, 256, station, epoch))) return false;
    if ((!sealed(a) && !interrupted(a)) || (!sealed(b) && !interrupted(b)) ||
        (!sealed(a) && !sealed(b))) return false;
    if (sealed(a) && sealed(b)) {
      if (a.generation > b.generation ? a.generation - b.generation != 1 :
                                      b.generation - a.generation != 1) return false;
      h = a.generation > b.generation ? a : b;
    } else h = sealed(a) ? a : b;
    valid = true;
    Record r{};
    return !h.last || fetch(h.last, h.last > h.archive, r);
  }

  /// Safe for draining previously stored data even while admission is blocked.
  bool healthy() const {
    return valid && sealed(h) && h.crc == detail::checksum(&h, offsetof(Head, crc));
  }
  bool recovered() const { return h.active != 0; }
  uint32_t floor() const { return h.floor; }
  uint32_t coalesced() const { return h.coalesced; }
  uint32_t last() const { return h.last; }
  uint32_t sent() const { return h.sent; }
  uint32_t retired() const { return h.retired; }
  uint8_t station() const { return uint8_t(h.station); }
  uint32_t epoch() const { return h.epoch; }

  /// Reserve one sector and sequence numbers to record a forced closure.
  bool admitting() const {
    return healthy() && started && h.last < UINT32_MAX - sector &&
           h.last - h.retired < Slots - sector && h.last - h.archive < Stage - sector;
  }

  /// Append before publishing an event. Full storage blocks admission, not drain.
  bool append(b1::Packet p) {
    const auto k = p[1];
    if (!healthy() || h.last == UINT32_MAX || h.last - h.retired >= Slots ||
        h.last - h.archive >= Stage || (k == b1::Open && !admitting())) return false;
    if (p[0] != 2 || p[3] != h.station || b1::word(&p[4]) != h.epoch ||
        (p[2] & 64) || (k != b1::Open && k != b1::Running && k != b1::Stopped &&
        k != b1::End && k != b1::Boot && k != b1::Fault && k != b1::Checkpoint &&
        k != b1::BadgeLoss) || (!started && k != b1::Boot) ||
        (k == b1::Boot && started) || (k == b1::Open && h.active)) return stop();
    if ((k == b1::Open || k == b1::Running || k == b1::Stopped || k == b1::End) &&
        (!b1::word(&p[16]) || !b1::word(&p[20]))) return stop();
    if ((h.active && k != b1::Boot && !advances(p)) ||
        (!h.active && (k == b1::Running || k == b1::Stopped ||
                       k == b1::End || k == b1::BadgeLoss)) ||
        (k == b1::Running && !(p[2] & b1::RunFlag)) ||
        (k == b1::Stopped && (p[2] & b1::RunFlag))) return stop();
    const uint32_t utc = b1::word(&p[12]);
    // Only identical unscoped fault bursts may be summarized. Never collapse
    // a session, transition, stop, boot or a newly changed diagnostic state.
    const uint64_t now = bus.now();
    if (k == b1::Fault && !h.active && !b1::word(&p[16]) && !b1::word(&p[20])) {
      if (p[2] == faultFlags && now < suppressUntil) {
        if (h.coalesced != UINT32_MAX) ++h.coalesced;
        h.lastDuplicateUtc = utc;
        return save();
      }
      faultFlags = p[2];
      suppressUntil = now + 60000;
    } else suppressUntil = 0;
    if (!utc || utc < h.floor) {
      b1::put(&p[12], 0);
      p[2] |= b1::Uncertain;
      if (k == b1::Open) return stop();
    } else if (!(p[2] & b1::Uncertain)) h.floor = utc;
    if (k == b1::Boot && h.active) {
      p[2] = uint8_t((p[2] | b1::Recovery) & ~b1::Permission);
      std::memcpy(&p[16], &h.snapshot[16], 20);
    }
    const uint32_t seq = h.last + 1;
    b1::put(&p[8], seq);
    Record r{p, detail::checksum(p.data(), p.size())}, check{};
    if (!mem.write(true, framAddr(seq), &r, sizeof(r)) ||
        !mem.read(true, framAddr(seq), &check, sizeof(check)) ||
        std::memcmp(&check, &r, sizeof(r))) return stop();
    if (k == b1::Open) h.active = 1;
    if (h.active) h.snapshot = p;
    if (k == b1::End || k == b1::Boot) h.active = 0;
    h.last = seq;
    if (!save()) return false;
    if (k == b1::Boot) started = true;
    return true;
  }

  /// Durable counters at each pulse and elapsed second without a radio event.
  bool retain(const b1::Packet &p) {
    if (!healthy() || !started || !h.active || p[0] != 2 || p[3] != h.station ||
        b1::word(&p[4]) != h.epoch || !advances(p)) return stop();
    h.snapshot = p;
    return save();
  }

  /// Return an immutable pending event. NOR reads defer while copying a sector.
  bool read(uint32_t seq, b1::Packet &p) {
    if (!healthy() || seq <= h.retired || seq > h.last ||
        (seq <= h.archive && phase != Idle)) return false;
    Record r{};
    if (!fetch(seq, seq > h.archive, r)) return false;
    p = r.packet;
    return true;
  }

  /// Retire only a cumulative receipt for a contiguous prefix sent earlier.
  bool complete(uint32_t seq, uint32_t receipt) {
    if (!healthy() || seq > h.last || (seq > h.sent && seq - h.sent > 1)) return false;
    bool change = false;
    if (receipt > h.retired && receipt <= h.sent) { h.retired = receipt; change = true; }
    if (seq > h.sent) { h.sent = seq; change = true; }
    return !change || save();
  }

  /// Perform at most one bounded archive operation per service call.
  void service(uint64_t now) {
    if (!healthy()) return;
    if (phase == Idle) {
      if (h.last - h.archive < sector) return;
      if (h.archive >= Slots && h.archive - Slots + sector > h.retired) return;
      offset = 0;
      if (!mem.erase(norAddr(h.archive + 1))) { stop(); return; }
      phase = Erasing;
      deadline = now + 600;
      return;
    }
    bool pending;
    if (!mem.busy(pending) || (pending && now >= deadline)) { stop(); return; }
    if (pending) return;
    Record src{};
    const uint32_t seq = h.archive + offset + 1;
    if (!fetch(seq, true, src)) return;
    if (phase == Writing) {
      Record check{};
      if (!fetch(seq, false, check) || std::memcmp(&src, &check, sizeof(src))) {
        stop();
        return;
      }
      if (++offset == sector) {
        h.archive += sector;
        phase = Idle;
        save();
        return;
      }
      if (!fetch(seq + 1, true, src)) return;
    }
    if (!mem.write(false, norAddr(h.archive + offset + 1), &src, sizeof(src))) {
      stop();
      return;
    }
    deadline = now + 15;
    phase = Writing;
  }
};
} // namespace b2
