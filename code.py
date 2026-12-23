"""
Cargador estable. Este archivo NO se actualiza por OTA (cámbialo solo por USB).

1. Conecta WiFi, la matriz y MQTT.
2. Al arrancar, y cada vez que llega un mensaje a matrix/ota, descarga
   los archivos que cambiaron desde GitHub y se reinicia.
3. Corre app.run(). Si la app truena, muestra "ERR", publica el error en
   matrix/status y espera un OTA que lo arregle; si no llega, se reinicia.
"""
import gc
import json
import os
import time
import traceback

import board
import busio
import displayio
import supervisor
import terminalio
from digitalio import DigitalInOut

import adafruit_connection_manager
import adafruit_requests
from adafruit_display_text.label import Label
from adafruit_esp32spi import adafruit_esp32spi
from adafruit_matrixportal.matrixportal import MatrixPortal

from secrets import secrets
from mqtt_manager import MqttManager
import ota

MQTT_BROKER = secrets.get("mqtt_broker", "192.168.0.22")
MQTT_PORT = secrets.get("mqtt_port", 1883)
OTA_BASE_URL = secrets.get(
    "ota_base_url", "https://raw.githubusercontent.com/schiob/pixel-clock/{ref}/")
OTA_DEFAULT_REF = secrets.get("ota_ref", "main")
OTA_CHECK_ON_BOOT = secrets.get("ota_check_on_boot", True)

TOPIC_OTA = "matrix/ota"        # payload: SHA/rama, o JSON {"ref": "...", "force": true}
TOPIC_STATUS = "matrix/status"  # aquí la placa reporta OTA, versión y errores
CRASH_FILE = "/crash.txt"       # último error, por si no había red para publicarlo
RESCUE_RESTART = 300            # segundos en modo rescate antes de reiniciar

# -------------------------
# WiFi + hardware
# -------------------------
esp32_cs = DigitalInOut(board.ESP_CS)
esp32_ready = DigitalInOut(board.ESP_BUSY)
esp32_reset = DigitalInOut(board.ESP_RESET)

if "SCK1" in dir(board):
    spi = busio.SPI(board.SCK1, board.MOSI1, board.MISO1)
else:
    spi = busio.SPI(board.SCK, board.MOSI, board.MISO)

esp = adafruit_esp32spi.ESP_SPIcontrol(spi, esp32_cs, esp32_ready, esp32_reset)
pool = adafruit_connection_manager.get_radio_socketpool(esp)
ssl_context = adafruit_connection_manager.get_radio_ssl_context(esp)
requests = adafruit_requests.Session(pool, ssl_context)

print("Connecting to WiFi...")
while not esp.is_connected:
    try:
        esp.connect_AP(secrets["ssid"], secrets["password"])
    except OSError as e:
        print("Could not connect to AP, retrying:", e)
print("Connected to:", esp.ap_info.ssid, "IP:", esp.ipv4_address)

# bit_depth 5 = 32 niveles por canal. Con el valor por defecto (2) los
# degradados del cielo salen a escalones y los colores oscuros se apagan.
matrixportal = MatrixPortal(status_neopixel=board.NEOPIXEL, esp=esp, bit_depth=5)
display = matrixportal.display
display.root_group = displayio.Group()


