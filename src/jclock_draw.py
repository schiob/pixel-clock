# Dibujo de las capas de la vista de reloj: paisaje, sol/luna/estrellas y
# el panel izquierdo (clima, temperatura, reloj y farol). Cada función recibe
# la vista `v` (ClockView) para usar sus bitmaps, su paleta y v.color().
import math

from jclock_const import (
    W, H, USE_24H, TWO_PI, WATER0, N_WATER, SNOW, SLOPE_L, SLOPE_R, HILLS,
    VERMILION, REFL_A, REFL_B, STAR0, N_STAR, STARS, COLON, COLON_SH,
    LANTERN_CORE, LANTERN_RIM, PILL_BG, PILL_BORDER, PILL_TEXT, DROP_A, DROP_B,
    STATUS, TEXT_SHADOW, rgb, iround,
)
from jclock_fonts import text5x7, text3x5


def put(bmp, x, y, idx):
    x = iround(x)
    y = iround(y)
    if 0 <= x < W and 0 <= y < H:
        bmp[x, y] = idx


def rect(bmp, x, y, w, h, idx):
    for py in range(y, y + h):
        for px in range(x, x + w):
            put(bmp, px, py, idx)


# ---- Paisaje (se dibuja una vez; sus colores cambian con la paleta) ----

def _water(bmp, y0, kx, ky):
    step = TWO_PI / N_WATER
    for y in range(y0, H):
        for x in range(W):
            k = int(((x * kx + y * ky) % TWO_PI) / step) % N_WATER
            bmp[x, y] = WATER0 + k


def landscape(v, night, sun_y, red_sun, weather):
    """Sol/luna/estrellas y encima el paisaje, en un solo bitmap.
    Devuelve True si hay estrellas."""
    bmp = v.land
    bmp.fill(0)
    stars = _celestial(v, bmp, night, sun_y, red_sun, weather)
    if v.scene == "torii":
        _torii(v, bmp)
    else:
        _fuji(v, bmp)
    return stars


def _fuji(v, bmp):
    peak_x, peak_y, base_y = 45, 13, 26
    for y in range(peak_y, base_y + 1):
        progress = (y - peak_y) / (base_y - peak_y)
        half = iround(2 + progress * 17)
        for x in range(peak_x - half, peak_x + half + 1):
            if progress <= 0.34 + ((x % 3) - 1) * 0.04:
                idx = SNOW
            else:
                idx = SLOPE_L if x < peak_x else SLOPE_R
            put(bmp, x, y, idx)

    _water(bmp, 27, 0.45, 1)

    branch = v.color((45, 24, 28))
    for x, y in ((63, 18), (62, 19), (61, 19), (60, 20), (59, 20), (58, 21), (61, 18), (59, 19)):
        bmp[x, y] = branch
    pink = (v.color((255, 148, 182)), v.color((255, 195, 215)))
    blossoms = ((62, 17), (63, 17), (60, 18), (62, 18), (58, 19), (60, 19), (57, 20), (59, 21), (61, 20))
    for i, (x, y) in enumerate(blossoms):
        bmp[x, y] = pink[i % 2]


def _torii(v, bmp):
    for x in range(W):
        hill_h = iround(3 + math.sin(x * 0.14) * 2 + math.cos(x * 0.07) * 1.5)
        for y in range(25 - hill_h, 26):
            put(bmp, x, y, HILLS)

    _water(bmp, 26, 0.5, 1.7)

    dark_red = v.color((145, 22, 20))
    gold = v.color((245, 195, 65))
    stone = v.color((35, 38, 48))
    bmp[40, 13] = VERMILION
    bmp[58, 13] = VERMILION
    rect(bmp, 41, 14, 17, 1, VERMILION)   # kasagi (viga superior)
    rect(bmp, 42, 15, 15, 1, dark_red)
    bmp[41, 14] = gold
    bmp[57, 14] = gold
    rect(bmp, 42, 18, 15, 1, VERMILION)   # nuki (viga inferior)
    rect(bmp, 49, 16, 1, 2, dark_red)     # placa central
    rect(bmp, 44, 16, 2, 11, VERMILION)   # pilares
    rect(bmp, 53, 16, 2, 11, VERMILION)
    rect(bmp, 44, 26, 2, 2, stone)
    rect(bmp, 53, 26, 2, 2, stone)
    # Reflejos rojos en el agua (alternan con la paleta)
    bmp[44, 29] = REFL_A
    bmp[53, 30] = REFL_A
    bmp[45, 30] = REFL_B
    bmp[54, 29] = REFL_B


# ---- Sol, luna y estrellas ----

