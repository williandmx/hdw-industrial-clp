# Telemetry, traceability and the Tractus boundary

## Processing path

Run the network server on a protected site LAN with persistent PostgreSQL, Redis and an authenticated broker. Provide backup power, redundant time sources, disk monitoring and tested off-host restores. Limit gateway ingress to Basics Station mTLS. Keep device enrollment and keys out of the Internet-facing tier. Use an outbound TLS connection over the site VPN from the site collector to the tenant's ingestion service. An unavailable WAN should create a visible backlog without changing machine eligibility.

1. Subscribe to `application/<application-id>/device/+/event/up` using the [ChirpStack JSON MQTT integration](https://www.chirpstack.io/docs/chirpstack/integrations/mqtt.html). Match topic and [UplinkEvent](https://www.chirpstack.io/docs/chirpstack/integrations/events.html) applicationId and devEui to the inventory. Reject unknown or retired bindings, wrong epoch, malformed base64, unexpected port, bad length, reserved bits, unsupported codes and inconsistent context. The authenticated tenant and historical device binding determine machine identity.
2. Stage immutable bytes, digest, first reception, server time, source, quality and radio metadata in a local transaction with an outbox. Retry transient delivery failures with jitter and an increasing delay capped at five minutes. Keep quarantine evidence access-controlled. Archive conflict and validation metrics without leaking QR, card data or keys to logs.
3. Submit batches idempotently to the final Tractus ingestion boundary. In one durable transaction lock the installation cursor, compare bytes on key collisions, insert immutable rows, advance across consecutive records only and enqueue the new receipt in an outbox. Same key and same bytes is success. Same key with different content freezes that stream and opens an incident. Never advance over a missing event. A late event can close a hole. A heartbeat updates observation freshness only.
4. The **final durable ingestion database** is the receipt authority. No receipt on local staging alone, MQTT PUBACK, confirmed LoRaWAN traffic, an HTTP timeout or a failed commit. A Linux test store may impersonate the final database only for synthetic tests. Have the site collector retrieve the authenticated cursor after uncertain HTTP outcomes. Retry the same bytes across restarts. Do not delete pending events until durable delivery is known.
5. The sole receipt worker coalesces the highest eligible cursor and publishes to `application/<application-id>/device/<dev-eui>/command/down` with matching devEui, confirmed false, fPort 11, base64 receipt and MQTT retain disabled. Limit outstanding queued receipts per device, apply expiry, monitor queue saturation and regenerate a lost receipt from committed state on replay. Do not dequeue unrelated downlinks. The board validates the [wire contract](protocol.md). No API below controls a machine.

## Proposed internal API

These are integration requirements to negotiate with the Tractus owner. No existing vendor endpoint, credentials or deployed service are assumed. Authenticate machines via workload identity and mTLS, enforce tenant scope from that identity, restrict operators to assigned sites and separate read, ingest, receipt and provisioning permissions.

| Method and path | Contract |
|---|---|
| POST `/v1/industrial/events:batch` | At most 100 events for one binding, fields deviceId, epoch and records of base64 data plus UTC receivedAt. Idempotent by event key. After commit return 200 with throughSequence, duplicateCount and missing ranges. Return 409 on conflict, 422 on invalid records and 503 on unavailable storage. |
| GET `/v1/industrial/devices/{id}/ack?epoch=1` | Return authorized installation, epoch, highest contiguous sequence, frozen flag and committedAt. Never synthesize a cursor from the largest observed sequence. |
| GET `/v1/industrial/machines/{id}/status` | Last observed feedback, observedAt, lastSeenAt, clock quality, freshness, last confirmed cursor and unresolved gaps. |
| GET `/v1/industrial/machines/{id}/sessions?from=...&to=...` | UTC half-open reporting window, paginated sessions and measured segments, unattributed seconds, uncertain intervals and revision trail. |
| POST `/v1/industrial/catalogs:export` | Restricted signed bundle for one station, with validity and monotonically increasing revision. Deliver locally under controlled service access. |

Example request body for a synthetic out-of-order record, with sequence 1 still missing.

```json
{"deviceId":"lab-01","epoch":1,"records":[{"data":"AQIAAAAAAAEAAAACa0nSAAAAAGUAAAOFAAcDBwAADhA=","receivedAt":"2027-01-15T08:00:01Z"}]}
```

The initial response cursor is 0. When sequence 1 is durably committed and matches the installation, it can advance to 2. A duplicate of sequence 2 must leave the total unchanged.

## Data model and reporting

- Maintain tenant, site, machine, device, installation (device, epoch, station, machine and validity interval), operator, credential version, work order, step and policy revision. Enforce unique active bindings. Replacements close old intervals without reassigning historical events. Separate the reidentification directory.
- Partition immutable events by tenant and installation. Unique key is (tenant, device, epoch, sequence). Maintain one cursor and durable receipt outbox per installation. Index site/machine, observed time and session. Retain the local grant-to-opening-event mapping for investigation. Store adjustments as authorized, signed revisions with reason.
- Materialize in sequence order only. SESSION_OPEN binds operator, work order and step. Pair actual RUN_ON and RUN_OFF in that session. Accumulate monotonic counter deltas, preserving subsecond carry at source. Use modulo 2^32 only for a proven wrap with a physically plausible duration, continuous sequence and trusted comparison interval. A reset, boot during RUN, missing edge, incompatible context or invalid time requires review. Show an unknown interval, preserve last good checkpoints and do not allocate it to a new operator. Never infer RUN_OFF from silence. Exclude normal pauses. For window totals, intersect trusted segments with the reporting interval and flag boundary estimates.
- Show machine, last observed state, last contact and connectivity separately. Pilot thresholds after two missed 15-minute heartbeats plus jitter are STALE at 35 min and OFFLINE at 65 min. Replayed history cannot make an old state live. Display uncertain or stale operation distinctly from confirmed STOP. Report run, idle and unclassified time separately. An operational ratio alone is insufficient for OEE.
- Alert on stale devices, stuck RUN, unassigned RUN, bad clocks, duplicate conflicts, aging outbox, unfilled gaps, missing receipts, failed joins, low storage and repeated power loss. Restrict detailed exports and audit access. Test backup recovery with a spare installation, reconcile outstanding cursors against the restore and never reuse rolled-back session counters.
