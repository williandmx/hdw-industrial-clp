#!/usr/bin/env bash
# Dedicated one-gateway pilot. Never expose or reuse the synthetic lab credentials.
set +x
set -euo pipefail
umask 077
cd "$(dirname "$0")"
compose=(docker compose -p hdw-b1-pilot -f ../lab/compose.yml -f pilot.yml)

validate_address() {
  python3 - "$1" <<'PY'
import ipaddress
import sys
host = ipaddress.IPv4Address(sys.argv[1])
if not any(host in ipaddress.IPv4Network(cidr) for cidr in
           ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
    raise SystemExit("The pilot requires a private RFC1918 address on the host.")
PY
}

render_acl() {
  cat pilot.acl > .local/new.acl
  if [[ -e .local/site.toml ]]; then
    (cd .. && python3 - <<'PYACL'
from pathlib import Path
import sys
from src.config.b1 import collector_acl
sys.stdout.write(collector_acl(Path("radio/.local/site.toml")))
PYACL
    ) >> .local/new.acl
  fi
  if ! cmp -s .local/new.acl .local/pilot.acl; then
    if [[ -n $("${compose[@]}" ps -q) ]]; then
      echo "Stop the pilot before changing the registry." >&2
      exit 1
    fi
    mv -f .local/new.acl .local/pilot.acl
  else
    rm .local/new.acl
  fi
}

issue_leaf() {
  local label=$1 cn=$2 extensions=$3
  openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
    -subj "/CN=$cn" -keyout "$label.key" -out "$label.csr"
  openssl x509 -req -days 180 -in "$label.csr" -out "$label.crt" \
    -CA gateway-ca.crt -CAkey gateway-ca.key -CAcreateserial \
    -extfile <(printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n%s\n' "$extensions")
  rm "$label.csr"
}

initialize() {
  local bind=$1 eui=$2 image
  validate_address "$bind"
  [[ $eui =~ ^[0-9a-f]{16}$ && $eui != 0000000000000000 ]] || {
    echo "Use the gateway's lowercase 16-digit hexadecimal EUI." >&2
    exit 2
  }
  export B1_BIND=$bind
  image=$("${compose[@]}" config --images | grep '^eclipse-mosquitto:')
  mkdir -m 700 .local
  (
    cd .local
    printf '%s' "$bind" > bind
    printf '%s' "$eui" > eui
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
      -subj '/CN=B1 private pilot CA' -keyout gateway-ca.key -out gateway-ca.crt \
      -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' -days 365
    issue_leaf lns "$bind" $'extendedKeyUsage=serverAuth\nsubjectAltName=IP:'"$bind"
    issue_leaf gateway "$eui" 'extendedKeyUsage=clientAuth'
    openssl rand -hex 32 > pg-password
    openssl rand -hex 24 | tr -d '\n' > admin-password
    SERVER_PASSWORD=$(openssl rand -hex 32)
    BRIDGE_PASSWORD=$(openssl rand -hex 32)
    API_SECRET=$(openssl rand -hex 32)
    DB_PASSWORD=$(openssl rand -hex 32)
    ingest_password=$(openssl rand -hex 32)
    export SERVER_PASSWORD BRIDGE_PASSWORD API_SECRET DB_PASSWORD
    printf '%s' "$DB_PASSWORD" > db-password
    printf 'MQTT_HOST=127.0.0.1\nMQTT_PORT=21883\nMQTT_USERNAME=ingest\nMQTT_PASSWORD=%s\n' \
      "$ingest_password" > client.env
    for service in bridge chirpstack; do
      envsubst < "../../lab/config/$service.toml" > "$service.toml"
    done
    printf 'bridge:%s\nchirpstack:%s\ningest:%s\n' \
      "$BRIDGE_PASSWORD" "$SERVER_PASSWORD" "$ingest_password" |
      docker run --rm -i --network none --user 1883:1883 --entrypoint sh "$image" \
        -ec 'umask 077; cat >/tmp/users; mosquitto_passwd -U /tmp/users; cat /tmp/users' > mqtt.passwd
    # Mount only the selected files. Non-root containers must be able to read them.
    chmod 444 pg-password db-password admin-password gateway-ca.crt lns.crt lns.key *.toml
    touch initialized
  )
}

case ${1:-help} in
  init)
    [[ $# == 3 ]] || { echo "Usage: ./radio/pilot.sh init PRIVATE_IPV4 GATEWAY_EUI" >&2; exit 2; }
    initialize "$2" "$3"
    ;;
  check|up|down) ;;
  *) echo "Usage: ./radio/pilot.sh {init PRIVATE_IPV4 GATEWAY_EUI|check|up|down}" >&2; exit 2 ;;
esac
[[ -d .local && -O .local && ! -L .local && -f .local/initialized ]] || {
  echo "Initialize the private pilot first or restore a complete matching backup." >&2
  exit 1
}
chmod 700 .local
B1_BIND=$(<.local/bind)
export B1_BIND
validate_address "$B1_BIND"
if [[ $1 == down ]]; then
  "${compose[@]}" down
  exit
fi
render_acl
openssl verify -CAfile .local/gateway-ca.crt -purpose sslserver -verify_ip "$B1_BIND" .local/lns.crt
openssl verify -CAfile .local/gateway-ca.crt -purpose sslclient .local/gateway.crt
"${compose[@]}" config --quiet
if [[ $1 == up ]]; then
  "${compose[@]}" up -d --wait --wait-timeout 90
fi
