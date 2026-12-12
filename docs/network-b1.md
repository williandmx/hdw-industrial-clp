# Standalone B1 radio and Linux receiver

Each station owns its I/O, credential checks, permissive and durable event journal. The Linux receiver accepts telemetry through ChirpStack v4 and returns **storage receipts only**. Network traffic cannot authorize an operator or command motion. A radio outage delays visibility and journal retirement. Local admission remains subject to available journal space and the [firmware policy](firmware-b1.md).

## Verify the software on Linux

From the repository root use Python 3.12, GNU Make, Node.js, OpenSSL, gettext (`envsubst`), curl, a C++17 compiler and Docker Engine with [Compose 2.24.4 or newer](https://docs.docker.com/reference/compose-file/merge/). The pilot overlay uses `!override` to replace published ports. Use a trusted host with a synchronized clock.

```bash
make setup
node radio/test_decoder.js "$(make -s -C firmware vector)"
./radio/test-pilot.sh
make b1-demo
make oee
```

- The Node test checks the ChirpStack decoder against the native firmware vector. The pilot test creates disposable credentials and containers, checks HTTP, rejects an unauthenticated gateway connection, upgrades an authenticated WebSocket and checks the MQTT subscription and allowed receipt. The broker must reject a forged uplink and a receipt for another station. It uses temporary loopback ports and removes its own volumes.
- The demo uses the [loopback lab](../lab/README.md) and [25 synthetic devices](../radio/bench.toml). It sends 250 MQTT uplinks, including delayed and duplicate messages. Expect 200 durable events, 25 idle heartbeats and 25 received cumulative receipts. The [OEE viewer](oee-b1.md) reads the resulting database at [localhost](http://127.0.0.1:18081/?lang=pt).
- For a custom demo output, run the following once per new filename after `make lab-up`. Run a single demo at a time. The simulation injects application events at MQTT. It exercises neither RF nor LoRaWAN joins, encryption, scheduling or physical I/O.

```bash
(
  set +x
  unset MQTT_CA MQTT_CERT MQTT_KEY
  set -a
  source lab/.local/client.env
  set +a
  .venv/bin/python -m src.services.b1_network demo --database build/b1-rehearsal.sqlite
)
```

## Commission a private pilot

Start with one cabinet, one B1 board and one gateway on an isolated maintenance network. The profile assumes a **RAK7268V2 WisGate Edge Lite 2**, the AU915-capable indoor version with Ethernet and the approved antenna. Verify the exact SKU, WisGateOS build, PoE supply, client-certificate support, frequency plan and operating environment before purchase. See [WisGateOS supported devices](https://docs.rakwireless.com/product-categories/software-apis-and-libraries/wisgateos2/wisgateos2-edge-soho/overview/) and [Basics Station LNS configuration](https://docs.rakwireless.com/product-categories/software-apis-and-libraries/wisgateos2/wisgateos2-edge-soho/lora-configuration/).

Brazil and AU915 FSB2 are **planning assumptions**. Before any field transmission, confirm the country, approved module and antenna combinations, cable losses, permitted channels, radiated power in both directions, ADR limits and the finished product's approval status. Check [ANATEL's equipment process](https://www.gov.br/pt-br/servicos/homologar-produtos-de-telecomunicacoes-anatel) for a Brazilian site. Keep RF disabled pending approval. The server settings cannot enforce every transmitter limit.

### 1. Create the server and gateway identities

Choose a stable RFC1918 IPv4 address on the Linux host. Restrict inbound TCP 3001 to the gateway VLAN with a Docker-aware firewall and test the rule from outside that VLAN. Restrict Docker access and maintenance logins. Set `B1_HOST` and `B1_GATEWAY_EUI` to the actual host address and the gateway's lowercase 16-digit hexadecimal EUI, respectively. The two values are distinct from any node identifier.

```bash
./radio/pilot.sh init "$B1_HOST" "$B1_GATEWAY_EUI"
./radio/pilot.sh check
./radio/pilot.sh up
```

The [pilot overlay](../radio/pilot.yml) reuses the pinned lab images with independent credentials, volumes and Compose project `hdw-b1-pilot`. No simulator account exists. The first start grants no collector topics. Keep `radio/.local/` owner-only and outside source control. Initialization refuses to replace it. Stop with `./radio/pilot.sh down` to preserve persistent volumes. Store an encrypted backup before registering devices.

| Endpoint | Exposure | Use |
| --- | --- | --- |
| `wss://<B1_HOST>:3001` | One private interface, mutual TLS | Gateway Bridge Basics Station LNS |
| `http://127.0.0.1:28080/` | Loopback | ChirpStack administration |
| `127.0.0.1:21883` | Loopback | Authenticated MQTT |
| `http://127.0.0.1:18081/` | Loopback, separate process | OEE viewer |

The ChirpStack login is `admin`. Retrieve its generated password locally from `radio/.local/admin-password` through a protected terminal. The container reapplies this password at each startup. Use a separate limited account for routine operations. Never distribute the directory, environment files or administrative credentials.

### 2. Match gateway, server and board

1. In ChirpStack, use a dedicated tenant and one application. Add the gateway using its exact EUI and create a [device profile](https://www.chirpstack.io/docs/chirpstack/use/device-profiles.html) for the settings below. Paste [decoder.js](../radio/decoder.js) into the JavaScript codec to inspect decoded frames in the UI. The receiver always validates raw bytes independently.
2. Provide a protected PoE connection, backup power and time synchronization. Mount the gateway high and clear of metal cabinets. Change its factory credentials and restrict management access. Select **Basics Station → LNS Server → TLS Server and Client Authentication**. Enter the server address and port above. Upload only `gateway-ca.crt` as trust anchor, `gateway.crt` as client certificate and `gateway.key` as its key from `radio/.local/`. Protect the key in transit and at rest. Keep the CA private key offline after issuance. The [Gateway Bridge](https://www.chirpstack.io/docs/gateway-bridge/backends/basics-station.html) checks the EUI in the client certificate CN. Verify the server IP SAN, TLS chain and reported channel list. Avoid fallback to UDP or anonymous TLS.
3. Register every DevEUI with its own random AppKey from protected provisioning storage. Set matching JoinEUI (AppEUI) and keys on the Wio-E5-HF using the isolated provisioning fixture with serial logging disabled. Keep frame-counter checks enabled. Reconcile the board serial, DevEUI, station, epoch and private work plan before admission. Never upload keys to the decoder or include them in purchase documents.
4. On the exact modem build verify saved OTAA settings, modem response grammar, allowed power, channel mask and join behavior across power loss. Follow the [Seeed AT command specification](https://files.seeedstudio.com/products/317990687/res/LoRa-E5%20AT%20Command%20Specification_V1.0%20.pdf) and [B1 firmware procedure](firmware-b1.md). The legacy PLC application's 32-byte format is incompatible with B1.

| Setting | B1 pilot |
| --- | --- |
| Region | AU915, ChirpStack `au915_1`, FSB2 |
| 125 kHz uplinks | Channels 8–15, 916.8–918.2 MHz in 200 kHz increments |
| 500 kHz uplink | Channel 65, 917.5 MHz, SF8 |
| Profile | Class A, OTAA, LoRaWAN 1.0.3, regional revision A subject to modem verification |
| Application radio | Unconfirmed frames, ADR, target DR3–DR5 |
| Receive windows | RX1 delay 1 s and offset 0, RX2 923.3 MHz DR8 |
| Gateway topics | Protobuf under `au915_1/gateway/<eui>/` |
| Application transport | ChirpStack v4 JSON over MQTT QoS 1 |

The [AU915 payload tables](https://lora-alliance.org/wp-content/uploads/2021/05/RP002-1.0.3-FINAL-1.pdf#page=50) give a conservative 400 ms dwell case of 11 application bytes at DR2 and 53 at DR3 before optional MAC traffic. Require a validated data rate and `AT+LW=LEN` of at least **36**. Defer the frame intact when length is insufficient. Confirm capacity again after join and rate changes.

### 3. Authorize the fleet

Stop the pilot after UI enrollment. Create `radio/.local/site.toml` using [bench.toml](../radio/bench.toml) as a structural example. Replace the application UUID with the one allocated by ChirpStack. Use only the actual devices. Each `[[device]]` entry contains a unique lowercase 16-hex-digit `eui`, unique `station` from 1 to 25 and its provisioned nonzero unsigned 32-bit `epoch`. The synthetic UUID is reserved. The application UUID and JoinEUI serve different purposes.

```bash
./radio/pilot.sh down
# Save site.toml and the private OEE plan.toml in radio/.local/ before continuing.
./radio/pilot.sh check
./radio/pilot.sh up
(
  set +x
  unset MQTT_CA MQTT_CERT MQTT_KEY
  set -a
  source radio/.local/client.env
  set +a
  .venv/bin/python -m src.services.b1_network listen \
    --registry radio/.local/site.toml --database radio/.local/b1.sqlite
)
```

`check` verifies the certificate chain and Compose model and generates exact per-device MQTT grants from the site registry while stopped. The receiver checks the topic, application UUID, DevEUI, station and epoch on every record. Run a **single writer** under supervision with restart on failure. In a second terminal, run the viewer against the same file.

```bash
.venv/bin/python -m src.api.oee --source radio/.local/b1.sqlite --plan radio/.local/plan.toml
```

The receiver uses `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME` and `MQTT_PASSWORD`. For a separately managed external broker, set `MQTT_CA` to a trusted CA file and optionally `MQTT_CERT` and `MQTT_KEY` for client TLS. Only `127.0.0.1` allows plaintext. Restrict any remote access to a protected network. Never publish the lab, dashboard or administrative endpoints to the public internet.

## B1 payload and receipt

All fields are unsigned and big-endian. FPort 10 carries **36 bytes** with struct layout `>BBBB8I`. No badge UID, QR text or secret key belongs in a frame. Operator and order numbers are opaque references. Protect the lookup table separately.

| Byte offset | Value |
| --- | --- |
| 0 | Protocol version 2 |
| 1 | 0 heartbeat, 1 open, 2 run on, 3 run off, 4 end, 5 fault, 7 boot, 10 checkpoint, 12 badge loss |
| 2 | Bits 0–7 for run, holder occupied, permissive, fault, ready, uncertain clock, reserved zero, recovery |
| 3 | Station 1–25 |
| 4, 8 | Installation epoch, durable sequence starting at 1. Heartbeats carry the latest sequence, possibly zero |
| 12 | UTC seconds since Unix epoch. Set bit 5 when unavailable |
| 16, 20 | Operator and work-order references |
| 24, 28, 32 | Running seconds, total pieces, rejected pieces. Each counter is cumulative within the session |

The [MQTT integration](https://www.chirpstack.io/docs/chirpstack/integrations/mqtt.html) supplies `application/<app>/device/<devEui>/event/up` and [uplink fields](https://www.chirpstack.io/docs/chirpstack/integrations/events.html) including `deviceInfo`, `fPort` and base64 `data`. The collector discards retained messages, malformed frames and trusted timestamps over five minutes in the future. It acknowledges accepted broker deliveries after local commit via [Paho manual acknowledgement](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).

SQLite stores raw events once per station and sequence under an immutable fleet binding. A repeated sequence with different bytes freezes the stream and preserves conflicting evidence. Missing sequences stop the contiguous cursor. A heartbeat may reveal a gap but cannot fill it. Late replay cannot replace a newer snapshot. The viewer reads the last contiguous session and latest signal separately. A completed session survives an idle heartbeat. Use `read_observations(path, all_sessions=True)` from `src.repositories.b1_store` for the complete contiguous history.

The only downlink is an unconfirmed, non-retained FPort 11 receipt on `application/<app>/device/<devEui>/command/down`. The base64 payload is **10 bytes** with layout `>BBII` for version 2, station, epoch and highest contiguous committed sequence. A receipt becomes due after eight new contiguous events, session end, an hour of pending records or replay of a previously receipted event. The publisher waits at least 60 seconds between receipts per station. Failed publications remain pending on disk. A broker acknowledgement does not prove radio delivery. The board can reclaim records only on a valid matching application receipt, potentially in a later Class A window.

## Storage, acceptance and operations

- **Storage authority.** The local SQLite commit is the point of retirement. Approve that durability boundary, power protection, encrypted backups and recovery objectives before field use. For stronger guarantees, require replication before issuing receipts. Back up the SQLite file consistently, PostgreSQL and Redis volumes, private registry and secrets. Do a protected restore drill without rolling counters back or starting a second publisher.
- **Changing the fleet.** To add a new station, stop the collector and pilot, append its binding to the registry, rerun the checks, then restart the pilot and collector against the existing database. Removing or changing an existing binding is blocked. Before moving to a fresh database, drain every board, archive the old database and coordinate a new unique epoch and sequence starting at one on every participating device. Never reuse an earlier epoch or reset a sequence in place. A conflict requires investigation against the physical journal and archived identity records. Keep receipts blocked until reconciled.
- **Operations.** Monitor rejected messages, broker disconnects, frozen streams, gaps, journal occupancy, oldest unreceipted event, disk space and clock quality. Alert ahead of certificate expiry. Generated gateway and server leaf certificates last 180 days, the CA 365 days. Schedule a maintenance window to replace both leaves and update gateway trust as needed. Keep the private gateway network and broker segregated.
- **Capacity.** With 36 application bytes, 13 framing bytes, no FOpts, eight preamble symbols, explicit header, CRC and CR 4/5, DR3 takes about 329 ms per uplink. Four events plus four heartbeats per station per hour yield 200 fleet uplinks, about 66 seconds total or 0.23% per channel with uniform use of eight channels. At one uplink per minute across 25 stations, the upper planning case is 1,500 per hour or 1.71% per channel. Allow for replay, joins, collisions, interference and gateway reception lost while transmitting receipts. Measure actual start/stop frequency. If events routinely exceed the sustainable rate, a larger journal only delays exhaustion.
- **Acceptance.** Test each position with operating equipment and closed enclosures. Record RSSI, SNR, rates, uplink loss and receipt delay over at least 100 transmissions per position. Check simultaneous shift starts, interrupted power, loss of gateway and server, stale and conflicting messages, backlog drain, unknown EUI rejection and count reconciliation. Prove the original totals and exactly one copy of every durable event after recovery. Relocate or add gateways if the survey requires it. These tests require the purchased hardware and field conditions.
