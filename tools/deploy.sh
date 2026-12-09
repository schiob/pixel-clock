#!/usr/bin/env bash
# Regenera el manifest, hace commit si cambió, push, y le avisa a la placa por MQTT.
# Uso: tools/deploy.sh        (requiere mosquitto_pub: sudo apt install mosquitto-clients)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
BROKER="${MQTT_BROKER:-192.168.0.22}"

if [ -n "$(git status --porcelain -- . ':(exclude)manifest.json')" ]; then
  echo "Hay cambios sin commit; haz commit primero." >&2
  exit 1
fi

python3 tools/make_manifest.py
git add manifest.json
if ! git diff --cached --quiet; then
  git commit -m "Update OTA manifest"
fi

git push
SHA="$(git rev-parse HEAD)"
mosquitto_pub -h "$BROKER" -t matrix/ota -m "$SHA"
echo "OTA enviado: $SHA  (mira el progreso con: mosquitto_sub -h $BROKER -t matrix/status)"
