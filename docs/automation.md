# Automation team handoff

**Each production cycle requires the assigned badge to stay in its holder, a valid work order and a deliberate local start.** The machine PLC decides whether to grant production permission. The custom board supplies identity and order evidence. The PLC also monitors the holder directly. Neither a successful card check, QR scan, incoming packet nor restored connection may start or restart a machine.

This document specifies behavior for the automation team to implement and validate. It contains no PLC program or approved machine circuit.

## Safety boundary

Production authorization is an administrative control. Keep personnel protection, guard interlocks, emergency stop, reset, prevention of unexpected motion and isolation of hazardous energy in the machine's independently validated safety design. A standard PLC, card holder, RFID reader, serial link and radio have no assigned safety integrity here. If an assessment identifies operator presence or stopping on badge removal as a safety function, the responsible machinery safety engineer must specify and validate a suitable independent system before installation. A retained card proves neither the person's presence nor their fitness to operate.

For installations in Brazil, review the current [Ministry of Labor NR-12 text](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-12-atualizada-2025.pdf/view), particularly sections 12.3–12.6, 12.11 and the applicable machine annexes. Include the [ministry's application manual](https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/manuais-e-publicacoes/2022/manual-de-aplicacao-da-nr-12.pdf/view) in the engineering review. Require a machine-specific risk assessment and documented acceptance by the responsible qualified professionals. These documents and lab tests alone cannot establish compliance.

When authorization is lost, prohibit a new cycle immediately and request the **local, machine-specific controlled stop**. The automation team must define the stopping sequence, feedback, maximum response and escalation for each machine. Never use badge loss to cut power directly. Keep all local stop and protective functions available regardless of authorization, communications, software or storage state.

## Select the PLC on a bench

| Candidate | Available resources | Selection gate |
| --- | --- | --- |
| Schneider Electric Modicon TM221C16T, pilot reference | 24 V DC, 9 digital inputs, 7 sourcing transistor outputs, one serial port. SL1 supports Modbus Serial IOScanner as RS485 RTU master with FC03 / FC16. A separate USB programming port remains available. | Validate adequate retained storage for the transition queue, including loss of battery backup. The automatic power-loss save covers only 50 words. |
| Delta DVP14SS211T, compact alternative | 24 V DC, 8 digital inputs, 6 transistor outputs. COM2 supports RS485 Modbus RTU master operation, with COM1 for programming. PLC LINK documents FC03 / FC16. The SS2 memory map lists 192 and 1,920 latched data words in separate ranges. | Verify output polarity, addressing, word order, separate read and write functions, block size and retention on the exact firmware. Verify serial settings after power-up in STOP. The SS2 real-time clock cannot supply outage duration. |

Use the [M221 hardware guide, pp. 97–99](https://download.se.com/files?p_Doc_Ref=EIO0000003313&p_File_Name=M221-Hardware-Guide-EN-EIO0000003313-04.pdf&p_enDocType=User+guide#page=97) and [programming guide, pp. 43–44, 124–125, 129–137](https://download.se.com/doc/EIO0000003297/M221-Programming-Guide-EN-EIO0000003297-04.pdf#page=44). For the alternate, see the [Delta catalog, DVP-SS2 model table](https://filecenter.deltaww.com/Products/download/06/060301/Catalogue/DELTA_IA-PLC_DVP_TP_C_EN_20231023.pdf#page=45) and [DVP programming manual, sections 2-5 to 2-6 and 2-76 to 2-78, plus PLC LINK](https://filecenter.deltaww.com/Products/download/06/060301/Manual/DELTA_IA-PLC_DVP-ES2-EX2-EC5-SS2-SA2-SX2-SE-SE2-TP_PM_EN_20241031.pdf#page=41). See also [Delta PLC LINK modes and limits](https://filecenter.deltaww.com/Products/download/06/060301/Manual/DELTA_IA-PLC_DVP-ES2-EX2-EC5-SS2-SA2-SX2-SE-SE2-TP_PM_EN_20241031.pdf#page=130). Compare local support, engineering tools, spare stock, retention hardware and installation effort before buying for the fleet.

### Set up the pilot link

1. In EcoStruxure Machine Expert Basic, select SL1, Modbus Serial IOScanner, RS485, 19,200 bit/s, even parity, 8 data bits and 1 stop bit. Select RTU and add the board as a generic slave at its provisioned unicast address. Configure FC03 for the grant and receipt, FC16 for the oldest pending event with its original feedback snapshot, following the [station protocol](protocol.md). Use a cyclic read and a triggered write for a pending event or a separate periodic nonqueued snapshot. Disable initialization writes. Set a 100 ms response timeout and verify cycle times under load.
2. The [M221 serial RJ45 pinout](https://www.se.com/us/en/faqs/FA231258/) assigns 4 to D1/+, 5 to D0/− and 8 to signal common. Leave pin 7 (+5 V) and unused pins disconnected. Keep this serial port separate from Ethernet. Restrict physical and service access. Only the PLC initiates exchanges on this link.
3. Monitor the scanner status from the PLC. The M221 guide warns that a communication interruption stops the scanner. Exercise scanner recovery separately from production re-arming. Treat stale channel images as invalid even if they still contain a valid-looking grant. Confirm the application watchdog and scan budget with all communication tasks running.
4. Start with one PLC and one board per machine. To share a PLC between nearby machines, use one PLC master with separately addressed boards on a qualified bus, or independent master ports. Keep each machine's signals, sessions, timers, queues, fault latches and permissions separate. Never connect competing masters. Check common failure impact, cable routing, I/O capacity, scan time, serial traffic and retention before grouping. Test simultaneous activity and one silent node without missing another station's deadline. Revert to independent links if deadlines fail.

## Allocate logical I/O per machine

The example uses M221 terminal labels. The Delta alternative can use X0–X7 and Y0–Y5 in the corresponding order, with expansion if maintenance input I8 is required. Confirm type, polarity, load, isolation, filtering and voltage with the actual machine drawings. The output allocations describe the existing machine controller's normal production interface. They do not authorize direct connection to an actuator.

| Point | Signal | Interpretation |
| --- | --- | --- |
| I0 | `holder_present` | Independent, normally open contact closes only at full insertion. Open circuit or broken wire means absent. |
| I1 | `run_feedback` | Qualified feedback of actual operation from the machine. Establish its meaning and minimum pulse duration on site. |
| I2 | `local_start` | Deliberate new local request. Require prior release of a held signal. |
| I3 | `local_stop` | Status of the existing normal stop request, always takes priority over start. |
| I4 | `machine_ready` | Diagnostic indication from the machine controller. |
| I5 | `machine_fault` | Diagnostic fault summary. Unknown or inconsistent indications inhibit new grants. |
| I6 | `end_session` | Local finish or logout request. |
| I7 | `local_ack` | Acknowledge a cleared production fault only. Never resets safety functions or starts a cycle. |
| I8 | `maintenance_mode` | Optional approved local selection. Keep production inhibited and audit entry and exit. |
| Q0 | `cycle_permitted` | Permission for the next local cycle. Its removal must prevent new starts without interrupting a required stopping sequence. |
| Q1 | `controlled_stop_request` | Request to the existing normal cycle controller upon withdrawal. Require a documented local response even if the monitoring system loses power. |
| Q2 | `scan_order` | Badge accepted, waiting for a work order. |
| Q3 | `ready_lamp` | Local production conditions met. |
| Q4 | `run_lamp` | Actual run feedback. |
| Q5 | `attention` | Fault, expired permission or missing evidence. |
| Q6 | Spare | Unassigned on the pilot. |

### Survey record for every machine

Copy this form to the controlled commissioning file for each station. Unresolved mandatory fields prevent commissioning.

| Group | Record |
| --- | --- |
| Installation | Opaque machine and device IDs, installation epoch, fixed cabinet location, diagram revision, responsible engineer, PLC type and firmware, program checksum, tool version and rollback copy |
| Each I/O point | Terminal, source, PNP/NPN or dry contact, active level, voltage, expected current and inrush, isolation, normal and broken-wire state, filtering, shortest valid pulse, signal validity and independent test result |
| Process | Define what constitutes RUN for this machine. Distinguish energized, spindle or motor on, cycle active and productive operation. Obtain the process owner's approval. |
| Timing | Measured maximum scan, poll latency, insertion debounce, start confirmation timeout, controlled stop profile and feedback timeout, session timeout, timebase tolerance and maximum unobserved interval |
| Controller | Watchdog response, reset behavior, retention depth and endurance, RTC source and outage behavior, diagnostics, service interface and access controls |
| Acceptance | Reviewed electrical drawings, safety validation reference, service and recovery instructions, test report and signed release |

## PLC state and permission

Separate the PLC program into input conditioning, board polling, local authorization, state transitions, timing, retained event storage and output handling. Process stop and fault inputs every scan even while waiting for serial traffic. Read a consistent FC03 grant snapshot. Reject stale, mismatched, partially updated or out-of-order data. Never let a duplicate generation extend the lease. Send the immutable oldest pending event and its original feedback through FC16. Do not replace feedback with the latest status while retrying. A successful write only confirms transport. Remove a pending record only on a matching durable board receipt from a subsequent poll. No board field supplies a motor command or safety reset.

| Code and state | Admission and exit |
| --- | --- |
| 0 BLOCKED (LOCKED) | Default inhibit. Clear stale grants and requests after cold or warm restart. Accept fresh identity only with I0 present and matching local evidence. |
| 1 IDENTIFIED (WAIT_WO) | Bind station, operator and session. Wait for a newly scanned work order and operation step for this session. Reject an earlier QR and a different operator. |
| 2 READY (AUTHORIZED_IDLE) | Accept the order only if valid for this machine and operator, with a live lease and healthy machine. Require a fresh local start edge and verified run feedback before recording RUNNING. A stuck start input cannot start a cycle. |
| 3 RUNNING | Count verified operation. Freeze the operator, order and step. Prevent reassignment until stopped and explicitly closed. A normal stop with feedback off enters PAUSED. End, permission loss and fault take precedence. |
| 4 PAUSED (STOPPED_SESSION) | Hold the same session while all evidence remains valid. Resume requires all readiness checks and another local start. Finish closes the session. |
| 5 FAULT | Inhibit production, latch the reason and observe feedback until stopped. Require the cause to clear, local acknowledgement and fresh badge and order acquisition before any new start. |
| 6 MAINTENANCE | Enter only stopped, after ending production and verifying local maintenance authority. Log entry and exit. Follow the approved maintenance procedure. Return to BLOCKED. |
| 7 RECOVERY_REQUIRED | Deny grants when previous operation, time, counters or retained data cannot be verified. Preserve the evidence. After authorized reconciliation and acknowledgement return to BLOCKED. |

The PLC must prioritize local stop, faults and permission loss over all grants in the same scan. Detect missing run confirmation, unexpected motion, inconsistent feedback and stop timeout against limits set for each machine. Log the reason and require local investigation. A close or withdrawal during a cycle latches a stop request, invalidates permission and preserves attribution through actual stop. Once stopped, record the final counter against the old session before clearing it. Return to BLOCKED unless a fault needs acknowledgement. A new grant cannot cancel a pending stop.

### Continuous presence and fault handling

- Check I0 every PLC scan. On loss, latch withdrawal immediately. Qualify insertion against bounce. Reclosing the contact does not restore a grant. A stuck contact alone cannot authorize production.
- The board challenges the same credential using the local PN5180 and DESFire EV3 interface every 250 ms. Reject a changed credential or authentication failure, expire unavailable evidence within 1 s and immediately publish withdrawal in its local register image on detected loss. Bind every renewal to the same active session. A successful check is valid only for that session.
- Poll every 250 ms. The board publishes a fresh generation every 500 ms only while eligible. At response time require authenticated evidence no older than 250 ms, otherwise withhold renewal. Accept only a fresh response within 100 ms of the request. Limit the independent PLC monotonic timer to the reported remaining lease, capped at 1,500 ms. Zero means expired. Stop refreshing on stale reads, errors and repeated generations. A withdrawal invalidates the grant immediately upon receipt.
- If the direct contact fails and the withdrawal cannot be read, the conservative bench bound from last valid authentication to lease expiry is 250 + 100 + 1,500 = 1,850 ms plus PLC scan latency. The 1 s reader expiry is a separate deadline. Validate the transport and scan assumptions, input filtering and machine response. This calculation gives neither time to standstill nor a safety reaction time.
- Limit each bench session to 8 h total and 15 min idle even with renewals. Apply earlier policy expiry. On expiry, badge removal, replacement, reader failure, invalid policy, PLC or board restart, or local communications timeout, require a fresh insertion, identification and a new order scan. Do not replay old grants.
- Loss of the radio, gateway or cloud alone leaves local checks running against valid offline records. Stop issuing new permission if evidence expires or the journal cannot accept required transitions. An ACK can retire telemetry only.

## Account for actual run time

Use a monotonic PLC timebase and the qualified operating feedback. Accumulate subsecond time across pauses and export the retained lifetime counter `run_s` as unsigned 64-bit whole seconds over Modbus. The radio sends only the low 32 bits. Never derive hours from the permission bit, operator login duration, packet arrival times or radio coverage. Preserve the lifetime counter across shifts, order changes and restarts. Count feedback remaining active during a controlled stop until it ends. Flag unexpected operation outside a valid session as unattributed and investigate. Never assign such time to the next order.

Snapshot session references, transition sequence, state, reason and counter together at each change. While running, maintain a separate persistent checkpoint every 60 s as a bench target, subject to endurance testing. Include the full cumulative value in each PLC event. A start at 12,000 s, pause at 12,120 s, resume at 12,120 s and stop at 12,180 s yields 180 s for that order, independent of pause length or retransmission. A decrease of the full counter, a replaced PLC or unknown continuity requires reconciliation before calculating further deltas. Preserve raw observations and record a new baseline. Never count power-off time.

Keep a retained first-in, first-out queue of at least 16 transitions per station for the bench, preferably 32 or more. Size the production queue from the peak transitions per second multiplied by the longest supported board outage, plus stop and fault reserve. Clear only entries confirmed durably stored by the board. A full queue must raise a visible fault, prevent new work and preserve unread entries. If an event cannot be recorded, latch a gap and reconcile from the cumulative counter before resuming. Do not invent missing intervals.

For M221, reserve the 50 automatically saved words for critical recovery metadata and counter copies with generation and integrity checks. At 20 words per event, 16 records require at least 320 words plus metadata. Qualify additional retained storage for the entire queue, including battery failure, before accepting the controller. Test memory initialization and downloads that reset saved values. If persistence cannot be demonstrated, select another controller or redesign the storage path. Back up the baseline and pending events before service. A retained identity helps recover accounting only. Clear the production grant on every restart.

### Classify events and uncertainty

Keep local operating state separate from link health (ONLINE, STALE, OFFLINE), signal validity and UTC timestamp quality (SYNCED, RTC, UNSURE). A missing message cannot create a stop edge. Timestamp each qualified edge at observation using the monotonic clock and the best available UTC reading. Preserve boot markers and clock changes. A clock correction cannot change elapsed RUN time. Keep session elapsed, measured RUN, known idle and unknown intervals separate. A run-time ratio alone cannot establish OEE.

Record session changes, RUN rise and fall, unexpected RUN, machine fault, lost grant, uncertain time, reset and recovery as distinct evidence. If the last known state was RUNNING and power failed, preserve the last good checkpoint and first valid post-boot observation as bounds. Mark the interval interrupted and unknown. Never extrapolate the final edge. Record a power-fail event if it was observable, otherwise record the discontinuity on boot.

### Bench acceptance trace

These are test vectors for the automation team. Verify them with timestamped input traces before field use.

| Stimulus | Expected activity |
| --- | --- |
| Badge A held, valid order A, then fresh local START | BLOCKED → IDENTIFIED → READY → RUNNING only after feedback rises. The operator and order remain fixed. |
| 45 min continuous feedback followed by a normal stop | PAUSED, one measured segment totaling 2,700 s within documented tolerance. |
| 900 s RUN, 300 s stopped, 1,800 s RUN, repeated stop indications | Two segments, 2,700 s measured, 300 s idle, no duplicate stop. Require deliberate resume. |
| Operator B or order B during A's active session | No reassignment. Require stop, explicit closure and fresh badge and QR for B. Removing A withdraws permission. |
| Lost grant during RUN or machine fault | Log cause, inhibit starts, follow approved local stop policy and retain actual feedback through stop. No automatic resume. |
| Gateway unavailable, local authorization healthy | Continue measurement. Flag connectivity separately. No fabricated OFF edge. |
| Power fails while running or during queue update | No start after reboot. Check queue and counter integrity. Enter RECOVERY_REQUIRED if continuity is uncertain. |
| Unsigned 32-bit radio counter moves from 4,294,967,290 to 4 | Credit 10 s only if continuity and a single wrap are proven by elapsed time and uninterrupted history. Otherwise flag uncertainty. |

## Required evidence from the automation team

1. For each machine, identify the existing controller, operating feedback, normal start/stop interfaces, safe operating modes, stop profile and local response limits. Supply the signed risk review and approved I/O schedule before any field connection.
2. With an isolated bench simulator, exercise held start, QR before badge, wrong order, stale generation, badge swap with I0 still high, broken holder wire, reader silence, link loss, simultaneous loss and start, power return and reconnection. Verify zero automatic starts. Capture input, PLC state, lease, request and feedback times.
3. Simulate run/pause/resume, rapid transitions between polls, retransmission, outage and power loss during a queue write. Compare the retained counter to an independent timer within the agreed scan, input-filter and timebase tolerance. Verify the same transition cannot be credited twice.
4. Submit the PLC project, firmware and tool versions, backup and restore procedure, verified register trace, measured time limits and test results for approval. Keep operational files and access credentials in controlled storage.
