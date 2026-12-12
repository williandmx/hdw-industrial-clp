# Linux LoRaWAN lab

Run a private ChirpStack v4 network server, PostgreSQL, Redis, Eclipse Mosquitto and ChirpStack Gateway Bridge on one development host. The profile targets the custom board's **AU915 FSB2** radio. All host ports bind to IPv4 loopback. Use synthetic data exclusively. The simulator can inject events that resemble network-server output.

## Start and check

From the repository root, use Linux with Bash, Docker Engine, Compose v2 with `up --wait`, Python 3.10+, OpenSSL 3, curl and `envsubst` (Ubuntu package `gettext-base`). Use a local Docker daemon with access to the repository. Free ports 18080, 11883 and 13001 are required.

```bash
./lab/lab.sh up
docker compose -f lab/compose.yml ps
./lab/lab.sh check
```

The launcher initializes credentials on first use, renders the two TOML configurations and starts the isolated `hdw-clp-lab` project. For a configuration-only preview, run `./lab/lab.sh init`, then `docker compose -f lab/compose.yml config -q`. Always initialize before using Compose directly. Docker can otherwise create missing bind-mount files as directories.

| Endpoint | Local settings |
| --- | --- |
| [ChirpStack](http://127.0.0.1:18080/) | User `admin`. Retrieve the generated password privately from `lab/.local/admin-password`. The service sets this password before opening HTTP on every start. |
| MQTT | `127.0.0.1:11883`, username and password required. Local plaintext transport for the isolated lab. |
| Basics Station | `wss://127.0.0.1:13001`, client certificate required. |
| PostgreSQL and Redis | Compose network only, persistent named volumes. |

The check requires a responsive web UI, a rejected TLS connection without a client certificate, a successful authenticated WebSocket upgrade on `/router-info` and an authenticated MQTT subscription. A TLS rejection in Gateway Bridge logs during this check is expected. The check does not transmit RF, join a device or assert that a gateway is connected.

## Synthetic MQTT path

Load credentials in a private terminal with tracing disabled. Use a subshell or close the terminal after testing. Avoid logging the process environment.

```bash
set +x
set -a
. lab/.local/client.env
set +a
```

Use `MQTT_HOST` and `MQTT_PORT` for both clients. Both topic paths below start with `application/<application-id>/device/<dev-eui>/`. Use the same application ID and station binding in the simulator and consumer. JSON event data is base64. Register no real devices on this broker.

| Role | Username and password environment variables | Publish | Subscribe |
| --- | --- | --- | --- |
| Consumer | `MQTT_USERNAME`, `MQTT_PASSWORD` | `command/down` | `event/up` |
| Simulator | `MQTT_SIM_USERNAME`, `MQTT_SIM_PASSWORD` | `event/up` | `command/down` |

Run the consumer before publishing unretained data. Check that a valid synthetic record reaches ingestion and that only the expected cumulative receipt returns after commit. Reverse-direction publishes and anonymous connections should be rejected. ChirpStack also subscribes to downlinks. It may report unknown devices for an application-only simulation with synthetic DevEUIs. Receiving an MQTT receipt here proves the broker path only. Over-the-air verification requires an enrolled modem and a gateway.

## Provisioning for a separate radio bench

1. Check local approval, antenna and power restrictions in the [radio guide](../docs/radio.md). Use the guide's site-specific listener, gateway EUI, certificates, private DNS, credentials and broker ACLs for a physically separate pilot. Remove simulator access there. The local loopback listener is deliberately unreachable from the shop floor.
2. In the ChirpStack UI create a test tenant, register the gateway EUI and create an application under that tenant. The local TLS test client uses synthetic EUI `0200000000000001` as its certificate common name. Its files are `gateway-ca.crt`, `gateway.crt` and `gateway.key` under `lab/.local/`. Keep the CA signing key on the host.
3. Add a device profile for AU915, configuration `au915_1`, LoRaWAN 1.0.3 revision A, OTAA and Class A. The server targets DR3–DR5. Confirm firmware compatibility and current payload capacity before transmitting. Add a device with its unique DevEUI and AppKey and match the board's JoinEUI. Map the DevEUI to its station. The MQTT application ID is the application UUID assigned in the UI.
4. Verify the live gateway channel list, join event and FPort 10 uplink. Confirm the FPort 11 receipt on a subsequent Class A window. Compare recorded RF behavior against the acceptance tests in the radio guide. Check that loss of the gateway leaves local machine control independent.

## Maintenance

- `./lab/lab.sh down` stops only this lab and keeps its volumes and credentials. Stop and start it after editing TOML or ACL files. Inspect sanitized service logs with `docker compose -f lab/compose.yml logs --tail=40` locally.
- Keep the owner-only `lab/.local/` directory and the named volumes together. Some read-only bind mounts must be readable by non-root service users inside containers. The host directory is mode 0700. Do not copy individual files into shared locations. Restore the matching credentials after a volume restore.
- The test certificates expire after 180 days. With the lab stopped, `./lab/lab.sh renew-certs` replaces the lab CA and both leaves. Refresh any local test clients and start the lab again. This command preserves the database and MQTT credentials.
- The image digests pin the tested set. Revalidate startup, account isolation, channel plan and enrollment before upgrading. References include the [ChirpStack Docker example](https://github.com/chirpstack/chirpstack-docker), [Gateway Bridge authentication](https://www.chirpstack.io/docs/gateway-bridge/backends/basics-station.html) and [Mosquitto password-file plugin](https://mosquitto.org/documentation/plugins/password-file/).
