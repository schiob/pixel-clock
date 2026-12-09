# pixel-clock

Reloj/pantalla para Adafruit Matrix Portal M4 con CircuitPython, MQTT y actualización OTA.

## Estructura

| Archivo | Qué es | ¿Se actualiza por OTA? |
|---|---|---|
| `boot.py` | Decide si el disco es de la placa (normal) o de la PC (modo dev) | No (USB) |
| `code.py` | Cargador: WiFi, MQTT, OTA y modo rescate | No (USB) |
| `ota.py`, `mqtt_manager.py` | Usados por el cargador | No (USB) |
| `settings.toml` | Config de CircuitPython (pystack más grande) | No (USB) |
| `app.py`, `view_*.py`, fuentes, imágenes | La aplicación | **Sí** |
| `src/*.py` → `*.mpy` | Módulos grandes (reloj `jclock_*`), compilados con `tools/build_mpy.sh` | **Sí** (el `.mpy`) |

## Vista de reloj (`src/jclock_*`)

Reloj 5x7 con cielo según la hora y paisaje (Monte Fuji o torii); a la izquierda,
icono de clima, temperatura y un farol (chōchin) de estado. Los datos llegan por
MQTT desde Home Assistant, todos con `retain` para que la placa los reciba al arrancar:

| Topic | Payload | Lo publica (Home Assistant) |
|---|---|---|
| `matrix/weather` | `{"condition": "sunny", "temp": 18.4}` (estados de `weather.*` de HA) | `automation.matrix_publicar_clima`, desde `weather.forecast_casa` |
| `matrix/presence` | `online` \| `focus` \| `away` \| `dnd` \| `off`, o `{"status": "dnd", "text": "MEET"}` | `automation.matrix_publicar_estado`, desde `input_select.matrix_estado` |
| `matrix/scene` | `fuji` \| `torii` | `automation.matrix_publicar_escena`, desde `input_select.matrix_escena` |

Las partículas dependen del clima: sakura con despejado, gotas con lluvia/tormenta,
copos con nieve, nada con nublado o niebla. El reloj está en 24 h (`USE_24H` en
`src/jclock_const.py`).

`code.py` usa `bit_depth=5`: con el valor por defecto (2) el cielo sale negro o a franjas.

### Stream Deck (Companion, conexión `homeassistant-server`)

Los íconos están en `streamdeck/` (`python3 streamdeck/make_icons.py` los regenera) y
se suben a mano a la Image Library de Companion (la REST API de la 5.1.2 aún no tiene
image library).

- **Tecla de estado:** acción `Execute script` → `script.matrix_siguiente_estado`
  (Open → Focus → Away → DND → Apagado → Open). Imagen base `matrix_estado_open` y un
  feedback `Change from input select state` por opción, con override de la imagen.
- **Tecla de escena:** acción `Input Select: Next` → `input_select.matrix_escena`.
  Imagen base `matrix_escena_fuji` y un feedback para `Torii` → `matrix_escena_torii`.

## Módulos compilados (.mpy)

La placa se queda sin RAM al compilar archivos `.py` grandes, así que esos van en
`src/` y se compilan a `.mpy` con el `mpy-cross` de CircuitPython 9.2.1
(`~/bin/mpy-cross`). Después de editar algo en `src/`:

```sh
tools/build_mpy.sh && git add *.mpy
```

Los `.mpy` van en git (el servidor OTA no tiene `mpy-cross`). La placa importa un
`.py` antes que un `.mpy` del mismo nombre y el OTA no borra archivos, así que un
módulo compilado nunca debe llamarse igual que un `.py` que ya estuvo en la placa.

## Instalación inicial (una vez, por USB)

1. Copia todo a CIRCUITPY (más `lib/` y `secrets.py`). No olvides `settings.toml`:
   sin él la app truena con `pystack exhausted` al pedir la hora.
2. Presiona RESET. Desde ahora la PC ve CIRCUITPY como **solo lectura**.

Para volver a editar por USB: **mantén UP y presiona RESET** (modo dev; el OTA se desactiva).

Copia `secrets.py.example` a `secrets.py` y ajusta tus valores. Claves opcionales:
`mqtt_broker`, `mqtt_port`, `ota_base_url`, `ota_ref`, `ota_check_on_boot`.

## De dónde baja el OTA

La placa descarga los archivos de `ota_base_url`. Hay dos formas:

### A) Desde tu LAN (recomendado, repo privado)

Un contenedor nginx (`pixel-ota`) sirve los archivos desde tu propia red, así el
repo puede ser privado y no hace falta ningún token en la placa.

- Servicio: `~/home-server/pixel-ota/docker-compose.yml` (nginx:alpine, puerto **8086**).
- Carpeta servida: `~/config/pixel-ota-config/www/`.
- En `secrets.py`: `"ota_base_url": "http://192.168.0.22:8086/"`.

Levantar el servicio una vez:

```sh
cd ~/home-server/pixel-ota && docker compose up -d
```

Publicar una actualización:

```sh
git commit -am "nueva vista"       # opcional, para versionar
tools/deploy_lan.sh                # regenera el manifest, copia a www/ y avisa a la placa
```

La URL de LAN no usa `{ref}`: siempre sirve lo último que publicaste. La placa
igual detecta qué cambió comparando hashes, así que solo baja lo necesario.
Para hacer **rollback**, haz `git checkout <commit-viejo>` y vuelve a correr
`tools/deploy_lan.sh`. Solo actualiza cuando la placa está en casa (es un reloj
de pared, así que siempre).

### B) Desde GitHub (solo si el repo es público)

```sh
tools/deploy.sh          # regenera manifest.json, push y publica el SHA en matrix/ota
```

Y en `secrets.py`: `"ota_base_url": "https://raw.githubusercontent.com/schiob/pixel-clock/{ref}/"`.

## Mandar actualizaciones a mano (topic `matrix/ota`)

- `lan` (o cualquier texto) con URL de LAN → revisa y baja lo que cambió.
- `main` o un SHA de commit (URL de GitHub) → baja lo que cambió y reinicia.
- `{"ref": "main", "force": true}` → vuelve a bajar todo.
- un SHA viejo (solo GitHub) → rollback.

La placa reporta progreso, versión y errores en `matrix/status`.
Si `app.py` truena, la matriz muestra **ERR**, publica el traceback y sigue
esperando un OTA que lo arregle.

Archivos nuevos (vistas, imágenes, `lib/*.mpy`) se incluyen solos en el
manifest si están en git; corre `tools/make_manifest.py` para verlo.
