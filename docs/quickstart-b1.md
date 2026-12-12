# Run the standalone B1 bench on Linux

The shortest path from a clean checkout to a measured demo is `make setup`, `make b1-check`, `make demo`, then `make oee`. Run commands from the repository root. The bench uses two separate tests. Native firmware code produces a wire vector for the ChirpStack decoder. A synthetic application then publishes 25 stations through a real local MQTT broker to the collector and OEE service.

## 1. Prepare the host

Use Python 3.12 with venv and pip, GNU Make, Bash, a C++17 compiler, and Node.js with `node:assert/strict` support. The MQTT lab also needs Docker Engine with a local daemon, Compose v2 supporting `up --wait`, OpenSSL 3, curl and `envsubst` (the `gettext-base` package on Ubuntu). Allow first-use image and package downloads. Check the prerequisites before creating the environments.

```bash
python3 --version
make --version
c++ --version
node --version
docker info >/dev/null
docker compose version
openssl version
command -v curl envsubst
make setup
make b1-check
```

`make b1-check` runs Ruff, mypy, Python tests and coverage, checks the lab and pilot scripts, compiles the host firmware tests and compares a firmware-generated 36-byte payload with the JavaScript decoder. It does not flash a device. `make check` additionally checks the historical A0 board map.

## 2. Exercise the application path

```bash
make demo
make oee
```

`make demo` and `make b1-demo` run the same test. The [loopback lab](../lab/README.md) creates credentials in `lab/.local/` and starts containers. Keep ports 11883, 13001 and 18080 available for MQTT, the Basics Station endpoint and the [ChirpStack console](http://127.0.0.1:18080/). The launcher checks HTTP, mutual TLS and an authenticated subscription. The test then injects ChirpStack-shaped messages **at the broker**. Physical reader traffic, a radio join and gateway forwarding are outside this test.

| Checkpoint | Expected observation |
| --- | --- |
| MQTT replay | 25 synthetic stations, duplicate and out-of-order delivery, 200 unique events, 25 heartbeats and 25 persistence receipts |
| Each session | 2,700 planned seconds, 2,400 measured RUN seconds and 300 idle seconds |
| Fleet | 5,073 pieces including 112 rejects, 4,961 good pieces and a 10-second ideal cycle |
| Weighted OEE | 49,610 ideal seconds of good output divided by 67,500 planned seconds, or 73.50% |

Each successful run creates a fresh `build/b1-demo-<UTC timestamp>.sqlite` and updates the `build/b1-demo.sqlite` symlink after all checks pass. The previous file remains intact. If the shortcut path already contains a regular file or an unfamiliar link, the command stops to preserve it. Back up that file and choose a separate location for it before retrying. Use one demo writer per broker.

Open [the dashboard](http://127.0.0.1:18081/?lang=pt), choose M01 and check order 901, 187 parts and four rejects. [JSON](http://127.0.0.1:18081/api/oee) and [CSV](http://127.0.0.1:18081/export.csv) return the same snapshot. The demo sends a final idle heartbeat per station and exits. After 35 minutes the link becomes stale and after 65 minutes it goes offline. Rerun `make demo` to refresh it. Stop the dashboard with Ctrl+C and use `make lab-down` to stop only the synthetic lab and retain its volumes.

For a quick UI preview with varied machine states, run `.venv/bin/python -m src.api.oee` instead of `make oee`. This preview generates sample data in memory. The Make target requires an existing database and never substitutes sample data for a missing file.

## 3. Prepare a physical pilot

1. Review the [KiCad project](../hardware/b1/HDW-B1.kicad_pro) and [hardware guide](hardware-b1.md). Generate the quotation package from the repository root with `bash hardware/b1/export.sh`. Review the 100-board estimate and component availability before authorizing first articles. A successful export alone cannot verify manufactured hardware.
2. Follow [firmware setup](firmware-b1.md). A separate `make -C firmware setup` installs the embedded toolchain. `make -C firmware build` compiles the stock image with contacts and radio disabled. Check the [badge holder and scanner](readers-b1.md) on an isolated fixture. Verify removal, wrong orders, lost reader data and unexpected RUN signals.
3. Follow the [B1 network guide](network-b1.md) for the commercial gateway and a dedicated private pilot. The optional `./radio/test-pilot.sh` checks a disposable installation on loopback and requires Compose 2.24.4 or newer. Use separate pilot identities, certificates and broker permissions. Keep the synthetic application and lab credentials out of the pilot.
4. Match the firmware station and epoch to the collector registry. Verify an actual join, event delivery, receipt, offline replay and power recovery on one assembled board. Compare counted pieces, rejects and measured time to independently recorded results.
5. Use the [OEE plan format](oee-b1.md) with private station and order references. For example, with the collector writing to the database below, run the viewer in another terminal.

```bash
make oee B1_SOURCE=/private/b1.sqlite B1_PLAN=/private/plan.toml OEE_PORT=18081
```

The dashboard binds only to loopback. A real stream without a matching production plan has no OEE score. Confirm local control and independent protective functions with the responsible machine team before any machine trial. Keep the pilot and volume release as separate decisions.
