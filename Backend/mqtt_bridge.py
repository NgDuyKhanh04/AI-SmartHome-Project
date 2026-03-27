"""
mqtt_bridge.py
FINAL VERSION - Non-blocking, UI-safe
- All MQTT operations run in background thread
- No UI freezing
- Proper throttling
"""

import json
import threading
import time
import re
from typing import Callable, Optional
from queue import Queue

import paho.mqtt.client as mqtt

from Backend.config import (
    BROKER_HOST,
    BROKER_PORT,
    TOPIC_ENV,
    TOPIC_LIGHT_CONTROL,
    TOPIC_FAN_CONTROL,
    DEVICE_ID,
    NUM_FANS,
    NUM_LIGHTS,
)
from Backend.device_protocol import build_led_cmd, build_fan_cmd


class MqttBridge:
    """
    MQTT Bridge with non-blocking operations.
    All commands are queued and processed in background thread.
    """

    def __init__(self):
        # MQTT Client
        client_id = f"SmartHome_App_{int(time.time())}"
        self.client = mqtt.Client(client_id=client_id, clean_session=True)
        
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_publish = self._on_publish
        self.client.on_disconnect = self._on_disconnect

        # State
        self.latest_env: Optional[dict] = None
        self.on_env_updated: Optional[Callable[[dict], None]] = None
        self.is_connected = False
        
        #  Command queue for non-blocking operations
        self.command_queue = Queue()
        self.command_worker_running = False
        
        # Throttling
        self.last_command_time = {}
        self.command_delay = 0.2  # 200ms between commands per device

    # ---------- MQTT Core ----------

    def connect(self):
        """Connect to MQTT broker."""
        try:
            self.client.connect(BROKER_HOST, BROKER_PORT, 60)
            
            # Start MQTT loop in background thread
            mqtt_thread = threading.Thread(target=self.client.loop_forever, daemon=True)
            mqtt_thread.start()
            
            # Start command worker thread
            self._start_command_worker()
            
            print(f"[MQTT]  Connecting to {BROKER_HOST}:{BROKER_PORT}...")
        except Exception as e:
            print(f"[MQTT]  Connection error: {e}")

    def _start_command_worker(self):
        """Start background thread to process command queue."""
        if self.command_worker_running:
            return
        
        self.command_worker_running = True
        worker = threading.Thread(target=self._process_command_queue, daemon=True)
        worker.start()
        print("[MQTT]  Command worker started")

    def _process_command_queue(self):
        """Process commands from queue (runs in background thread)."""
        from queue import Empty
        
        while self.command_worker_running:
            try:
                # Get command from queue (blocks until available)
                cmd_data = self.command_queue.get(timeout=1)
                
                if cmd_data is None:  # Shutdown signal
                    break
                
                device_type, index, value, topic, build_func = cmd_data
                key = (device_type, index)
                
                # Check throttling
                last_time = self.last_command_time.get(key, 0)
                time_since_last = time.time() - last_time
                
                if time_since_last < self.command_delay:
                    # Wait before sending
                    time.sleep(self.command_delay - time_since_last)
                
                # Build and send command
                if device_type == "light":
                    cmd = build_func(index, value)
                else:  # fan
                    cmd = build_func(index, on=(value > 0), power=value)
                
                self._publish_immediate(topic, cmd)
                self.last_command_time[key] = time.time()
                
                self.command_queue.task_done()
                
            except Empty:
                # Timeout waiting for command - this is normal, continue loop
                continue
            except Exception as e:
                print(f"[MQTT]  Command worker error: {e}")
                import traceback
                traceback.print_exc()

    def _on_connect(self, client, userdata, flags, rc):
        """Connected to broker."""
        if rc == 0:
            self.is_connected = True
            print(f"[MQTT]  Connected (rc={rc})")
            
            client.subscribe(TOPIC_ENV, qos=1)
            print(f"[MQTT] 📡 Subscribed to: {TOPIC_ENV}")
            
        else:
            self.is_connected = False
            print(f"[MQTT]  Connection failed (rc={rc})")

    def _on_disconnect(self, client, userdata, rc):
        """Disconnected from broker."""
        self.is_connected = False
        if rc != 0:
            print(f"[MQTT]   Disconnected (rc={rc})")

    def _on_publish(self, client, userdata, mid):
        """Message published."""
        # Silent - too verbose
        pass

    def _on_message(self, client, userdata, msg):
        """Process incoming messages."""
        try:
            topic = msg.topic
            payload = msg.payload.decode("utf-8")
            
            if topic == TOPIC_ENV:
                self._process_env_data(payload)
                
        except Exception as e:
            print(f"[MQTT]  Error: {e}")

    def _process_env_data(self, payload: str):
        """Process sensor data with duplicate key handling."""
        try:
            # ✅ Extract FIRST "temp" value
            temp_match = re.search(r'"temp"\s*:\s*([0-9.]+)', payload)
            first_temp = float(temp_match.group(1)) if temp_match else None
            
            # Parse JSON
            data = json.loads(payload)
            
            # Validate device MAC
            if data.get("mac") != DEVICE_ID:
                return
            
            # ✅ Override with FIRST temp value
            if first_temp is not None:
                data["temp"] = first_temp
            
            # Validate other values
            try:
                for key in ["humd", "lux"]:
                    if key in data:
                        data[key] = float(data[key])
            except (ValueError, TypeError):
                pass
            
            # Validate device states
            for i in range(1, 5):
                for key in [f"light_{i}", f"fan_{i}"]:
                    if key in data:
                        try:
                            data[key] = int(data[key])
                        except (ValueError, TypeError):
                            pass
            
            # Store and notify
            self.latest_env = data
            
            if self.on_env_updated:
                self.on_env_updated(data)
            
        except json.JSONDecodeError as e:
            print(f"[MQTT]  JSON error: {e}")
        except Exception as e:
            print(f"[MQTT]  Parse error: {e}")

    def _publish_immediate(self, topic: str, payload: dict) -> bool:
        """Publish immediately (called from worker thread)."""
        if not self.is_connected:
            print(f"[MQTT]   Not connected")
            return False
        
        try:
            json_str = json.dumps(payload)
            result = self.client.publish(topic, json_str, qos=1)
            
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                print(f"[MQTT] ✓ Sent: {json_str[:50]}...")
                return True
            else:
                print(f"[MQTT]  Failed (rc={result.rc})")
                return False
                
        except Exception as e:
            print(f"[MQTT]  Error: {e}")
            return False

    def _queue_command(self, device_type: str, index: int, value: any, 
                      topic: str, build_func):
        """
         Queue command for background processing (NON-BLOCKING).
        This ensures UI never freezes.
        """
        cmd_data = (device_type, index, value, topic, build_func)
        self.command_queue.put(cmd_data)
        print(f"[MQTT] 📥 Queued {device_type} {index}={value}")

    # ---------- Public API ----------

    def set_light(self, index: int, on: bool):
        """Control light (non-blocking)."""
        if index < 1 or index > NUM_LIGHTS:
            return False
        
        print(f"[MQTT] 💡 Light {index} -> {'ON' if on else 'OFF'}")
        self._queue_command("light", index, on, TOPIC_LIGHT_CONTROL, build_led_cmd)
        return True

    def set_all_lights(self, on: bool):
        """Turn all lights ON/OFF."""
        for i in range(1, NUM_LIGHTS + 1):
            self.set_light(i, on)
        return True

    def set_fan_percent(self, index: int, percent: int):
        """Control fan (non-blocking)."""
        if index < 1 or index > NUM_FANS:
            return False
        
        percent = max(0, min(100, int(percent)))
        
        print(f"[MQTT] 🌀 Fan {index} -> {percent}%")
        self._queue_command("fan", index, percent, TOPIC_FAN_CONTROL, build_fan_cmd)
        return True

    def set_all_fans_percent(self, percent: int):
        """Set all fans to same speed."""
        for i in range(1, NUM_FANS + 1):
            self.set_fan_percent(i, percent)
        return True

    def turn_all_fans_on(self, percent: int = 60):
        """Turn all fans ON."""
        return self.set_all_fans_percent(percent)

    def turn_all_fans_off(self):
        """Turn all fans OFF."""
        return self.set_all_fans_percent(0)

    def get_latest_sensor_data(self) -> Optional[dict]:
        """Get latest sensor data."""
        return self.latest_env

    def disconnect(self):
        """Disconnect cleanly."""
        self.command_worker_running = False
        self.command_queue.put(None)  # Signal worker to stop
        
        if self.is_connected:
            self.client.disconnect()
            print("[MQTT] 🔌 Disconnected")


# Test
if __name__ == "__main__":
    print("="*60)
    print("MQTT Bridge Test - Non-Blocking Version")
    print("="*60)
    
    bridge = MqttBridge()
    bridge.connect()

    print("\n⏳ Waiting for connection...")
    time.sleep(3)
    
    if not bridge.is_connected:
        print("❌ Failed to connect!")
        exit(1)

    print("\n🧪 Testing rapid commands (should not block)...")
    for i in range(5):
        bridge.set_fan_percent(1, i * 20)
        print(f"  Command {i+1} sent (non-blocking)")
    
    print("\n💡 Testing lights...")
    bridge.set_light(1, True)
    time.sleep(1)
    bridge.set_light(1, False)

    print("\n📡 Listening for sensor data...")
    print("Press Ctrl+C to stop")
    
    try:
        while True:
            time.sleep(5)
            if bridge.latest_env:
                print(f"📊 T={bridge.latest_env.get('temp')}°C "
                      f"H={bridge.latest_env.get('humd')}% "
                      f"L={bridge.latest_env.get('lux')}lx")
    except KeyboardInterrupt:
        print("\n👋 Stopped")
        bridge.disconnect()