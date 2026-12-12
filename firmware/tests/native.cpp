#include "journal.hpp"
#include "contact.hpp"
#include "rtc.hpp"
#include "radio.hpp"
#include "readers.hpp"
#include "station.hpp"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <deque>
#include <string>
#include <vector>

using namespace b1;

static Packet golden() {
  return encode(Running, 0x17, 1, 1, 2, 1800000000, 101, 901, 0, 0, 0);
}

struct Flash {
  std::array<uint8_t, 256 * 64> bytes;
  Cursor cursor{};
  bool empty = true, failSync = false;
  Flash() { bytes.fill(0xff); }
  bool virgin() { return empty; }
  bool sync(const Cursor &c) {
    if (failSync) return false;
    cursor = c;
    empty = false;
    return true;
  }
  bool load(Cursor &c) { c = cursor; return !empty; }
  bool erase(size_t i) {
    assert(!(i % 4096) && i + 4096 <= bytes.size());
    std::memset(&bytes[i], 0xff, 4096);
    return true;
  }
  bool read(size_t i, Slot &s) {
    assert(i + sizeof(s) <= bytes.size());
    std::memcpy(&s, &bytes[i], sizeof(s));
    return true;
  }
  bool write(size_t i, const void *p, size_t len) {
    assert(i + len <= bytes.size());
    for (size_t j = i; j < i + len; ++j) assert(bytes[j] == 0xff);
    std::memcpy(&bytes[i], p, len);
    return true;
  }
};
using Log = Journal<Flash, 256>;

static void journalTest() {
  assert(receipt("+MSGHEX: PORT: 11; RX: \"02010000000100000002\"", 1, 1) == 2);
  assert(!receipt("+MSGHEX: PORT: 11; RX: \"02010000000100000002\"", 2, 1));
  assert(!receipt("+MSGHEX: PORT: 11; RX: \"02010000000100000002\"", 1, 2));
  assert(!receipt("+MSGHEX: PORT: 11; RX: \"02010000000100000002\"x", 1, 1));
  assert(!receipt("+MSGHEX: PORT: 10; RX: \"02010000000100000002\"", 1, 1));
  Flash f;
  Log log(f);
  assert(log.begin(1, 1));
  Packet p = golden();
  p[1] = Open;
  f.failSync = true;
  assert(!log.append(p) && !log.healthy());
  f.failSync = false;
  Log rebooted(f);
  assert(!rebooted.begin(1, 2));
  assert(rebooted.begin(1, 1) && rebooted.state().active && rebooted.state().last == 1);
  p[1] = Boot;
  assert(rebooted.append(p) && !rebooted.state().active);
  assert(!rebooted.transmitted(2) && !rebooted.retire(1));
  assert(rebooted.transmitted(1) && !rebooted.retire(2));
  assert(rebooted.retire(1) && !rebooted.retire(1));
  for (unsigned i = 2; i <= 512; ++i) {
    if (i > 2) assert(rebooted.append(p));
    assert(rebooted.transmitted(i));
    assert(rebooted.read(i, p) && word(&p[8]) == i);
    if (i > 100) assert(rebooted.retire(i - 99));
  }
  assert(rebooted.state().timeFloor == 1800000000);
  for (int i = 0; i < 74; ++i) assert(rebooted.append(p));
  assert(rebooted.healthy() && !rebooted.admitting());
  f.bytes[0] ^= 1;  // Seq 513 in the current lap.
  assert(!rebooted.read(513, p) && !rebooted.healthy());
  f.bytes[74 * sizeof(Slot)] = 0;  // Body torn in a partly used sector.
  assert(!Log(f).begin(1, 1));
}

struct Port {
  std::deque<uint8_t> rx;
  std::vector<uint8_t> tx;
  bool available() const { return !rx.empty(); }
  uint8_t read() { uint8_t b = rx.front(); rx.pop_front(); return b; }
  void write(const uint8_t *bytes, size_t len) { tx.insert(tx.end(), bytes, bytes + len); }
  void reply(std::initializer_list<uint8_t> data, bool corrupt = false) {
    uint8_t n = data.size(), check = corrupt;
    rx.insert(rx.end(), {0, 0, 255, 0, 255, 0, 0, 0, 255, n, uint8_t(-n)});
    for (auto b : data) { check -= b; rx.push_back(b); }
    rx.insert(rx.end(), {check, 0});
  }
};

