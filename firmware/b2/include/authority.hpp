#pragma once
#include "wire.hpp"
#include "checks.hpp"

namespace b2 {
struct Scan {
  uint64_t now = 0, evidenceAt = 0;
  uint32_t utc = 0, person = 0, ticket = 0;
  bool run = false, ready = false, fault = false, held = false;
  bool arm = false, end = false, power = false, trip = false;
  bool readers = false, policy = false, meterFault = false;
  bool piece = false, reject = false, measuring = false;
};

/// Operational reporting only. A motion command never originates at the station.
class Station {
 public:
  enum class Phase : uint32_t {
    Inhibit = 0x7e31, ResetRelease = 0x8634, Empty = 0x19ad, Card = 0x33c5,
    Order = 0x1b76, Arm = 0x5e91, Live = 0xa46b, Closing = 0xf12d
  };
  static constexpr uint32_t maxGap = 15, maxEvidence = 500, settle = 2000;
 private:
  const uint8_t id;
  const uint32_t epoch;
  Phase mode = Phase::Inhibit;
  uint32_t seal = ~uint32_t(Phase::Inhibit);
  Button reset, arm;
  Stable empty, stop, resetUp;
  uint64_t began = 0, last = 0, lastRun = 0, saved = 0, checkpoint = 0, quiet = 0;
  uint64_t runtime = 0;
  uint32_t user = 0, job = 0, pieces = 0, rejects = 0;
  bool prevRun = false, booted = false, broken = false, forced = false;
  bool scoped() const { return mode == Phase::Live || mode == Phase::Closing; }
  void change(Phase phase) { mode = phase; seal = ~uint32_t(mode); }
  void block() {
    change(Phase::Inhibit);
    reset.reset(); arm.reset(); resetUp.reset(); empty.reset(); stop.reset();
    user = job = pieces = rejects = 0; runtime = 0;
  }
  bool fresh(const Scan &s, uint64_t now) const {
    return s.held && user && s.person == user && s.readers && s.policy &&
           s.evidenceAt <= now && now - s.evidenceAt < maxEvidence;
  }
  template<class IO>
  bool record(IO &io, const Scan &s, b1::Kind kind) {
    if (!broken && io.append(packet(kind, s))) return true;
    broken = true;
    io.drop();
    return false;
  }
 public:
  Station(uint8_t station, uint32_t stream) : id(station), epoch(stream) {}
  Phase phase() const { return mode; }
  bool locked() const { return broken; }
  /// A latched hardware or deadline fault also revokes all future telemetry grants.
  template<class IO>
  void inhibit(IO &io) { broken = true; io.drop(); }
  bool granted() const { return !broken && mode == Phase::Live && seal == ~uint32_t(mode); }
  bool wantsQR() const { return mode == Phase::Order; }
  uint32_t operatorId() const { return user; }
  uint32_t workOrder() const { return job; }

