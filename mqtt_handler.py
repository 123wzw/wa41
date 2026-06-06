import json
import logging
import threading
from datetime import datetime
from typing import Optional
import paho.mqtt.client as mqtt
from config import settings
from models import DeviceStatus, DeviceSnapshot, ConflictRecord
from storage import redis_client
from conflict_engine import conflict_detector, priority_resolver
from diagnosis import diagnosis_generator

logger = logging.getLogger(__name__)


class MQTTClient:
    STABILIZATION_WINDOW_SECONDS = 2

    def __init__(self):
        self.client = mqtt.Client(
            client_id=settings.mqtt_client_id,
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2
        )
        if settings.mqtt_username and settings.mqtt_password:
            self.client.username_pw_set(
                settings.mqtt_username,
                settings.mqtt_password
            )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect
        self._timers: dict[str, threading.Timer] = {}
        self._timer_lock = threading.Lock()

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            logger.info("Connected to MQTT broker")
            client.subscribe(settings.mqtt_topic, qos=1)
            logger.info(f"Subscribed to topic: {settings.mqtt_topic}")
        else:
            logger.error(f"Failed to connect to MQTT broker, code: {rc}")

    def _on_disconnect(self, client, userdata, disconnect_flags, rc, properties=None):
        if rc != 0:
            logger.warning(f"Unexpected disconnection from MQTT broker, code: {rc}")

    def _on_message(self, client, userdata, msg):
        try:
            self._process_incoming_message(msg)
        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)

    def _process_incoming_message(self, msg):
        payload = json.loads(msg.payload.decode("utf-8"))
        device_status = DeviceStatus(**payload)

        logger.info(
            f"Received status: device={device_status.device_id}, "
            f"state={device_status.state}, "
            f"controller={device_status.controller_id}"
        )

        device_id = device_status.device_id
        redis_client.add_pending_status(device_id, device_status)

        with self._timer_lock:
            if device_id in self._timers:
                self._timers[device_id].cancel()
            timer = threading.Timer(
                self.STABILIZATION_WINDOW_SECONDS,
                self._process_stable_status,
                args=[device_id]
            )
            self._timers[device_id] = timer
            timer.start()

        logger.info(
            f"Status queued for stabilization: device={device_id}, "
            f"window={self.STABILIZATION_WINDOW_SECONDS}s"
        )

    def _process_stable_status(self, device_id: str):
        try:
            pending_statuses = redis_client.get_pending_statuses(device_id)
            if not pending_statuses:
                return

            logger.info(
                f"Processing stable status for device {device_id}: "
                f"{len(pending_statuses)} pending messages"
            )

            controllers = set(s.controller_id for s in pending_statuses)
            has_multiple_controllers = len(controllers) > 1

            final_status = pending_statuses[-1]

            if has_multiple_controllers:
                logger.info(
                    f"Multiple controllers detected for device {device_id}: "
                    f"{controllers}, running conflict detection"
                )
                self._process_with_conflict_detection(final_status, pending_statuses)
            else:
                logger.info(
                    f"Single controller for device {device_id}: "
                    f"applying last state without conflict resolution"
                )
                self._apply_status_directly(final_status)

            redis_client.clear_pending_statuses(device_id)

            with self._timer_lock:
                self._timers.pop(device_id, None)

        except Exception as e:
            logger.error(
                f"Error processing stable status for device {device_id}: {e}",
                exc_info=True
            )

    def _process_with_conflict_detection(
        self,
        final_status: DeviceStatus,
        all_statuses: list[DeviceStatus]
    ):
        device_id = final_status.device_id
        snapshot = redis_client.get_device_snapshot(device_id)

        conflicting_states = self._collect_conflicting_states(all_statuses, snapshot)

        if conflicting_states:
            logger.warning(
                f"Conflict detected for device {device_id}: "
                f"{len(conflicting_states)} conflicting states"
            )
            resolved_state, strategy = priority_resolver.resolve(conflicting_states)

            diagnosis_text = diagnosis_generator.generate(
                device_id=device_id,
                device_type=final_status.device_type,
                conflicting_states=conflicting_states,
                resolved_state=resolved_state,
                resolution_strategy=strategy,
                timestamp=datetime.utcnow()
            )

            conflict_record = ConflictRecord(
                device_id=device_id,
                device_type=final_status.device_type,
                conflicting_states=conflicting_states,
                resolved_state=resolved_state,
                resolution_strategy=strategy,
                diagnosis=diagnosis_text
            )
            redis_client.add_conflict_record(conflict_record)

            if resolved_state != final_status.state:
                self._publish_resolution(device_id, resolved_state)

            if snapshot:
                for status in all_statuses[:-1]:
                    snapshot.previous_states.append({
                        "controller_id": status.controller_id,
                        "state": status.state,
                        "timestamp": status.timestamp.isoformat()
                    })
                if len(snapshot.previous_states) > 10:
                    snapshot.previous_states = snapshot.previous_states[-10:]
                snapshot.current_state = resolved_state
                snapshot.last_controller_id = final_status.controller_id
                snapshot.last_update = datetime.utcnow()
            else:
                snapshot = DeviceSnapshot(
                    device_id=device_id,
                    device_type=final_status.device_type,
                    current_state=resolved_state,
                    last_controller_id=final_status.controller_id,
                    last_update=datetime.utcnow(),
                    previous_states=[
                        {
                            "controller_id": s.controller_id,
                            "state": s.state,
                            "timestamp": s.timestamp.isoformat()
                        }
                        for s in all_statuses[:-1]
                    ]
                )
            redis_client.save_device_snapshot(snapshot)
        else:
            self._apply_status_directly(final_status, all_statuses[:-1])

    def _collect_conflicting_states(
        self,
        all_statuses: list[DeviceStatus],
        snapshot: Optional[DeviceSnapshot]
    ) -> list[dict]:
        states = []
        for status in all_statuses:
            states.append({
                "controller_id": status.controller_id,
                "state": status.state,
                "timestamp": status.timestamp.isoformat()
            })

        unique_states = set(s["state"] for s in states)
        if len(unique_states) <= 1:
            return []

        controllers = set(s["controller_id"] for s in states)
        if len(controllers) <= 1:
            return []

        return states

    def _apply_status_directly(
        self,
        status: DeviceStatus,
        history_statuses: Optional[list[DeviceStatus]] = None
    ):
        snapshot = redis_client.get_device_snapshot(status.device_id)

        if snapshot:
            if history_statuses:
                for hist in history_statuses:
                    snapshot.previous_states.append({
                        "controller_id": hist.controller_id,
                        "state": hist.state,
                        "timestamp": hist.timestamp.isoformat()
                    })
            snapshot.previous_states.append({
                "controller_id": snapshot.last_controller_id,
                "state": snapshot.current_state,
                "timestamp": snapshot.last_update.isoformat()
            })
            if len(snapshot.previous_states) > 10:
                snapshot.previous_states = snapshot.previous_states[-10:]
            snapshot.current_state = status.state
            snapshot.last_controller_id = status.controller_id
            snapshot.last_update = status.timestamp
        else:
            prev_states = []
            if history_statuses:
                prev_states = [
                    {
                        "controller_id": hist.controller_id,
                        "state": hist.state,
                        "timestamp": hist.timestamp.isoformat()
                    }
                    for hist in history_statuses
                ]
            snapshot = DeviceSnapshot(
                device_id=status.device_id,
                device_type=status.device_type,
                current_state=status.state,
                last_controller_id=status.controller_id,
                last_update=status.timestamp,
                previous_states=prev_states
            )
        redis_client.save_device_snapshot(snapshot)

    def _publish_resolution(self, device_id: str, resolved_state: str):
        topic = f"smart_home/{device_id}/command"
        payload = json.dumps({
            "device_id": device_id,
            "state": resolved_state,
            "source": "conflict_resolver",
            "timestamp": datetime.utcnow().isoformat()
        })
        self.client.publish(topic, payload, qos=1)
        logger.info(
            f"Published resolution: device={device_id}, "
            f"state={resolved_state}, topic={topic}"
        )

    def connect(self):
        try:
            self.client.connect(
                settings.mqtt_host,
                settings.mqtt_port,
                keepalive=60
            )
        except Exception as e:
            logger.error(f"Failed to connect to MQTT broker: {e}")
            raise

    def start(self):
        self.client.loop_start()

    def stop(self):
        with self._timer_lock:
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()
        self.client.loop_stop()
        self.client.disconnect()

    def publish_command(self, device_id: str, state: str, source: str = "api"):
        topic = f"smart_home/{device_id}/command"
        payload = json.dumps({
            "device_id": device_id,
            "state": state,
            "source": source,
            "timestamp": datetime.utcnow().isoformat()
        })
        self.client.publish(topic, payload, qos=1)
        logger.info(f"Published command: device={device_id}, state={state}")


mqtt_client = MQTTClient()
