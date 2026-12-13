# B2 retained counts, storage recovery and telemetry

This is an engineering prototype for a disconnected test fixture. Keep motion and protective functions independent of the station. No downlink can start a session or set an output. The stock synthetic image probes the memories without enrolling them or transmitting RF. It cannot operate a machine.

## Reproduce the Linux checks

From the project root, with the project Python environment, Make and a C++17 host compiler with ASan and UBSan, run the following.

```sh
make -C firmware/b2/data test
```

The runner creates temporary synthetic SPI media, modem transcripts and SQLite databases. It writes the scheduler results to `firmware/b2/data/build/fleet-radio.csv`. The tests open no UART or network socket. To run the controller tests as well, use `make -C firmware/b2 test`. For the target build and private offline profiles see [B2 firmware](firmware-b2.md).

## Hardware contract

| Device | Pins and behavior |
| --- | --- |
| [RAMXEED MB85RS4MTYPF-G-BCERE1](https://www.ramxeed.com/assets/images/products/datasheet/FeRAM/s2/MB85RS4MTY-DS3v2-E.pdf#page=11) | PB8 active low, 512 KiB FRAM, RDID `04 7F 49 0B`. Reject the non-Y part ending in `03`. |
| [Winbond W25Q64JVSSIQ](https://media.digikey.com/pdf/Data%20Sheets/Winbond%20PDFs/W25Q64JV_RevK_3-10-21.pdf) | PB9 active low, 8 MiB NOR, JEDEC `EF 40 17`. Sector erase 4 KiB, page program limited to 256 bytes with no page crossing. |
| SPI4 | PE12 SCK, PE13 MISO, PE14 MOSI. Mode 0, MSB first. Both selects idle high. Confirm idle levels on WP and HOLD and the CS timing for both devices. Do not share the bus with another master. |
| [Grove Wio-E5 HF AT](https://wiki.seeedstudio.com/Grove_LoRa_E5_New_Version/) | UART5, PC12 transmits and PD2 receives. Verify the exact hardware supply, logic levels, AT revision and 9600 8N1 profile under load. |

Use the production XML pin check in addition to checking the fitted component markings, pull-ups, decoupling, signal integrity and voltage margins. The target holds initialization until 550 ms of uptime. A wrong ID, protection state, busy device at recognition or failed transaction inhibits admission.

## Storage rules

[Memory](../firmware/b2/data/memory.hpp) implements bounded SPI transactions. [Journal](../firmware/b2/data/journal.hpp) and [Data](../firmware/b2/data/data.hpp) manage retention. Fields internal to the memories are little-endian for the STM32 target. Wire fields remain big-endian.

1. **Enrollment.** Use a new, never reused nonzero stream epoch for each fresh pair of fixture-prepared media. Verify virgin contents and a protected registry before the first private boot. Bytes 0–95 and 256–351 of FRAM and 0–23 of NOR must each be `FF` for initial binding. Factory FRAM contents are not assumed. Firmware tests sentinel areas only. It never erases the NOR enrollment sector. Initial binding performs a single NOR program with a bounded status poll. Incomplete first enrollment, a missing cursor with an existing binding or a mismatched station, geometry or epoch requires controlled reconciliation. Never clear identifying bytes to revive a stream.
2. **Commit.** Each event goes to a 64-byte FRAM slot starting at offset 4096, with the 36-byte payload and CRC32. Readback precedes publication in the next cursor bank. Two 96-byte FRAM banks at offsets 0 and 256 alternate. Each stores generation, stream, cumulative cursors, UTC floor, session status, idle-fault count, retained snapshot, CRC and complementary seal. Invalidate the old target bank, verify, write and compare the body, write the seal last and compare the full bank. Only an intact previous bank survives an interrupted commit. Inconsistent sealed data stops the station.
3. **Counter retention.** Each accepted piece or reject and each elapsed second during a session triggers a retained snapshot without creating a separate radio event. The application also writes events on measured RUN transitions, end, fault and periodic checkpoints. An interrupted session never restores permission. The recovery boot preserves the last committed identity and counters with the recovery flag. The receiver withholds OEE for that interrupted session. A physical cut before the next durable commit can still lose an in-flight observation. Independent counting, measured power hold-up and reconciliation remain necessary for any zero-loss requirement.
4. **Archive.** The staging ring uses 4,096 FRAM slots. The first NOR sector holds the binding. The other 2,047 sectors hold 131,008 records. At most one erase, program or verification step is issued per service call. A complete group of 64 records remains in FRAM until every NOR record compares equal and the new archive boundary is committed. After a reset, the in-flight sector can be erased and recopied. Reuse requires retirement of its entire previous range. The NOR busy timeouts are 600 ms for erase and 15 ms for programming. These are service deadlines, not loop delays.
5. **Capacity.** Block a new session at 130,944 pending records, 4,032 unarchived records or within 64 increments of sequence exhaustion. One sector is reserved for forced closure. Consecutive unscoped, identical fault flags within 60 seconds share one event and a durable local duplicate tally. Scoped faults and changed flags remain separate. A full intact queue continues draining with RF enabled even when the boot event cannot fit. Record the delayed boot with uncertain time after space returns. The application remains inhibited until a new local restart and its ordinary checks. An enrollment mismatch, integrity failure, exhausted sequence, disabled RF or damaged hardware requires authorized local extraction and reconciliation. Do not erase pending data.
6. **Clock and identity.** The controller verifies RTC progress independently of the journal. The journal rejects a new opening with missing or regressing UTC. Abnormal later readings are marked uncertain. The station cannot independently authenticate a wrong but advancing clock after an unobserved outage. Verify time against a trusted reference before restarting and reconcile a clock fault before accepting a new plan.

These CRCs guard against accidental corruption. They do not authenticate untrusted media. Secure the local fixture, SPI, SWD, UARTs and broker and protect the private commissioning catalog.

## Radio and existing OEE interface

Use the same [network enrollment, gateway and server contract](network-b1.md) and [OEE plan](oee-b1.md). The [B2 modem client](../firmware/b2/data/modem.hpp) keeps the 36-byte version 2 event on FPort 10, the 10-byte cumulative persistence receipt on FPort 11 and the existing ChirpStack decoder. Keep receipt delivery limited to the authenticated, bound application. The reader and modem interfaces never exchange raw identities or order text.

The [Seeed AT specification](https://files.seeedstudio.com/products/317990687/res/LoRa-E5%20AT%20Command%20Specification_V1.0.pdf) is a starting point. Verify the modem's exact replies before pilot use. The host checks OTAA mode, sets the application port and requests a new join. The private profile assumes AU915 DR3–5 and at least 36 available application bytes from `AT+LW=LEN`. DR2 or zero length defers the whole record and probes the MAC with a rate-limited empty message. No fragmented application record is sent. A serial timeout, error or oversized line aborts the exchange. The parser drains stale input, requires a 25 ms quiet gap before the next request and reads at most 96 bytes per service call.

Allow at least 10 seconds plus up to 4 seconds of jitter after AT completion before the next ordinary exchange. An idle heartbeat is due every 15 minutes. The first join is staggered. Rejoin backs off from one minute to one hour. Two hours without receipt progress on outstanding uploads triggers rejoin. The sender keeps up to 16 transmitted events in flight, replays pending records and retires only a matching unicast cumulative receipt through a previously submitted record. A heartbeat cannot fill a sequence gap. The receipt parser has no machine command handler. An attacker with physical access to the modem UART could falsify a receipt, so the UART is inside the trusted enclosure.

The schedule is a test hypothesis. It does not establish legal transmission limits or gateway capacity. Keep RF disabled until the selected antenna, module, area-specific rules, duty limits, measured message rate, downlink airtime, receive windows, interference and recovery time are qualified. A deployment may require a slower schedule, lower event volume, more gateways or wired collection.

## Evidence and remaining work

| Test | Synthetic result or acceptance question |
| --- | --- |
| [Native SPI and application](../firmware/b2/data/native.cpp) | Simulated cuts across 421 byte boundaries of an append and 768 one-bit cursor corruptions. Recovered the last committed 8,998 pieces and 899 s in a recovery boot. A hung NOR transfer inhibited service. A reduced ring exercised erase, torn sector recovery and rollover. |
| [Modem and fleet](../firmware/b2/data/network.cpp) | A full 128-slot test queue drained after a rejected boot while admission remained locked. Ten absent or malformed receipt scenarios preserved pending records. A stale combined transcript could not satisfy the subsequent request. |
| [Cloud test](../firmware/b2/data/cloud.py) | 25 simulated controllers passed through the actual station, FRAM model and wire codec. Ingesting 500 shuffled deliveries produced 125 distinct events and 25 receipts. The synthetic OEE was 31.6667% from 19 good pieces at a 10 s ideal cycle over 600 planned seconds per machine. A conflicting duplicate quarantined one stream. An interrupted SQLite transaction preserved the committed records and receipt. |
| Bench acceptance | Verify physical counters and timing under simultaneous reader, RTC, FRAM, NOR and radio traffic. Interrupt power at each commit step. Measure CS, reset, supply levels, component temperature, boot, maximum scan latency, contact status and retained counts. Repeat after a long outage and with each candidate cabinet and cable set. |

The separate fleet scheduler test runs the actual modem state machine with 25 independent mocked cursors and deterministic virtual clocks over eight hours. It exercises 12, 30, 40, 50, 60 and 120 persistent events per hour per station with and without an outage from hours 1 to 3. In the 60 and 120 cases all 12,000 and 24,000 distinct events respectively reached a synthetic receipt by shift end. Each event is a persistent station update, not a pulse. The model assumes DR3, two seconds per submitted frame and successful cumulative receipts on the next exchange after every eight events. It excludes gateway contention, RF collisions, infrastructure delays, physical flash timing and hardware resets. The OEE check uses local envelopes without MQTT or RF. Reproduce the separate broker integration as documented in the network guide.
