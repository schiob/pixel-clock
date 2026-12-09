# boot.py: corre solo en un reset "duro" (botón RESET o al conectar la corriente).
#
# Modo normal: CircuitPython puede escribir en su propio disco, así el OTA
#              puede guardar archivos nuevos. La PC ve CIRCUITPY como solo lectura.
# Modo dev:    mantén presionado el botón UP mientras presionas RESET.
#              La PC puede escribir en CIRCUITPY como siempre y el OTA se desactiva.
import board
import digitalio
import storage

button = digitalio.DigitalInOut(board.BUTTON_UP)
button.switch_to_input(pull=digitalio.Pull.UP)
dev_mode = not button.value  # presionado = LOW
button.deinit()

if not dev_mode:
    storage.remount("/", readonly=False)