static void readerTest() {
  Scanner qr;
  std::string token = "WO1-00000000000000000000000000000001";
  const std::string frame = std::string("\x04\x00\x24", 3) + token;
  auto feed = [&](const std::string &s, uint32_t t) {
    unsigned matches = 0;
    for (auto b : s) matches += qr.feed(b, t++);
    return matches;
  };
  assert(!feed(token, 0));
  assert(!feed(frame.substr(0, 38) + "z", 200));
  assert(!feed(frame.substr(0, 10), 400) && !feed(frame.substr(10), 800));
  assert(feed(frame, 1000) == 1 && qr.token == token);
  assert(!feed(frame, 1040));  // No gap.
  Badge badge;
  Port port;
  auto poll = [&](uint32_t t) {
    return badge.tick(port, t, [](const uint8_t *uid, size_t n) {
      return n == 4 && !std::memcmp(uid, "test", 4) ? 101 : 0;
    });
  };
  assert(!poll(0) && !poll(20));
  port.reply({0xd5, 0x15});
  assert(!poll(30));
  port.reply({0xd5, 0x33});
  assert(!poll(40));
  auto one = {uint8_t(0xd5), uint8_t(0x4b), uint8_t(1), uint8_t(1), uint8_t(0), uint8_t(4),
              uint8_t(0), uint8_t(4), uint8_t('t'), uint8_t('e'), uint8_t('s'), uint8_t('t')};
  port.reply(one);
  assert(poll(45) == 101 && poll(290) == 101);
  port.reply({0xd5, 0x4b, 2, 1, 0, 4, 0, 4, 't', 'e', 's', 't'});
  assert(!poll(295) && !poll(540));
  port.reply(one);
  assert(poll(550) == 101 && poll(790) == 101);
  port.reply(one, true);
  assert(!poll(795));
}

struct Fixture {
  Station station;
  Inputs in;
  std::vector<Packet> events;
  uint32_t now = 0;
  bool out = false, writeOk = true, admitting = true;
  explicit Fixture(bool enabled = true) : station(1, 1, enabled) {
    in.ready = in.policy = true;
    in.utc = 1800000000;
  }
  void tick(uint32_t dt = 10) {
    now += dt;
    station.tick(in, now, admitting, [&](Packet p) {
      if (p[1] == BadgeLoss || p[1] == Open) assert(!out);
      events.push_back(p);
      return writeOk;
    }, [&](bool level) { out = level; });
    in.scan = in.pieces = in.rejects = 0;
  }
  void request() {
    in = Inputs{};
    in.ready = in.policy = true;
    in.utc = 1800000000;
    tick();
    in.holder = true;
    in.person = 101;
    tick();
    in.scan = 901;
    tick();
    assert(!out);
    tick();  // Observe a physical ARM release after the scan.
    in.arm = in.armRaw = true;
    tick();
  }
};

