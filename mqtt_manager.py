import json
import time

import adafruit_minimqtt.adafruit_minimqtt as MQTT

RECONNECT_INTERVAL = 5  # segundos entre intentos de reconexión


class MqttManager:
    """
    Maneja la conexión MQTT y el almacenamiento de datos para múltiples topics.
    """

    def __init__(self, broker, port, pool, keep_alive=60):
        self.broker = broker
        self.port = port
        self.keep_alive = keep_alive

        # Último payload de cada topic. clave: topic, valor: dict (JSON) o str
        self.topic_data = {}

        # Funciones a llamar cuando llega un mensaje: topic -> fn(topic, payload)
        self.handlers = {}

        self.mqtt_client = MQTT.MQTT(
            broker=self.broker,
            port=self.port,
            socket_pool=pool,
            keep_alive=self.keep_alive
        )
        self.mqtt_client.on_message = self._message_callback

        self.view_manager = None
        self._last_reconnect = 0

    def set_view_manager(self, view_manager):
        """
        Para que el MqttManager pueda cambiar la vista activa si
        recibe un mensaje en "matrix/view".
        """
        self.view_manager = view_manager

    def connect(self):
        print("Conectando a MQTT...")
        self.mqtt_client.connect()
        print("Conectado a MQTT broker:", self.broker)

    def subscribe(self, topic):
        """Suscribe a un topic dado."""
        print("Suscribiendo a topic:", topic)
        self.mqtt_client.subscribe(topic)

    def add_handler(self, topic, handler):
        """Suscribe a `topic` y llama handler(topic, payload) con cada mensaje."""
        self.handlers[topic] = handler
        self.subscribe(topic)

    def publish(self, topic, message, retain=False):
        try:
            self.mqtt_client.publish(topic, message, retain=retain)
        except (OSError, MQTT.MMQTTException) as e:
            print("No se pudo publicar en", topic, e)

    def loop(self):
        """Se llama periódicamente en el bucle principal. Reconecta si se cayó."""
        try:
            self.mqtt_client.loop()
        except (OSError, MQTT.MMQTTException) as e:
            now = time.monotonic()
            if now - self._last_reconnect < RECONNECT_INTERVAL:
                return
            self._last_reconnect = now
            print("MQTT desconectado, reconectando:", e)
            try:
                self.mqtt_client.reconnect()  # vuelve a suscribir los topics
            except (OSError, MQTT.MMQTTException) as e2:
                print("Reconexión fallida:", e2)

    def _message_callback(self, client, topic, payload):
        print("Mensaje MQTT recibido ->", topic, payload)

        try:
            data_json = json.loads(payload)
        except ValueError:
            data_json = None
        self.topic_data[topic] = data_json if data_json else payload

        handler = self.handlers.get(topic)
        if handler:
            handler(topic, payload)

        if topic == "matrix/view" and self.view_manager:
            try:
                self.view_manager.set_view(int(payload))
            except (ValueError, IndexError):
                print("Vista inválida:", payload)

    def get_data(self, topic):
        """Devuelve el último payload almacenado para 'topic'."""
        return self.topic_data.get(topic, None)
