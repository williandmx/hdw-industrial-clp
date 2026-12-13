#pragma once
#include "wire.hpp"

namespace b2 {
/// Wio-E5, unconfirmed Class A. No output, authorization or configuration RPC.
template<class Bus> class Modem {
  enum class State { Idle, Mode, Port, Join, Rate, Length, Sending, Flush };
  State state = State::Idle, nextState = State::Idle;
  char queued[96]{};
  Bus &bus;
  bool joined = false, net = false, started = false, rejectReceipt = false;
  uint32_t seq = 0, ack = 0, replay = 0, noise = 1, backoff = 60000;
  uint64_t due = 0, timeout = 0, heartbeatAt = 0, retryAt = 0, progress = 0, quiet = 0;
  b1::Packet packet{};
  char line[160]{};
  size_t used = 0;

  uint32_t random() {
    noise ^= noise << 13;
    noise ^= noise >> 17;
    noise ^= noise << 5;
    return noise;
  }
  void rest(uint64_t now, bool reconnect) {
    if (reconnect) joined = false;
    state = nextState = State::Idle;
    due = now + (joined ? 10000 : backoff) + random() % 4001u;
    if (!joined) backoff = backoff < 1800000 ? backoff * 2 : 3600000;
    ack = seq = 0;
    used = 0;
  }
  // Require a drained UART and a quiet interval between commands. A delayed
  // line already present in the FIFO must not satisfy the next request.
  void send(uint64_t now, State next, const char *cmd) {
    if (now < quiet || bus.available()) {
      const auto len = std::strlen(cmd);
      if (len >= sizeof(queued)) { rest(now, true); return; }
      if (queued != cmd) std::memcpy(queued, cmd, len + 1);
      state = State::Idle;
      nextState = next;
      due = now;
      timeout = now + 3000;
      return;
    }
    state = next;
    timeout = now + ((next == State::Join || next == State::Sending ||
                      next == State::Flush) ? 30000u : 3000u);
    if (!bus.write(reinterpret_cast<const uint8_t *>(cmd), std::strlen(cmd))) rest(now, true);
  }
  bool is(const char *s) const { return !std::strcmp(line, s); }
  template<size_t N> bool prefix(const char (&s)[N]) const {
    return !std::strncmp(line, s, N - 1);
  }
  static int length(const char *s) {
    unsigned n = 0, count = 0;
    while (*s && count < 3) {
      if (*s < '0' || *s > '9') return -1;
      n = n * 10 + unsigned(*s++ - '0');
      ++count;
    }
    return !count || *s || n > 255 ? -1 : int(n);
  }
  template<class Log>
  void receive(uint64_t now, Log &log) {
    if (state == State::Idle) return;
    if (prefix("+ERROR") || prefix("ERROR") || prefix("+JOIN: Join failed")) {
      rest(now, true);
      return;
    }
    if (state == State::Mode && is("+MODE: LWOTAA")) {
      send(now, State::Port, "AT+PORT=10\r\n");
    } else if (state == State::Port && is("+PORT: 10")) {
      net = false;
      send(now, State::Join, "AT+JOIN=FORCE\r\n");
    } else if (state == State::Join) {
      if (prefix("+JOIN: NetID ")) net = true;
      if (is("+JOIN: Done")) {
        joined = net;
        if (joined) { backoff = 60000; progress = now; }
        rest(now, !joined);
      }
    } else if (state == State::Rate && prefix("+DR: AU915 DR")) {
      const char *p = line + sizeof("+DR: AU915 DR") - 1;
      if (!*p || (p[1] && p[1] != ' ')) { rest(now, true); return; }
      if (*p >= '3' && *p <= '5') send(now, State::Length, "AT+LW=LEN\r\n");
      else if (*p == '2') send(now, State::Flush, "AT+MSG\r\n");
      else rest(now, false);
    } else if (state == State::Length && prefix("+LW: LEN, ")) {
      const int len = length(line + sizeof("+LW: LEN, ") - 1);
      if (!len) send(now, State::Flush, "AT+MSG\r\n");
      else if (len < int(packet.size())) { rest(now, false); due += 60000; }
      else {
        constexpr char pre[] = "AT+MSGHEX=\"";
        char cmd[sizeof(pre) - 1 + 72 + 4];
        std::memcpy(cmd, pre, sizeof(pre) - 1);
        b1::hex(packet.data(), packet.size(), cmd + sizeof(pre) - 1);
        std::memcpy(cmd + sizeof(pre) - 1 + 72, "\"\r\n", 4);
        started = rejectReceipt = false;
        ack = 0;
        send(now, State::Sending, cmd);
      }
    } else if (state == State::Flush && is("+MSG: Done")) {
      rest(now, false);
      due += 300000; // Limit empty MAC probes on persistent rate/length mismatch.
    } else if (state == State::Sending) {
      if (is("+MSGHEX: Start")) {
        if (started) rejectReceipt = true;
        started = true;
      } else if (prefix("+MSGHEX: MULTICAST")) {
        rejectReceipt = true;
      } else if (started && is("+MSGHEX: Done")) {
        if (bus.error()) { rest(now, true); return; }
        const auto old = log.retired();
        if (seq) {
          if (seq <= log.sent()) replay = seq;
          retryAt = now + 900000;
        } else heartbeatAt = now + 900000;
        log.complete(seq, rejectReceipt ? 0 : ack);
        if (old != log.retired()) progress = now;
        rest(now, false);
      } else if (started && prefix("+MSGHEX: PORT:")) {
        const uint32_t through = b1::receipt(line, log.station(), log.epoch());
        if (!through || through > log.sent() || ack) rejectReceipt = true;
        else ack = through;
      }
    }
  }

public:
  explicit Modem(Bus &io) : bus(io) {}

  /// Delay the first attempt independently per station. The fixture configures OTAA keys.
  void begin(uint64_t now, uint32_t seed) {
    state = nextState = State::Idle;
    joined = false;
    replay = 0;
    backoff = 60000;
    used = 0;
    noise = seed ? seed : 1;
    due = now + random() % 60000;
    heartbeatAt = retryAt = now + 900000;
    progress = quiet = now;
  }

  /// Bound UART work and sleep between real uplinks. Never block the control scan.
  template<class Log>
  void poll(uint64_t now, Log &log, const b1::Packet &heartbeat) {
    if (bus.error() || ((state != State::Idle || nextState != State::Idle) && now >= timeout)) {
      rest(now, true);
      return;
    }
    for (unsigned budget = 96; budget && bus.available(); --budget) {
      int b = bus.read();
      quiet = now + 25;
      if (state == State::Idle) continue;
      if (b == '\n') {
        if (used && line[used - 1] == '\r') --used;
        line[used] = 0;
        if (used) receive(now, log);
        used = 0;
      } else if (b <= 0 || b > 127 || used + 1 >= sizeof(line) ||
                 (used && line[used - 1] == '\r')) {
        rest(now, true);
        return;
      } else line[used++] = char(b);
    }
    if (state != State::Idle || now < due || now < quiet || bus.available()) return;
    if (nextState != State::Idle) {
      const State target = nextState;
      nextState = State::Idle;
      send(now, target, queued);
      return;
    }
    if (!joined) { send(now, State::Mode, "AT+MODE=?\r\n"); return; }
    const uint32_t count = log.sent() - log.retired();
    if (!count) progress = now;
    else if (now - progress >= 7200000) { rest(now, true); return; }
    if (now >= heartbeatAt) {
      packet = heartbeat;
      if (packet[0] != 2 || packet[1] || packet[3] != log.station() ||
          b1::word(&packet[4]) != log.epoch()) return;
      seq = 0;
      b1::put(&packet[8], log.last());
    } else {
      if (count < 16 && log.last() > log.sent()) seq = log.sent() + 1;
      else if (count && (count >= 8 || now >= retryAt))
        seq = replay > log.retired() && replay < log.sent() ? replay + 1 : log.retired() + 1;
      else return;
      if (!log.read(seq, packet)) return;
    }
    send(now, State::Rate, "AT+DR\r\n");
  }
};
} // namespace b2