static void stationTest() {
  Fixture stock(false);
  stock.request();
  assert(!stock.out && stock.events.empty());
  Fixture f;
  f.in.holder = true;
  f.in.person = 101;
  f.tick();
  f.in.scan = 901;
  f.tick();
  f.in.arm = true;
  f.tick();
  assert(!f.out);  // Card held over boot.
  f.now = UINT32_MAX - 500;
  f.request();
  assert(f.out && f.events.size() == 1 && f.events[0][1] == Open);
  f.in.run = true;
  f.tick();
  assert(f.events.back()[1] == Running);
  f.in.pieces = 4;
  f.in.rejects = 1;
  f.in.holder = false;
  f.tick(2000);
  assert(!f.out && f.events.back()[1] == BadgeLoss);
  f.in.holder = true;
  f.tick(1000);
  assert(!f.out);
  f.in.run = false;
  f.tick(1000);
  assert(f.events[3][1] == Stopped && f.events[4][1] == End);
  const Packet end = f.events.back();
  assert(word(&end[16]) == 101 && word(&end[20]) == 901 && word(&end[24]) == 4 &&
         word(&end[28]) == 4 && word(&end[32]) == 1);
  f.in.arm = false;
  f.in.scan = 901;
  f.tick();
  f.in.arm = true;
  f.tick();
  assert(!f.out);
  f.request();
  assert(!f.out && f.station.attention());  // Forced loss also needs an END acknowledgment.
  f.in.holder = false;
  f.in.end = true;
  f.tick();
  f.request();
  assert(f.out);
  for (int reason = 0; reason < 9; ++reason) {
    Fixture d;
    d.request();
    assert(d.out);
    switch (reason) {
      case 0: d.in.person = 102; break;
      case 1: d.in.fault = true; break;
      case 2: d.in.ready = false; break;
      case 3: d.in.utc = 0; break;
      case 4: d.in.end = true; break;
      case 5: d.admitting = false; break;
      case 6: d.in.policy = false; break;
      case 7: d.in.person = 0; break;
    }
    d.tick(reason == 8 ? 900000 : 10);
    assert(!d.out && d.events.back()[1] == End);
  }
  Fixture err;
  err.writeOk = false;
  err.request();
  assert(!err.out && err.station.attention());
}

static void unexpectedRunTest() {
  for (bool boot : {false, true}) {
    Fixture f;
    f.in.run = true;
    if (boot) {
      f.station.captureBoot(f.in);
      const auto p = f.station.packet(Boot, f.in);
      assert((p[2] & (RunFlag | FaultFlag)) == (RunFlag | FaultFlag));
    }
    f.tick();
    assert(!f.out && f.station.attention());
    if (!boot) assert(f.events.back()[1] == Fault && (f.events.back()[2] & FaultFlag));
    f.in.run = false;
    f.tick();
    assert(f.events.back()[1] == Fault && !(f.events.back()[2] & RunFlag));
    assert(f.station.packet(Heartbeat, f.in)[2] & FaultFlag);
    f.in.end = true;
    f.tick();
    assert(!f.station.attention() && !(f.events.back()[2] & FaultFlag));
    f.request();
    assert(f.out);
  }
  Contact run;
  run.prime(true, 0);
  assert(run.sample(false, 1));
  assert(!run.sample(false, 11));
}

static void debounceTest() {
  Fixture f;
  Contact holder, arm;
  auto sample = [&](bool present, bool pressed, uint32_t dt = 1) {
    f.in.holderRaw = present;
    f.in.holder = holder.sample(present, f.now + dt, true);
    f.in.armRaw = pressed;
    f.in.arm = arm.sample(pressed, f.now + dt, true);
    f.in.person = f.in.holder ? 101 : 0;
    f.tick(dt);
  };
  sample(true, false);  // Raw occupied during the first debounce interval.
  sample(true, false, 15);
  f.in.scan = 901;
  sample(true, false);
  sample(true, true);
  sample(true, true, 15);
  assert(!f.out && !f.station.operatorId());
  sample(false, false);
  sample(true, false);
  sample(true, false, 15);
  sample(true, true);
  f.in.scan = 901;
  sample(true, true, 3);  // ARM already held, but not stable at the scan.
  sample(true, true, 15);
  assert(!f.out && f.station.workOrder() == 901);
  sample(true, false);
  sample(true, true);
  sample(true, true, 15);
  assert(f.out);
}

static void clockTest() {
  uint8_t calendarData[7] = {0, 0, 0, 4, 0x29, 0x02, 0x24};
  assert(calendar(calendarData, 0) == 1709164800);
  assert(!calendar(calendarData, 0x80));
  calendarData[6] = 0x25;
  assert(!calendar(calendarData, 0));
  calendarData[4] = 0x28;
  calendarData[2] = 0x1a;
  assert(!calendar(calendarData, 0));
  calendarData[2] = 0x40;
  assert(!calendar(calendarData, 0));
  Clock clock;
  assert(!clock.observe(100, 1, 101));
  assert(clock.observe(101, 2, 100) == 101);
  assert(!clock.observe(100, 3, 100));
  assert(!clock.observe(101, 2010, 100));
  assert(clock.observe(103, 2100, 100) == 103);
}

