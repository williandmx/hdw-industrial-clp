#pragma once
#include "journal.hpp"
#include <cstdio>

namespace b1 {
/// Class A client. Receipts can advance only a durable journal cursor.
class Radio {
  enum Phase { Idle, Mode, AppPort, Join, Rate, Length, Upload, Flush } phase = Idle;
  bool joined = false, net = false, started = false, multicast = false;
  uint32_t due = 0, timeout = 0, backoff = 60000, noise = 1;
  uint32_t replay = 0, seq = 0, ack = 0, heartbeatAt = 0, retryAt = 0, progress = 0;
  char line[160]{};
  size_t n = 0;
  Packet pending{};

  uint32_t jitter() {
    noise ^= noise << 13;
    noise ^= noise >> 17;
    noise ^= noise << 5;
    return noise % 10000;
  }
  void sleep(uint32_t now, bool reconnect = false) {
    phase = Idle;
    if (reconnect) joined = false;
    due = now + (joined ? 60000 : backoff) + jitter();
    if (!joined) backoff = backoff < 1800000 ? backoff * 2 : 3600000;
  }
  template<class Port>
  void request(Port &port, uint32_t now, Phase next, const char *cmd) {
    phase = next;
    timeout = now + ((next == Join || next == Upload || next == Flush) ? 30000 : 3000);
    port.write(reinterpret_cast<const uint8_t *>(cmd), std::strlen(cmd));
  }
  template<class Port, class Log>
  void parse(Port &port, uint32_t now, Log &log) {
    if (phase == Idle) return;
    if (std::strstr(line, "ERROR") || std::strstr(line, "failed") ||
        std::strstr(line, "join network") || std::strstr(line, "Please join")) {
      sleep(now, true);
      return;
    }
    if (phase == Mode && !std::strcmp(line, "+MODE: LWOTAA")) {
      request(port, now, AppPort, "AT+PORT=10\r\n");
    } else if (phase == AppPort && !std::strcmp(line, "+PORT: 10")) {
      net = false;
      request(port, now, Join, "AT+JOIN=FORCE\r\n");
    } else if (phase == Join) {
      if (!std::strncmp(line, "+JOIN: NetID ", 13)) net = true;
      if (!std::strcmp(line, "+JOIN: Done")) {
        joined = net;
        if (joined) { backoff = 60000; progress = now; }
        sleep(now);
      }
    } else if (phase == Rate) {
      unsigned dr;
      if (std::sscanf(line, "+DR: AU915 DR%2u", &dr) == 1) {
        if (dr >= 3 && dr <= 5) request(port, now, Length, "AT+LW=LEN\r\n");
        else if (dr == 2) request(port, now, Flush, "AT+MSG\r\n");
        else sleep(now);  // Hold full record for an approved data rate.
      }
    } else if (phase == Length) {
      unsigned len;
      if (std::sscanf(line, "+LW: LEN, %3u", &len) != 1) return;
      if (len == 0) request(port, now, Flush, "AT+MSG\r\n");
      else if (len < pending.size() || len > 255) sleep(now);
      else {
        char data[73], cmd[94];
        hex(pending.data(), pending.size(), data);
        std::snprintf(cmd, sizeof(cmd), "AT+MSGHEX=\"%s\"\r\n", data);
        started = multicast = false;
        ack = 0;
        request(port, now, Upload, cmd);
      }
    } else if (phase == Flush && !std::strcmp(line, "+MSG: Done")) {
      sleep(now);
    } else if (phase == Upload) {
      if (!std::strcmp(line, "+MSGHEX: Start")) started = true;
      else if (started && !std::strcmp(line, "+MSGHEX: MULTICAST")) multicast = true;
      else if (started && !std::strcmp(line, "+MSGHEX: Done")) {
        if (seq) {
          if (seq <= log.state().sent) replay = seq;
          log.transmitted(seq);
          retryAt = now + 900000;
        } else heartbeatAt = now + 900000;
        if (ack && !multicast && log.retire(ack)) progress = now;
        sleep(now);
      } else if (started) {
        const auto &c = log.state();
        const uint32_t through = receipt(line, c.station, c.epoch);
        if (through) ack = through;
      }
    }
  }

public:
  /// Seed independent start offsets and retry jitter at boot.
  void begin(uint32_t now, uint32_t seed) {
    noise = seed ? seed : 1;
    due = now + noise % 60000;
    heartbeatAt = retryAt = now + 900000;
  }

  /// Service one bounded serial input batch and at most one scheduled transmission.
  template<class Port, class Log>
  void tick(Port &port, uint32_t now, Log &log, const Packet &heartbeat) {
    if (!log.healthy()) return;
    if (phase != Idle && int32_t(now - timeout) >= 0) sleep(now, true);
    for (unsigned budget = 160; budget && port.available(); --budget) {
      uint8_t b = port.read();
      if (b == '\n') {
        if (n && n < sizeof(line)) {
          if (line[n - 1] == '\r') --n;
          line[n] = 0;
          parse(port, now, log);
        }
        n = 0;
      } else if (!b || n >= sizeof(line)) n = sizeof(line);
      else line[n++] = char(b);
    }
    if (phase != Idle || int32_t(now - due) < 0) return;
    if (!joined) {
      request(port, now, Mode, "AT+MODE=?\r\n");
      return;
    }
    const auto &c = log.state();
    const uint32_t outstanding = c.sent - c.retired;
    if (!outstanding) progress = now;
    if (outstanding && now - progress >= 7200000) {
      // The network may have discarded the session while the modem still reports joined.
      sleep(now, true);
      return;
    }
    if (int32_t(now - heartbeatAt) >= 0) {
      pending = heartbeat;
      seq = 0;
    } else {
      if (outstanding < 16 && c.last > c.sent) seq = c.sent + 1;
      else if (outstanding && (outstanding >= 8 || int32_t(now - retryAt) >= 0))
        seq = replay > c.retired && replay < c.sent ? replay + 1 : c.retired + 1;
      else return;
      if (!log.read(seq, pending)) return;
    }
    request(port, now, Rate, "AT+DR\r\n");
  }
};
}  // namespace b1
