// Real B2 scheduler with deterministic station clocks. No gateway, credentials or RF.
#include "data.hpp"
#include "fake.hpp"
#include <fstream>
#include <iostream>

namespace {
constexpr uint32_t base = 1800000000;
b1::Packet event(unsigned station, uint32_t seq, b1::Kind kind = b1::Checkpoint) {
  return b1::encode(kind, 0, station, 1, seq, base, 0, 0, 0, 0, 0);
}
struct MockCursor {
  uint32_t id, generated = 0, tail = 0, received = 0;
  uint32_t last() const { return generated; }
  uint32_t sent() const { return tail; }
  uint32_t retired() const { return received; }
  uint8_t station() const { return uint8_t(id); }
  uint32_t epoch() const { return 1; }
  bool read(uint32_t seq, b1::Packet &p) {
    assert(seq > received && seq <= generated);
    p = event(id, seq);
    return true;
  }
  void complete(uint32_t seq, uint32_t ack) {
    assert(seq <= tail + 1 && seq <= generated);
    assert(ack <= tail);
    tail = std::max(tail, seq);
    received = std::max(received, ack);
  }
};
enum class Reply { Good, None, OldEpoch, OtherStation, Multicast, Oversized, WrongPort,
                   Premature, Twice, Trailing, TransportError };
struct Channel {
  Fake &f;
  Reply response = Reply::Good;
  unsigned rate = 3;
  uint32_t uplinks = 0, heartbeats = 0, flush = 0;
  uint64_t inAir = 0;
  unsigned payload = 53;

