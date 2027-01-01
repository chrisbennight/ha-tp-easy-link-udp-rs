#!/bin/sh
# Load the release ZIP in Home Assistant, then again after an offline restart.
# No switch answers at the address, so the bundled library reports a timeout.
set -eu

image=ghcr.io/home-assistant/home-assistant:${1:-2026.12.4}
root=$(cd "$(dirname "$0")/.." && pwd)
config=$root/build/config
name=tplink-easy-smart-udp-test

rm -rf "$config"
mkdir -p "$config/.storage" "$config/custom_components/tplink_easy_smart_udp"
unzip -q "$root/tplink_easy_smart_udp.zip" -d "$config/custom_components/tplink_easy_smart_udp"
# Outside Home Assistant first, where no other package has loaded a library
# that the bundled one needs.
docker run --rm --entrypoint python3 -v "$config:/config" "$image" \
  /config/custom_components/tplink_easy_smart_udp/library.py
printf 'homeassistant:\n  debug: true\nlogger:\n  default: info\n' >"$config/configuration.yaml"
cat >"$config/.storage/core.config_entries" <<'JSON'
{"version": 1, "minor_version": 1, "key": "core.config_entries", "data": {"entries": [{
  "entry_id": "test", "version": 1, "minor_version": 1, "domain": "tplink_easy_smart_udp",
  "title": "Switch", "source": "user", "unique_id": "02:00:00:00:00:02", "options": {},
  "data": {"address": "192.0.2.10", "mac": "02:00:00:00:00:02", "username": "admin",
    "password": "password", "session": "static", "offer": null},
  "pref_disable_new_entities": false, "pref_disable_polling": false, "disabled_by": null}]}}
JSON

trap 'docker rm -f "$name" >/dev/null; docker network rm "$name" >/dev/null' EXIT
docker network create --internal --subnet 192.0.2.0/24 "$name" >/dev/null
docker run -d --name "$name" -v "$config:/config" "$image" >/dev/null

check() {
  for _ in $(seq 60); do
    docker logs --since "$1" "$name" >"$root/build/log" 2>&1
    if grep "tplink_easy_smart_udp integration not ready yet: ESCP request timed out" "$root/build/log"; then
      if grep -E "ERROR.*tplink|blocking call" "$root/build/log"; then exit 1; fi
      return
    fi
    sleep 5
  done
  cat "$root/build/log"
  exit 1
}

check 0
docker network connect "$name" "$name"
docker network disconnect bridge "$name"
docker stop "$name" >/dev/null
since=$(date +%s)
docker start "$name" >/dev/null
check "$since"
