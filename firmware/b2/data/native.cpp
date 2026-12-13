// No target code, RF, field data or physical GPIO.
#include "data.hpp"
#include "authority.hpp"
#include "fake.hpp"
#include <fstream>
#include <iostream>
using b1::Packet;
using Store = b2::Data<Fake>;
constexpr uint32_t ts = 1800000000;
Packet frame(b1::Kind kind, uint32_t total = 0, uint32_t elapsed = 0) {
  bool scoped = kind != b1::Boot && kind != b1::Fault && kind != b1::Heartbeat;
  uint8_t flags = kind == b1::Running ? 7 : 0;
  return b1::encode(kind, flags, 1, 1, 0, ts + elapsed, scoped ? 101 : 0,
                    scoped ? 901 : 0, elapsed, total, 0);
}

void recovery() {
  Fake f;
  Store d(f);
  f.id = 3;
  assert(!d.begin(1, 1)); // reject the non-Y part
  f.id = 0x0b;
  assert(d.begin(1, 1) && d.healthy() && !d.admitting());
  assert(d.append(frame(b1::Boot)) && d.append(frame(b1::Open)) &&
         d.append(frame(b1::Running)));
  for (uint32_t n = 1; n <= 8998; ++n) assert(d.retain(frame(b1::Checkpoint, n, n / 10)));
  d.tick(900000, frame(b1::Heartbeat)); assert(f.tx.empty());
  f.reboot();
  Store next(f);
  assert(!next.begin(2, 1) && !next.begin(1, 2));
  assert(next.begin(1, 1) && next.recovered() && !next.admitting());
  Packet boot = frame(b1::Boot, 0, 920);
  assert(next.append(boot) && !next.recovered());
  std::ofstream interrupted("interrupted.bin", std::ios::binary);
  for (unsigned n = 1; n <= 4; ++n) {
    Packet p{};
    assert(next.read(n, p));
    interrupted.write(reinterpret_cast<const char *>(p.data()), p.size());
    if (n == 4) {
      assert(p[1] == b1::Boot && (p[2] & b1::Recovery) && !(p[2] & b1::Permission));
      assert(b1::word(&p[28]) == 8998 && b1::word(&p[24]) == 899);
    }
  }
  assert(interrupted.good() && next.floor() == ts + 920);
  assert(next.append(frame(b1::Fault)));
  Packet untrusted{};
  assert(next.read(5, untrusted) && (untrusted[2] & b1::Uncertain) &&
         !b1::word(&untrusted[12]) && next.floor() == ts + 920);
  std::cout << "Recovery: 8998 pieces and 899 seconds retained, BOOT marked uncertain session, no RF\n";
}

void cuts() {
  Fake f;
  Store d(f);
  assert(d.begin(1, 1) && d.append(frame(b1::Boot)) && d.append(frame(b1::Open)));
  assert(d.retain(frame(b1::Checkpoint, 5)));
  const auto head = std::vector<uint8_t>(f.fram.begin(), f.fram.begin() + 8192);
  // Cut any SPI byte of an append including both sides of cursor publication.
  unsigned attempts = 0;
  for (int n = 0; n < 1024; ++n) {
    f.reboot();
    std::copy(head.begin(), head.end(), f.fram.begin());
    Store interrupted = d;
    f.bytes = n;
    const bool ok = interrupted.append(frame(b1::Checkpoint, 6));
    f.reboot();
    Store after(f);
    assert(after.begin(1, 1) && after.recovered());
    assert(after.last() == 2 || after.last() == 3);
    assert(after.append(frame(b1::Boot)));
    Packet p{};
    assert(after.read(after.last(), p) && (p[2] & b1::Recovery));
    assert(b1::word(&p[28]) == (after.last() == 4 ? 6u : 5u));
    ++attempts;
    if (ok) break;
  }
  assert(attempts > 300 && attempts < 1024);
  // No enrollment or rollback of an existing cursor after a single damaged bit.
  for (unsigned bit = 0; bit < sizeof(b2::detail::Head) * 8; ++bit) {
    std::copy(head.begin(), head.end(), f.fram.begin());
    f.fram[bit / 8] ^= 1u << (bit % 8);
    f.reboot(); Store after(f);
    assert(!after.begin(1, 1));
  }
  std::fill(f.fram.begin(), f.fram.end(), 255);
  Store replaced(f);
  assert(!replaced.begin(1, 1));
  std::cout << "FRAM: " << attempts << " append boundaries, 768 cursor bit flips, replacement blocked\n";
}

template<class D> void cycle(Fake &f, D &d, unsigned steps) {
  for (unsigned i = 0; i < steps; ++i) d.tick(++f.ms, frame(b1::Heartbeat));
}

