# Constantes y utilidades de la vista de reloj (jclock_view.py).
# La vista está partida en varios módulos porque la placa no tiene RAM
# para compilar un solo archivo grande.
import math

W = 64
H = 32
USE_24H = True

TOPIC_WEATHER = "matrix/weather"
TOPIC_PRESENCE = "matrix/presence"
TOPIC_SCENE = "matrix/scene"
SCENES = ("fuji", "torii")

TWO_PI = 2 * math.pi
TICK_NS = 33333333  # un "tick" = 1/30 s, igual que en el diseño original

# Índices de la paleta (una sola paleta para todas las capas; 0 = transparente)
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


def rgb(c):
    return (int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2])


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def iround(v):
    return int(math.floor(v + 0.5))


# Cielo: (arriba, abajo) por periodo
NIGHT = ((7, 10, 26), (18, 26, 56))
DAWN = ((38, 28, 68), (225, 115, 88))
DAY = ((32, 105, 185), (138, 202, 238))
DUSK = ((45, 22, 68), (238, 92, 58))


def _mix(a, b, t):
    return lerp(a[0], b[0], t), lerp(a[1], b[1], t)


def sky(minutes):
    """Devuelve (arriba, abajo, es_noche, y_sol_luna, sol_rojo)."""
    hour = minutes / 60
    if hour < 5:
        return NIGHT + (True, 5, False)
    if hour < 6.5:
        return _mix(NIGHT, DAWN, (hour - 5) / 1.5) + (False, 14, True)
    if hour < 8:
        return _mix(DAWN, DAY, (hour - 6.5) / 1.5) + (False, 9, False)
    if hour < 16.5:
        return DAY + (False, 5, False)
    if hour < 18.5:
        return _mix(DAY, DUSK, (hour - 16.5) / 2.0) + (False, 13, True)
    if hour < 20:
        return _mix(DUSK, NIGHT, (hour - 18.5) / 1.5) + (True, 16, False)
    return NIGHT + (True, 5, False)
