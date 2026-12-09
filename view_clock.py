# Vista de reloj "japonesa" para 64x32.
#
# Derecha: cielo que cambia con la hora + paisaje (Monte Fuji o torii).
# Izquierda: reloj 5x7, icono de clima + temperatura y farol de estado.
#
# Datos desde Home Assistant por MQTT (publícalos con retain para que la
# placa los reciba al arrancar):
#   matrix/weather   {"condition": "sunny", "temp": 18.4}
#                    condition acepta los estados del weather de HA
#                    (sunny, cloudy, rainy, ...) o clear/clouds/rain/snow/storm.
#   matrix/presence  "focus"  o  {"status": "focus", "text": "CODE"}
#                    status: online | focus | away | dnd | off (oculta el farol)
#   matrix/scene     "fuji" | "torii"
#
# Para que corra fluido en el M4, casi todo se anima cambiando colores de la
# paleta (cielo, olas, estrellas, farol, dos puntos) en vez de redibujar
# píxeles. Cada capa es un Bitmap con la misma paleta; el índice 0 es
# transparente. El dibujo está en clock_draw.py y las constantes en
# clock_const.py: en un solo archivo la placa se quedaba sin RAM al compilar.
import json
import math
import time

import displayio

from base_view import BaseView
import clock_draw
from clock_const import (
    W, H, TOPIC_WEATHER, TOPIC_PRESENCE, TOPIC_SCENE, SCENES, TWO_PI, TICK_NS,
    P_SIZE, SKY0, WATER0, N_WATER, SNOW, SLOPE_L, SLOPE_R, HILLS, VERMILION,
    REFL_A, REFL_B, STAR0, N_STAR, COLON, COLON_SH, LANTERN_CORE, DROP_A,
    DROP_B, FIXED0, STATUS, HA_WEATHER, WEATHERS, PARTICLES, rgb, lerp, iround,
    sky,
)


