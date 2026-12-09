"""
Vista de reloj "japonesa" para 64x32.

Derecha: cielo que cambia con la hora + paisaje (Monte Fuji o torii).
Izquierda: reloj 5x7, icono de clima + temperatura y farol (chōchin) de estado.

Datos desde Home Assistant por MQTT (publícalos con retain para que la placa
los reciba al arrancar):
  matrix/weather   {"condition": "sunny", "temp": 18.4}
                   condition acepta los estados del weather de HA
                   (sunny, cloudy, rainy, ...) o clear/clouds/rain/snow/storm.
  matrix/presence  "focus"  o  {"status": "focus", "text": "CODE"}
                   status: online | focus | away | dnd | off (oculta el farol)
  matrix/scene     "fuji" | "torii"

Para que corra fluido en el M4, casi todo se anima cambiando colores de la
paleta (cielo, olas, estrellas, farol, dos puntos) en vez de redibujar píxeles.
Cada capa es un Bitmap con la misma paleta; el índice 0 es transparente.
"""
import json
import math
import time

import displayio

from base_view import BaseView

W = 64
H = 32
USE_24H = True

TOPIC_WEATHER = "matrix/weather"
TOPIC_PRESENCE = "matrix/presence"
TOPIC_SCENE = "matrix/scene"
SCENES = ("fuji", "torii")

TWO_PI = 2 * math.pi
TICK_NS = 33333333  # un "tick" = 1/30 s, igual que en el diseño original

# ---- Índices de la paleta ----
P_SIZE = 160
SKY0 = 1            # 1..32: un color por fila del cielo
WATER0 = 33         # 33..44: fases de las olas
N_WATER = 12
SNOW = 45
SLOPE_L = 46
SLOPE_R = 47
HILLS = 48
VERMILION = 49
REFL_A = 50
REFL_B = 51
STAR0 = 52          # 52..55: grupos de estrellas que titilan
N_STAR = 4
COLON = 56
COLON_SH = 57
LANTERN_CORE = 58
LANTERN_RIM = 59
PILL_BG = 60
PILL_BORDER = 61
PILL_TEXT = 62
DROP_A = 63
DROP_B = 64
FIXED0 = 70         # colores fijos, se asignan conforme se usan

# ---- Fuentes ----
FONT_5x7 = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    ":": ("0", "1", "1", "0", "1", "1", "0"),
}

FONT_3x5 = {
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111",
    "3": "111001111001111", "4": "101101111001001", "5": "111100111001111",
    "6": "111100111101111", "7": "111001001010010", "8": "111101111101111",
    "9": "111101111001111", "-": "000000111000000", "°": "110110000000000",
    "A": "010101111101101", "B": "110101110101110", "C": "111100100100111",
    "D": "110101101101110", "E": "111100110100111", "F": "111100110100100",
    "G": "111100101101111", "H": "101101111101101", "I": "111010010010111",
    "J": "001001001101111", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "111101101101101", "O": "111101101101111",
    "P": "111101111100100", "Q": "111101101111001", "R": "110101110101101",
    "S": "111100111001111", "T": "111010010010010", "U": "101101101101111",
    "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
    "Y": "101101010010010", "Z": "111001010100111", "!": "010010010000010",
    ".": "000000000000010", " ": "000000000000000",
}

# status: (texto por defecto, núcleo farol, borde farol, fondo, borde, texto)
STATUS = {
    "online": ("OPEN", (52, 235, 140), (12, 135, 75), (8, 36, 24), (24, 150, 90), (130, 255, 190)),
    "focus": ("FOCUS", (255, 68, 56), (165, 22, 22), (45, 10, 12), (195, 38, 38), (255, 155, 145)),
    "away": ("AWAY", (255, 188, 42), (175, 105, 12), (44, 28, 6), (190, 125, 20), (255, 222, 130)),
    "dnd": ("DND", (168, 95, 255), (95, 40, 175), (26, 14, 48), (125, 65, 210), (215, 175, 255)),
}

# Estados del weather de Home Assistant -> los 5 climas que dibujamos
HA_WEATHER = {
    "sunny": "clear", "clear-night": "clear",
    "partlycloudy": "clouds", "cloudy": "clouds", "fog": "clouds",
    "windy": "clouds", "windy-variant": "clouds", "exceptional": "clouds",
    "rainy": "rain", "pouring": "rain", "snowy-rainy": "rain",
    "snowy": "snow",
    "lightning": "storm", "lightning-rainy": "storm", "hail": "storm",
}
WEATHERS = ("clear", "clouds", "rain", "snow", "storm")

