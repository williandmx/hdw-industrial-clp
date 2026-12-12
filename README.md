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