class ClockView(BaseView):
    def __init__(self, display, mqtt_manager):
        super().__init__(None, None, display)

        self.pal = displayio.Palette(P_SIZE)
        self.pal.make_transparent(0)
        self._fixed = {}

        # Cielo: una columna de 32 px repetida 64 veces (1 color por fila)
        sky_bmp = displayio.Bitmap(1, H, P_SIZE)
        for y in range(H):
            sky_bmp[0, y] = SKY0 + y
        self.group.append(displayio.TileGrid(
            sky_bmp, pixel_shader=self.pal, width=W, height=1, tile_width=1, tile_height=H))

        # Capas (de atrás hacia adelante): sol/luna/estrellas, paisaje,
        # partículas de clima, y el panel con reloj/clima/estado.
        self.celestial = displayio.Bitmap(W, H, P_SIZE)
        self.scene_bmp = displayio.Bitmap(W, H, P_SIZE)
        self.fx = displayio.Bitmap(W, H, P_SIZE)
        self.hud = displayio.Bitmap(W, H, P_SIZE)
        for bmp in (self.celestial, self.scene_bmp, self.fx, self.hud):
            self.group.append(displayio.TileGrid(bmp, pixel_shader=self.pal))

        self.pal[DROP_A] = rgb((80, 175, 255))
        self.pal[DROP_B] = rgb((80, 175, 255))

        # Estado (llega por MQTT)
        self.scene = "fuji"
        self.weather = None
        self.temp = None
        self.status = None
        self.status_text = ""

        # Estado de dibujo
        self._minute = -1
        self._night = True
        self._sky_rows = [(0, 0, 0)] * H
        self._cel_key = None
        self._stars_on = False
        self._flash = False
        self._colon_on = None
        self._fx_pixels = []
        self._water_base = 0
        self._water_foam = 0
        self._scene_dirty = True
        self._sky_dirty = True
        self._hud_dirty = True

        mqtt_manager.add_handler(TOPIC_WEATHER, self._on_weather)
        mqtt_manager.add_handler(TOPIC_PRESENCE, self._on_presence)
        mqtt_manager.add_handler(TOPIC_SCENE, self._on_scene)

    def color(self, c):
        """Índice de paleta para un color fijo (se asigna la primera vez)."""
        key = rgb(c)
        idx = self._fixed.get(key)
        if idx is None:
            idx = FIXED0 + len(self._fixed)
            if idx >= P_SIZE:
                raise RuntimeError("paleta llena")
            self.pal[idx] = key
            self._fixed[key] = idx
        return idx

    # ---- MQTT ----

    def _on_weather(self, topic, payload):
        try:
            data = json.loads(payload)
        except ValueError:
            data = payload
        temp = None
        if isinstance(data, dict):
            cond = data.get("condition") or data.get("state") or ""
            temp = data.get("temp", data.get("temperature"))
        else:
            cond = data
        cond = str(cond).strip().lower()
        self.weather = cond if cond in WEATHERS else HA_WEATHER.get(cond)
        try:
            self.temp = iround(float(temp)) if temp is not None else None
        except ValueError:
            self.temp = None
        self._sky_dirty = True
        self._hud_dirty = True

    def _on_presence(self, topic, payload):
        try:
            data = json.loads(payload)
        except ValueError:
            data = payload
        text = None
        if isinstance(data, dict):
            status = data.get("status", "")
            text = data.get("text")
        else:
            status = data
        status = str(status).strip().lower()
        if status in STATUS:
            self.status = status
            self.status_text = str(text or STATUS[status][0]).upper()[:6]
        else:
            self.status = None
        self._hud_dirty = True

    def _on_scene(self, topic, payload):
        scene = str(payload).strip().lower()
        if scene in SCENES and scene != self.scene:
            self.scene = scene
            self._scene_dirty = True

    # ---- Vista ----

    def show(self):
        self._sky_dirty = True
        self._hud_dirty = True
        super().show()

    def update(self):
        now = time.localtime()
        minute = now[3] * 60 + now[4]
        if minute != self._minute:
            self._minute = minute
            self._sky_dirty = True
            self._hud_dirty = True

        if self._scene_dirty:
            clock_draw.scene(self)
            self._scene_dirty = False
            self._sky_dirty = True  # para aplicar los colores día/noche
        if self._sky_dirty:
            self._update_sky()
        if self._hud_dirty:
            clock_draw.hud(self, now)
            self._colon_on = None
            self._hud_dirty = False

        self._animate((time.monotonic_ns() // TICK_NS) % 100000)

    def _update_sky(self):
        top, bot, night, sun_y, red_sun = sky(self._minute)
        weather = self.weather or "clear"
        rows = []
        for y in range(H):
            c = lerp(top, bot, y / (H - 1))
            if weather in ("rain", "storm"):
                c = lerp(c, (14, 18, 28), 0.55)
            elif weather == "clouds":
                c = lerp(c, (45, 52, 68), 0.3)
            rows.append(c)
            self.pal[SKY0 + y] = rgb(c)
        self._sky_rows = rows
        self._flash = False
        self._night = night

        key = (night, sun_y, red_sun, weather)
        if key != self._cel_key:
            self._cel_key = key
            self._stars_on = clock_draw.celestial(self, night, sun_y, red_sun, weather)

        # Colores del paisaje según día/noche
        n = night
        p = self.pal
        p[SNOW] = rgb((195, 210, 235) if n else (250, 252, 255))
        p[SLOPE_L] = rgb((24, 34, 68) if n else (46, 68, 122))
        p[SLOPE_R] = rgb((16, 22, 46) if n else (30, 45, 88))
        p[HILLS] = rgb((18, 26, 46) if n else (45, 65, 95))
        p[VERMILION] = rgb((215, 42, 34) if n else (238, 52, 38))
        if self.scene == "torii":
            self._water_base = rgb((10, 18, 38) if n else (20, 55, 98))
            self._water_foam = rgb((42, 68, 110) if n else (115, 175, 220))
        else:
            self._water_base = rgb((12, 24, 48) if n else (22, 62, 118))
            self._water_foam = rgb((65, 95, 145) if n else (175, 225, 250))
        self._sky_dirty = False

    # ---- Animación (cada cuadro) ----

    def _animate(self, tick):
        p = self.pal
        sin = math.sin

        # Olas: cada fase se prende o apaga según el tiempo
        torii = self.scene == "torii"
        speed, threshold = (-0.1, 0.5) if torii else (0.08, 0.35)
        step = TWO_PI / N_WATER
        base, foam = self._water_base, self._water_foam
        for k in range(N_WATER):
            on = sin((k + 0.5) * step + tick * speed) > threshold
            p[WATER0 + k] = foam if on else base

        if torii:
            red = rgb((155, 35, 35))
            a = (tick // 6) % 2 == 0
            p[REFL_A] = red if a else base
            p[REFL_B] = base if a else red

        if self._stars_on:
            for g in range(N_STAR):
                tw = sin(tick * 0.08 + g * 1.6)
                if tw > -0.2:
                    b = int(130 + tw * 110)
                    p[STAR0 + g] = rgb((b, b, min(255, b + 20)))
                    p.make_opaque(STAR0 + g)
                else:
                    p.make_transparent(STAR0 + g)

        # Relámpago: aclara el cielo un instante
        flash = self.weather == "storm" and tick % 95 < 3
        if flash != self._flash:
            self._flash = flash
            for y in range(H):
                c = self._sky_rows[y]
                if flash and y < 25:
                    c = lerp(c, (220, 235, 255), 0.35)
                p[SKY0 + y] = rgb(c)

        # Dos puntos parpadeando cada medio segundo
        colon_on = (tick // 15) % 2 == 0
        if colon_on != self._colon_on:
            self._colon_on = colon_on
            if colon_on:
                p.make_opaque(COLON)
                p.make_opaque(COLON_SH)
            else:
                p.make_transparent(COLON)
                p.make_transparent(COLON_SH)

        # Farol que "respira"
        if self.status:
            pulse = 0.85 + sin(tick * 0.1) * 0.15
            core = STATUS[self.status][1]
            p[LANTERN_CORE] = rgb((min(255, core[0] * pulse),
                                   min(255, core[1] * pulse),
                                   min(255, core[2] * pulse)))

        if self.weather == "rain":
            if (tick // 8) % 2 == 0:
                p.make_opaque(DROP_A)
                p.make_transparent(DROP_B)
            else:
                p.make_transparent(DROP_A)
                p.make_opaque(DROP_B)

        self._particles(tick)

    def _particles(self, tick):
        fx = self.fx
        for x, y in self._fx_pixels:
            fx[x, y] = 0
        drawn = []

        def put(x, y, idx):
            x = iround(x)
            y = iround(y)
            if 0 <= x < W and 0 <= y < H:
                fx[x, y] = idx
                drawn.append((x, y))

        w = self.weather
        sin = math.sin
        if w == "clear":
            petal = self.color((255, 165, 195))
            for x, y, sx, sy, ph in PARTICLES[:10]:
                px = W - ((x + tick * sx) % W)
                py = (y + tick * sy * 0.55 + sin(tick * 0.08 + ph) * 1.2) % 27
                put(px, py, petal)
        elif w in ("rain", "storm"):
            drop = self.color((110, 185, 255))
            tail = self.color((60, 100, 170))
            n = 30 if w == "storm" else 20
            for x, y, sx, sy, ph in PARTICLES[:n]:
                px = W - ((x + tick * 0.9) % W)
                py = (y + tick * 1.6) % 28
                put(px + 1, py - 1, tail)
                put(px, py, drop)
        elif w == "snow":
            flake = self.color((245, 250, 255))
            for x, y, sx, sy, ph in PARTICLES[:24]:
                px = (x + sin(tick * 0.06 + ph) * 2.2 + W) % W
                py = (y + tick * 0.35) % 28
                put(px, py, flake)
        self._fx_pixels = drawn
