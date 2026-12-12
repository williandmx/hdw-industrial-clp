# Linux station simulator

Run `make demo` from the repository root. The fixture does not open a serial device or provide an actuator interface.

| Layer | Responsibility |
|---|---|
| `__main__.py` | Command-line arguments and JSON report |
| `services/station.py` | Synthetic reader, policy, order matching, freshness and lease |
| `services/rtu.py` | Request framing, CRC, timing and access checks |
| `services/scenario.py` | PLC fixture, two operating segments, restart and delivery replay |
| `services/ingestion.py` | Binding validation, envelope conversion and time accounting |
| `models/wire.py` | Mailbox, radio event and receipt formats |
| `config/bench.py` | Isolated synthetic installation inventory from the bench profile |
| `repositories/` | SQLite board journal, synthetic final authority and loopback MQTT I/O |
