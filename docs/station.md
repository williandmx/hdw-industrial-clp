# Station design and rollout

## Decision record

The selected scope is a custom board with its own LoRaWAN module. Earlier external RS485 radio proposals in the issue history are superseded. The commercial device shared across machines is the gateway. The radio accepts only a narrowly defined receipt for data already committed at the backend. An optional future HMI would require a separate display-only message specification and review. No route exists from the network to PLC writes or outputs.

The custom board in the Linux bench owns acquisition, authentication and telemetry. The PLC owns machine control. The bench simulates the PLC on Linux to keep the same interface before any physical controller is purchased. See the alternatives in #17.

| Decision criterion | Standalone MCU, outside this baseline | Custom board with PLC, selected for the bench |
|---|---|---|
| Local I/O and timing | Board needs isolated feedback, operational output drivers and qualified startup behavior for each interface | Existing or compact PLC acquires feedback and enforces the local lease. Verify serial latency and retained FIFO. |
| Power and recovery | One device can timestamp transitions directly. Its failure affects sensing and permission together. | Two devices can reset separately. Retentive buffers and durable receipts are required at the boundary. |
| Qualification and service | Custom I/O, fault behavior, EMC, harnesses and replacement procedures increase board validation work | Reuse qualified I/O and automation tooling where possible. Test PLC versions, field cabling, recovery and spares independently. |

A standalone controller would require a new controls decision, design review and separate validation. Neither option assigns a safety function to the ordinary electronics. The [component schedule](components.csv) counts engineering units per stated basis. TBD groups require schematic capture or survey. A PLC alternative replaces the reference PLC. Shared assets depend on the installation survey.

Start with a single fixed, nominal 24 V cabinet, one board per operator position and one PLC per machine. Count the 25 machines as 25 distinct station identities even when a PLC is shared. Each machine needs its own reader pair, holder switch, status signals, permission, counters, queue and session. Nearby machines may share a sufficiently sized PLC acting as the **only** client on one multidrop RS485 trunk. Each board is a server with a distinct unit ID. A radio outage does not remove local control.

| Topology | Qualification criterion |
|---|---|
| Dedicated PLC | Lowest coupling, preferred for the first trial and dissimilar machines |
| Shared PLC | Survey I/O, watchdog and retention per station, common-cause downtime and separate safety zones. Start with two stations and measure worst-case polling under faults before adding another. Split a trunk if the 250 ms polling target fails. |
| Additional gateway | Decide from radio survey and outage requirements. Multiple gateways may hear the same frame. Deduplicate by application identity. |

At 19,200 bit/s, 11 bits/character, a read of 20 registers costs 8 + 45 characters and a write of 20 registers costs 49 + 8. Four 3.5-character gaps bring a read/write cycle to about 71.0 ms of wire time per station. Two stations need about 142 ms before turnaround, processing, retries and PLC scans. Stagger writes, poll fresh presence first, isolate a slow node and measure the worst case. Node IDs on distinct single-drop buses can repeat. Device and machine identities cannot.

## Identity and local workflow