def _celestial(v, bmp, night, sun_y, red_sun, weather):
    stars = night and weather in ("clear", "snow")
    if stars:
        for i, (x, y) in enumerate(STARS):
            bmp[x, y] = STAR0 + i % N_STAR

    if weather in ("clear", "clouds"):
        cx, cy = 54, sun_y + 4
        if night:
            moon = v.color((252, 238, 175))
            for dx, dy in ((0, -2), (1, -2), (-1, -1), (0, -1), (-1, 0),
                           (0, 0), (-1, 1), (0, 1), (0, 2), (1, 2)):
                put(bmp, cx + dx, cy + dy, moon)
        else:
            sun = v.color((255, 85, 55) if red_sun else (255, 225, 130))
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    if dx * dx + dy * dy <= 5:
                        put(bmp, cx + dx, cy + dy, sun)
    return stars


# ---- Panel izquierdo: clima, temperatura, reloj y estado ----

def hud(v, now):
    bmp = v.hud
    bmp.fill(0)

    def hput(x, y, idx):
        put(bmp, x, y, idx)

    if v.weather:
        _weather_icon(v, bmp, 2, 12)
    if v.temp is not None:
        text3x5(hput, "%d°C" % v.temp, 10, 12,
                v.color((245, 248, 255)), v.color((10, 12, 20)))
    _clock(v, hput, now)
    if v.status:
        _status(v, bmp, hput)


def _weather_icon(v, bmp, ix, iy):
    w = v.weather
    c = v.color
    if w == "clear":
        rect(bmp, ix + 1, iy + 1, 3, 3, c((255, 210, 55)))
        ray = c((255, 175, 35))
        for dx, dy in ((2, 0), (2, 4), (0, 2), (4, 2)):
            bmp[ix + dx, iy + dy] = ray
    elif w == "clouds":
        rect(bmp, ix + 3, iy, 2, 2, c((255, 200, 50)))
        rect(bmp, ix + 1, iy + 2, 4, 2, c((225, 232, 242)))
        rect(bmp, ix, iy + 3, 6, 2, c((195, 206, 222)))
    elif w == "rain":
        rect(bmp, ix + 1, iy + 1, 4, 2, c((170, 185, 205)))
        rect(bmp, ix, iy + 2, 6, 1, c((145, 162, 185)))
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
        rect(bmp, ix + 1, iy, 4, 2, c((120, 130, 150)))
        bolt = c((255, 225, 45))
        for dx, dy in ((3, 2), (2, 3), (3, 3), (2, 4)):
            bmp[ix + dx, iy + dy] = bolt


def _clock(v, hput, now):
    hours, mins = now[3], now[4]
    ampm = ""
    if not USE_24H:
        ampm = "PM" if hours >= 12 else "AM"
        hours = hours % 12 or 12
    white = v.color((255, 252, 245))
    shadow = v.color(TEXT_SHADOW)
    text5x7(hput, "%02d" % hours, 2, 2, white, shadow)
    v.pal[COLON] = rgb((255, 110, 95))
    v.pal[COLON_SH] = rgb(TEXT_SHADOW)
    text5x7(hput, ":", 14, 2, COLON, COLON_SH)
    text5x7(hput, "%02d" % mins, 16, 2, white, shadow)
    if ampm:
        text3x5(hput, ampm, 29, 4, v.color((255, 205, 130)), shadow)


def _status(v, bmp, hput):
    _, core, rim, bg, border, text = STATUS[v.status]
    p = v.pal
    p[LANTERN_RIM] = rgb(rim)
    p[PILL_BG] = rgb(bg)
    p[PILL_BORDER] = rgb(border)
    p[PILL_TEXT] = rgb(text)
    label = v.status_text

    # Píldora detrás del texto
    pill_w = max(16, len(label) * 4 + 5)
    right = 7 + pill_w - 1
    for py in range(21, 28):
        for px in range(7, 7 + pill_w):
            edge = py == 21 or py == 27 or px == right
            put(bmp, px, py, PILL_BORDER if edge else PILL_BG)

    # Farol de papel
    cap = v.color((20, 18, 24))
    rect(bmp, 3, 20, 3, 1, cap)
    rect(bmp, 3, 28, 3, 1, cap)
    rect(bmp, 2, 22, 5, 5, LANTERN_RIM)
    rect(bmp, 3, 21, 3, 7, LANTERN_RIM)
    rect(bmp, 3, 23, 3, 3, LANTERN_CORE)
    bmp[4, 24] = v.color((255, 255, 245))

    text3x5(hput, label, 9, 22, PILL_TEXT, v.color((5, 7, 12)))
