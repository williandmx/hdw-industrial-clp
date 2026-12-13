#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace b2 {
/// Single-owner, mode 0, MSB first. Each operation releases CS on every exit.
template<class Bus> class Memory {
  Bus &bus;
  static constexpr uint32_t framBytes = 512u * 1024, norBytes = 8u * 1024 * 1024;

  bool transaction(bool fram, uint8_t op, int32_t address = -1,
                   const uint8_t *src = nullptr, uint8_t *dst = nullptr, size_t n = 0) {
    uint8_t v;
    bool valid = bus.select(fram, true);
    if (valid) valid = bus.transfer(op, v);
    if (address >= 0)
      for (int i = 16; valid && i >= 0; i -= 8)
        valid = bus.transfer(uint8_t(address >> i), v);
    for (size_t i = 0; valid && i < n; ++i) {
      valid = bus.transfer(src ? src[i] : 0xff, v);
      if (valid && dst) dst[i] = v;
    }
    return bus.select(fram, false) && valid;
  }

  bool writable(bool fram) {
    uint8_t status = 0;
    return transaction(fram, 6) && transaction(fram, 5, -1, nullptr, &status, 1) &&
           (status & (fram ? 0x0f : 0x7f)) == 2;
  }

public:
  explicit Memory(Bus &io) : bus(io) {}

  /// Check exact approved parts and reject any protected array before writing.
  bool recognize() {
    constexpr uint8_t f[] = {4, 0x7f, 0x49, 0x0b}, n[] = {0xef, 0x40, 0x17};
    uint8_t id[4], s = 0;
    return transaction(true, 0x9f, -1, nullptr, id, 4) && std::memcmp(f, id, 4) == 0 &&
           transaction(false, 0x9f, -1, nullptr, id, 3) && std::memcmp(n, id, 3) == 0 &&
           transaction(true, 4) && transaction(false, 4) &&
           transaction(true, 5, -1, nullptr, &s, 1) && !(s & 0x0f) &&
           transaction(false, 5, -1, nullptr, &s, 1) && !(s & 0x7f);
  }

  /// Caller must have observed NOR ready before reading from NOR.
  bool read(bool fram, uint32_t addr, void *dst, size_t size) {
    uint32_t end = fram ? framBytes : norBytes;
    return size && size <= 256 && addr <= end - size &&
           transaction(fram, 3, int32_t(addr), nullptr, static_cast<uint8_t *>(dst), size);
  }

  /// A FRAM write is complete at CS high. NOR operations finish asynchronously.
  bool write(bool fram, uint32_t addr, const void *src, size_t size) {
    uint32_t end = fram ? framBytes : norBytes;
    return size && size <= 256 && addr <= end - size &&
           (fram || (addr & 255u) + size <= 256) && writable(fram) &&
           transaction(fram, 2, int32_t(addr), static_cast<const uint8_t *>(src), nullptr, size);
  }

  /// The first 4 KiB contains the enrollment record and is never erased here.
  bool erase(uint32_t addr) {
    return addr && addr < norBytes && !(addr & 4095u) &&
           writable(false) && transaction(false, 0x20, int32_t(addr));
  }

  /// One poll only, including when a NOR operation is still in progress.
  bool busy(bool &pending) {
    uint8_t s = 0;
    if (!transaction(false, 5, -1, nullptr, &s, 1) || (s & 0x7c)) return false;
    pending = (s & 1) != 0;
    return true;
  }
};
} // namespace b2
