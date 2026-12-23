"""
La aplicación: vistas, fuentes, topics y bucle principal.
Este archivo (y todo lo que importa) se actualiza por OTA.

code.py llama run(ctx) con el hardware ya inicializado:
    ctx["display"], ctx["matrixportal"], ctx["mqtt"], ctx["requests"], ctx["esp"]
"""
import gc
import time

# La vista de reloj se importa primero y con la RAM recién liberada: la placa
# compila cada módulo .py al importarlo y se puede quedar sin memoria.
gc.collect()
from jclock_view import ClockView
gc.collect()

import displayio
from adafruit_bitmap_font import bitmap_font

from view_manager import ViewManager
from view_youtube import YoutubeView

COLOR_BLACK = 0x000000
COLOR_BLUE_GREEN = 0x0085FF
COLOR_AMBER = 0xCC4000
COLOR_GREENISH = 0x85FF00

FONT_PATH = "/RetroGaming-11.bdf"
NTP_REFRESH = 900       # segundos entre sincronizaciones de hora
NTP_RETRY = 60          # segundos para reintentar si falló
WIFI_CHECK = 30         # segundos entre revisiones del WiFi
LOOP_SLEEP = 0.05      # bajo para que la animación del reloj sea fluida


def run(ctx):
    display = ctx["display"]
    matrixportal = ctx["matrixportal"]
    esp = ctx["esp"]
    mqtt_manager = ctx["mqtt"]

    palette = displayio.Palette(4)
    palette[0] = COLOR_BLACK       # Fondo negro
    palette[1] = COLOR_BLUE_GREEN  # Azul-verde
    palette[2] = COLOR_AMBER       # Ámbar
    palette[3] = COLOR_GREENISH    # Verdoso

    font = bitmap_font.load_font(FONT_PATH)
    # Solo lo que muestra la vista de YouTube (un número); precargar todo el
    # alfabeto gasta RAM que la placa no tiene. Otros glifos se cargan solos.
    font.load_glyphs(b"0123456789-.,: ")

    display.root_group = displayio.Group()

    mqtt_manager.subscribe("matrix/view")

    # ---- Vistas ----
    clock_view = ClockView(display, mqtt_manager)
    homeassistant_view = YoutubeView(
        palette, font, display, mqtt_manager, "matrix/youtube")

    manager = ViewManager(display)
    manager.add_view(clock_view)
    manager.add_view(homeassistant_view)
    mqtt_manager.set_view_manager(manager)
    manager.set_view(0)

    # ---- Bucle principal ----
    next_ntp = 0
    next_wifi = 0
    while True:
        # Nadie más reconecta el WiFi: sin esto, MQTT no puede volver.
        if time.monotonic() >= next_wifi:
            try:
                if not esp.is_connected:
                    print("WiFi caído, reconectando...")
                    matrixportal.network.connect(max_attempts=1)
            except Exception as e:
                print("Sin WiFi:", e)
            next_wifi = time.monotonic() + WIFI_CHECK

        if time.monotonic() >= next_ntp:
            try:
                print("Obtaining time from Adafruit IO server...")
                gc.collect()  # la respuesta HTTP necesita RAM libre
                matrixportal.get_local_time(max_attempts=1)
                next_ntp = time.monotonic() + NTP_REFRESH
            except Exception as e:
                # Sin WiFi lanza OSError, no RuntimeError. Un fallo de red nunca
                # debe tirar la app: el reloj sigue con la hora que ya tiene.
                print("Unable to obtain time, retrying -", e)
                next_ntp = time.monotonic() + NTP_RETRY

        manager.update()
        mqtt_manager.loop()
        time.sleep(LOOP_SLEEP)