  /// Preserve the existing 36-byte telemetry format and cumulative counters.
  b1::Packet packet(b1::Kind k, const Scan &s, bool recovered = false) const {
    const uint8_t flags = (s.run ? b1::RunFlag : 0) | (s.held ? b1::Holder : 0) |
        (granted() && k != b1::Open ? b1::Permission : 0) | (s.ready ? b1::Ready : 0) |
        (s.fault || s.trip || !s.power || broken || k == b1::Fault ||
         mode == Phase::Inhibit ? b1::FaultFlag : 0) | (recovered ? b1::Recovery : 0);
    return b1::encode(k, flags, id, epoch, 0, s.utc, scoped() ? user : 0,
      scoped() ? job : 0, runtime / 1000, pieces, rejects);
  }
  /// The driver must drop locally on a veto, including during a storage callback.
  template<class IO>
  void step(const Scan &s, IO &io) {
    uint64_t now = s.now;
    const bool invalid = !s.power || s.fault || s.trip || !s.utc || !s.readers ||
                         s.meterFault || !io.admitting();
    if ((booted && (now < last || now - last > maxGap)) ||
        seal != ~uint32_t(mode) || !io.healthy() || s.meterFault) broken = true;
    booted = true;
    if (broken) { io.drop(); return; }
    const bool rising = s.run && !prevRun;
    const bool falling = !s.run && prevRun;
    if (scoped()) {
      if (prevRun) runtime += now - last;
      if (s.piece && pieces == UINT32_MAX) broken = true;
      if (s.reject && rejects == UINT32_MAX) broken = true;
      if (broken) { io.drop(); return; }
      pieces += s.piece; rejects += s.reject;
      const bool stale = !fresh(s, now);
      // Deadline wins over a simultaneous rising RUN edge.
      const bool expire = now - began >= 28800000 || (!prevRun && now - lastRun >= 900000);
      if (prevRun || s.run) lastRun = now;
      bool recordedVeto = false;
      if (mode == Phase::Live && (invalid || stale || expire || !s.ready || s.end)) {
        io.drop();
        change(Phase::Closing); quiet = now;
        forced = invalid || stale || expire || !s.ready;
        recordedVeto = forced;
        if (stale) record(io, s, b1::BadgeLoss);
        else if (forced) record(io, s, b1::Fault);
        else if (s.run) record(io, s, b1::Checkpoint);
      }
      // Preserve a transient fault during the inspection window. The operator
      // may remove a badge after END once stopped without losing the normal close.
      if (mode == Phase::Closing && !forced && (invalid || !s.ready || (s.run && stale))) {
        forced = recordedVeto = true;
        record(io, s, b1::Fault);
      }
      if (rising) {
        if (mode == Phase::Live) record(io, s, b1::Running);
        else if (!recordedVeto) { forced = true; record(io, s, b1::Fault); }
      }
      if (falling) record(io, s, b1::Stopped);
      if (s.piece || s.reject || now - saved >= 1000) {
        saved = now;
        if (!io.retain(packet(b1::Checkpoint, s))) broken = true;
      }
      if (mode == Phase::Closing && (s.run || falling || s.piece || s.reject || s.measuring)) quiet = now;
      if (mode == Phase::Closing && !s.run && now - quiet >= settle) {
        if (rejects > pieces) { forced = true; record(io, s, b1::Fault); }
        record(io, s, b1::End);
        block();
        if (!forced) change(Phase::Empty);
      } else if (now - checkpoint >= 900000) {
        checkpoint = now;
        record(io, s, b1::Checkpoint);
      }
    } else if (invalid || s.run || (s.arm && mode == Phase::Inhibit) || s.piece || s.reject) {
      const bool report = rising || mode != Phase::Inhibit;
      block();
      if (report) record(io, s, b1::Fault);
    } else if (mode == Phase::Inhibit) {
      if (s.held) reset.reset();
      else if (reset.edge(s.end, now)) change(Phase::ResetRelease);
    } else if (mode == Phase::ResetRelease) {
      if (s.held || s.arm) block();
      else if (resetUp.test(!s.end, now, 50)) change(Phase::Empty);
    } else if (s.end) {
      block();
    } else if (mode == Phase::Empty) {
      if (empty.test(!s.held && !s.arm, now, 100)) change(Phase::Card);
    } else if (mode == Phase::Card) {
      if (s.held && s.person && s.policy && s.evidenceAt <= now && now - s.evidenceAt < maxEvidence) {
        user = s.person;
        began = now;
        change(Phase::Order);
      }
    } else if (mode == Phase::Order || mode == Phase::Arm) {
      if (!fresh(s, now) || now - began >= 120000) block();
      else if (mode == Phase::Order && s.ticket) {
        job = s.ticket; arm.reset(); stop.reset(); change(Phase::Arm);
      } else if (mode == Phase::Arm) {
        if (!stop.test(s.ready && !s.run, now, 50)) arm.reset();
        else if (arm.edge(s.arm, now)) {
          change(Phase::Live);
          began = lastRun = saved = checkpoint = now;
          forced = false;
          if (!record(io, s, b1::Open)) { io.drop(); return; }
        }
      }
    } else broken = true;
    // Read time, GPIOs and edge latches again after a potentially slow commit.
    const uint64_t after = io.now();
    if (after < now || after - now > maxGap || !io.healthy()) broken = true;
    const bool permit = granted();
    const bool alarm = mode == Phase::Closing && forced && s.power && !s.trip;
    if (broken || (permit && (!fresh(s, after) || !io.admitting() || !job || !s.ready ||
        after - began >= 28800000 || (!s.run && after - lastRun >= 900000))) ||
        !io.apply(permit, alarm, s, rising || prevRun)) {
      io.drop(); broken = true;
    }
    last = now;
    prevRun = s.run;
  }
};
}  // namespace b2