def show_message(text, color):
    """Pone un texto encima de lo que se esté mostrando."""
    group = displayio.Group()
    label = Label(terminalio.FONT, text=text, color=color)
    label.anchor_point = (0.5, 0.5)
    label.anchored_position = (display.width // 2, display.height // 2)
    group.append(label)
    display.root_group.append(group)
    return group


def save_crash(text):
    try:
        with open(CRASH_FILE, "w") as f:
            f.write(text)
    except OSError as e:  # modo dev: el disco es de la PC
        print("No se pudo guardar el error:", e)


def report_last_crash():
    """Publica (con retain) el error guardado antes del último reinicio."""
    try:
        with open(CRASH_FILE) as f:
            text = f.read()
        mqtt.publish(TOPIC_STATUS + "/last_crash", text, retain=True)
        os.remove(CRASH_FILE)
    except OSError:
        pass  # no hay error guardado


mqtt = MqttManager(broker=MQTT_BROKER, port=MQTT_PORT, pool=pool, keep_alive=60)
while True:
    try:
        mqtt.connect()
        break
    except Exception as e:
        print("MQTT no disponible, reintentando en 5 s:", e)
        time.sleep(5)


# -------------------------
# OTA
# -------------------------
def run_ota(ref, force=False):
    """Descarga cambios de `ref`. Si hubo cambios, reinicia la VM."""
    if not ota.is_writable():
        mqtt.publish(TOPIC_STATUS, "OTA ignorado: modo dev (disco en manos de la PC)")
        return
    try:
        changed = ota.update(
            requests, OTA_BASE_URL, ref, force=force,
            log=lambda msg: (print(msg), mqtt.publish(TOPIC_STATUS, msg)),
            on_start=lambda files: show_message("UPD", 0x00FF00),
        )
    except Exception as e:
        msg = "OTA falló: %r" % e
        print(msg)
        mqtt.publish(TOPIC_STATUS, msg)
        return
    if changed:
        supervisor.reload()  # no ejecuta boot.py, el disco sigue escribible


def on_ota_message(topic, payload):
    payload = payload.strip()
    ref, force = OTA_DEFAULT_REF, False
    if payload.startswith("{"):
        try:
            data = json.loads(payload)
            ref = data.get("ref", ref)
            force = bool(data.get("force", False))
        except ValueError:
            pass
    elif payload:
        ref = payload
    run_ota(ref, force)


if OTA_CHECK_ON_BOOT:
    run_ota(OTA_DEFAULT_REF)

mqtt.add_handler(TOPIC_OTA, on_ota_message)
state = ota.load_state()
mqtt.publish(TOPIC_STATUS, "online ref=%s writable=%s" % (state.get("ref"), ota.is_writable()))
report_last_crash()

# -------------------------
# App
# -------------------------
try:
    import app
    app.run({
        "esp": esp,
        "requests": requests,
        "matrixportal": matrixportal,
        "display": display,
        "mqtt": mqtt,
    })
except Exception as e:
    # Primero soltar la pantalla de la app y liberar RAM: si la app tronó por
    # falta de memoria, armar el traceback también podría fallar.
    display.root_group = displayio.Group()
    gc.collect()
    # Si algo de aquí falla, code.py no debe terminar: CircuitPython apaga la
    # matriz al terminar y la placa queda negra hasta un RESET manual.
    try:
        show_message("ERR", 0xFF0000)
        try:
            error = "".join(traceback.format_exception(e))
        except MemoryError:
            error = repr(e)
        print(error)
        save_crash(error[-400:])
        mqtt.publish(TOPIC_STATUS, "crash:\n" + error[-400:])

        # Modo rescate: un mensaje en matrix/ota reinicia la placa. Al arrancar,
        # el cargador revisa el OTA con la RAM limpia, antes de cargar la app
        # (aquí la app que tronó sigue ocupando memoria y la descarga podría fallar).
        # Si no llega nada, se reinicia sola después de RESCUE_RESTART segundos.
        def reload_for_ota(topic, payload):
            mqtt.publish(TOPIC_STATUS, "rescate: reiniciando para aplicar el OTA")
            supervisor.reload()

        mqtt.handlers[TOPIC_OTA] = reload_for_ota  # ya está suscrito
        restart_at = time.monotonic() + RESCUE_RESTART
        while time.monotonic() < restart_at:
            mqtt.loop()
            time.sleep(0.5)
    except Exception as e2:
        print("Falló el modo rescate:", repr(e2))
        time.sleep(10)
    supervisor.reload()
