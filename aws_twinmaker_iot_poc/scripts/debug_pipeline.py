"""Debug script to verify the complete data pipeline."""
import json
import os
import time
from pathlib import Path
from datetime import datetime, timedelta
from dotenv import load_dotenv
import boto3

# Load config
project_root = Path(__file__).resolve().parent.parent
load_dotenv(project_root / "config" / ".env")

region = os.getenv("AWS_REGION", "us-east-1")
workspace_id = "iot-sensors-workspace"

iot_client = boto3.client("iot-data", region_name=region)
logs_client = boto3.client("logs", region_name=region)
twinmaker_client = boto3.client("iottwinmaker", region_name=region)
iot_core_client = boto3.client("iot", region_name=region)


def check_iot_rule():
    """Check if IoT Rule is enabled."""
    print("\n=== 1/5 Checking IoT Rule ===")
    try:
        rule = iot_core_client.get_topic_rule(ruleName="TwinMakerSensorDataRule")
        sql = rule["rule"]["sql"]
        disabled = rule["rule"].get("ruleDisabled", False)
        
        print(f"✓ Rule exists: TwinMakerSensorDataRule")
        print(f"  SQL: {sql}")
        print(f"  Status: {'DISABLED ❌' if disabled else 'ENABLED ✓'}")
        
        if disabled:
            print("\n⚠️  ISSUE: Rule is disabled. Enable it in IoT Core console.")
            return False
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def check_lambda_logs():
    """Check recent Lambda invocations."""
    print("\n=== 2/5 Checking Lambda Logs ===")
    try:
        log_group = "/aws/lambda/TwinMakerPropertyUpdater"
        
        # Get recent log streams
        response = logs_client.describe_log_streams(
            logGroupName=log_group,
            orderBy="LastEventTime",
            descending=True,
            limit=3
        )
        
        if not response.get("logStreams"):
            print("❌ No log streams found. Lambda may not have been invoked yet.")
            return False
        
        print(f"✓ Found {len(response['logStreams'])} recent log stream(s)")
        
        # Get recent events from the latest stream
        latest_stream = response["logStreams"][0]["logStreamName"]
        start_time = int((datetime.utcnow() - timedelta(minutes=5)).timestamp() * 1000)
        
        events = logs_client.get_log_events(
            logGroupName=log_group,
            logStreamName=latest_stream,
            startTime=start_time,
            limit=20
        )
        
        if events.get("events"):
            print(f"\n  Recent log entries (last {len(events['events'])}):")
            for event in events["events"][-5:]:
                msg = event["message"].strip()
                print(f"    {msg}")
            return True
        else:
            print("⚠️  No recent events in last 5 minutes")
            return False
            
    except logs_client.exceptions.ResourceNotFoundException:
        print(f"❌ Log group not found: {log_group}")
        print("   Lambda may never have been invoked.")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def check_entity_properties():
    """Check if entity properties have recent values."""
    print("\n=== 3/5 Checking TwinMaker Entity Properties ===")
    
    sensor_id = "sensor_1"
    component_name = "SensorComponent"
    property_name = "temperature"
    
    try:
        response = twinmaker_client.get_property_value(
            workspaceId=workspace_id,
            entityId=sensor_id,
            componentName=component_name,
            selectedProperties=[property_name]
        )
        
        if "propertyValues" in response and property_name in response["propertyValues"]:
            prop_data = response["propertyValues"][property_name]
            value = prop_data.get("propertyValue")
            timestamp = prop_data.get("time")
            
            if value and "doubleValue" in value:
                temp = value["doubleValue"]
                print(f"✓ Entity {sensor_id} has data:")
                print(f"  Property: {property_name}")
                print(f"  Value: {temp}°C")
                print(f"  Timestamp: {timestamp}")
                
                # Check how recent the data is
                if timestamp:
                    age_seconds = (datetime.utcnow() - datetime.fromisoformat(timestamp.replace('Z', '+00:00'))).total_seconds()
                    print(f"  Age: {int(age_seconds)}s ago")
                    
                    if age_seconds > 300:
                        print(f"  ⚠️  Data is stale (>{int(age_seconds/60)} min old)")
                        print(f"     Publisher may not be running.")
                        return False
                return True
            else:
                print(f"⚠️  Property exists but has no value")
                return False
        else:
            print(f"❌ Property {property_name} has no data")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def check_publisher_running():
    """Check if data is being published to IoT Core."""
    print("\n=== 4/5 Checking IoT Core Message Activity ===")
    print("  (This requires the publisher to be running)")
    
    endpoint = os.getenv("IOT_ENDPOINT")
    if not endpoint:
        print("❌ IOT_ENDPOINT not set in config/.env")
        return False
    
    print(f"  IoT Endpoint: {endpoint}")
    print(f"  Expected topic: twinmaker/sensors/sensor_1")
    print("\n  💡 To verify messages are arriving:")
    print("     1. Go to AWS IoT Core console")
    print("     2. Click 'MQTT test client'")
    print("     3. Subscribe to: twinmaker/sensors/#")
    print("     4. Run: python scripts/iot_publisher.py")
    print("     5. You should see messages appearing every 60s")
    
    return None


def check_scene_bindings():
    """Check scene configuration."""
    print("\n=== 5/5 Checking Scene Configuration ===")
    
    try:
        scenes = twinmaker_client.list_scenes(workspaceId=workspace_id)
        
        if not scenes.get("sceneSummaries"):
            print("❌ No scenes found in workspace")
            print("   Create a scene in TwinMaker console (Step 7 in README)")
            return False
        
        for scene in scenes["sceneSummaries"]:
            scene_id = scene["sceneId"]
            print(f"✓ Scene found: {scene_id}")
            
            # Get scene details
            scene_data = twinmaker_client.get_scene(
                workspaceId=workspace_id,
                sceneId=scene_id
            )
            
            print(f"  Content location: {scene_data.get('contentLocation', 'N/A')}")
            
        print("\n  💡 In the scene editor:")
        print("     - Make sure you added Tags (not just imported the model)")
        print("     - Each Tag must have Data Binding configured:")
        print("       Entity: sensor_1")
        print("       Component: SensorComponent")
        print("       Property: temperature")
        print("     - Click the ▶️ (play) button to enter preview mode")
        
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def main():
    print("=" * 60)
    print("TwinMaker IoT Pipeline Debugger")
    print("=" * 60)
    
    results = {
        "IoT Rule": check_iot_rule(),
        "Lambda Logs": check_lambda_logs(),
        "Entity Data": check_entity_properties(),
        "Publisher": check_publisher_running(),
        "Scene": check_scene_bindings(),
    }
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    for name, status in results.items():
        if status is True:
            print(f"✓ {name}")
        elif status is False:
            print(f"❌ {name}")
        else:
            print(f"⚠️  {name} (manual check required)")
    
    print("\n" + "=" * 60)
    print("NEXT STEPS")
    print("=" * 60)
    
    if not all(v in [True, None] for v in results.values()):
        print("Fix the issues marked with ❌ above, then re-run this script.")
    else:
        print("All automated checks passed!")
        print("\nIf scene still shows no data:")
        print("1. Make sure iot_publisher.py is running")
        print("2. In TwinMaker scene editor, click ▶️ (play) to preview")
        print("3. Wait 60s for next publish cycle")
        print("4. Verify Tag Data Bindings match entity IDs exactly:")
        print("   - sensor_1, sensor_2, sensor_3, sensor_4, sensor_5")


if __name__ == "__main__":
    main()
