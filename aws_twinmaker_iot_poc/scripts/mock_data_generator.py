"""Mock IoT sensor data generator."""
import random
import time
from datetime import datetime
from typing import Dict, List, Any
import json


class MockSensorDataGenerator:
    """Generate realistic mock sensor data."""
    
    def __init__(self, num_sensors: int = 5, publish_interval: int = 60):
        """
        Initialize the mock data generator.
        
        Args:
            num_sensors: Number of sensors to generate data for
            publish_interval: Interval between publishes in seconds
        """
        self.num_sensors = num_sensors
        self.publish_interval = publish_interval
        self.sensor_states = self._initialize_sensor_states()
    
    def _initialize_sensor_states(self) -> Dict[str, Dict[str, float]]:
        """Initialize sensor states with starting values."""
        states = {}
        for i in range(1, self.num_sensors + 1):
            sensor_id = f"sensor_{i}"
            states[sensor_id] = {
                "temperature": random.uniform(18.0, 28.0),
                "pressure": random.uniform(990.0, 1010.0),
                "water_leak": random.choice([False, True]),
                "location_x": float(10 + (i - 1) * 5),
                "location_y": 20.0,
                "location_z": 5.0,
                "timestamp": datetime.utcnow().isoformat(),
            }
        return states
    
    def generate_sensor_data(self) -> Dict[str, Dict[str, Any]]:
        """
        Generate updated mock sensor data with realistic variations.
        
        Returns:
            Dictionary with sensor data
        """
        for sensor_id in self.sensor_states:
            state = self.sensor_states[sensor_id]
            
            # Temperature: small random walk
            state["temperature"] += random.uniform(-0.5, 0.5)
            state["temperature"] = max(15.0, min(35.0, state["temperature"]))
            
            # Pressure: small random walk
            state["pressure"] += random.uniform(-0.2, 0.2)
            state["pressure"] = max(980.0, min(1020.0, state["pressure"]))
            
            # Water leak: occasional toggle (10% chance per cycle)
            if random.random() < 0.1:
                state["water_leak"] = not state["water_leak"]
            
            # Update timestamp
            state["timestamp"] = datetime.utcnow().isoformat()
        
        return self.sensor_states
    
    def get_sensor_topics(self) -> Dict[str, str]:
        """
        Get MQTT topic mapping for each sensor.
        
        Returns:
            Dictionary mapping sensor_id to MQTT topic
        """
        topics = {}
        for i in range(1, self.num_sensors + 1):
            sensor_id = f"sensor_{i}"
            topics[sensor_id] = f"twinmaker/sensors/{sensor_id}"
        return topics
    
    def format_payload(self, sensor_id: str) -> str:
        """
        Format sensor data as JSON payload for MQTT.
        
        Args:
            sensor_id: Sensor identifier
            
        Returns:
            JSON string payload
        """
        if sensor_id not in self.sensor_states:
            raise ValueError(f"Unknown sensor: {sensor_id}")
        
        data = {
            "sensor_id": sensor_id,
            "timestamp": self.sensor_states[sensor_id]["timestamp"],
            "readings": {
                "temperature": round(self.sensor_states[sensor_id]["temperature"], 2),
                "pressure": round(self.sensor_states[sensor_id]["pressure"], 2),
                "water_leak": self.sensor_states[sensor_id]["water_leak"],
            },
            "location": {
                "x": self.sensor_states[sensor_id]["location_x"],
                "y": self.sensor_states[sensor_id]["location_y"],
                "z": self.sensor_states[sensor_id]["location_z"],
            }
        }
        return json.dumps(data)


if __name__ == "__main__":
    # Example usage
    generator = MockSensorDataGenerator(num_sensors=5, publish_interval=60)
    
    # Generate and print sample data
    for i in range(3):
        data = generator.generate_sensor_data()
        print(f"\n--- Generation {i + 1} ---")
        for sensor_id in data:
            payload = generator.format_payload(sensor_id)
            print(f"{sensor_id}: {payload}")
        time.sleep(1)
