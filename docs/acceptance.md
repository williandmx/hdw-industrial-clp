# Qualification and release gates

All cases below are planned unless recorded with dated evidence. Use isolated signals and dummy loads on the bench. Site trials require the responsible professionals' machine-specific risk assessment, reviewed electrical design, controlled commissioning procedure and sign-off. Apply current Brazilian [NR-10 and NR-12 requirements](https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/seguranca-e-saude-no-trabalho/ctpp-nrs/normas-regulamentadoras-nrs) where applicable. No software test establishes electrical, EMC, radio or machinery compliance.

| ID | Owner and test | Pass criteria and evidence |
|---|---|---|
| SYS-01 | Integration, bind a board, replace it and replay late events | Inventory retains correct machine, epoch, operator, order and step. Foreign traffic rejected. Save anonymized map and audit log. |
| SYS-02A | Controls, try held start, absent, removed, substituted or unreadable card, stuck switch, early or invalid QR, expired catalog, lost link, reboot | No automatic starts or grant transfer. Capture local traces of inhibition, re-arm, controlled stop and actual standstill per approved profile. |
| SYS-02B | Firmware, tear a multiword request, alter CRC, replay stale renewal, send unexpected ports, duplicate grant or radio command | Malformed requests never renew authority. No downlink reaches PLC control. Save packet and generation traces. |
| SYS-03 | Controls and reporting, simulate 45 min continuous, then 15 + 30 min split with a pause | Both trials total 2,700 s each, pause excluded. Compare physical measurements to calibrated timebase and approved error budget. Test wrap, gap, power loss and uncertain time independently. |
| SYS-04 | Electronics, switch power at each commit phase, reset PLC and board separately, exhaust queue, disconnect WAN and gateway independently | Recover all committed events or explicitly isolate corruption. No false STOP, lost pending record, silent overrun or restored grant. Capture hold-up waveform under worst load, recovery cursors and gap alarms. |
| SYS-05 | Backend, reorder 1/3/2, duplicate identical and conflicting bodies, drop receipts, crash after commit, restore backup | Cursor moves 1/1/3, repeated identical input counts once, conflict freezes stream. No acknowledgment past a gap. Verify service export and exact reconciliation. |
| SYS-06 | Electronics, review isolation, schematic, ERC/DRC, load/thermal margins and transient test reports | Signed evidence for the as-built fixed installation, no unresolved safety blocker. Mobile installations need separate qualification. |
| SYS-07 | Operations, test all 25 positions, simultaneous shift changes, burst and backlog recovery | [Radio targets](radio.md) met per station under load, recovery measured and verified. Replace a node with a spare and restore configs without identity reuse. |

## Sequence and rollback

1. Survey all machines using the [inventory sheet](survey.csv) in private storage. Freeze signal definitions, acceptable stop behavior, reader dimensions, order format, key issuer, credential expiry, actual number of stations per PLC and legal radio profile. Identify existing controllers and available cabinet power. Prioritize one representative machine.
2. On Linux, test the byte vectors, timers, storage and cloud contract with synthetic data. Then build a non-actuating A0 prototype. Perform design review, isolated bench tests and hardware-in-the-loop qualification. Capture actual component revisions, compiler settings, firmware hash, PLC backup and measurement equipment.
3. Observe only on one fixed machine after engineering release. Reconcile shifts against independent records. Enable operational permission only following separate authorization and validated tests. Next qualify a small group spanning machine types and noise conditions. Expand to 25 after documenting capacity, operator feedback and support ownership.
4. On discrepancies suspend rollout, preserve the journal and PLC evidence, and have qualified personnel restore the previously approved machine configuration per site procedure. Do not bypass interlocks. Reconcile counters, revoke replaced identities, restore approved signed software and policy, then repeat the affected cases before resuming.

Store test reports outside Git with case, station, time, expected and measured values, trace location, deviations, responsible person and release decision. Record spares, credentials custodian, recovery runbook, calibration schedule, incident contact and agreed recovery objectives.