1. At commissioning, bind a board serial, station ID, PLC unit, machine ID, DevEUI and nonzero installation epoch. Factory resets and replacements require reconciliation and a new epoch. Assign a unique, never recycled operator reference. Assign each work order an opaque nonzero 32-bit reference paired with a nonzero 16-bit step in the authorized catalog. Do not truncate business IDs or hash card UIDs into these fields.
2. Inserting a card closes a supervised-by-software presence input at the PLC. The board also requires a current, authenticated credential in the fixture. Use an [NXP DESFire EV3](https://www.nxp.com/products/MF3DHx3) application with mutual AES authentication, diversified credentials, controlled issuance, rotation and revocation. Provision secrets through a restricted station with auditable key custody. The UID, a closed contact or a past read alone cannot prove continuous presence. A card left in place cannot prove the person's presence. Address that residual risk with operations.
3. Verify the same credential periodically, target 250 ms, using fresh cryptographic exchanges and a secure reader key store. Reject ambiguous multi-card reads. Suppress new grants at the first failed check. Treat removal, replacement, reader fault, clock rollback, invalid cache or loss of authentication for 1 s as session invalidation. The independent slot contact immediately inhibits new starts at the next qualified PLC scan. Require a fresh insertion and fresh QR after loss. No silent transfer of a running session.
4. Scan the work order only after identity. Use RS-232 9600 8N1, no flow control, one ASCII record ending in CR. The pilot token is exactly `WO1-` followed by 32 uppercase hexadecimal characters identifying a random lookup key in the signed local catalog. For example, `WO1-0123456789ABCDEF0123456789ABCDEF` is synthetic. Reject missing CR, embedded controls, whitespace, URL, extra bytes, timeout over 500 ms or length over 37 including CR. On overflow discard through the next CR. Disable other symbologies, prefixes and suffixes. A copied QR alone confers no permission.
5. Check signed catalog validity, station, operator skill, order step, permitted time interval, revocation and explicit offline policy. No valid lookup means no new grant. A duplicate for the same open context is idempotent. Reject a different order until the prior session is explicitly closed while stopped. Sessions expire at the earliest of catalog, operator, order or local policy expiry. Trial limits are 8 h total and 15 min idle. Reassess against shift rules.
6. Publish candidate context to the PLC. The PLC checks the holder, current lease, readiness, faults, maintenance mode and local conditions. A fresh local start is required even after recovery. Never equate eligibility with motion. Measure operation from actual RUN feedback. Loss during operation is handled by the machine-specific approved stop sequence. Preserve attribution through the last measured RUN edge.
7. End locally while stopped, close the context and require a new identification cycle. Use labeled indicators for power, reader ready, QR accepted, communication and fault. Distinguish waiting, rejected, storage pressure and stale connection by documented patterns. The authoritative permission indication comes from the PLC. Avoid displaying personal information.

## Offline administration

Provision a signed, versioned manifest via authenticated local service. Include issuer and key ID, monotonic revision, station scope, validity window, credential references and skills, revoked entries, digest of every permitted QR token with its order and step reference, and permitted machines. Verify the signature against a pinned trust anchor, reject rollback, write the inactive slot, read back and verify it, then atomically switch redundant generation pointers. Power loss must preserve a complete valid version. Withdraw affected grants on revocation. Offline revocations can only take effect when received or the current manifest expires. Agree on the maximum exposure and a local emergency revocation process before use.

Secure service access inside a locked enclosure. Disable debug access in production after verifying recovery. Require signed firmware and rollback protection. Keep backups of signed manifests, device mappings and commissioning records separately from credentials. Never upload production data or keys to this repository. Treat linkable identifiers as sensitive, restrict reidentification, audit access, and define purpose, retention and deletion with the data controller under the [Brazilian data protection law](https://planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm).

## Delivery responsibilities

- Electronics owns the carrier, energy and isolation budgets, firmware, authenticated badge checks, scanner, RTC, durable journal, radio, serial interface and enclosure.
- Automation owns surveyed signal meanings, PLC program, operational permission and stop behavior, counter retention, local fault recovery and machine-by-machine validation. The ordinary board and PLC are outside safety functions. Review each machine against [NR-12 and its application manual](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/norma-regulamentadora-no-12-nr-12) with qualified personnel.
- IT owns gateway placement, isolated network, certificate lifecycle, ChirpStack, backup/restore and monitoring. Production and ERP owners approve the order catalog, downtime definitions and Tractus contract.
- Confirm jurisdiction and [Anatel product homologation](https://www.gov.br/pt-br/servicos/homologar-produtos-de-telecomunicacoes-anatel) for actual hardware, enclosure and antenna before use in Brazil. A selected module alone does not establish approval of the final assembly.
