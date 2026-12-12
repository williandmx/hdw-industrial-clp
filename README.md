# Industrial PLC telemetry for 25 machines

A custom station board identifies the operator, reads a work-order QR code, exchanges data with a local programmable logic controller (PLC) over isolated RS485 and reports events over LoRaWAN. The operator keeps the badge in a holder while working. Only the PLC can grant operational permission. A deliberate local start and the machine's independent safety functions are still required.

**Status.** Engineering proposal for fixed machines. All example identifiers are synthetic. The PLC program, site wiring, production firmware, PCB layout, RF approvals and machine safety validation remain engineering work. No machine connection is authorized by this design.

```mermaid
flowchart LR
  Card["Badge in holder"] --> NFC["PN5180 / DESFire EV3"]
  Card --> Sensor["Slot contact"]
  Sensor --> PLC
  NFC --> Board["Custom STM32 board<br/>RTC + FRAM + flash"]
  QR["Serial QR reader"] --> Board
  PLC["Local PLC<br/>Modbus RTU client"] <-->|"Isolated RS485"| Board
  Signals["RUN / READY / FAULT<br/>Local controls"] --> PLC
  PLC -->|"Operational permission"| Machine["Existing machine controls"]
  Safety["Independent protective functions"] --> Machine
  Board --> Radio["On-board Wio-E5-HF"]
  Radio -->|"Class A uplinks"| GW["Commercial gateway"]
  GW -->|"Basics Station"| NS["ChirpStack"]
  NS -->|"MQTT"| Ingest["Event store + outbox"]
  Ingest --> ERP["Tractus adapter"]
  Ingest -.->|"Durable receipt only via network"| Radio
```

## Run the Linux bench

Use Git, GNU Make and Python 3.12 with venv. For MQTT also install Docker Engine with Compose v2, Bash, curl, OpenSSL 3 and envsubst. Start at the repository root.

```bash
make setup
make check
make demo
make lab-test
```

- `make check` validates the [A0 board profile](board/README.md), exports a pin map in `build/a0-nets.csv` and runs lint, types and tests. The [machine inventory](profiles/bench.toml) has synthetic identifiers for 25 stations.
- `make demo` runs without a broker. For Docker only, run `docker compose run --rm app`. The disposable container keeps no report after exit.
- `make lab-test` starts the [loopback lab](lab/README.md), verifies the ChirpStack HTTP and gateway mTLS endpoints and exercises the MQTT application topics. It leaves the lab running at [localhost](http://127.0.0.1:18080/). Use `make lab-down` to stop it without deleting its volumes. Private files under `lab/.local/` stay on the host.
- Each host run creates a new `build/<run>/report.json`, a station journal per device and a final test database. To limit a run, use `.venv/bin/python -m src build/one-station --stations 1` with an unused output directory.

### What success looks like

The [simulator](src/README.md) checks a synthetic badge and QR, exercises RTU reads and writes, measures 15 and 30 minutes of RUN with a one-minute pause, and withdraws the grant when the badge is removed before the last measured stop. Each station commits eight events while offline. After reopening the journal the fixture delivers a duplicate and a gap, then checks that the cumulative receipt releases exactly the committed records. Expected results are 2,700 measured seconds, eight unique events and zero pending entries per station. A separate heartbeat reports the final observed STOP. The connectivity and feedback fields describe only the latest trusted heartbeat. Replayed production history has a separate cursor and never refreshes this status. Tests distinguish loss of coverage from stopped equipment.

The synthetic reader supplies already authenticated identity evidence and an in-memory policy. The simulation uses one PLC epoch per installation and models the final persistence boundary with SQLite. It injects ChirpStack-shaped JSON at the application broker. It does not provision real devices, send RF, exercise an actual PLC scan, perform DESFire cryptography, simulate electrical power interruption or contact Tractus. Do not use the lab credentials or role permissions for field deployment.

## Engineering package

| Question | Reference |
|---|---|
| How are the badge, QR code, PLC and radio separated? | [Station design and rollout](docs/station.md) |
| Which components, rails, pins and protections need review? | [Board design](docs/hardware.md) and [component list](docs/components.csv) |
| Which signals and decisions belong to automation? | [PLC handoff](docs/automation.md) |
| Which registers, events and receipts cross each interface? | [Wire contract and recovery](docs/protocol.md) |
| How is the gateway dimensioned and commissioned? | [LoRaWAN profile](docs/radio.md) |
| How are events turned into reliable work-order hours? | [Ingestion, reporting and Tractus](docs/cloud.md) |
| What evidence is needed before rollout? | [Acceptance plan](docs/acceptance.md) and [survey template](docs/survey.csv) |

Use [CONTRIBUTING.md](CONTRIBUTING.md) for changes. Keep installation data, credentials, badge identifiers and actual work orders outside this public repository.
