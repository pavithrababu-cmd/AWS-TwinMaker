"""Tear down all AWS resources created by this POC."""
import json
import logging
import os
import time
from pathlib import Path
from dotenv import load_dotenv
import boto3

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

# ── Constants (must match what the setup scripts create) ──────────────────────
THING_NAME = "iot-sensor-publisher"
POLICY_NAME = f"{THING_NAME}-policy"
WORKSPACE_ID = "iot-sensors-workspace"
COMPONENT_TYPE_ID = "SensorComponent"
SENSOR_IDS = [f"sensor_{i}" for i in range(1, 6)]
CF_STACKS = ["twinmaker-lambda-updater", "twinmaker-iot-sensors"]


def delete_twinmaker(region: str):
    """Delete TwinMaker entities, component type, scene, and workspace."""
    client = boto3.client("iottwinmaker", region_name=region)

    # 1. Delete entities
    for entity_id in SENSOR_IDS:
        try:
            client.delete_entity(workspaceId=WORKSPACE_ID, entityId=entity_id, isRecursive=True)
            logger.info(f"Deleted entity: {entity_id}")
        except client.exceptions.ResourceNotFoundException:
            logger.info(f"Entity not found (skip): {entity_id}")
        except Exception as e:
            logger.warning(f"Error deleting entity {entity_id}: {e}")

    # 2. Delete scene(s)
    try:
        scenes = client.list_scenes(workspaceId=WORKSPACE_ID).get("sceneSummaries", [])
        for scene in scenes:
            sid = scene["sceneId"]
            client.delete_scene(workspaceId=WORKSPACE_ID, sceneId=sid)
            logger.info(f"Deleted scene: {sid}")
    except client.exceptions.ResourceNotFoundException:
        pass
    except Exception as e:
        logger.warning(f"Error deleting scenes: {e}")

    # 3. Delete component type
    try:
        client.delete_component_type(workspaceId=WORKSPACE_ID, componentTypeId=COMPONENT_TYPE_ID)
        logger.info(f"Deleted component type: {COMPONENT_TYPE_ID}")
    except client.exceptions.ResourceNotFoundException:
        logger.info(f"Component type not found (skip): {COMPONENT_TYPE_ID}")
    except Exception as e:
        logger.warning(f"Error deleting component type: {e}")

    # 4. Delete workspace (may need a short wait for children to fully delete)
    for attempt in range(5):
        try:
            client.delete_workspace(workspaceId=WORKSPACE_ID)
            logger.info(f"Deleted workspace: {WORKSPACE_ID}")
            break
        except client.exceptions.ResourceNotFoundException:
            logger.info(f"Workspace not found (skip): {WORKSPACE_ID}")
            break
        except Exception as e:
            if attempt < 4:
                logger.info(f"Waiting for child resources to finish deleting… (attempt {attempt + 1})")
                time.sleep(5)
            else:
                logger.warning(f"Could not delete workspace: {e}")


