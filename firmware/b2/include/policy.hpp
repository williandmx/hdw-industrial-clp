#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace b2 {
/// One-block SHA-256 for local lookup of short binary UIDs and 36-byte tickets.
inline bool digest(const uint8_t *input, size_t size, uint8_t (&out)[32]) {
  if (!size || size > 55) return false;
  static constexpr uint32_t k[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
  };
  uint32_t hash[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
                      0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
  uint32_t w[64]{};
  auto r = [](uint32_t x, unsigned n){ return x>>n | x<<(32-n); };
  for (unsigned i=0; i<size; ++i) w[i/4] |= uint32_t(input[i]) << (24-8*(i%4));
  w[size/4] |= 0x80000000u >> (8*(size%4));
  w[15] = uint32_t(size)*8;
  for (unsigned i=16; i<64; ++i) {
    uint32_t x=w[i-15], y=w[i-2];
    w[i]=w[i-16]+(r(x,7)^r(x,18)^(x>>3))+w[i-7]+(r(y,17)^r(y,19)^(y>>10));
  }
  auto [a,b,c,d,e,f,g,h]=hash;
  for (unsigned i=0; i<64; ++i) {
    uint32_t x=h+(r(e,6)^r(e,11)^r(e,25))+((e&f)^(~e&g))+k[i]+w[i];
    uint32_t y=(r(a,2)^r(a,13)^r(a,22))+((a&b)^(a&c)^(b&c));
    h=g; g=f; f=e; e=d+x; d=c; c=b; b=a; a=x+y;
  }
  uint32_t words[8]={a,b,c,d,e,f,g,h};
  for(unsigned i=0; i<32; ++i) out[i]=uint8_t((hash[i/4]+words[i/4])>>(24-8*(i%4)));
  return true;
}

struct Rule {
  const char *uidDigest, *ticketDigest;
  uint32_t person, order, start, until;
};
#include "profile.inc"
static_assert(stationId >= 1 && stationId <= 25 && streamEpoch != 0);
static_assert(sizeof rules / sizeof *rules <= 256);

/// Resolve a digest to one alias. The provisioning tool rejects ambiguous mappings.
inline uint32_t lookup(const uint8_t *raw, size_t n, bool qr) {
  uint8_t out[32];
  if (!digest(raw,n,out)) return 0;
  char encoded[64];
  const char *digits="0123456789abcdef";
  for (size_t i=0; i<32; ++i) {
    encoded[2*i]=digits[out[i]>>4]; encoded[2*i+1]=digits[out[i]&15];
  }
  for (auto &r:rules)
    if (!std::memcmp(encoded, qr ? r.ticketDigest : r.uidDigest, sizeof encoded))
      return qr ? r.order : r.person;
  return 0;
}
inline bool permits(uint32_t user, uint32_t order, uint32_t utc) {
  for (auto &r:rules)
    if (r.person==user && (!order || r.order==order) && utc>=r.start && utc<r.until)
      return true;
  return false;
}
}  // namespace b2
