# Genera los íconos pixel art (24x24 escalados a 144x144) de las teclas del Stream Deck.
# Uso: python3 streamdeck/make_icons.py   (los PNG quedan en streamdeck/)
import sys, math
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from PIL import Image
from jclock_fonts import FONT_3x5
from jclock_const import STATUS

G = 24
SCALE = 6
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))

def canvas(bg=(6, 7, 12)):
    return [[bg for _ in range(G)] for _ in range(G)]

def put(c, x, y, col):
    if 0 <= x < G and 0 <= y < G:
        c[y][x] = tuple(int(v) for v in col)

def rect(c, x, y, w, h, col):
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            put(c, xx, yy, col)

def text(c, s, y, col, shadow=(0, 0, 0)):
    w = sum((2 if ch == "°" else 3) + 1 for ch in s) - 1
    x = (G - w) // 2
    for ch in s:
        g = FONT_3x5.get(ch, FONT_3x5[" "])
        cw = 2 if ch == "°" else 3
        for r in range(5):
            for k in range(cw):
                if g[r * 3 + k] == "1":
                    put(c, x + k + 1, y + r + 1, shadow)
                    put(c, x + k, y + r, col)
        x += cw + 1

def save(c, name):
    img = Image.new("RGB", (G, G))
    img.putdata([px for row in c for px in row])
    img.resize((G * SCALE, G * SCALE), Image.NEAREST).save(f"{OUT}/{name}.png")

def dim(col, f):
    return tuple(min(255, v * f) for v in col)

# ---- Farol (chōchin) por estado ----
def lantern(core, rim, label, label_col, lit=True):
    c = canvas()
    cap = (40, 34, 30)
    cx = 12
    # cordón y tapas
    put(c, cx, 1, (90, 80, 70)); put(c, cx - 1, 1, (90, 80, 70))
    rect(c, cx - 3, 2, 6, 1, cap)
    rect(c, cx - 3, 16, 6, 1, cap)
    put(c, cx - 1, 17, (90, 80, 70)); put(c, cx, 17, (90, 80, 70))
    # cuerpo redondeado (filas 3..15)
    widths = [6, 8, 10, 10, 12, 12, 12, 12, 12, 10, 10, 8, 6]
    for i, w in enumerate(widths):
        y = 3 + i
        x0 = cx - w // 2
        for x in range(x0, x0 + w):
            edge = x in (x0, x0 + w - 1)
            rib = i in (2, 5, 8, 11)          # costillas de bambú
            if edge or rib:
                col = rim
            else:
                # brillo más intenso al centro
                d = abs(x + 0.5 - cx) / (w / 2)
                col = core if lit else rim
                if lit:
                    col = tuple(min(255, v * (1.15 - 0.45 * d)) for v in core)
            put(c, x, y, col)
    if lit:
        put(c, cx - 1, 9, (255, 255, 240)); put(c, cx, 9, (255, 255, 240))
    text(c, label, 18, label_col)
    return c

for key, name in (("online", "open"), ("focus", "focus"), ("away", "away"), ("dnd", "dnd")):
    label, core, rim, bg, border, txt = STATUS[key]
    save(lantern(core, rim, label, txt), f"matrix_estado_{name}")
save(lantern((60, 60, 66), (44, 44, 50), "OFF", (120, 120, 130), lit=False), "matrix_estado_apagado")

# ---- Escenas ----
def sky(c, top, bot, rows):
    for y in range(rows):
        t = y / (rows - 1)
        col = tuple(top[i] + (bot[i] - top[i]) * t for i in range(3))
        rect(c, 0, y, G, 1, col)

def water(c, y0, base, foam, k):
    for y in range(y0, G):
        for x in range(G):
            on = math.sin(x * k + y * 1.3) > 0.35
            put(c, x, y, foam if on else base)

def fuji():
    c = canvas()
    sky(c, (32, 105, 185), (138, 202, 238), 18)
    # sol
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            if dx * dx + dy * dy <= 5:
                put(c, 18 + dx, 5 + dy, (255, 85, 55))
    peak, base = 7, 17
    for y in range(peak, base + 1):
        p = (y - peak) / (base - peak)
        half = round(1 + p * 10)
        for x in range(12 - half, 12 + half + 1):
            if p <= 0.32 + ((x % 3) - 1) * 0.05:
                col = (250, 252, 255)
            else:
                col = (46, 68, 122) if x < 12 else (30, 45, 88)
            put(c, x, y, col)
    water(c, 18, (22, 62, 118), (175, 225, 250), 0.6)
    # rama de sakura
    for x, y in ((23, 9), (22, 10), (21, 10), (20, 11)):
        put(c, x, y, (45, 24, 28))
    for i, (x, y) in enumerate(((23, 8), (21, 9), (22, 9), (19, 10), (20, 12), (22, 11))):
        put(c, x, y, (255, 148, 182) if i % 2 else (255, 195, 215))
    return c

def torii():
    c = canvas()
    sky(c, (45, 22, 68), (238, 92, 58), 17)
    for x in range(G):
        h = round(2 + math.sin(x * 0.35) * 1.2 + math.cos(x * 0.2))
        for y in range(16 - h, 17):
            put(c, x, y, (45, 40, 70))
    water(c, 17, (20, 55, 98), (115, 175, 220), 0.7)
    verm, dark, gold, stone = (238, 52, 38), (145, 22, 20), (245, 195, 65), (35, 38, 48)
    put(c, 3, 4, verm); put(c, 20, 4, verm)
    rect(c, 4, 5, 16, 1, verm)          # kasagi
    rect(c, 5, 6, 14, 1, dark)
    put(c, 4, 5, gold); put(c, 19, 5, gold)
    rect(c, 5, 9, 14, 1, verm)          # nuki
    rect(c, 11, 7, 2, 2, dark)          # placa
    rect(c, 7, 7, 2, 11, verm)          # pilares
    rect(c, 15, 7, 2, 11, verm)
    rect(c, 7, 17, 2, 1, stone); rect(c, 15, 17, 2, 1, stone)
    for x, y in ((7, 20), (8, 21), (15, 21), (16, 20)):
        put(c, x, y, (155, 35, 35))     # reflejo
    return c

save(fuji(), "matrix_escena_fuji")
save(torii(), "matrix_escena_torii")
