#!/usr/bin/env bash
# Publica la app al servidor OTA de tu LAN (contenedor pixel-ota) y avisa a la placa.
# Copia solo los archivos del manifest (no el cargador) a la carpeta servida por nginx.
#
# Uso: tools/deploy_lan.sh
# Requiere: mosquitto_pub (sudo apt install mosquitto-clients)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

BROKER="${MQTT_BROKER:-192.168.0.22}"
WWW="${PIXEL_OTA_WWW:-$HOME/config/pixel-ota-config/www}"

mkdir -p "$WWW"
python3 tools/make_manifest.py

# Copiar manifest + cada archivo listado (respetando subcarpetas tipo lib/)
cp manifest.json "$WWW/"
python3 - "$WWW" <<'PY'
import json, os, shutil, sys
www = sys.argv[1]
files = json.load(open("manifest.json"))["files"]
for path in files:
    dst = os.path.join(www, path)
    os.makedirs(os.path.dirname(dst) or www, exist_ok=True)
    shutil.copy2(path, dst)
print("Copiados %d archivos a %s" % (len(files), www))
PY

# Un identificador para el log (SHA si hay commit, si no la hora)
REF="$(git rev-parse --short HEAD 2>/dev/null || date +%s)"
mosquitto_pub -h "$BROKER" -t matrix/ota -m "$REF"
echo "OTA LAN enviado (ref=$REF)."
echo "Progreso: mosquitto_sub -h $BROKER -t matrix/status"
