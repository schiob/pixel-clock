import json
import time

import adafruit_minimqtt.adafruit_minimqtt as MQTT

RECONNECT_INTERVAL = 5  # segundos entre intentos de reconexión
# RuntimeError: lo lanzan esp32spi y el manejador de sockets cuando falla la red
NETWORK_ERRORS = (OSError, RuntimeError, MQTT.MMQTTException)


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
            keep_alive=self.keep_alive,
            connect_retries=1  # loop() ya reintenta; más intentos congelan la pantalla
        )
        self.mqtt_client.on_message = self._message_callback

        self.view_manager = None
        self._last_reconnect = 0

        # Lista propia de topics: MiniMQTT olvida los suyos si falla un intento
        # de reconexión, y la placa quedaría conectada pero sin recibir nada.
        self.topics = []
        self._needs_reconnect = False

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
        """Suscribe a un topic. Si no hay red, se suscribe al reconectar."""
        print("Suscribiendo a topic:", topic)
        if topic not in self.topics:
            self.topics.append(topic)
        try:
            self.mqtt_client.subscribe(topic)
        except NETWORK_ERRORS as e:
            print("No se pudo suscribir a", topic, e)
            self._needs_reconnect = True

    def add_handler(self, topic, handler):
        """Suscribe a `topic` y llama handler(topic, payload) con cada mensaje."""
        self.handlers[topic] = handler
        self.subscribe(topic)

    def publish(self, topic, message, retain=False):
        try:
            self.mqtt_client.publish(topic, message, retain=retain)
        except NETWORK_ERRORS as e:
            print("No se pudo publicar en", topic, e)

    def loop(self):
        """Se llama periódicamente en el bucle principal. Reconecta si se cayó."""
        if not self._needs_reconnect:
            try:
                self.mqtt_client.loop()
                return
            except NETWORK_ERRORS as e:
                print("MQTT desconectado:", e)
                self._needs_reconnect = True

        if time.monotonic() - self._last_reconnect < RECONNECT_INTERVAL:
            return
        print("Reconectando a MQTT...")
        try:
            self.mqtt_client.reconnect(resub_topics=False)
            for topic in self.topics:
                self.mqtt_client.subscribe(topic)
            self._needs_reconnect = False
        except NETWORK_ERRORS as e:
            print("Reconexión fallida:", e)
        self._last_reconnect = time.monotonic()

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
