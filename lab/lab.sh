#!/usr/bin/env bash
# Local synthetic-data bench. No physical device is required.
set +x
set -euo pipefail
umask 077
cd "$(dirname "$0")"
compose=(docker compose -p hdw-clp-lab -f compose.yml)

# Create a short-lived leaf under the local CA, with one intended use.
issue_certificate() {
  local name=$1 subject=$2 extensions=$3
  openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -nodes -keyout "$name.key" -subj "/CN=$subject" -out "$name.csr"
  openssl x509 -req -days 180 -in "$name.csr" -CA gateway-ca.crt \
    -CAkey gateway-ca.key -CAcreateserial -out "$name.crt" \
    -extfile <(printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nauthorityKeyIdentifier=keyid,issuer\nsubjectKeyIdentifier=hash\n%s\n' "$extensions")
  rm "$name.csr"
}

# Generate a CA only for local Basics Station tests.
create_certificates() {
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -nodes -days 365 -keyout gateway-ca.key -out gateway-ca.crt \
    -subj '/CN=HDW isolated lab CA' -addext 'basicConstraints=critical,CA:TRUE' \
    -addext 'keyUsage=critical,keyCertSign,cRLSign'
  issue_certificate lns localhost $'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1'
  issue_certificate gateway 0200000000000001 'extendedKeyUsage=clientAuth'
  chmod 444 gateway-ca.crt lns.crt lns.key
}

# Use an ignored, owner-only directory. Never overwrite an existing identity.
initialize() {
  if [[ -e .local ]]; then
    [[ -f .local/initialized && -O .local && ! -L .local ]] || {
      echo "Incomplete or unsafe lab/.local directory. Check ownership and restore the lab backup." >&2
      exit 1
    }
    chmod 700 .local
    return
  fi
  local broker_image
  broker_image=$("${compose[@]}" config --images | grep '^eclipse-mosquitto:')
  mkdir -m 700 .local
  (
    cd .local
    openssl rand -hex 32 > pg-password
    openssl rand -hex 32 | tr -d '\n' > db-password
    openssl rand -hex 24 | tr -d '\n' > admin-password
    for key in SERVER_PASSWORD BRIDGE_PASSWORD API_SECRET; do
      printf '%s=%s\n' "$key" "$(openssl rand -hex 32)"
    done > services.env
    cat >client.env <<VARS
MQTT_HOST=127.0.0.1
MQTT_PORT=11883
MQTT_USERNAME=ingest
MQTT_PASSWORD=$(openssl rand -hex 32)
MQTT_SIM_USERNAME=simulator
MQTT_SIM_PASSWORD=$(openssl rand -hex 32)
VARS
    # shellcheck disable=SC1091
    source ./services.env
    # shellcheck disable=SC1091
    source ./client.env
    printf 'bridge:%s\nchirpstack:%s\ningest:%s\nsimulator:%s\n' \
      "$BRIDGE_PASSWORD" "$SERVER_PASSWORD" "$MQTT_PASSWORD" "$MQTT_SIM_PASSWORD" |
      docker run --rm -i --network none --user 1883:1883 --entrypoint sh \
        "$broker_image" -ec 'umask 077; cat >/tmp/users; mosquitto_passwd -U /tmp/users; cat /tmp/users' > mqtt.passwd

    create_certificates

    # These files are individually mounted read-only for non-root containers.
    # The host directory stays mode 0700. Never mount the entire directory.
    chmod 444 pg-password db-password admin-password
    touch initialized
  )
}

# Render service credentials off the command line, without Compose interpolation.
render() {
  (
    # shellcheck disable=SC1091
    source .local/services.env
    DB_PASSWORD=$(<.local/db-password)
    export SERVER_PASSWORD BRIDGE_PASSWORD API_SECRET DB_PASSWORD
    for service in chirpstack bridge; do
      envsubst < "config/$service.toml" > ".local/$service.tmp"
      chmod 444 ".local/$service.tmp"
      if cmp -s ".local/$service.tmp" ".local/$service.toml"; then
        rm ".local/$service.tmp"
      else
        mv -f ".local/$service.tmp" ".local/$service.toml"
      fi
    done
  )
}

# Smoke-test the HTTP endpoint, mutual TLS listener and authenticated broker.
check() {
  curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:18080/ -o /dev/null
  python3 - <<'PYTLS'
import base64
import http.client
import secrets
import ssl

ctx = ssl.create_default_context(cafile=".local/gateway-ca.crt")
headers = {"Connection": "Upgrade", "Upgrade": "websocket", "Sec-WebSocket-Version": "13",
           "Sec-WebSocket-Key": base64.b64encode(secrets.token_bytes(16)).decode()}
for authenticated in [False, True]:
    if authenticated:
        ctx.load_cert_chain(".local/gateway.crt", ".local/gateway.key")
    conn = http.client.HTTPSConnection("127.0.0.1", 13001, context=ctx, timeout=5)
    try:
        conn.request("GET", "/router-info", headers=headers)
        response = conn.getresponse()
        if not authenticated or response.status != 101:
            raise SystemExit("Gateway Bridge failed mutual TLS / WebSocket test")
    except (ssl.SSLError, ConnectionError):
        if authenticated:
            raise
    finally:
        conn.close()
PYTLS
  # shellcheck disable=SC1091
  source .local/client.env
  printf '%s\n' "-u $MQTT_SIM_USERNAME" "-P $MQTT_SIM_PASSWORD" |
    "${compose[@]}" exec -T mosquitto mosquitto_sub -o /dev/stdin \
      -t 'application/+/device/+/command/down' -E
  echo "ChirpStack HTTP, Gateway Bridge mTLS and MQTT subscription passed."
}

case ${1:-help} in
  init) initialize; render ;;
  up)
    initialize
    render
    "${compose[@]}" up -d --wait --wait-timeout 90
    check
    ;;
  check) check ;;
  renew-certs)
    [[ -f .local/initialized && -O .local && ! -L .local ]] || exit 1
    [[ -z $("${compose[@]}" ps -q) ]] || {
      echo "Stop the lab before renewing its certificates." >&2
      exit 1
    }
    (cd .local; chmod u+w lns.crt lns.key gateway-ca.crt; create_certificates)
    ;;
  down) "${compose[@]}" down ;;
  *) echo 'Usage: ./lab/lab.sh {init|up|check|down|renew-certs}' >&2; exit 2 ;;
esac
