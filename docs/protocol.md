# Station interface v1

## PLC link

Use [Modbus RTU, application protocol 1.1b3 and serial guide 1.02](https://www.modbus.org/modbus-specifications). The PLC is the sole client. The board serves a configured address from 1 to 247, at 19,200 bit/s, 8E1. Use a linear trunk, suitable twisted pair, isolated reference, matched termination at the two physical ends when required and one controlled bias point. Verify vendor polarity and shield bonding. No gateway access to this trunk.

Use an interframe gap of at least 3.5 characters (2.01 ms rounded up) and discard incomplete frames with internal gaps over 1.5 characters (0.859375 ms). Standard RTU CRC16 starts at 0xFFFF, reflected polynomial 0xA001, low byte first on wire. Bad CRC, foreign addresses and broadcasts are silent and cannot mutate state. For addressed valid frames reject unsupported function (exception 01), invalid address span (02), malformed count or data (03), storage failure (04) and busy processing (06). A CRC cannot authenticate a sender. Physically restrict the bus and maintenance access.

[Register CSV](registers.csv) uses decimal zero-based PDU offsets and function numbers, unsigned big-endian words, most significant word first. FC03 at 0 for exactly 20 words reads one frozen snapshot. FC16 (0x10) at 100 for exactly 20 words writes one whole event. No other access. Both lengths extend the preliminary issue draft to include a renewal generation and retained counter. Unit 1 snapshot request including CRC is `01 03 00 00 00 14 45 C5`.

### Reader snapshot and PLC authority

- Version = 1. Status bits from least significant are 0 authenticated, 1 order valid, 2 policy valid, 3 trusted clock, 4 storage available, 5 reader healthy. Other bits zero. Eligibility needs all six, nonzero grant, operator, work order and step and independent PLC checks. Partial context only drives indications. Reserved word = 0.
- The board assigns a unique grant ID within the installation. The PLC binds it to the board boot counter and immutable context. It polls every 250 ms. Renew every 500 ms only with an unchanged identity, current policy and a successful challenge no older than 250 ms. Publish a new increasing refresh generation per renewal, lease at most 1,500 ms. Subtract elapsed time since renewal from the published lease. Set lease to zero immediately on invalidation. Do not publish eligibility on stale evidence.
- The PLC starts its own monotonic countdown only on a strictly newer generation, valid response within 100 ms and full eligibility. Repeated snapshots cannot extend a lease. Discard late responses. A changed boot counter, wrap, loss of holder, zero lease or invalid status latches loss. Require withdrawal, fresh acquisition and local re-arm. Without an explicit withdrawal a lost link can leave up to 250 + 100 + 1,500 ms plus PLC scan latency from the last challenge. The independent holder input must be evaluated locally on every scan. These bounds require measurement.
- Board status carries no output command. On local end or withdrawal the PLC closes the grant and refuses its reuse even if the board repeats it. The PLC posts the end event with the old context. A delayed end for a prior grant must not clear a new one.

### Event handoff

1. Capture every actual transition into a retained PLC FIFO with stable nonzero PLC epoch, sequence starting at 1, time quality and the cumulative 64-bit operating seconds. Keep the original snapshot until acknowledged. The PLC owns production event ordering. Use a separate local diagnostic log for board-only incidents. Do not insert a fabricated PLC event during a link outage.
2. Write only the oldest entry. The server snapshots all 40 data bytes, validates field ranges and consistency, and journals the source tuple and exact body before returning an application receipt. A normal FC16 reply only acknowledges transport. A repeated identical last entry gets the same receipt without another record. Any conflicting duplicate, hole or uncommissioned change of epoch triggers investigation. Do not reset sequence on power loss.
3. Read the accepted PLC epoch and sequence via FC03. Result 0 means no result, 1 durable success, 2 invalid, 3 gap, 4 conflict, 5 storage unavailable. Remove only an exact tuple match with result 1. On timeout retry identical bytes with bounded backoff without starving presence polls. Preserve pending events across faults, restarts and delayed replies.
4. Every 60 s when the FIFO is empty, submit a nonqueued current snapshot using event code 0 and the latest issued PLC sequence. It never advances either receipt. Never interpret an old snapshot as a new transition. Use the last measured feedback until it becomes stale, then show unknown. Keep a local running checkpoint at least every 60 s in separate retained storage.

## Application format

One 32-byte binary record per unconfirmed Class A uplink on FPort 10. Network byte order throughout. Avoid dependency on a network-server decoder. The station reference comes from the enrolled DevEUI and application binding. Preserve the original bytes during replay.

| Byte | Width | Meaning |
|---|---:|---|
| 0 | 1 | Version 1 |
| 1 | 1 | Event code |
| 2 | 2 | Quality, bits 0–1 = 0 synchronized, 1 RTC, 2 uncertain. Bit 2 = gap, bit 3 = counter reset. Other bits zero |
| 4 | 4 | Installation journal epoch, assigned before service |
| 8 | 4 | Contiguous journal sequence starting at 1, heartbeat carries the latest committed number, initially 0 |
| 12 | 4 | Observed Unix seconds UTC, zero only when uncertain |
| 16 | 4 | Operator reference or 0 |
| 20 | 4 | Work-order reference or 0 |
| 24 | 2 | Step reference or 0 |
| 26 | 2 | Feedback bits 0 RUN, 1 holder, 2 permission, 3 fault, 4 ready. Bits 8–10 state per [PLC contract](automation.md). Others zero |
| 28 | 4 | Low 32 bits of retained lifetime RUN seconds |

Codes are 0 HEARTBEAT, 1 SESSION_OPEN, 2 RUN_ON, 3 RUN_OFF, 4 SESSION_END, 5 FAULT, 6 POWER_FAIL, 7 BOOT, 8 TIME_UNCERTAIN, 9 UNAUTHORIZED_RUN, 10 CHECKPOINT, 11 STORAGE_ALARM and 12 BADGE_LOSS. Open, RUN_ON, RUN_OFF and end carry the original full context for attributed work. A RUN_ON must assert feedback and RUN_OFF must clear it. Use code 9 with actual feedback for unattributed edges, quarantine unexplained intervals. A badge loss can precede the actual RUN_OFF. Define a cloud session by the unique opening tuple, link consecutive events until explicit end and preserve the grant in the local audit record.

Golden RUN_ON with epoch 1, sequence 2, UTC 1800000000, operator 101, order 901, step 7 and counter 3600 is `0102000000000001000000026b49d20000000065000003850007030700000e10`. The base64 value is `AQIAAAAAAAEAAAACa0nSAAAAAGUAAAOFAAcDBwAADhA=`.

### Receipts and replay

The sole downlink is an unconfirmed FPort 11 receipt, exactly ten bytes. Version u8 = 1, commissioned station u8 (1–25 in the initial fleet), journal epoch u32 and highest contiguous committed sequence u32. Example for station 1 through event 2 is `01010000000100000002`. Require a validated unicast LoRaWAN session, fresh network frame counters and the authorized backend publisher. Reject everything else. Accept only a strictly advancing cursor no higher than the highest contiguous sent sequence, for this exact station and epoch. Persist before reclaim. An invalid or duplicate receipt has zero effect on grants, PLC state and journal.

Transmit new records, interleave retries of the oldest gaps with a bounded rotating replay window and repeat receipts on duplicates. Sending exclusively the oldest entry would deadlock a batch waiting for eight entries. Coalesce after eight newly contiguous events or an hour of waiting and schedule on an available Class A receive window. Keep the rate limits in the [radio plan](radio.md). Store radio counters separately from journal identifiers. Rotate journal epoch before wrap after controlled reconciliation. Fail closed on ambiguous recovery.

## Persistence design

Use FRAM for redundant metadata, source receipts, checkpoints and staging. Commit the full record with local context to a pre-erased NOR log before reporting durable handoff. A 512-byte slot uses a body page and a separate commit page. Include magic, schema, length, epoch, sequence, grant, PLC tuple, original mailbox, exact radio record and CRC-32/ISO-HDLC over the body excluding the CRC field. Verify the body, program the commit marker last, read back, then update alternating metadata copies with generation, CRC and final marker. Never erase a sector containing an unacknowledged entry. Provision separate sectors for the signed catalog. Rebuild after power loss by scanning committed slots newer than the last valid metadata copy and reconciling the last PLC receipt. Keep that receipt and its original content even after reclaim. Incomplete tails may be discarded, internal corruption or contradictory generations require service and preserved evidence.

A 12 MiB log provides 24,576 gross slots. Qualify at least 16,000 usable after reserves, defect handling and erase granularity. This covers both 14 days at 200 events/day and seven days at 60/hour (10,080). Alarm at 80% of usable space, inhibit new sessions at 90%, reserve closure and incident capacity. Never overwrite unacknowledged entries. If full, retain the PLC queue, signal loss of accounting capability and follow the local stop policy. Export using authenticated maintenance access and reconcile through the same ingestion path. Release space only after verified persistence. Measure wear, sustained traffic, worst-case commit duration and hold-up rather than extrapolating from nominal capacity.
