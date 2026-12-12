# B1 standalone firmware

The [firmware](../firmware) runs on one [ESP32-S3-DevKitC-1-N8R8 v1.1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html) per machine. The carrier supplies eight isolated field inputs, two normally open mechanical relay dry contacts and external peripherals. Each station evaluates its own catalog, monitors present credentials and records actual machine feedback without a PLC or network dependency.

**Bench prototype.** Use an isolated fixture and dummy loads. Leave JP1 open to isolate the Omron G5V-1-DC5 coil supply. Fit it only for an authorized dummy-load contact test with power removed. The stock image leaves PERMIT and ALARM open and never initializes the radio UART. Keep the modem disconnected during non-RF tests because a previously configured modem may autonomously join. No machine start, emergency action, safeguarding or personnel protection is assigned to this board. The machine team must qualify the existing local start, independent protective functions, restart prevention and controlled response to permission loss before any connection to equipment. Loss of PERMIT requests an operational inhibit. It carries no guarantee that motion has stopped.

## Build on Linux

Use Python 3.12 with venv and pip, GNU Make, a C++17 compiler and an Internet connection for initial package installation. Run these commands from the repository root.

```bash
make -C firmware test
make -s -C firmware vector
make -C firmware setup
make -C firmware build
```

PlatformIO Core 6.1.18 and Espressif32 6.10.0 install under `firmware/.venv` and `firmware/.pio-cache`. The Arduino ESP32 platform uses the N8 board definition with 8 MB QIO flash and octal PSRAM overrides for the N8R8. The application partition is 3 MiB. The locked environment `b1` ignores all local enrollments. Its application is `firmware/.pio/build/b1/firmware.bin`. The bootloader and partition table are separate images. Building never flashes a device.

Native tests exercise reader framing, contact sequencing, counter and timer rollover, UTC validation, flash integrity, cumulative receipts, replay windows and AT transcripts. The [network check](network-b1.md) compares the native golden vector to the ChirpStack decoder. Cross compilation and host tests leave real reader timing, field polarity, RF behavior, flash endurance, reset behavior and contact latency to hardware qualification.

## Map and sequence

| Signal | GPIO | Interpretation |
| --- | --- | --- |
| RUN | 4 | Actual running feedback, 10 ms stable transitions |
| READY | 5 | Maintained eligibility including while running |
| FAULT | 6 | Equipment fault, immediate veto on observation |
| HOLDER | 7 | Badge physically inserted, release edge latched |
| PIECE | 15 | Total completed units, including rejects |
| REJECT | 16 | Rejected units, one event per rejected unit |
| END | 17 | End request and acknowledgment after forced loss |
| AUX / ARM | 18 | Separate local permission request, fresh press required |
| PERMIT | 13 | Active-high contact drive, operational request only |
| ALARM | 14 | Active-high contact drive, local attention indication |
| RTC SDA / SCL | 47 / 21 | DS3231, address 0x68, 100 kHz |

Asserted 24 V PNP inputs produce a low GPIO through the carrier. See the [reader pin and protocol guide](readers-b1.md) for UART0, UART1 and UART2. Each count input triggers a falling-edge interrupt with a 5 ms blanking interval on that channel. Specify clean 24 V PNP pulses with **at least 20 ms asserted and 20 ms released**, starting at no more than 10 Hz per channel on the fixture. Faster edges might be counted but are outside this initial test envelope. Firmware counts edges without measuring active pulse duration. Verify any higher rate or shorter pulse under flash writes, UART load and simultaneous inputs.

Generate one PIECE pulse per unit, good or rejected. For a rejected unit, generate one additional REJECT pulse on the other input. Both pulses must occur in the same open session, before END with stopped feedback or the final falling RUN after forced withdrawal. Simultaneous edges on the two channels are acceptable. B1 associates aggregate counts by session only. Late inspection results crossing a session boundary require separate reconciliation. For example, 100 PIECE and 3 REJECT represent 97 good units. Inconsistent counts remain visible for OEE review.

