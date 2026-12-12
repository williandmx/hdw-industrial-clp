"""Loopback-only transport for the isolated synthetic MQTT fixture."""

import os
from queue import Queue
from threading import Event
from types import TracebackType
from typing import Self

from paho.mqtt.client import CallbackAPIVersion, Client


class Broker:
    """Wrap one lab MQTT role with a bounded receive queue and delivery timeouts."""

    def __init__(self, app: str, *, simulator: bool):
        self.inbox: Queue[tuple[str, bytes]] = Queue(maxsize=512)
        self.ready = Event()
        suffix = "command/down" if simulator else "event/up"
        self.topic = f"application/{app}/device/+/{suffix}"
        key = "MQTT_SIM_" if simulator else "MQTT_"
        self.client = Client(CallbackAPIVersion.VERSION2)
        self.client.username_pw_set(
            os.environ[key + "USERNAME"], os.environ[key + "PASSWORD"]
        )
        self.client.on_connect = self._connect
        self.client.on_subscribe = self._subscribed
        self.client.on_message = self._receive

    def _connect(self, client, userdata, flags, reason, properties) -> None:
        if not reason.is_failure:
            client.subscribe(self.topic, qos=1)

    def _subscribed(self, client, userdata, mid, reasons, properties) -> None:
        if reasons and not reasons[0].is_failure:
            self.ready.set()

    def _receive(self, client, userdata, message) -> None:
        if not message.retain:
            self.inbox.put_nowait((message.topic, bytes(message.payload)))

    def __enter__(self) -> Self:
        host = os.environ["MQTT_HOST"]
        if host != "127.0.0.1":
            raise ValueError("the lab broker must be on loopback")
        self.client.connect(host, int(os.environ["MQTT_PORT"]))
        self.client.loop_start()
        if not self.ready.wait(5):
            self.client.disconnect()
            self.client.loop_stop()
            raise TimeoutError("MQTT role did not subscribe")
        return self

    def __exit__(
        self,
        typ: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.client.disconnect()
        self.client.loop_stop()

    def send(self, topic: str, payload: bytes) -> None:
        """Require broker acknowledgment for transport only."""
        info = self.client.publish(topic, payload, qos=1, retain=False)
        info.wait_for_publish(timeout=5)
        if not info.is_published():
            raise TimeoutError("MQTT publish timeout")

    def receive(self) -> tuple[str, bytes]:
        """Read a non-retained packet with a bounded wait."""
        return self.inbox.get(timeout=5)
