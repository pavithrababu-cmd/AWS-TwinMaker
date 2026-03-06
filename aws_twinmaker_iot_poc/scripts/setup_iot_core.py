"""Setup AWS IoT Core resources and generate certificates."""
import json
import logging
import os
from pathlib import Path
from dotenv import load_dotenv
import boto3
import urllib.request

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def create_iot_thing_and_certificates(
    thing_name: str,
    region: str = "us-east-1",
    cert_output_dir: str = "config/certs"
) -> dict:
    """
    Create an IoT Thing and generate certificates.
    
    Args:
        thing_name: Name for the IoT Thing
        region: AWS region
        cert_output_dir: Directory to save certificates
        
    Returns:
        Dictionary with certificate details
    """
    client = boto3.client("iot", region_name=region)
    
    # Create certificate
    logger.info(f"Creating certificate for {thing_name}...")
    cert_response = client.create_keys_and_certificate(setAsActive=True)
    
    cert_arn = cert_response["certificateArn"]
    cert_id = cert_response["certificateId"]
    cert_pem = cert_response["certificatePem"]
    key_pair = cert_response["keyPair"]
    private_key = key_pair["PrivateKey"]
    
    # Create IoT Thing
    logger.info(f"Creating IoT Thing: {thing_name}...")
    thing_response = client.create_thing(thingName=thing_name)
    thing_arn = thing_response["thingArn"]
    
    # Attach certificate to thing
    logger.info(f"Attaching certificate to thing...")
    client.attach_thing_principal(thingName=thing_name, principal=cert_arn)
    
    # Create and attach policy
    policy_name = f"{thing_name}-policy"
    policy_document = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "iot:*",
                "Resource": "*"
            }
        ]
    }
    
    try:
        client.create_policy(
            policyName=policy_name,
            policyDocument=json.dumps(policy_document)
        )
        logger.info(f"Created policy: {policy_name}")
    except client.exceptions.ResourceAlreadyExistsException:
        logger.info(f"Policy already exists: {policy_name}")
    
    # Attach policy to certificate
    client.attach_policy(policyName=policy_name, target=cert_arn)
    logger.info(f"Attached policy to certificate")
    
    # Save certificates to files
    Path(cert_output_dir).mkdir(parents=True, exist_ok=True)
    
    cert_file = os.path.join(cert_output_dir, "certificate.pem")
    key_file = os.path.join(cert_output_dir, "private.key")
    
    with open(cert_file, "w") as f:
        f.write(cert_pem)
    logger.info(f"Saved certificate to {cert_file}")
    
    with open(key_file, "w") as f:
        f.write(private_key)
    logger.info(f"Saved private key to {key_file}")
    
    # Download Amazon Root CA
    logger.info("Downloading Amazon Root CA 1...")
    ca_file = os.path.join(cert_output_dir, "AmazonRootCA1.pem")
    urllib.request.urlretrieve(
        "https://www.amazontrust.com/repository/AmazonRootCA1.pem",
        ca_file
    )
    logger.info(f"Saved Root CA to {ca_file}")
    
    return {
        "thing_name": thing_name,
        "thing_arn": thing_arn,
        "certificate_id": cert_id,
        "certificate_arn": cert_arn,
        "certificate_pem": cert_file,
        "private_key": key_file,
        "ca_certificate": ca_file
    }


def get_iot_endpoint(region: str = "us-east-1") -> str:
    """
    Get the AWS IoT endpoint for the account and region.
    
    Args:
        region: AWS region
        
    Returns:
        IoT endpoint URL
    """
    client = boto3.client("iot", region_name=region)
    response = client.describe_endpoint(endpointType="iot:Data-ATS")
    return response["endpointAddress"]


def main():
    """Main setup function."""
    # Resolve paths relative to project root
    project_root = Path(__file__).resolve().parent.parent
    os.chdir(project_root)
    load_dotenv(project_root / "config" / ".env")
    
    region = os.getenv("AWS_REGION", "us-east-1")
    thing_name = "iot-sensor-publisher"
    
    try:
        # Create IoT Thing and certificates
        logger.info("Setting up AWS IoT Core resources...")
        cert_info = create_iot_thing_and_certificates(
            thing_name=thing_name,
            region=region,
            cert_output_dir=str(project_root / "config" / "certs")
        )
        
        # Get endpoint
        logger.info("Retrieving IoT endpoint...")
        endpoint = get_iot_endpoint(region=region)
        logger.info(f"IoT Endpoint: {endpoint}")
        
        # Save configuration
        config = {
            "region": region,
            "endpoint": endpoint,
            "thing_name": cert_info["thing_name"],
            "certificate_id": cert_info["certificate_id"],
            "certificates_dir": "config/certs"
        }
        
        config_file = project_root / "config" / "iot_config.json"
        with open(config_file, "w") as f:
            json.dump(config, f, indent=2)
        logger.info(f"Saved configuration to {config_file}")
        
        logger.info("\n=== Setup Complete ===")
        logger.info(f"Thing Name: {cert_info['thing_name']}")
        logger.info(f"IoT Endpoint: {endpoint}")
        logger.info(f"Certificates saved to config/certs/")
        logger.info("\nUpdate your .env file with:")
        logger.info(f"IOT_ENDPOINT={endpoint}")
        
    except Exception as e:
        logger.error(f"Setup failed: {e}")
        raise


if __name__ == "__main__":
    main()