void archive() {
  // Small geometries exercise the same ring wrap code rapidly.
  using Small = b2::Data<Fake, 128, 128>;
  Fake f;
  Small d(f);
  assert(d.begin(1, 1) && d.append(frame(b1::Boot)));
  while (d.last() < 128) assert(d.append(frame(b1::Checkpoint)));
  assert(!d.admitting() && !d.append(frame(b1::Fault)) && d.healthy());
  cycle(f, d, 60); // in-flight NOR programming interrupted, all data remain in FRAM
  assert(f.programmes > 3 && f.programmes < 65);
  f.reboot();
  Small reboot(f);
  assert(reboot.begin(1, 1) && !reboot.append(frame(b1::Boot)) && reboot.healthy());
  cycle(f, reboot, 400);
  assert(f.erases == 3);
  Packet p{};
  for (unsigned n = 1; n <= 128; ++n) {
    assert(reboot.read(n, p) && b1::word(&p[8]) == n);
    assert(reboot.complete(n, n + 1) && !reboot.retired()); // future receipt ignored
  }
  assert(reboot.complete(0, 64) && !reboot.read(1, p));
  cycle(f, reboot, 2);
  assert(reboot.read(129, p) && p[1] == b1::Boot && (p[2] & b1::Uncertain));
  assert(!reboot.admitting() && !reboot.append(frame(b1::Open)));
  f.reboot();
  Small restart(f);
  assert(restart.begin(1, 1) && restart.append(frame(b1::Boot)));
  for (unsigned n = 131; n <= 192; ++n) assert(restart.append(frame(b1::Checkpoint)));
  cycle(f, restart, 200);
  for (unsigned n = 65; n <= 192; ++n) assert(restart.read(n, p) && b1::word(&p[8]) == n);
  f.nor[4096] ^= 0x40;
  assert(!restart.read(129, p) && !restart.healthy());
  std::cout << "NOR: torn-sector retry, occupied boot, exact ring wrap, no pending data erased, corrupt entry veto\n";
}

void storm() {
  Fake f;
  Store d(f);
  assert(d.begin(1, 1) && d.append(frame(b1::Boot)));
  for (unsigned t = 0; t < 600; ++t) {
    f.ms = t * 1000;
    assert(d.append(frame(b1::Fault, 0, t)));
  }
  assert(d.last() == 11 && d.coalesced() == 590);
  Store again(f);
  assert(again.begin(1, 1) && again.coalesced() == 590);
  std::cout << "Rate limit: 600 matching idle faults -> 10 events and 590 retained repeats\n";
}

void stuckNor() {
  Fake f; Store d(f);
  assert(d.begin(1, 1) && d.append(frame(b1::Boot)));
  while (d.last() < 64) assert(d.append(frame(b1::Checkpoint)));
  f.stuckBusy = true; cycle(f, d, 700);
  assert(!d.healthy() && !d.admitting());
  std::cout << "NOR busy timeout inhibits admission without polling loop\n";
}

struct Sim {
  Fake bus;
  Store log{bus};
  bool req = false;
  bool healthy() const { return log.healthy(); }
  bool admitting() const { return log.admitting(); }
  bool append(const Packet &p) { return log.append(p); }
  bool retain(const Packet &p) { return log.retain(p); }
  uint64_t now() const { return bus.now(); }
  void drop() { req = false; }
  bool apply(bool permit, bool, const b2::Scan &, bool) { req = permit; return true; }
};

void chain() {
  std::ofstream frames("fleet.bin", std::ios::binary);
  for (uint8_t n = 1; n <= 25; ++n) {
    Sim sim; b2::Station control(n, 1); b2::Scan s{};
    s.utc = ts; s.readers = s.power = s.ready = true;
    assert(sim.log.begin(n, 1));
    assert(sim.log.append(control.packet(b1::Boot, s)));
    for (uint32_t t = 0; t <= 304000; t += 10) {
      sim.bus.ms = s.now = 500 + t;
      s.utc = ts + t / 1000;
      s.end = (t >= 100 && t < 200) || (t >= 301100 && t < 301200);
      s.held = s.policy = t >= 500;
      s.person = s.held ? 100 + n : 0;
      s.ticket = t == 600 ? 900 + n : 0;
      s.evidenceAt = s.now;
      s.arm = t >= 800 && t < 900;
      s.run = t >= 1000 && t < 301000;
      s.piece = s.run && (t - 1000) % 15000 == 0;
      s.reject = t == 16000;
      control.step(s, sim);
      sim.log.tick(s.now, control.packet(b1::Heartbeat, s));
      assert(!control.locked());
      if (s.run) assert(sim.req);
    }
    assert(!sim.req && sim.log.last() == 5 && sim.log.healthy());
    for (unsigned i = 1; i <= 5; ++i) {
      Packet p{};
      assert(sim.log.read(i, p));
      frames.write(reinterpret_cast<const char *>(p.data()), p.size());
    }
  }
  assert(frames.good());
  std::cout << "25 simulated B2 stations through production station logic, FRAM and wire bytes\n";
}
int main() {
  assert(b2::detail::checksum("123456789", 9) == 0xcbf43926u);
  recovery(); cuts(); archive(); storm(); stuckNor(); chain();
}