1. Start stopped, with the holder empty, END released and no fault. The stock image never grants. A commissioned board must have a valid clock and available journal space.
2. Insert one enrolled card. Confirm its identity by repeated serial polls. Present a fresh, matching QR after the card is recognized. A candidate expires after 120 seconds.
3. With READY maintained, press ARM after the scan. Observe ARM released after scanning before pressing it. A held ARM signal cannot grant permission. An enabled test contact can close only after session-open storage succeeds. The open record describes the instant before contact closure.
4. Use a separate machine-local start action. RUN feedback starts and pauses the running timer. A session may include multiple machine-controlled cycles. PIECE and REJECT accumulate throughout that session, including the final stopping interval. Checkpoints are written every 15 minutes while active. The grant expires after 15 idle minutes or eight hours of session time.
5. END, removal, a different UID, expired evidence, policy expiry, a fault, lost READY, clock failure or journal pressure withdraws permission. If the machine remains running, continue measuring until the actual falling RUN edge. Unexpected running outside a valid grant, including at boot, latches a fault. Its falling edge is recorded. END acknowledges the stopped condition and records a cleared status. A forced withdrawal requires the holder empty, feedback stopped and a new END press after fault clearance. Release END before inserting a card again. Every new session requires fresh identification, a new scan and another ARM press.
6. Reset always opens the contacts. A boot during a session marks recovery in the journal and abandons the old session. The board cannot reconstruct pulses or elapsed time since the last durable event. Reconcile interrupted sessions against independent production records.

## Set the clock on a disconnected fixture

