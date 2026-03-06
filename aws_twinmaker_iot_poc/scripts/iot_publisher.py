"""AWS IoT Core MQTT publisher for sensor data."""
import time
import logging
import json
from typing import Optional
import boto3
import paho.mqtt.client as mqtt
from pathlib import Path
from dotenv import load_dotenv
import os

from mock_data_generator import MockSensorDataGenerator


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class IoTCorePublisher:
    """Publish sensor data to AWS IoT Core."""
    
    def __init__(
        self,
        endpoint: str,
        cert_path: str,
        key_path: str,
        ca_cert_path: str,
        topic_prefix: str = "twinmaker/sensors",
        client_id: str = "iot-sensor-publisher"
    ):
        """
        Initialize the IoT Core publisher.
        
        Args:
            endpoint: AWS IoT endpoint
            cert_path: Path to device certificate
            key_path: Path to private key
            ca_cert_path: Path to CA certificate
            topic_prefix: MQTT topic prefix
            client_id: MQTT client ID
        """
        self.endpoint = endpoint
        self.cert_path = cert_path
        self.key_path = key_path
        self.ca_cert_path = ca_cert_path
        self.topic_prefix = topic_prefix
        self.client_id = client_id
        self.client: Optional[mqtt.Client] = None
        self.connected = False
    
    def _on_connect(self, client, userdata, flags, rc):
        """Handle MQTT connection."""
        if rc == 0:
            logger.info("Connected to AWS IoT Core")
            self.connected = True
        else:
            logger.error(f"Failed to connect to AWS IoT Core. Return code: {rc}")
            self.connected = False
    
    def _on_disconnect(self, client, userdata, rc):
        """Handle MQTT disconnection."""
        if rc != 0:
            logger.warning(f"Unexpected disconnection. Return code: {rc}")
        self.connected = False
    
    def _on_publish(self, client, userdata, mid):
        """Handle MQTT publish."""
        logger.debug(f"Message {mid} published successfully")
    
    def _on_message(self, client, userdata, msg):
        """Handle MQTT messages."""
        logger.info(f"Received message from {msg.topic}: {msg.payload.decode()}")
    
    def connect(self) -> bool:
        """
        Connect to AWS IoT Core.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            # Create MQTT client
            self.client = mqtt.Client(client_id=self.client_id, protocol=mqtt.MQTTv311)
            
            # Set callbacks
            self.client.on_connect = self._on_connect
            self.client.on_disconnect = self._on_disconnect
            self.client.on_publish = self._on_publish
            self.client.on_message = self._on_message
            
            # Set TLS certificates
            self.client.tls_set(
                ca_certs=self.ca_cert_path,
                certfile=self.cert_path,
                keyfile=self.key_path,
                cert_reqs=mqtt.ssl.CERT_REQUIRED,
                tls_version=mqtt.ssl.PROTOCOL_TLSv1_2,
                ciphers=None
            )
            
            # Disable insecure TLS
            self.client.tls_insecure = False
            
            # Connect to IoT Core
            logger.info(f"Connecting to AWS IoT Core at {self.endpoint}")
            self.client.connect(self.endpoint, 8883, keepalive=60)
            
            # Start network loop
            self.client.loop_start()
            
            # Wait for connection
            for _ in range(10):
                if self.connected:
                    return True
                time.sleep(0.5)
            
            logger.error("Connection timeout")
            return False
            
        except Exception as e:
            logger.error(f"Error connecting to AWS IoT Core: {e}")
            return False
    
    def publish_message(self, topic: str, payload: str, qos: int = 1) -> bool:
        """
        Publish a message to AWS IoT Core.
        
        Args:
            topic: MQTT topic
            payload: Message payload
            qos: Quality of Service (0, 1, or 2)
            
        Returns:
            True if publish successful, False otherwise
        """
        if not self.client or not self.connected:
            logger.error("Not connected to AWS IoT Core")
            return False
        
        try:
            info = self.client.publish(topic, payload, qos=qos)
            if info.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(f"Published to {topic}")
                return True
            else:
                logger.error(f"Failed to publish to {topic}: {info.rc}")
                return False
        except Exception as e:
            logger.error(f"Error publishing message: {e}")
            return False
    
    def disconnect(self):
        """Disconnect from AWS IoT Core."""
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            logger.info("Disconnected from AWS IoT Core")


def main():
    """Main function to start publishing sensor data."""
    # Load environment variables from config/.env
    project_root = Path(__file__).resolve().parent.parent
    load_dotenv(project_root / "config" / ".env")
    
    # Get configuration from environment
    endpoint = os.getenv("IOT_ENDPOINT")
    cert_path = str(project_root / os.getenv("IOT_CERT_PATH", "config/certs/certificate.pem"))
    key_path = str(project_root / os.getenv("IOT_KEY_PATH", "config/certs/private.key"))
    ca_cert_path = str(project_root / os.getenv("IOT_CA_CERT_PATH", "config/certs/AmazonRootCA1.pem"))
    publish_interval = int(os.getenv("PUBLISH_INTERVAL_SECONDS", "60"))
    num_sensors = int(os.getenv("NUM_SENSORS", "5"))
    
    # Validate configuration
    if not endpoint:
        logger.error("IOT_ENDPOINT not set in environment")
        return
    
    if not all([
        Path(cert_path).exists(),
        Path(key_path).exists(),
        Path(ca_cert_path).exists()
    ]):
        logger.error("Certificate files not found. Please configure IoT credentials.")
        return
    
    # Initialize publisher and generator
    publisher = IoTCorePublisher(
        endpoint=endpoint,
        cert_path=cert_path,
        key_path=key_path,
        ca_cert_path=ca_cert_path
    )
    
    generator = MockSensorDataGenerator(
        num_sensors=num_sensors,
        publish_interval=publish_interval
    )
    
    # Connect to AWS IoT Core
    if not publisher.connect():
        logger.error("Failed to connect to AWS IoT Core")
        return
    
    try:
        logger.info(f"Starting sensor data publication (interval: {publish_interval}s)")
        
        while True:
            # Generate sensor data
            data = generator.generate_sensor_data()
            
            # Publish data for each sensor
            for sensor_id in data:
                topic = f"twinmaker/sensors/{sensor_id}"
                payload = generator.format_payload(sensor_id)
                publisher.publish_message(topic, payload)
            
            # Wait for next cycle
            time.sleep(publish_interval)
            
    except KeyboardInterrupt:
        logger.info("Stopping sensor data publication")
    finally:
        publisher.disconnect()


if __name__ == "__main__":
    main()
