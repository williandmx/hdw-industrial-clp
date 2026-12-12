#pragma once
#include <array>
#include <cstdint>
#include <cstring>

namespace b1 {
using Packet = std::array<uint8_t, 36>;
enum Kind : uint8_t {
  Heartbeat = 0, Open = 1, Running = 2, Stopped = 3, End = 4, Fault = 5,
  Boot = 7, Checkpoint = 10, BadgeLoss = 12
};
enum Flag : uint8_t {
  RunFlag = 1, Holder = 2, Permission = 4, FaultFlag = 8, Ready = 16,
  Uncertain = 32, Recovery = 128
};

/// Decode an unsigned, network-order application word.
inline uint32_t word(const uint8_t *p) {
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

/// Encode an unsigned, network-order application word.
inline void put(uint8_t *p, uint32_t n) {
  for (int i = 3; i >= 0; --i, n >>= 8) p[i] = n & 0xff;
}

/// Produce an exact v2 event or heartbeat. The journal owns sequence assignment.
inline Packet encode(Kind kind, uint8_t flags, uint8_t station, uint32_t epoch,
                     uint32_t seq, uint32_t utc, uint32_t person, uint32_t order,
                     uint32_t runSeconds, uint32_t total, uint32_t rejects) {
  Packet p{2, kind, uint8_t(flags | (utc ? 0 : Uncertain)), station};
  const uint32_t values[] = {epoch, seq, utc, person, order, runSeconds, total, rejects};
  for (unsigned i = 0; i < 8; ++i) put(&p[4 + 4 * i], values[i]);
  return p;
}

/// Encode an AT payload. Caller provides twice size plus one bytes.
inline void hex(const uint8_t *bytes, size_t size, char *out) {
  const char *digits = "0123456789abcdef";
  for (size_t i = 0; i < size; ++i) {
    *out++ = digits[bytes[i] >> 4];
    *out++ = digits[bytes[i] & 15];
  }
  *out = 0;
}

/// Decode only the documented unicast application receipt format on FPort 11.
inline uint32_t receipt(const char *line, uint8_t station, uint32_t epoch) {
  constexpr char prefix[] = "+MSGHEX: PORT: 11; RX: \"";
  if (std::strncmp(line, prefix, sizeof(prefix) - 1)) return 0;
  line += sizeof(prefix) - 1;
  if (std::strlen(line) != 21 || line[20] != '"') return 0;
  uint8_t bytes[10]{};
  for (unsigned i = 0; i < 20; ++i) {
    char c = line[i];
    if (c >= 'A' && c <= 'F') c += 'a' - 'A';
    if (c >= '0' && c <= '9') c -= '0';
    else if (c >= 'a' && c <= 'f') c = c - 'a' + 10;
    else return 0;
    bytes[i / 2] = uint8_t((bytes[i / 2] << 4) | c);
  }
  if (bytes[0] != 2 || bytes[1] != station || word(bytes + 2) != epoch) return 0;
  return word(bytes + 6);
}
}  // namespace b1