  void ack(unsigned id, uint32_t through) {
    if (response == Reply::None) return;
    if (response == Reply::TransportError) { f.sticky = true; return; }
    if (response == Reply::Oversized) f.reply(std::string(400, 'Z'));
    if (response == Reply::Multicast) f.reply("+MSGHEX: MULTICAST");
    char result[96];
    std::snprintf(result, sizeof(result), "+MSGHEX: PORT: %d; RX: \"02%02x%08x%08x\"",
                  response == Reply::WrongPort ? 10 : 11, id + (response == Reply::OtherStation),
                  response == Reply::OldEpoch ? 2u : 1u, through + (response == Reply::Premature));
    if (response == Reply::Twice) f.reply(result);
    f.reply(std::string(result) + (response == Reply::Trailing ? "?" : ""));
  }
  template<class Cursor, class Poll>
  void advance(Cursor &log, uint64_t now, Poll poll, bool lost = false) {
    // Give a transmission two seconds before delivering its RX results.
    if (now < inAir) return;
    for (unsigned n = 0; n < 8; ++n) {
      poll();
      std::string cmd = f.tx;
      f.tx.clear();
      if (cmd.empty() || lost) return;
      if (cmd == "AT+MODE=?\r\n") f.reply("+MODE: LWOTAA");
      else if (cmd == "AT+PORT=10\r\n") f.reply("+PORT: 10");
      else if (cmd == "AT+JOIN=FORCE\r\n") {
        f.reply("+JOIN: NetID 000024 DevAddr 48:00:00:01"); f.reply("+JOIN: Done");
      } else if (cmd == "AT+DR\r\n") f.reply("+DR: AU915 DR" + std::to_string(rate));
      else if (cmd == "AT+LW=LEN\r\n") f.reply("+LW: LEN, " + std::to_string(payload));
      else if (cmd == "AT+MSG\r\n") { ++flush; f.reply("+MSG: Done"); }
      else if (cmd.rfind("AT+MSGHEX=\"", 0) == 0) {
        assert(cmd.size() == 86 && cmd.substr(83) == "\"\r\n");
        assert(cmd.find_first_not_of("0123456789abcdef", 11) == 83);
        if (cmd.substr(11, 4) == "0200") ++heartbeats;
        else ++uplinks;
        f.reply("+MSGHEX: Start");
        if (log.sent() - log.retired() >= 8) ack(log.station(), log.sent());
        f.reply("+MSGHEX: Done");
        inAir = now + 2000;
        return;
      } else assert(false);
    }
    assert(false);
  }
};

void fullDrain() {
  using Small = b2::Data<Fake, 128, 128>;
  Fake f;
  Small original(f);
  assert(original.begin(1, 1) && original.append(event(1, 0, b1::Boot)));
  while (original.last() < 128) assert(original.append(event(1, 0)));
  for (unsigned i = 0; i < 500; ++i) original.tick(++f.ms, event(1, 0, b1::Heartbeat));
  f.reboot();
  Small next(f, true);
  assert(next.begin(1, 1) && !next.append(event(1, 0, b1::Boot)));
  Channel ch{f};
  for (unsigned t = 1; t <= 3800; ++t) {
    f.ms = t * 1000;
    ch.advance(next, f.ms, [&] { next.tick(f.ms, event(1, 0, b1::Heartbeat)); });
    assert(!next.admitting() && next.healthy());
  }
  assert(next.sent() == 129 && next.retired() >= 128);
  assert(next.last() == 129 && !next.admitting());
  f.reboot();
  Small fresh(f);
  assert(fresh.begin(1, 1) && fresh.append(event(1, 0, b1::Boot)) && fresh.admitting());
  std::cout << "Full queue: refused BOOT, drained 128 events with valid modem receipts, restart required\n";
}

void oldLines() {
  Fake f;
  MockCursor log{1, 12, 8};
  b2::Modem<Fake> radio(f);
  radio.begin(0, 1);
  const auto beat = event(1, 0, b1::Heartbeat);
  radio.poll(60000, log, beat);
  assert(f.tx == "AT+MODE=?\r\n");
  f.tx.clear();
  f.reply("+MODE: LWOTAA");
  f.reply("+PORT: 10");
  f.reply("+JOIN: NetID 000024 DevAddr 48:00:00:01");
  f.reply("+JOIN: Done");
  f.reply("+MSGHEX: Start");
  f.reply("+MSGHEX: PORT: 11; RX: \"02010000000100000008\"");
  f.reply("+MSGHEX: Done");
  radio.poll(60001, log, beat);
  radio.poll(60002, log, beat);
  assert(!f.available() && f.tx.empty() && !log.retired());
  radio.poll(60050, log, beat);
  assert(f.tx == "AT+PORT=10\r\n" && !log.retired());
  std::cout << "Stale serial burst did not advance the next transaction\n";
}

void invalidReceipts() {
  Fake f;
  for (Reply mode : {Reply::None, Reply::OldEpoch, Reply::OtherStation, Reply::Multicast,
                     Reply::Oversized, Reply::WrongPort, Reply::Premature, Reply::Twice,
                     Reply::Trailing, Reply::TransportError}) {
    f.reboot();
    MockCursor log{1, 100};
    b2::Modem<Fake> radio(f); radio.begin(0, 1);
    Channel ch{f, mode};
    for (unsigned t = 0; t < 3600; ++t)
      ch.advance(log, 1000ull * t, [&]{radio.poll(1000ull*t, log, event(1, 0, b1::Heartbeat));});
    assert(!log.received && log.sent() >= 8 && log.sent() <= 16);
  }
  std::cout << "Wio: 10 absent or defective receipt scenarios, pending records preserved\n";
  for (auto p : {std::pair{2u, 53u}, {3u, 0u}, {3u, 35u}}) {
    f.reboot();
    MockCursor log{1, 100};
    b2::Modem<Fake> radio(f); radio.begin(0, 1);
    Channel ch{f}; ch.rate = p.first; ch.payload = p.second;
    for (unsigned t = 0; t < 3600; ++t)
      ch.advance(log, 1000ull*t, [&]{radio.poll(1000ull*t, log, event(1, 0, b1::Heartbeat));});
    assert(!log.sent() && !ch.uplinks && ch.flush <= 12);
    if (!p.second || p.first == 2) assert(ch.flush > 0);
  }
  std::cout << "DR2 or LEN below 36: no partial event, empty MAC probes limited to <=12/h\n";
}

void fleet() {
  Fake f;
  std::ofstream csv("fleet-radio.csv");
  csv << "events_hour_station,loss_hours,generated,unique_sent,receipted,await_first_send,await_receipt,pending,uplinks,heartbeats\n";
  for (bool outage : {false, true}) {
    for (unsigned interval : {300u, 120u, 90u, 72u, 60u, 30u}) {
      unsigned total = 0, sent = 0, confirmed = 0, uplinks = 0, beats = 0;
      for (unsigned id = 1; id <= 25; ++id) {
        f.reboot();
        MockCursor log{id};
        b2::Modem<Fake> radio(f);
        radio.begin(0, id * 137771u + 109u);
        Channel ch{f};
        for (unsigned t = 0; t < 28800; ++t) {
          if (!(t % interval)) ++log.generated;
          const uint64_t now = t * 1000;
          ch.advance(log, now, [&]{radio.poll(now, log, event(id, 0, b1::Heartbeat));},
                     outage && t >= 3600 && t < 10800);
        }
        assert(log.sent() <= log.last() && log.retired() <= log.sent());
        total += log.last(); sent += log.sent(); confirmed += log.retired();
        uplinks += ch.uplinks; beats += ch.heartbeats;
      }
      assert(total == 25 * 28800 / interval);
      assert(total - sent <= 25 && sent - confirmed <= 25 * 8);
      csv << 3600 / interval << ',' << 2 * outage << ',' << total << ',' << sent << ','
          << confirmed << ',' << total - sent << ',' << sent - confirmed << ','
          << total - confirmed << ',' << uplinks << ',' << beats << std::endl;
      if (interval <= 60)
        std::cout << "25 stations, 8 h, " << 3600 / interval << " events/h, outage "
                  << 2 * outage << " h: " << sent << "/" << total << " sent, "
                  << confirmed << " receipted\n";
    }
  }
  assert(csv.good());
}
} // namespace
int main() { fullDrain(); oldLines(); invalidReceipts(); fleet(); }
