#pragma once
#include "wire.hpp"

namespace b1 {
struct Inputs {
  bool run = false, ready = false, fault = false, holder = false;
  bool end = false, arm = false, armRaw = false, holderRaw = false;
  uint32_t pieces = 0, rejects = 0;  // Deltas since preceding scan.
  uint32_t person = 0;              // Current reader evidence, zero on loss.
  uint32_t scan = 0;                // Resolved work-order edge, never latched externally.
  uint32_t utc = 0;
  bool policy = false;              // Current identity/order/clock window allowed.
};

/// Local production context. A permissive never commands motion.
class Station {
  enum Phase { WaitClear, WaitCard, WaitOrder, WaitArm, Active, Closing, WaitEnd } mode = WaitClear;
  Inputs prev{};
  uint32_t person = 0, order = 0, started = 0, lastRun = 0, lastScan = 0;
  uint32_t lastCheckpoint = 0, pieces = 0, rejects = 0;
  uint64_t runtime = 0;
  bool permit = false, broken = false, acknowledge = false, armReleased = false;
  const uint8_t station;
  const uint32_t epoch;
  const bool outputs;

  void clear() {
    mode = WaitClear;
    permit = false;
    person = order = pieces = rejects = 0;
    runtime = 0;
  }
public:
  Station(uint8_t id, uint32_t stream, bool enabled)
      : station(id), epoch(stream), outputs(enabled) {}
  /// A running machine at boot has no valid grant. Require a stopped acknowledgment.
  void captureBoot(const Inputs &in) {
    prev = in;
    if (in.run) mode = WaitEnd;
  }
  /// Operational request. Both physical outputs are locked in the stock image.
  bool permission() const { return permit && !broken; }
  /// Report an output that may be used as a local inhibit indication.
  bool attention() const { return outputs && (broken || prev.fault || mode == Closing || mode == WaitEnd); }
  /// Identification bound to the current candidate or open session.
  uint32_t operatorId() const { return person; }
  /// Order bound to the current candidate or open session.
  uint32_t workOrder() const { return order; }
  /// Build telemetry without mutating accounting state.
  Packet packet(Kind kind, const Inputs &in, uint32_t seq = 0, bool recovery = false) const {
    const bool fault = in.fault || broken || mode == WaitEnd || kind == Fault;
    const uint8_t flags = (in.run ? RunFlag : 0) | (in.holder ? Holder : 0) |
        (permission() ? Permission : 0) | (fault ? FaultFlag : 0) |
        (in.ready ? Ready : 0) | (recovery ? Recovery : 0);
    const bool scoped = mode == Active || mode == Closing;
    return encode(kind, flags, station, epoch, seq, in.utc,
                  scoped ? person : 0, scoped ? order : 0, runtime / 1000, pieces, rejects);
  }

  /// Advance one scan. Emit is a durable write callback and drive controls only the permissive.
  template<class Emit, class Drive>
  void tick(const Inputs &in, uint32_t now, bool admitting, Emit emit, Drive drive) {
    auto record = [&](Kind kind) {
      if (!broken && !emit(packet(kind, in))) {
        broken = true;
        permit = false;
        drive(false);
      }
    };
    const bool rising = in.run && !prev.run;
    const bool falling = !in.run && prev.run;
    const bool loss = !in.holder || (person && in.person != person);
    const bool bad = broken || in.fault || !in.policy || !in.utc || !admitting;
    if (mode == Active || mode == Closing) {
      if (prev.run) runtime += uint32_t(now - lastScan);
      if (prev.run || in.run) lastRun = now;
      pieces += in.pieces;
      rejects += in.rejects;
      if (mode == Active && (loss || bad || in.end || !in.ready ||
          now - started >= 28800000 || now - lastRun >= 900000)) {
        permit = false;
        drive(false);
        mode = Closing;
        acknowledge = loss || bad || !in.ready || !in.end;
        if (loss) record(BadgeLoss);
        else if (acknowledge) record(Fault);
        else if (in.run) record(Checkpoint);
      }
      if (rising) {
        if (mode == Active && permit) record(Running);
        else {
          acknowledge = true;
          record(Fault);
        }
      }
      if (falling) record(Stopped);
      if (mode == Closing && !in.run) {
        record(End);
        clear();
        if (acknowledge) mode = WaitEnd;
      } else if (now - lastCheckpoint >= 900000) {
        lastCheckpoint = now;
        record(Checkpoint);
      }
    } else if (mode == WaitEnd) {
      if (rising || falling || (in.fault && !prev.fault)) record(Fault);
      if (!in.run && !in.holder && !in.holderRaw && !in.fault && in.end && !prev.end) {
        clear();
        record(Checkpoint);  // Explicit, unscoped return to idle after a forced inhibit.
      }
    } else {
      if (in.run || in.fault || !admitting || broken || in.end || !in.utc) {
        clear();
        if (in.run) mode = WaitEnd;
        if (rising || (in.fault && !prev.fault)) record(Fault);
      } else if (!in.holder && !in.holderRaw) {
        clear();
        mode = WaitCard;
      } else if (mode == WaitCard && in.holder && in.person && in.policy) {
        person = in.person;
        mode = WaitOrder;
        started = now;
      } else if (mode == WaitOrder || mode == WaitArm) {
        if (loss || bad || now - started >= 120000) clear();
        else if (mode == WaitOrder && in.scan) {
          order = in.scan;
          mode = WaitArm;
          armReleased = false;
        } else if (mode == WaitArm && !in.armRaw && !in.arm) {
          armReleased = true;
        } else if (mode == WaitArm && armReleased && in.armRaw && in.arm && !prev.arm &&
                   in.ready && outputs) {
          mode = Active;
          started = lastRun = lastCheckpoint = now;
          // Persist identity and work order before closing the contact.
          record(Open);
          if (!broken) permit = true;
        }
      }
    }
    drive(permission());
    prev = in;
    lastScan = now;
  }
};
}  // namespace b1
