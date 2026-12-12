#!/usr/bin/env bash
# Start a disposable copy on random loopback ports. No site files or volumes.
set +x
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python=$PWD/.venv/bin/python
scratch=$(mktemp -d)
project="hdw-b1-test-${scratch##*.}-$$"
project=${project,,}
compose=(docker compose -p "$project" -f lab/compose.yml -f radio/pilot.yml -f loopback.yml)
cleanup() {
  (cd "$scratch" && "${compose[@]}" down --volumes)
  rm -rf -- "$scratch"
}
mkdir "$scratch"/{lab,radio}
ln -s "$PWD/src" "$scratch/src"
cp -a lab/config lab/compose.yml "$scratch/lab/"
cp -a radio/pilot.{sh,yml,acl} "$scratch/radio/"
cd "$scratch"
export B1_BIND=192.168.37.10
./radio/pilot.sh init "$B1_BIND" 02b1000000000011
if grep -q '^user ingest' radio/.local/pilot.acl; then exit 1; fi
cat >radio/.local/site.toml <<'TOML'
application_id = "00000000-0000-4000-8000-0000000000b2"
[[device]]
eui = "02b1000000000001"
station = 1
epoch = 23
TOML
./radio/pilot.sh check
docker compose -p "$project" -f lab/compose.yml -f radio/pilot.yml config --format json |
  python3 -c '
import json, os, sys
data = json.load(sys.stdin)
assert "lab/.local" not in str(data)
ports = {(key, port["host_ip"], port["published"])
         for key, service in data["services"].items() for port in service.get("ports", [])}
assert ports == {("gateway-bridge", os.environ["B1_BIND"], "3001"),
                 ("chirpstack", "127.0.0.1", "28080"), ("mosquitto", "127.0.0.1", "21883")}
'
cat >loopback.yml <<'YAML'
services:
  gateway-bridge:
    ports: !override ["127.0.0.1::3001"]
  chirpstack:
    ports: !override ["127.0.0.1::8080"]
  mosquitto:
    ports: !override ["127.0.0.1::1883"]
YAML
trap cleanup EXIT
"${compose[@]}" up -d --wait --wait-timeout 90
curl --noproxy '*' -fsS --max-time 5 "http://$("${compose[@]}" port chirpstack 8080)/" -o /dev/null
python3 - "$("${compose[@]}" port gateway-bridge 3001)" <<'PY'
import base64
import os
import http.client
import socket
import ssl
import sys

host, port = sys.argv[1].split(":")
assert host == "127.0.0.1"
ctx = ssl.create_default_context(cafile="radio/.local/gateway-ca.crt")
for valid in [False, True]:
    if valid:
        ctx.load_cert_chain("radio/.local/gateway.crt", "radio/.local/gateway.key")
    with socket.create_connection((host, int(port)), timeout=5) as tcp:
        try:
            with ctx.wrap_socket(tcp, server_hostname=os.environ["B1_BIND"]) as conn:
                key = base64.b64encode(os.urandom(16))
                conn.sendall(b"GET /router-info HTTP/1.1\r\nHost: localhost\r\n"
                             b"Connection: Upgrade\r\nUpgrade: websocket\r\n"
                             b"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: " + key + b"\r\n\r\n")
                response = http.client.HTTPResponse(conn)
                response.begin()
                if not valid or response.status != 101:
                    raise SystemExit("Gateway Bridge mTLS handshake failed")
        except (ConnectionError, ssl.SSLError, http.client.RemoteDisconnected):
            if valid:
                raise
PY
# No devices or real gateway exist in this isolated test. Exercise the exact grants.
address=$("${compose[@]}" port mosquitto 1883)
[[ $address == 127.0.0.1:* ]]
unset MQTT_CA MQTT_CERT MQTT_KEY
set -a
# shellcheck disable=SC1091
source radio/.local/client.env
MQTT_PORT=${address##*:}
set +a
"$python" - <<'PY'
from contextlib import closing
from pathlib import Path
from src.config.b1 import registry
from src.repositories.b1_mqtt import Connection
from src.services.b1_network import receipt

d = registry(Path("radio/.local/site.toml"))[0]
with closing(Connection(d.app)) as client:
    topic, payload = receipt(d, 1)
    client.send(topic, payload)
    for forbidden in [topic.replace(d.eui, "02b1000000000002"), d.topic + "/event/up"]:
        try:
            client.send(forbidden, payload)
        except ConnectionError:
            continue
        raise SystemExit("Broker allowed an unauthorized B1 publication")
    client.send(topic, payload)
PY
echo "B1 pilot containers, HTTP, mTLS and MQTT grants passed on loopback."