static void radioTest() {
  Flash flash;
  Log log(flash);
  assert(log.begin(1, 1));
  for (int i = 0; i < 20; ++i) assert(log.append(golden()));
  Port port;
  Radio radio;
  radio.begin(0, 1);
  uint32_t t = 1;
  auto act = [&](const std::string &response = "") {
    port.tx.clear();
    if (!response.empty()) {
      port.rx.insert(port.rx.end(), response.begin(), response.end());
      port.rx.push_back('\n');
    }
    radio.tick(port, t, log, encode(Heartbeat, 0x17, 1, 1, log.state().last, 1800000000,
                                     101, 901, 0, 0, 0));
    return std::string(port.tx.begin(), port.tx.end());
  };
  assert(act() == "AT+MODE=?\r\n");
  assert(act("+MODE: LWOTAA") == "AT+PORT=10\r\n");
  assert(act("+PORT: 10") == "AT+JOIN=FORCE\r\n");
  act("+JOIN: NetID 000024 DevAddr 48:00:00:01");
  act("+JOIN: Done");
  t += 59999;
  assert(act().empty());
  t += 11000;
  assert(act() == "AT+DR\r\n");
  assert(act("+DR: AU915 DR2 SF10 BW125K") == "AT+MSG\r\n");
  act("+MSG: Done");
  auto send = [&](int available = 53) {
    t += 70000;
    assert(act() == "AT+DR\r\n");
    assert(act("+DR: AU915 DR3 SF9 BW125K") == "AT+LW=LEN\r\n");
    return act("+LW: LEN, " + std::to_string(available));
  };
  auto done = [&]() {
    act("+MSGHEX: Start");
    act("+MSGHEX: Done");
  };
  assert(send(0) == "AT+MSG\r\n");
  act("+MSG: Done");
  assert(send(35).empty());
  assert(send().find("AT+MSGHEX=\"020217010000000100000001") == 0);
  act("+MSGHEX: Start");
  act("+MSGHEX: MULTICAST");
  act("+MSGHEX: PORT: 11; RX: \"02010000000100000001\"");
  act("+MSGHEX: Done");
  assert(log.state().sent == 1 && !log.state().retired);
  const std::string second = send();
  assert(second.find("AT+MSGHEX=\"020217010000000100000002") == 0);
  act("+MSGHEX: Start");
  act("+MSGHEX: PORT: 11; RX: \"02010000000100000001\"");
  assert(!log.state().retired);
  act("+MSGHEX: Done");
  assert(log.state().sent == 2 && log.state().retired == 1);
  bool heartbeat = false;
  while (log.state().sent < 17) {
    assert(t < 2000000);
    if (send().find("AT+MSGHEX=\"0200") == 0) heartbeat = true;
    done();
  }
  assert(heartbeat);
  assert(send() == second);  // First missing receipt after saturating the window.
  act("+MSGHEX: Start");
  act("+MSGHEX: PORT: 11; RX: \"02010000000100000011\"");
  act("+MSGHEX: Done");
  assert(log.state().retired == 17);
}

int main(int argc, char **argv) {
  const Packet p = golden();
  char out[73];
  hex(p.data(), p.size(), out);
  if (argc == 2 && std::string(argv[1]) == "--vector") return std::puts(out) < 0;
  assert(std::string(out) ==
         "0202170100000001000000026b49d2000000006500000385000000000000000000000000");
  assert(encode(Boot, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0)[2] == Uncertain);
  unexpectedRunTest();
  debounceTest();
  clockTest();
  radioTest();
  journalTest();
  readerTest();
  stationTest();
  std::puts("B1 firmware host tests passed");
}
