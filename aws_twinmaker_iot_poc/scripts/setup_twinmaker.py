"""Setup AWS TwinMaker workspace and sensor entities using Python SDK."""
import json
import logging
import os
from pathlib import Path
from dotenv import load_dotenv
import boto3

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')


def create_twinmaker_workspace(
    workspace_name: str,
    s3_bucket: str,
    role_arn: str,
    region: str = "us-east-1"
) -> dict:
    """
    Create a TwinMaker workspace.
    
    Args:
        workspace_name: Name for the workspace
        s3_bucket: S3 bucket name
        role_arn: IAM role ARN
        region: AWS region
        
    Returns:
        Workspace details
    """
    client = boto3.client("iottwinmaker", region_name=region)
    
    try:
        logger.info(f"Creating TwinMaker workspace: {workspace_name}...")
        response = client.create_workspace(
            workspaceId=workspace_name,
            s3Location=f"arn:aws:s3:::{s3_bucket}",
            role=role_arn
        )
        
        workspace_id = response.get('workspaceId')
        logger.info(f"Created workspace: {workspace_id}")
        return response
        
    except client.exceptions.ConflictException:
        logger.info(f"Workspace already exists: {workspace_name}")
        response = client.get_workspace(workspaceId=workspace_name)
        return response
    except Exception as e:
        logger.error(f"Error creating workspace: {e}")
        raise


def create_component_type(
    workspace_name: str,
    component_type_id: str,
    region: str = "us-east-1"
) -> dict:
    """
    Create a component type for sensors.
    
    Args:
        workspace_name: Workspace name
        component_type_id: Component type ID
        region: AWS region
        
    Returns:
        Component type details
    """
    client = boto3.client("iottwinmaker", region_name=region)
    
    property_definitions = {
        "temperature": {"dataType": {"type": "DOUBLE"}},
        "pressure": {"dataType": {"type": "DOUBLE"}},
        "water_leak": {"dataType": {"type": "BOOLEAN"}},
        "location_x": {"dataType": {"type": "DOUBLE"}},
        "location_y": {"dataType": {"type": "DOUBLE"}},
        "location_z": {"dataType": {"type": "DOUBLE"}},
    }
    
    try:
        logger.info(f"Creating component type: {component_type_id}...")
        response = client.create_component_type(
            workspaceId=workspace_name,
            componentTypeId=component_type_id,
            propertyDefinitions=property_definitions
        )
        
        logger.info(f"Created component type: {component_type_id}")
        return response
        
    except client.exceptions.ConflictException:
        logger.info(f"Component type already exists: {component_type_id}")
        return {"componentTypeId": component_type_id}
    except Exception as e:
        logger.error(f"Error creating component type: {e}")
        raise


def create_entity(
    workspace_name: str,
    entity_name: str,
    component_type_id: str,
    properties: dict,
    region: str = "us-east-1"
) -> dict:
    """
    Create a TwinMaker entity.
    
    Args:
        workspace_name: Workspace name
        entity_name: Entity name
        component_type_id: Component type ID
        properties: Entity properties
        region: AWS region
        
    Returns:
        Entity details
    """
    client = boto3.client("iottwinmaker", region_name=region)
    
    try:
        logger.info(f"Creating entity: {entity_name}...")
        
        # Prepare component properties
        component_properties = {}
        for prop_name, prop_value in properties.items():
            if isinstance(prop_value, bool):
                component_properties[prop_name] = {"value": {"booleanValue": prop_value}}
            elif isinstance(prop_value, (int, float)):
                if isinstance(prop_value, float):
                    component_properties[prop_name] = {"value": {"doubleValue": prop_value}}
                else:
                    component_properties[prop_name] = {"value": {"integerValue": prop_value}}
        
        response = client.create_entity(
            workspaceId=workspace_name,
            entityId=entity_name,
            entityName=entity_name,
            components={
                component_type_id: {
                    "componentTypeId": component_type_id,
                    "properties": component_properties
                }
            }
        )
        
        logger.info(f"Created entity: {entity_name}")
        return response
        
    except client.exceptions.ConflictException:
        logger.info(f"Entity already exists: {entity_name}")
        return {"entityId": entity_name}
    except Exception as e:
        logger.error(f"Error creating entity: {e}")
        raise


def main():
    """Main setup function."""
    project_root = Path(__file__).resolve().parent.parent
    load_dotenv(project_root / "config" / ".env")
    
    region = os.getenv("AWS_REGION", "us-east-1")
    workspace_name = "iot-sensors-workspace"
    component_type_id = "SensorComponent"
    s3_bucket = f"twinmaker-content-{boto3.client('sts').get_caller_identity()['Account']}"
    
    # Get role ARN and Lambda ARN from CloudFormation outputs
    cf_client = boto3.client("cloudformation", region_name=region)
    try:
        response = cf_client.describe_stacks(StackName="twinmaker-iot-sensors")
        stack = response["Stacks"][0]
        
        role_arn = None
        for output in stack.get("Outputs", []):
            if output["OutputKey"] == "TwinMakerRoleArn":
                role_arn = output["OutputValue"]
                break
        
        if not role_arn:
            logger.error("TwinMaker role ARN not found in CloudFormation outputs")
            return
    except Exception as e:
        logger.error(f"Error reading CloudFormation outputs: {e}")
        return
    
    try:
        # Create workspace
        logger.info("\n=== Creating TwinMaker Workspace ===")
        create_twinmaker_workspace(workspace_name, s3_bucket, role_arn, region)
        
        # Create component type
        logger.info("\n=== Creating Component Type ===")
        create_component_type(workspace_name, component_type_id, region)
        
        # Create sensor entities
        logger.info("\n=== Creating Sensor Entities ===")
        sensor_locations = {
            "sensor_1": (10.0, 20.0, 5.0),
            "sensor_2": (15.0, 20.0, 5.0),
            "sensor_3": (20.0, 20.0, 5.0),
            "sensor_4": (25.0, 20.0, 5.0),
            "sensor_5": (30.0, 20.0, 5.0),
        }
        
        for sensor_id, (x, y, z) in sensor_locations.items():
            properties = {
                "temperature": 22.5,
                "pressure": 1000.0,
                "water_leak": False,
                "location_x": x,
                "location_y": y,
                "location_z": z,
            }
            create_entity(workspace_name, sensor_id, component_type_id, properties, region)
        
        logger.info("\n=== Setup Complete ===")
        logger.info(f"Workspace: {workspace_name}")
        logger.info(f"Created 5 sensor entities")
        logger.info("\nNext steps:")
        logger.info("1. Go to AWS TwinMaker console")
        logger.info("2. Create a scene and import your 3D model")
        logger.info("3. Add the sensor entities to the scene")
        logger.info("4. Run: python scripts/iot_publisher.py")
        
    except Exception as e:
        logger.error(f"Setup failed: {e}")
        raise


if __name__ == "__main__":
    main()
