# LoRaWAN commissioning and capacity

The custom board owns the journal and drives a Wio-E5-HF modem over its local UART. A commercial gateway forwards encrypted LoRaWAN frames to a private ChirpStack v4 network. The only application downlink is a receipt for stored events. The board has no path from a downlink to a PLC write, a credential, a work order, a start request or an HMI command. Loss of the entire radio path must leave local control independent.

## Confirm the site before enabling RF

Brazil is a planning assumption. Select AU915-928, frequency sub-band 2 (FSB2), as the candidate private network plan. [The Things Network lists Brazil under AU915](https://www.thethingsnetwork.org/docs/lorawan/frequencies-by-country/index.html) and its [plan catalog](https://github.com/TheThingsNetwork/lorawan-frequency-plans/blob/master/frequency-plans.yml) includes `AU_915_928_FSB_2_BR`. Other sub-bands exist. FSB2 is a project choice. The server, gateway and nodes must all agree.

Record the country, applicable rules, equipment approval IDs, precise module and antenna assemblies, feedline loss and approved transmit limits. Have the responsible radio specialist verify the use of the finished assembly and gateway under [ANATEL equipment approval rules](https://www.gov.br/pt-br/servicos/homologar-produtos-de-telecomunicacoes-anatel) before field transmission. Check both uplink and downlink EIRP as conducted power plus antenna gain minus cable and connector losses. Configure permitted power limits on the actual equipment, including ADR operation. Do not infer product approval from a chip, band name or example configuration.

## Match all three radio configurations

| Setting | Pilot value |
| --- | --- |
| Regional plan | `AU915`, ChirpStack ID `au915_1` (zero-based index 1) |
| Multi-SF uplinks | Channels 8–15, 916.8 through 918.2 MHz in 200 kHz steps, BW 125 kHz |
| Wide uplink | Channel 65, 917.5 MHz, BW 500 kHz, SF8 |
| Channel mask | Channels 0–15 = `0xFF00`, 16–63 all zero, 64–71 = `0x02`, bit 0 is the first channel in each block |
| Application uplinks | Class A, OTAA, unconfirmed, ADR enabled, target DR3–DR5 for fixed machines |
| Downlink channels | 923.3 through 927.5 MHz in 600 kHz steps, BW 500 kHz |
| Data RX1 | Uplink channel modulo 8, offset 0, delay 1 s. For DR3 uplink expect DR11 downlink |
| Data RX2 | 923.3 MHz, DR8, delay 2 s |
| Join accept | Separate receive windows at 5 s and 6 s |
| Application ports | Uplink 10, exact 32-byte record. Downlink 11, exact 10-byte cumulative receipt |

Use the [LoRa Alliance 1.0.3 regional parameters revision A](https://resources.lora-alliance.org/technical-specifications/lorawan-regional-parameters-v1-0-3reva) for the proposed modem profile. The [AU915 tables in RP002-1.0.3, section 2.8](https://lora-alliance.org/wp-content/uploads/2021/05/RP002-1.0.3-FINAL-1.pdf#page=50) also document the effect of dwell time. Under the conservative 400 ms uplink case, DR2 permits only 11 application bytes, DR3 permits 53 before optional MAC commands. Use the smaller of the modem's available length and the validated regional budget. A lower ADR fallback or a pending MAC response can prevent application transmission. Queue the complete record, keep servicing MAC traffic and report a persistent coverage fault. Avoid fragmentation and silent truncation.

## Gateway and server

1. Survey with a [RAK7268V2 WisGate Edge Lite 2](https://downloads.rakwireless.com/Product%20Training/WisGate%20Edge%20Overview%20Presentation.pdf#page=5), AU915-capable indoor variant. Verify support for all channels above and Basics Station on the installed firmware. Use the antenna approved for the variant. Place it high with clear sight across machine rows, away from steel cabinets and motor drives. Test with doors closed, cranes moving and machines loaded. Use protected PoE Ethernet on a segregated network with backup power, reliable DNS and synchronized clocks. Start with one gateway and add an independently powered, spatially separated gateway on the same network if coverage or availability requires it.
2. Change factory credentials, restrict management to the maintenance network and disable unused radios and local network-server functions. Select **Basics Station → LNS** with server and client TLS authentication. Point it at the site Gateway Bridge using `wss://<lns-host>:3001`. Load the issuing CA, unique client certificate and matching protected key. The client CN is the exact 16-hex-digit gateway EUI. Validate the server DNS name and certificate chain. Allow only required outbound traffic from the gateway. See [RAK configuration](https://docs.rakwireless.com/product-categories/software-apis-and-libraries/wisgateos/) and [ChirpStack certificate matching](https://www.chirpstack.io/docs/gateway-bridge/backends/basics-station.html).
3. Start from the [upstream Gateway Bridge AU915 FSB2 template](https://github.com/chirpstack/chirpstack-docker/blob/master/configuration/chirpstack-gateway-bridge/chirpstack-gateway-bridge-basicstation-au915_1.toml). Replace its empty TLS fields and example broker settings. The key channel and listener settings are shown below. Restrict the listener to the gateway network. Keep the [gateway MQTT topics](https://www.chirpstack.io/docs/gateway-bridge/configuration.html) under `au915_1/gateway/<gateway-eui>/` with Protobuf encoding. Permit only the bridge and network server to access these topics.
4. In [ChirpStack](https://www.chirpstack.io/docs/chirpstack/configuration.html), set `[network]` → `enabled_regions = ["au915_1"]`. Load the [region file](https://github.com/chirpstack/chirpstack/blob/master/chirpstack/configuration/region_au915_1.toml) from the installed release. Keep `topic_prefix = "au915_1"`. In `[regions.network]` set `min_dr = 3`, `max_dr = 5`, `enabled_uplink_channels = [8,9,10,11,12,13,14,15,65]` and the RX values above. Verify the actual Basics Station channel list after connection. Editing only the region file does not configure the Gateway Bridge concentrator.
5. Register the gateway EUI in a dedicated tenant. Create the plant application and a device profile with region AU915, region configuration `au915_1`, MAC 1.0.3, regional revision A, Class A and OTAA. Register every modem with a unique DevEUI and random per-device AppKey. Match its JoinEUI (AppEUI in this modem) to the join configuration. Bind the DevEUI to its authorized station in the application inventory. Keep frame-counter checks enabled. Rotate compromised credentials, revoke old devices and test restores without counter rollback.
6. Enable the [JSON MQTT application integration](https://www.chirpstack.io/docs/chirpstack/integrations/mqtt.html). Subscribe to `application/<application-id>/device/+/event/up`. The application ID comes from ChirpStack and differs from the JoinEUI. Decode the base64 `data` field exactly once. The receipt publisher alone may publish to the enrolled devices' `application/<application-id>/device/<dev-eui>/command/down` topics, with matching `devEui`, `confirmed=false`, `fPort=11` and base64 `data`. Disable retained command messages. Use authenticated broker connections with per-service ACLs and TLS across hosts. Separate maintenance permissions from service permissions.

Combine this Gateway Bridge listener excerpt with the upstream MQTT section and site-specific certificate mounts.

```toml
[backend]
type = "basic_station"

[backend.basic_station]
bind = ":3001"
tls_cert = "/run/secrets/lns.crt"
tls_key = "/run/secrets/lns.key"
ca_cert = "/run/secrets/gateway-ca.crt"
region = "AU915"
frequency_min = 915000000
frequency_max = 928000000

[[backend.basic_station.concentrators]]
[backend.basic_station.concentrators.multi_sf]
frequencies = [916800000, 917000000, 917200000, 917400000,
               917600000, 917800000, 918000000, 918200000]

[backend.basic_station.concentrators.lora_std]
frequency = 917500000
bandwidth = 500000
spreading_factor = 8
```

## Board commissioning

Use the factory AT firmware, 3.3 V UART, 9600 8N1, CRLF. Inspect `AT+VER` and compare against the [Seeed AT specification](https://files.seeedstudio.com/products/317990687/res/LoRa-E5%20AT%20Command%20Specification_V1.0%20.pdf) and [Seeed examples](https://wiki.seeedstudio.com/LoRa_E5_mini/). The documented default protocol can differ from the selected profile. Validate V103 support on the exact build. Record the accepted modem version, board revision and non-secret settings.

Provision on an isolated fixture with serial logging disabled. Use `AT+ID` to verify the assigned DevEUI. Inject `AT+ID=AppEui,"<16 hex digits>"` and `AT+KEY=APPKEY,"<32 hex digits>"` from protected provisioning storage only. The modem can echo keys. Never use the example keys from vendor material. Lock down UART and debug access after provisioning.

For a new modem, wait for each response and stop on rejection. Confirm that all configured power settings meet the site approval before joining.

```text
AT
AT+VER
AT+MODE=LWOTAA
AT+LW=VER,V103
AT+DR=AU915
AT+DR=SCHEME
AT+CH=NUM,8-15,65
AT+CH=NUM
AT+CLASS=A,SAVE
AT+DR=3
AT+ADR=ON
AT+PORT=10
AT+JOIN
```

Wait for successful join and transaction completion. Recheck `AT+CH=NUM`, `AT+DR`, `AT+CLASS` and `AT+PORT=?` after join, reset and ADR changes. Inspect gateway frequencies too. On boot, restore a valid session with non-reused counters if supported or perform a fresh OTAA join with valid nonce behavior. Retain the journal across rejoins. Back off failed joins with device-specific jitter and respect modem timing restrictions.

Before each send, query `AT+LW=LEN`. With at least 32 bytes available and a validated DR, issue `AT+MSGHEX="<64 hex digits>"` for one binary record. If length is zero due to queued MAC replies, follow Seeed's empty `AT+MSG` procedure within the transmit budget and recheck. Keep the UART parser active through RX1/RX2 and the modem's completion response. Parse only unicast port 11 data using the receipt contract. Reject wrong version, length, station, epoch and impossible or stale sequences. A modem completion, MAC confirmation or MQTT delivery cannot retire journal records. Queue the highest contiguous committed sequence for the next available Class A window. Coalesce receipts after eight new contiguous events or one hour of pending receipts. Re-issue on duplicate replay if a receipt was lost. Never depend on a same-uplink turnaround.

## Capacity and recovery

The planning case assumes four durable events per station per hour and a heartbeat every 15 minutes. Randomize initial phase across the fleet and jitter subsequent heartbeats. Heartbeats carry current status and are replaceable. Journal every production event locally before transmission. Allow an additional replay attempt at most once per 60 seconds per station, with staggered starts and positive jitter. Keep live traffic flowing during recovery.

| Scenario | Fleet uplinks per hour | DR3 airtime summed over all channels | Mean occupancy per 125 kHz channel |
| --- | ---: | ---: | ---: |
| Nominal, 25 × 8 | 200 | 61.6 s | 0.21% |
| All stations replaying, 25 × (8 + 60) | 1,700 | 524.0 s | 1.82% |

These estimates use 32 application bytes plus 13 framing bytes, no FOpts, CR 4/5, eight preamble symbols, explicit header, uplink CRC and uniform selection across eight channels. At SF9/125 kHz, one symbol takes 4.096 ms and a 45-byte frame uses 75.25 symbols, or 308.224 ms. DR5 takes about 92.4 ms. For receipts under the same framing assumptions with no downlink PHY CRC, RX2 at DR8 takes about 330 ms for 10 application bytes. About 25 hourly receipts would occupy a half-duplex gateway for 8.2 seconds. At 200 receipts per hour during ideal recovery, this grows to about 66 seconds. RX1 can be faster. Include joins, MAC traffic, repeats, interference and muted reception during actual gateway transmissions in the survey. [Semtech discusses the limits of airtime estimates](https://www.semtech.com/design-support/faq/faq-lorawan).

A seven-day outage at four durable events per hour accumulates 672 events per station, or 16,800 fleet-wide. At 60 successful **additional** uploads per hour per station, ideal drain time is 11 h 12 min plus the final receipt delay. Loss, jitter, event bursts, downlink congestion and coverage can extend it. Recalculate from the measured event rate, especially if counting individual machine cycles. If the sustainable send rate falls below the live arrival rate, backlog grows. Alert on queue depth and oldest age, investigate coverage and provide controlled local reconciliation before journal exhaustion.

## Radio acceptance evidence

- Save sanitized gateway status, firmware revisions, channel list, negotiated rates, RSSI/SNR distribution, uplink delivery ratio, received receipts, queue depth and time to drain per station. Use synthetic identities during tests.
- Run at least 100 transmissions per position across operating shifts. Proposed starting target is at least 98% unique first-attempt delivery per station and full reconciliation after replay. Repeat with all stations starting a shift together, including simultaneous gateway recovery. Reposition or add a gateway and repeat if targets fail.
- Exercise join, rejoin, power loss, network interruption, delayed and lost receipts, out-of-order events and duplicated uplinks through two gateways where available. Confirm the journal drains only through a valid receipt and runtime is counted once.
- Reject a mismatched gateway certificate and an unknown DevEUI. Inject malformed and stale receipts into the bench application. Verify zero changes to PLC command traffic and local permissives throughout. Save evidence separately from credentials.
