import json
import time
import random
import paho.mqtt.client as mqtt
from datetime import datetime

MQTT_HOST = "localhost"
MQTT_PORT = 1883


def publish_status(client, device_id, device_type, state, controller_id):
    topic = f"smart_home/{device_id}/status"
    payload = json.dumps({
        "device_id": device_id,
        "device_type": device_type,
        "state": state,
        "controller_id": controller_id,
        "timestamp": datetime.utcnow().isoformat()
    })
    client.publish(topic, payload, qos=1)
    print(f"Published: {topic} -> {payload}")


def test_basic_status_updates():
    print("\n=== Test 1: Basic status updates ===")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    devices = [
        ("light_001", "light"),
        ("socket_001", "socket"),
        ("curtain_001", "curtain"),
    ]
    controllers = ["wall_switch_01", "mobile_app_01", "voice_assistant_01"]

    for device_id, device_type in devices:
        state = random.choice(["ON", "OFF"])
        controller = random.choice(controllers)
        publish_status(client, device_id, device_type, state, controller)
        time.sleep(0.5)

    client.loop_stop()
    client.disconnect()


def test_conflict_detection():
    print("\n=== Test 2: Conflict detection (rapid conflicting commands) ===")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    device_id = "light_001"
    device_type = "light"

    publish_status(client, device_id, device_type, "ON", "wall_switch_01")
    time.sleep(0.3)
    publish_status(client, device_id, device_type, "OFF", "mobile_app_01")
    time.sleep(0.3)
    publish_status(client, device_id, device_type, "ON", "voice_assistant_01")

    time.sleep(1)
    client.loop_stop()
    client.disconnect()


def test_priority_strategy():
    print("\n=== Test 3: Priority strategy (wall_switch vs mobile_app) ===")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    device_id = "light_002"
    device_type = "light"

    publish_status(client, device_id, device_type, "OFF", "mobile_app_01")
    time.sleep(0.2)
    publish_status(client, device_id, device_type, "ON", "wall_switch_01")

    time.sleep(1)
    client.loop_stop()
    client.disconnect()


def test_multiple_devices_conflicts():
    print("\n=== Test 4: Multiple devices with conflicts ===")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    devices = [
        ("light_003", "light", ["ON", "OFF"]),
        ("curtain_002", "curtain", ["OPEN", "CLOSE"]),
        ("socket_002", "socket", ["ON", "OFF"]),
    ]

    for device_id, device_type, states in devices:
        publish_status(client, device_id, device_type, states[0], "timer_01")
        time.sleep(0.2)
        publish_status(client, device_id, device_type, states[1], "sensor_01")

    time.sleep(1)
    client.loop_stop()
    client.disconnect()


def test_network_fluctuation_same_controller():
    print("\n=== Test 5: Network fluctuation - same controller (NO conflict expected) ===")
    print("Simulating ON -> OFF -> ON from same controller within 2 seconds")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    device_id = "light_004"
    device_type = "light"
    controller_id = "wall_switch_01"

    publish_status(client, device_id, device_type, "ON", controller_id)
    time.sleep(0.1)
    publish_status(client, device_id, device_type, "OFF", controller_id)
    time.sleep(0.1)
    publish_status(client, device_id, device_type, "ON", controller_id)

    print("\nWaiting 3 seconds for stabilization window to complete...")
    time.sleep(3)
    print("Final state should be ON, no conflict record should be created")

    client.loop_stop()
    client.disconnect()


def test_network_fluctuation_different_controllers():
    print("\n=== Test 6: Network fluctuation - different controllers (CONFLICT expected) ===")
    print("Simulating ON -> OFF -> ON from different controllers within 2 seconds")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    device_id = "light_005"
    device_type = "light"

    publish_status(client, device_id, device_type, "ON", "wall_switch_01")
    time.sleep(0.1)
    publish_status(client, device_id, device_type, "OFF", "mobile_app_01")
    time.sleep(0.1)
    publish_status(client, device_id, device_type, "ON", "voice_assistant_01")

    print("\nWaiting 3 seconds for stabilization window to complete...")
    time.sleep(3)
    print("Conflict record should be created with 3 conflicting states")

    client.loop_stop()
    client.disconnect()


def test_mixed_same_and_different_controllers():
    print("\n=== Test 7: Mixed same and different controllers ===")
    print("First 2 from same controller (no conflict), then 3rd from different (conflict)")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    device_id = "curtain_003"
    device_type = "curtain"

    publish_status(client, device_id, device_type, "OPEN", "wall_switch_01")
    time.sleep(0.1)
    publish_status(client, device_id, device_type, "CLOSE", "wall_switch_01")
    time.sleep(0.1)
    publish_status(client, device_id, device_type, "OPEN", "mobile_app_01")

    print("\nWaiting 3 seconds for stabilization window to complete...")
    time.sleep(3)
    print("Conflict should be detected due to different controllers")

    client.loop_stop()
    client.disconnect()


def test_top_conflict_devices():
    print("\n=== Test 8: Generate multiple conflicts for Top 3 statistics ===")
    print("Generating 3 conflicts for light_001, 2 for light_005, 1 for curtain_003")
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_HOST, MQTT_PORT)
    client.loop_start()

    for i in range(3):
        publish_status(client, "light_001", "light", "ON", "wall_switch_01")
        time.sleep(0.1)
        publish_status(client, "light_001", "light", "OFF", "mobile_app_01")
        time.sleep(3)

    for i in range(2):
        publish_status(client, "light_005", "light", "ON", "wall_switch_01")
        time.sleep(0.1)
        publish_status(client, "light_005", "light", "OFF", "voice_assistant_01")
        time.sleep(3)

    publish_status(client, "curtain_003", "curtain", "OPEN", "wall_switch_01")
    time.sleep(0.1)
    publish_status(client, "curtain_003", "curtain", "CLOSE", "mobile_app_01")
    time.sleep(3)

    print("Done! Check /api/v1/stats/conflict-devices for Top 3 ranking")
    client.loop_stop()
    client.disconnect()


def main():
    print("Smart Home MQTT Test Simulator")
    print("=" * 50)

    try:
        test_basic_status_updates()
        time.sleep(3)

        test_conflict_detection()
        time.sleep(3)

        test_priority_strategy()
        time.sleep(3)

        test_multiple_devices_conflicts()
        time.sleep(3)

        test_network_fluctuation_same_controller()
        time.sleep(1)

        test_network_fluctuation_different_controllers()
        time.sleep(1)

        test_mixed_same_and_different_controllers()
        time.sleep(1)

        test_top_conflict_devices()

        print("\n" + "=" * 50)
        print("All tests completed!")
        print("\nCheck the API endpoints:")
        print("  - GET http://localhost:8000/api/v1/devices")
        print("  - GET http://localhost:8000/api/v1/conflicts")
        print("  - GET http://localhost:8000/api/v1/stats/conflict-devices")
        print("  - GET http://localhost:8000/docs")
        print("\nExpected results:")
        print("  - light_004: Final state=ON, NO conflict record (same controller)")
        print("  - light_005: Conflict record SHOULD exist (different controllers)")
        print("  - curtain_003: Conflict record SHOULD exist (mixed controllers)")
        print("  - Conflict records now include 'diagnosis' field with AI-generated text")
        print("  - /stats/conflict-devices returns Top 3: light_001(3), light_005(2+), curtain_003(1+)")
    except Exception as e:
        print(f"Error: {e}")
        print("Make sure MQTT broker and Redis are running!")


if __name__ == "__main__":
    main()
