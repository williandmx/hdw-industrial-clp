"""One serial stream of MQTT v5 QoS 1 publications with explicit broker outcomes."""

import os
from queue import Empty, Full, Queue
from threading import Event

from paho.mqtt.client import CallbackAPIVersion, Client, MQTTMessage, MQTTv5
from paho.mqtt.subscribeoptions import SubscribeOptions

from src.config.b1 import DEMO_APP


class Connection:
    """Use TLS off-host. The synthetic application is strictly loopback-only."""

    def __init__(self, app: str, *, simulator: bool = False):
        """Connect to the configured broker and wait for subscription acceptance."""
        host = os.environ["MQTT_HOST"]
        if (app == DEMO_APP and host != "127.0.0.1") or (simulator and app != DEMO_APP):
            raise ValueError("simulation requires the local synthetic application")
        ca = os.environ.get("MQTT_CA")
        if not ca and host != "127.0.0.1":
            raise ValueError("set MQTT_CA for TLS to an external broker")
        self.client = Client(
            CallbackAPIVersion.VERSION2, protocol=MQTTv5, manual_ack=True
        )
        if ca:
            self.client.tls_set(
                ca, os.environ.get("MQTT_CERT"), os.environ.get("MQTT_KEY")
            )
        prefix = "MQTT_SIM_" if simulator else "MQTT_"
        self.client.username_pw_set(
            os.environ[prefix + "USERNAME"], os.environ[prefix + "PASSWORD"]
        )
        role = "command/down" if simulator else "event/up"
        self.topic = f"application/{app}/device/+/{role}"
        self.inbox: Queue[MQTTMessage] = Queue(maxsize=256)
        self.pubacks: Queue[tuple[int, bool]] = Queue(maxsize=4)
        self.ready = Event()
        self.client.on_connect = self._connect
        self.client.on_subscribe = self._subscribed
        self.client.on_message = self._received
        self.client.on_publish = self._published
        self.client.connect(host, int(os.environ["MQTT_PORT"]))
        self.client.loop_start()
        if not self.ready.wait(10):
            self.close()
            raise TimeoutError("MQTT subscription failed")

    def _connect(self, client, userdata, flags, reason, properties) -> None:
        if not reason.is_failure:
            client.subscribe(
                self.topic, options=SubscribeOptions(qos=1, retainAsPublished=True)
            )

    def _subscribed(self, client, userdata, mid, reasons, properties) -> None:
        if reasons and not reasons[0].is_failure:
            self.ready.set()

    def _received(self, client, userdata, message) -> None:
        if message.retain or len(message.payload) > 65536:
            self.complete(message)
            return
        try:
            self.inbox.put_nowait(message)
        except Full:
            # The board retains unreceipted data. Force service supervision to notice.
            self.ready.clear()
            client.disconnect()

    def _published(self, client, userdata, mid, reason, properties) -> None:
        self.pubacks.put_nowait((mid, reason.value == 0))

    def receive(self, timeout: float = 5) -> MQTTMessage:
        """Take one unretained packet. Raise Empty on timeout."""
        if not self.ready.is_set():
            raise ConnectionError("MQTT queue overflow")
        return self.inbox.get(timeout=timeout)

    def complete(self, msg: MQTTMessage) -> None:
        """Confirm a broker delivery only after processing the envelope."""
        if msg.qos:
            self.client.ack(msg.mid, msg.qos)

    def send(self, topic: str, body: bytes) -> None:
        """Reject denied, unobserved and timed-out publishing attempts."""
        info = self.client.publish(topic, body, qos=1, retain=False)
        if info.rc:
            raise ConnectionError("MQTT publish failed")
        try:
            mid, success = self.pubacks.get(timeout=8)
        except Empty as exc:
            raise TimeoutError("MQTT publish timeout") from exc
        if not success or mid != info.mid:
            raise ConnectionError("MQTT publish rejected or no subscriber")

    def close(self) -> None:
        """Stop the broker network loop."""
        self.client.disconnect()
        self.client.loop_stop()