def delete_iot_core(region: str):
    """Delete IoT Thing, certificates, and policy."""
    client = boto3.client("iot", region_name=region)

    # Find principals (certs) attached to thing
    try:
        principals = client.list_thing_principals(thingName=THING_NAME).get("principals", [])
    except client.exceptions.ResourceNotFoundException:
        principals = []
        logger.info(f"IoT Thing not found (skip): {THING_NAME}")

    for cert_arn in principals:
        cert_id = cert_arn.split("/")[-1]

        # Detach policies from cert
        try:
            policies = client.list_attached_policies(target=cert_arn).get("policies", [])
            for p in policies:
                client.detach_policy(policyName=p["policyName"], target=cert_arn)
                logger.info(f"Detached policy {p['policyName']} from cert")
        except Exception as e:
            logger.warning(f"Error detaching policies: {e}")

        # Detach cert from thing
        try:
            client.detach_thing_principal(thingName=THING_NAME, principal=cert_arn)
            logger.info(f"Detached cert from thing")
        except Exception as e:
            logger.warning(f"Error detaching cert: {e}")

        # Deactivate & delete cert
        try:
            client.update_certificate(certificateId=cert_id, newStatus="INACTIVE")
            client.delete_certificate(certificateId=cert_id, forceDelete=True)
            logger.info(f"Deleted certificate: {cert_id}")
        except Exception as e:
            logger.warning(f"Error deleting cert {cert_id}: {e}")

    # Delete policy
    try:
        # Detach all targets first
        targets = client.list_targets_for_policy(policyName=POLICY_NAME).get("targets", [])
        for t in targets:
            client.detach_policy(policyName=POLICY_NAME, target=t)
        client.delete_policy(policyName=POLICY_NAME)
        logger.info(f"Deleted policy: {POLICY_NAME}")
    except client.exceptions.ResourceNotFoundException:
        logger.info(f"Policy not found (skip): {POLICY_NAME}")
    except Exception as e:
        logger.warning(f"Error deleting policy: {e}")

    # Delete thing
    try:
        client.delete_thing(thingName=THING_NAME)
        logger.info(f"Deleted IoT Thing: {THING_NAME}")
    except client.exceptions.ResourceNotFoundException:
        logger.info(f"Thing not found (skip): {THING_NAME}")
    except Exception as e:
        logger.warning(f"Error deleting thing: {e}")


def delete_cloudformation_stacks(region: str):
    """Delete CloudFormation stacks (Lambda/IoT Rule first, then S3/IAM)."""
    client = boto3.client("cloudformation", region_name=region)

    for stack_name in CF_STACKS:
        try:
            client.describe_stacks(StackName=stack_name)
        except client.exceptions.ClientError:
            logger.info(f"Stack not found (skip): {stack_name}")
            continue

        try:
            logger.info(f"Deleting stack: {stack_name} …")
            client.delete_stack(StackName=stack_name)

            # Wait for deletion
            waiter = client.get_waiter("stack_delete_complete")
            waiter.wait(StackName=stack_name, WaiterConfig={"Delay": 10, "MaxAttempts": 60})
            logger.info(f"Stack deleted: {stack_name}")
        except Exception as e:
            logger.warning(f"Error deleting stack {stack_name}: {e}")


def delete_local_certs():
    """Remove generated certificate files."""
    project_root = Path(__file__).resolve().parent.parent
    certs_dir = project_root / "config" / "certs"
    config_json = project_root / "config" / "iot_config.json"

    for f in certs_dir.glob("*"):
        f.unlink()
        logger.info(f"Removed: {f}")
    if certs_dir.exists():
        certs_dir.rmdir()
        logger.info(f"Removed directory: {certs_dir}")
    if config_json.exists():
        config_json.unlink()
        logger.info(f"Removed: {config_json}")


def main():
    project_root = Path(__file__).resolve().parent.parent
    load_dotenv(project_root / "config" / ".env")
    region = os.getenv("AWS_REGION", "us-east-1")

    print("\n⚠️  This will DELETE all AWS resources created by this POC:")
    print(f"   • TwinMaker workspace: {WORKSPACE_ID}")
    print(f"   • IoT Thing: {THING_NAME}")
    print(f"   • CloudFormation stacks: {', '.join(CF_STACKS)}")
    print(f"   • Local certificates in config/certs/")
    confirm = input("\nType 'yes' to confirm: ").strip().lower()
    if confirm != "yes":
        print("Aborted.")
        return

    logger.info("\n=== 1/4  Deleting TwinMaker resources ===")
    delete_twinmaker(region)

    logger.info("\n=== 2/4  Deleting IoT Core resources ===")
    delete_iot_core(region)

    logger.info("\n=== 3/4  Deleting CloudFormation stacks ===")
    delete_cloudformation_stacks(region)

    logger.info("\n=== 4/4  Cleaning up local files ===")
    delete_local_certs()

    logger.info("\n✅  Teardown complete. All POC resources removed.")


if __name__ == "__main__":
    main()