Fit a backed [DS3231](https://www.analog.com/media/en/technical-documentation/data-sheets/ds3231.pdf) in 24-hour UTC mode. Follow the [PCB power-source rules](hardware-b1.md). **For USB-powered commissioning, disconnect the 24 V source and all field, load and UART harnesses. Remove JP1 and JP2.** This prevents USB back-power through the carrier or peripheral leads. Use a fresh, dedicated board for initial setup. Identify its native USB serial port by its physical location and serial number. The following example programs the complete stock image using PlatformIO and the partition layout in [station.csv](../firmware/station.csv). Replace the placeholder with the verified device. Keep equipment, loads and modem disconnected.

```bash
cd firmware
export PLATFORMIO_CORE_DIR="$PWD/.pio-cache"
PORT=/dev/serial/by-id/REPLACE_WITH_VERIFIED_BOARD
.venv/bin/pio run -e b1 -t upload --upload-port "$PORT"
```

After flashing, disconnect USB. With all power removed, fit JP2 and leave JP1 open. Connect the RTC, then power the station from the approved 24 V fixture. For a powered RTC or reader test, attach only a **data-only native USB connection with VBUS blocked**. Verify isolation and identify the port again after enumeration. Never join the two 5 V supplies. Return to the USB-powered commissioning configuration before each flash operation. The locked image accepts exactly 14 decimal digits and LF on native CDC. They represent seconds, minutes, hour, ISO weekday, day, month and two-digit year in that order. Check Linux UTC against a trusted clock before setting it. The following example uses pySerial installed with PlatformIO.

```bash
.venv/bin/python - "$PORT" <<'PY'
from datetime import datetime, timezone
import sys
import time
import serial

with serial.Serial(sys.argv[1], 115200, timeout=6) as link:
    time.sleep(3)
    link.write(datetime.now(timezone.utc).strftime("%S%M%H0%u%d%m%y\n").encode("ascii"))
    for _ in range(3):
        sys.stdout.buffer.write(link.readline())
PY
date -u +%s
```

Verify `RTC set`, compare the reported `utc` to Unix seconds and repeat after removing main power. The setter clears OSF only after writing a valid calendar. A commissioned image has no USB clock-write path. BCD errors, invalid dates, 12-hour mode, an oscillator stop, a frozen reading, I²C failure or a rollback below the saved time floor produce UTC zero and the uncertainty flag. Monitor drift independently and service the clock during an isolated maintenance window.

## Prepare local enrollment

From `firmware/`, create a private CSV in an ignored directory. This synthetic example applies to an isolated fixture only. Select current UTC validity bounds for a live test.

```bash
umask 077
mkdir -p .local
cat > .local/fixture.csv <<'CSV'
uid,ticket,person,order,start,until
01020304,WO1-00000000000000000000000000000001,101,901,1800000000,1800000300
CSV
python3 tools/configure.py .local/fixture.csv --station 1 --epoch 1 && make commissioned
```

Use one station number 1–25 and one unique nonzero uint32 stream epoch matching the private collector inventory. Keep the same epoch for normal policy updates. Each row permits one badge/order pair from `start` inclusive through `until` exclusive in UTC seconds. Up to 256 rows are supported. Use uppercase UID bytes in reader order without separators and unique opaque nonzero uint32 aliases. The OEE plan and production system must agree on the work-order alias. A badge maps to one operator and a ticket maps to one order. Catalog generation rejects aliases shared by conflicting credentials.

The generator stores SHA-256 digests of UID bytes and exact ticket ASCII plus aliases and time bounds in the ignored `include/config.local.h`. Use the chained command to prevent building a stale profile after a rejected CSV. Rebuild per board and keep each derived binary and local file private. The pilot has no secure provisioning service, encrypted journal, authenticated badge challenge or remote revocation. Updating permissions requires a controlled reflash. Never commit a catalog, generated credentials or a commissioned image.

The separate `commissioned` environment requires that generated header. It defaults to locked contacts and silent radio. For a dummy-load contact test, add `--dummy-contacts` to the generator command and rebuild. To test actual RF, complete the modem and network steps below before adding `--radio`. Return to the isolated USB-powered commissioning configuration, verify the profile, physically identify the board and then use the same upload command with `-e commissioned` instead of `-e b1`. Restore the powered test configuration with JP2 fitted and USB VBUS blocked. Read the five-second native USB status line to check station, UTC, scanner setup, badge and order match, grant, journal health and pending count. Raw credentials are never printed. Leave power stable and preserve the log and NVS partitions during normal updates.

## Modem setup and delivery

Follow the [gateway and ChirpStack procedure](network-b1.md), including approval and channel checks. Commission the Wio-E5-HF separately with a 3.3 V UART adapter at 9600 8N1 and an approved antenna in the permitted test environment. Follow the [Seeed AT specification](https://files.seeedstudio.com/products/317990687/res/LoRa-E5%20AT%20Command%20Specification_V1.0%20.pdf) for the installed modem firmware. Program a unique DevEUI, JoinEUI and per-device AppKey through a trusted local process without recording secrets. The ESP32 image contains no modem keys. Verify LoRaWAN version, allowed power and persistence after reset before enabling any join.

Use the following pilot profile only for the approved AU915 FSB2 configuration. Check each response. Disable modem auto-join so the board owns retry timing.

```text
AT
AT+VER
AT+MODE=LWOTAA
AT+JOIN=0
AT+LW=VER,V103
AT+DR=AU915
AT+DR=SCHEME
AT+CH=NUM,8-15,65
AT+CH=NUM
AT+CLASS=A,SAVE
AT+DR=3
AT+ADR=ON
AT+PORT=10
```

Validate join nonce and frame-counter handling over resets. Attach the modem to the carrier only after removing the programming adapter. With RF enabled, the board checks OTAA mode, sets port 10 and forces a new join after an initial offset under 60 seconds. Failed joins back off from one minute to one hour with up to ten seconds of jitter. A two-hour interval without receipt progress on outstanding submissions triggers a fresh join. Verify the actual modem response strings and regional settings in the fixture.

A single transmit scheduler enforces a minimum 60 seconds plus 0–9.999 seconds of jitter after completion. A heartbeat becomes due after 900 seconds and takes precedence at the next send opportunity. The client checks AU915 DR3–DR5 and `AT+LW=LEN` for 36 available bytes. DR2 or a zero length requests an empty MAC-service exchange. Other unsupported lengths hold the packet intact. The client retains at most 16 submitted, unreceipted events in flight. It replays that window cyclically at eight or more outstanding submissions, or after 15 minutes at lower occupancy. The receiver can return a cumulative FPort 11 receipt during a later unicast RX window. Only a validated matching receipt through a submitted sequence advances retirement. No radio command changes machine permissions.

## Durability and release checks

The 4 MiB `b1log` partition has 65,536 slots of 64 bytes. Each stores the network packet, CRC and a commit marker programmed last. NVS holds the cursor, stream binding, active-session marker and UTC floor. The ring reserves a 64-slot erase block and inhibits grants at 58,924 pending events. A power failure between commit and cursor persistence can recover the next valid record. A torn body within an occupied sector, mismatched binding, CRC failure on access, exhausted sequence or storage fault inhibits operation. Stop, preserve a complete forensic image and reconcile it with the collector before any reset of storage. Never reuse an epoch after a destructive flash operation.

Test full-cycle counts against a reference counter, release latency under serial and flash load, wrong and stale credentials, simultaneous input edges, modem loss, delayed receipts, power cuts at each write phase, reboot with a held card and repeated offline replay. Measure write amplification and endurance for the actual event rate, particularly NVS cursor updates. Record evidence for the assembled unit and machine interface before volume release.