# Partículas: (x, y, vel_x, vel_y, fase)
PARTICLES = tuple(
    ((i * 19) % W, (i * 11) % H, 0.15 + (i % 5) * 0.06, 0.25 + (i % 4) * 0.12, i * 0.7)
    for i in range(34)
)
STARS = tuple(((i * 29 + 7) % W, (i * 13 + 2) % 16) for i in range(22))

TEXT_SHADOW = (8, 10, 18)


def _rgb(c):
    return (int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2])


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _round(v):
    return int(math.floor(v + 0.5))


# Cielo: (arriba, abajo) por periodo
NIGHT = ((7, 10, 26), (18, 26, 56))
DAWN = ((38, 28, 68), (225, 115, 88))
DAY = ((32, 105, 185), (138, 202, 238))
DUSK = ((45, 22, 68), (238, 92, 58))


def _sky(minutes):
    """Devuelve (arriba, abajo, es_noche, y_sol_luna, sol_rojo)."""
    hour = minutes / 60

    def mix(a, b, t):
        return _lerp(a[0], b[0], t), _lerp(a[1], b[1], t)

    if hour < 5:
        return NIGHT + (True, 5, False)
    if hour < 6.5:
        return mix(NIGHT, DAWN, (hour - 5) / 1.5) + (False, 14, True)
    if hour < 8:
        return mix(DAWN, DAY, (hour - 6.5) / 1.5) + (False, 9, False)
    if hour < 16.5:
        return DAY + (False, 5, False)
    if hour < 18.5:
        return mix(DAY, DUSK, (hour - 16.5) / 2.0) + (False, 13, True)
    if hour < 20:
        return mix(DUSK, NIGHT, (hour - 18.5) / 1.5) + (True, 16, False)
    return NIGHT + (True, 5, False)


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

        self.pal[DROP_A] = _rgb((80, 175, 255))
        self.pal[DROP_B] = _rgb((80, 175, 255))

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

    # ------------------------------------------------------------------
    # MQTT
    # ------------------------------------------------------------------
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
            self.temp = _round(float(temp)) if temp is not None else None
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

    # ------------------------------------------------------------------
    # Vista
    # ------------------------------------------------------------------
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
            self._draw_scene()
        if self._sky_dirty:
            self._update_sky()
        if self._hud_dirty:
            self._draw_hud(now)

        self._animate((time.monotonic_ns() // TICK_NS) % 100000)

    # ------------------------------------------------------------------
    # Utilidades de dibujo
    # ------------------------------------------------------------------
    def _color(self, c):
        """Índice de paleta para un color fijo (se asigna la primera vez)."""
        key = _rgb(c)
        idx = self._fixed.get(key)
        if idx is None:
            idx = FIXED0 + len(self._fixed)
            if idx >= P_SIZE:
                raise RuntimeError("paleta llena")
            self.pal[idx] = key
            self._fixed[key] = idx
        return idx

    @staticmethod
    def _put(bmp, x, y, idx):
        x = _round(x)
        y = _round(y)
        if 0 <= x < W and 0 <= y < H:
            bmp[x, y] = idx

    def _rect(self, bmp, x, y, w, h, idx):
        for py in range(y, y + h):
            for px in range(x, x + w):
                self._put(bmp, px, py, idx)

    def _text5x7(self, text, x, y, idx, sh_idx):
        bmp = self.hud
        for ch in text:
            glyph = FONT_5x7.get(ch)
            if glyph is None:
                x += 3
                continue
            w = len(glyph[0])
            for r in range(7):
                row = glyph[r]
                for c in range(w):
                    if row[c] == "1":
                        self._put(bmp, x + c + 1, y + r + 1, sh_idx)
                        self._put(bmp, x + c, y + r, idx)
            x += w + 1

    def _text3x5(self, text, x, y, idx, sh_idx):
        bmp = self.hud
        for ch in text.upper():
            glyph = FONT_3x5.get(ch, FONT_3x5[" "])
            w = 2 if ch == "°" else 3
            for r in range(5):
                for c in range(w):
                    if glyph[r * 3 + c] == "1":
                        self._put(bmp, x + c + 1, y + r + 1, sh_idx)
                        self._put(bmp, x + c, y + r, idx)
            x += w + 1

    # ------------------------------------------------------------------
    # Paisaje (se dibuja una vez; sus colores cambian con la paleta)
    # ------------------------------------------------------------------
    def _draw_scene(self):
        bmp = self.scene_bmp
        bmp.fill(0)
        if self.scene == "torii":
            self._draw_torii(bmp)
        else:
            self._draw_fuji(bmp)
        self._scene_dirty = False
        self._sky_dirty = True  # para aplicar los colores día/noche

    def _water(self, bmp, y0, phase_fn):
        step = TWO_PI / N_WATER
        for y in range(y0, H):
            for x in range(W):
                k = int((phase_fn(x, y) % TWO_PI) / step) % N_WATER
                bmp[x, y] = WATER0 + k

    def _draw_fuji(self, bmp):
        peak_x, peak_y, base_y = 45, 13, 26
        for y in range(peak_y, base_y + 1):
            progress = (y - peak_y) / (base_y - peak_y)
            half = _round(2 + progress * 17)
            for x in range(peak_x - half, peak_x + half + 1):
                snow_line = 0.34 + ((x % 3) - 1) * 0.04
                if progress <= snow_line:
                    idx = SNOW
                else:
                    idx = SLOPE_L if x < peak_x else SLOPE_R
                self._put(bmp, x, y, idx)

        self._water(bmp, 27, lambda x, y: x * 0.45 + y)

        branch = self._color((45, 24, 28))
        for x, y in ((63, 18), (62, 19), (61, 19), (60, 20), (59, 20), (58, 21), (61, 18), (59, 19)):
            bmp[x, y] = branch
        pink = (self._color((255, 148, 182)), self._color((255, 195, 215)))
        blossoms = ((62, 17), (63, 17), (60, 18), (62, 18), (58, 19), (60, 19), (57, 20), (59, 21), (61, 20))
        for i, (x, y) in enumerate(blossoms):
            bmp[x, y] = pink[i % 2]

    def _draw_torii(self, bmp):
        for x in range(W):
            hill_h = _round(3 + math.sin(x * 0.14) * 2 + math.cos(x * 0.07) * 1.5)
            for y in range(25 - hill_h, 26):
                self._put(bmp, x, y, HILLS)

        self._water(bmp, 26, lambda x, y: x * 0.5 + y * 1.7)

        dark_red = self._color((145, 22, 20))
        gold = self._color((245, 195, 65))
        stone = self._color((35, 38, 48))
        bmp[40, 13] = VERMILION
        bmp[58, 13] = VERMILION
        self._rect(bmp, 41, 14, 17, 1, VERMILION)   # kasagi (viga superior)
        self._rect(bmp, 42, 15, 15, 1, dark_red)
        bmp[41, 14] = gold
        bmp[57, 14] = gold
        self._rect(bmp, 42, 18, 15, 1, VERMILION)   # nuki (viga inferior)
        self._rect(bmp, 49, 16, 1, 2, dark_red)     # placa central
        self._rect(bmp, 44, 16, 2, 11, VERMILION)   # pilares
        self._rect(bmp, 53, 16, 2, 11, VERMILION)
        self._rect(bmp, 44, 26, 2, 2, stone)
        self._rect(bmp, 53, 26, 2, 2, stone)
        # Reflejos rojos en el agua (alternan con la paleta)
        bmp[44, 29] = REFL_A
        bmp[53, 30] = REFL_A
        bmp[45, 30] = REFL_B
        bmp[54, 29] = REFL_B

    # ------------------------------------------------------------------
    # Cielo, sol/luna y colores día/noche
    # ------------------------------------------------------------------
    def _update_sky(self):
        top, bot, night, sun_y, red_sun = _sky(self._minute)
        weather = self.weather or "clear"
        rows = []
        for y in range(H):
            c = _lerp(top, bot, y / (H - 1))
            if weather in ("rain", "storm"):
                c = _lerp(c, (14, 18, 28), 0.55)
            elif weather == "clouds":
                c = _lerp(c, (45, 52, 68), 0.3)
            rows.append(c)
            self.pal[SKY0 + y] = _rgb(c)
        self._sky_rows = rows
        self._flash = False
        self._night = night

        key = (night, sun_y, red_sun, weather)
        if key != self._cel_key:
            self._cel_key = key
            self._draw_celestial(night, sun_y, red_sun, weather)

        self._apply_scene_colors()
        self._sky_dirty = False

    def _draw_celestial(self, night, sun_y, red_sun, weather):
        bmp = self.celestial
        bmp.fill(0)
        self._stars_on = night and weather in ("clear", "snow")
        if self._stars_on:
            for i, (x, y) in enumerate(STARS):
                bmp[x, y] = STAR0 + i % N_STAR

        if weather in ("clear", "clouds"):
            cx, cy = 54, sun_y + 4
            if night:
                moon = self._color((252, 238, 175))
                for dx, dy in ((0, -2), (1, -2), (-1, -1), (0, -1), (-1, 0),
                               (0, 0), (-1, 1), (0, 1), (0, 2), (1, 2)):
                    self._put(bmp, cx + dx, cy + dy, moon)
            else:
                sun = self._color((255, 85, 55) if red_sun else (255, 225, 130))
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        if dx * dx + dy * dy <= 5:
                            self._put(bmp, cx + dx, cy + dy, sun)

    def _apply_scene_colors(self):
        n = self._night
        p = self.pal
        p[SNOW] = _rgb((195, 210, 235) if n else (250, 252, 255))
        p[SLOPE_L] = _rgb((24, 34, 68) if n else (46, 68, 122))
        p[SLOPE_R] = _rgb((16, 22, 46) if n else (30, 45, 88))
        p[HILLS] = _rgb((18, 26, 46) if n else (45, 65, 95))
        p[VERMILION] = _rgb((215, 42, 34) if n else (238, 52, 38))
        if self.scene == "torii":
            self._water_base = _rgb((10, 18, 38) if n else (20, 55, 98))
            self._water_foam = _rgb((42, 68, 110) if n else (115, 175, 220))
        else:
            self._water_base = _rgb((12, 24, 48) if n else (22, 62, 118))
            self._water_foam = _rgb((65, 95, 145) if n else (175, 225, 250))

    # ------------------------------------------------------------------
    # Panel izquierdo: clima, temperatura, reloj y estado
    # ------------------------------------------------------------------
    def _draw_hud(self, now):
        self.hud.fill(0)
        self._colon_on = None
        if self.weather:
            self._draw_weather_icon(2, 12)
        if self.temp is not None:
            self._text3x5("%d°C" % self.temp, 10, 12,
                          self._color((245, 248, 255)), self._color((10, 12, 20)))
        self._draw_clock(now)
        if self.status:
            self._draw_status()
        self._hud_dirty = False

    def _draw_weather_icon(self, ix, iy):
        bmp = self.hud
        w = self.weather
        c = self._color
        if w == "clear":
            self._rect(bmp, ix + 1, iy + 1, 3, 3, c((255, 210, 55)))
            ray = c((255, 175, 35))
            for dx, dy in ((2, 0), (2, 4), (0, 2), (4, 2)):
                bmp[ix + dx, iy + dy] = ray
        elif w == "clouds":
            self._rect(bmp, ix + 3, iy, 2, 2, c((255, 200, 50)))
            self._rect(bmp, ix + 1, iy + 2, 4, 2, c((225, 232, 242)))
            self._rect(bmp, ix, iy + 3, 6, 2, c((195, 206, 222)))
        elif w == "rain":
            self._rect(bmp, ix + 1, iy + 1, 4, 2, c((170, 185, 205)))
            self._rect(bmp, ix, iy + 2, 6, 1, c((145, 162, 185)))
            bmp[ix + 1, iy + 4] = DROP_A
            bmp[ix + 4, iy + 5] = DROP_A
            bmp[ix + 1, iy + 5] = DROP_B
            bmp[ix + 4, iy + 4] = DROP_B
        elif w == "snow":
            bmp[ix + 2, iy + 2] = c((255, 255, 255))
            arm = c((175, 230, 255))
            for dx, dy in ((2, 0), (2, 4), (0, 2), (4, 2)):
                bmp[ix + dx, iy + dy] = arm
            diag = c((130, 205, 255))
            bmp[ix + 1, iy + 1] = diag
            bmp[ix + 3, iy + 3] = diag
        elif w == "storm":
            self._rect(bmp, ix + 1, iy, 4, 2, c((120, 130, 150)))
            bolt = c((255, 225, 45))
            for dx, dy in ((3, 2), (2, 3), (3, 3), (2, 4)):
                bmp[ix + dx, iy + dy] = bolt

    def _draw_clock(self, now):
        hours, mins = now[3], now[4]
        ampm = ""
        if not USE_24H:
            ampm = "PM" if hours >= 12 else "AM"
            hours = hours % 12 or 12
        white = self._color((255, 252, 245))
        shadow = self._color(TEXT_SHADOW)
        self._text5x7("%02d" % hours, 2, 2, white, shadow)
        self.pal[COLON] = _rgb((255, 110, 95))
        self.pal[COLON_SH] = _rgb(TEXT_SHADOW)
        self._text5x7(":", 14, 2, COLON, COLON_SH)
        self._text5x7("%02d" % mins, 16, 2, white, shadow)
        if ampm:
            self._text3x5(ampm, 29, 4, self._color((255, 205, 130)), shadow)

    def _draw_status(self):
        _, core, rim, bg, border, text = STATUS[self.status]
        p = self.pal
        p[LANTERN_RIM] = _rgb(rim)
        p[PILL_BG] = _rgb(bg)
        p[PILL_BORDER] = _rgb(border)
        p[PILL_TEXT] = _rgb(text)
        bmp = self.hud
        label = self.status_text

        # Píldora detrás del texto
        pill_w = max(16, len(label) * 4 + 5)
        right = 7 + pill_w - 1
        for py in range(21, 28):
            for px in range(7, 7 + pill_w):
                edge = py == 21 or py == 27 or px == right
                self._put(bmp, px, py, PILL_BORDER if edge else PILL_BG)

        # Farol de papel
        cap = self._color((20, 18, 24))
        self._rect(bmp, 3, 20, 3, 1, cap)
        self._rect(bmp, 3, 28, 3, 1, cap)
        self._rect(bmp, 2, 22, 5, 5, LANTERN_RIM)
        self._rect(bmp, 3, 21, 3, 7, LANTERN_RIM)
        self._rect(bmp, 3, 23, 3, 3, LANTERN_CORE)
        bmp[4, 24] = self._color((255, 255, 245))

        self._text3x5(label, 9, 22, PILL_TEXT, self._color((5, 7, 12)))

    # ------------------------------------------------------------------
    # Animación (cada cuadro)
    # ------------------------------------------------------------------
    def _animate(self, tick):
        p = self.pal
        sin = math.sin

        # Olas: cada fase se prende o apaga según el tiempo
        if self.scene == "torii":
            speed, threshold = -0.1, 0.5
        else:
            speed, threshold = 0.08, 0.35
        step = TWO_PI / N_WATER
        base, foam = self._water_base, self._water_foam
        for k in range(N_WATER):
            on = sin((k + 0.5) * step + tick * speed) > threshold
            p[WATER0 + k] = foam if on else base

        if self.scene == "torii":
            red = _rgb((155, 35, 35))
            a = (tick // 6) % 2 == 0
            p[REFL_A] = red if a else base
            p[REFL_B] = base if a else red

        if self._stars_on:
            for g in range(N_STAR):
                tw = sin(tick * 0.08 + g * 1.6)
                if tw > -0.2:
                    b = int(130 + tw * 110)
                    p[STAR0 + g] = _rgb((b, b, min(255, b + 20)))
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
                    c = _lerp(c, (220, 235, 255), 0.35)
                p[SKY0 + y] = _rgb(c)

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
            p[LANTERN_CORE] = _rgb((min(255, core[0] * pulse),
                                    min(255, core[1] * pulse),
                                    min(255, core[2] * pulse)))

        if self.weather == "rain":
            if (tick // 8) % 2 == 0:
                p.make_opaque(DROP_A)
                p.make_transparent(DROP_B)
            else:
                p.make_transparent(DROP_A)
                p.make_opaque(DROP_B)

        self._draw_particles(tick)

    def _draw_particles(self, tick):
        fx = self.fx
        for x, y in self._fx_pixels:
            fx[x, y] = 0
        drawn = []

        def put(x, y, idx):
            x = _round(x)
            y = _round(y)
            if 0 <= x < W and 0 <= y < H:
                fx[x, y] = idx
                drawn.append((x, y))

        w = self.weather
        sin = math.sin
        if w == "clear":
            petal = self._color((255, 165, 195))
            for x, y, sx, sy, ph in PARTICLES[:10]:
                px = W - ((x + tick * sx) % W)
                py = (y + tick * sy * 0.55 + sin(tick * 0.08 + ph) * 1.2) % 27
                put(px, py, petal)
        elif w in ("rain", "storm"):
            drop = self._color((110, 185, 255))
            tail = self._color((60, 100, 170))
            n = 30 if w == "storm" else 20
            for x, y, sx, sy, ph in PARTICLES[:n]:
                px = W - ((x + tick * 0.9) % W)
                py = (y + tick * 1.6) % 28
                put(px + 1, py - 1, tail)
                put(px, py, drop)
        elif w == "snow":
            flake = self._color((245, 250, 255))
            for x, y, sx, sy, ph in PARTICLES[:24]:
                px = (x + sin(tick * 0.06 + ph) * 2.2 + W) % W
                py = (y + tick * 0.35) % 28
                put(px, py, flake)
        self._fx_pixels = drawn
