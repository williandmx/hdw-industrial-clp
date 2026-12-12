# B1 production monitor

Run the local dashboard from the repository root. Use Python 3.12 and the standard library. The interface is read-only and binds to 127.0.0.1. It has no machine controls.

```bash
# Generated layout example with several machine states and one missing plan.
.venv/bin/python -m src.api.oee

# Read the actual database created by the synthetic B1 radio test.
.venv/bin/python -m src.api.oee --source build/b1-demo.sqlite

# For a separately commissioned source, provide a private, measured plan.
.venv/bin/python -m src.api.oee --source /private/b1.sqlite --plan /private/plan.toml
```

Run one command at a time or pass a different `--port`. Open [Portuguese](http://127.0.0.1:18081/?lang=pt) or [English](http://127.0.0.1:18081/?lang=en). The page refreshes every 30 seconds. Select a station to see the last session, output, rejection count and component scores. Search by station or work order. The review filter includes faults, missing inputs, stale links and incomplete scores. It can overlap the other filters.

## Input and provenance

The B1 receiver stores immutable events and provides a separate snapshot of the latest signal. The dashboard reads one coherent database view. A filename never determines whether the data are synthetic. Stations registered to the bench application get the **Synthetic telemetry** label and a demonstration plan of 2,700 seconds with a 10-second ideal cycle for orders 901 through 925 at M01 through M25 respectively. Passing a plan replaces these defaults. A missing source returns HTTP 503. A field installation without a plan has no OEE score.

For a private plan, repeat this TOML block for each approved station and order. The order is an opaque reference. Never commit field data.

```toml
[[plan]]
station = 1
order = 901
planned_s = 2700
ideal_cycle_s = 10.0
```

Each session corresponds to one planned production window with a single ideal cycle. Exclude scheduled breaks from the plan. Validate part and reject sensors before assigning the plan. Each finished piece must count once in total, including pieces needing rework. Count each first-pass reject once as a subset of total. A disconnected reject input can look like perfect quality, so prove the counts using independently counted batches. Keep all firmware, sensor and plan revisions in the installation record.

## Interpretation

Follow the [Vorne OEE calculation guide](https://www.oee.com/calculating-oee/). For each station use the latest contiguous session. Read the last cumulative counters once. A subsequent idle heartbeat may have zero counters and does not erase a completed session.

- Availability is measured run seconds divided by planned production seconds.
- Performance is total parts times ideal cycle seconds divided by run seconds.
- Quality is first-pass good parts divided by total parts.
- OEE is their product. An open session uses the full planned duration and is provisional. The idle duration shown is elapsed time less run time, including any breaks inside the session.
- The summary covers eligible sessions across the fleet, independent of filters. Weight availability by planned time, performance by run time and quality by ideal production time. This yields total ideal seconds for good parts divided by total planned seconds. The latest sessions can belong to different shifts. Use a separately aligned reporting window before comparing shifts.

Reject duplicate plan keys, invalid inputs, impossible performance, time reversals, stream gaps, conflicting duplicates, changed session identity, regressing counters or a new run after a veto. Only an authorized Running event starts a credited interval. A rising RUN signal that coincides with badge loss or another veto produces a Fault event and makes the session inconsistent. An already authorized interval continues through measured stop following withdrawal. An incomplete score displays a dash. Report a stale link after 35 minutes and offline after 65 minutes using the older of source and receive time. Machine state becomes unknown while offline. Past session counters do not imply present machine activity.

`GET /api/oee` returns the same view as JSON. `GET /export.csv` exports all stations including the data source, epoch, last session sequence and missing-data reason. Times are Unix seconds and factors are fractions. Browser timestamps use local time. Keep exports private. The loopback viewer has no multi-user authentication. Do not expose it directly on the plant network.

Run `.venv/bin/python -m pytest tests/unit/test_oee.py tests/integration/test_oee_http.py` to check calculations, source handling, HTTP routes and SQLite integration.
