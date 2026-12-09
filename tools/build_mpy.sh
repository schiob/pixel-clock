#!/usr/bin/env bash
# Compila src/*.py a .mpy en la raíz del repo (lo que baja la placa).
# Los .mpy no se compilan en la placa, así que ahorran RAM al importarlos.
#
# Requiere el mpy-cross de la MISMA versión de CircuitPython que la placa (9.2.1):
#   https://adafruit-circuit-python.s3.amazonaws.com/bin/mpy-cross/linux-amd64/mpy-cross-linux-amd64-9.2.1.static
# Ruta: $MPY_CROSS o ~/bin/mpy-cross.
#
# Ojo: la placa importa un .py antes que un .mpy del mismo nombre, y el OTA no
# borra archivos. Por eso los módulos compilados tienen nombres que nunca
# existieron como .py en la placa (p. ej. jclock_*).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
MPY_CROSS="${MPY_CROSS:-$HOME/bin/mpy-cross}"
"$MPY_CROSS" --version
for src in src/*.py; do
    out="$(basename "${src%.py}").mpy"
    "$MPY_CROSS" -o "$out" "$src"
    printf '  %-20s %6d B\n' "$out" "$(stat -c %s "$out")"
done
