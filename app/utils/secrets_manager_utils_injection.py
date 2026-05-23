import os
import json
import boto3
from botocore.exceptions import BotoCoreError, ClientError

class SecretsManagerUtils:
    def __init__(self, region_name=None):
        """
        Initialize SecretsManagerUtils with an optional region name.
        AWS credentials will be read from environment variables if provided.
        """
        self.region_name = region_name or os.getenv("AWS_REGION_SFTP")

        self.secrets_client = self.create_secrets_client()

    def create_secrets_client(self):
        """Creates a boto3 Secrets Manager client using AWS credentials from environment variables."""
        aws_access_key_id = os.getenv("AWS_ACCESS_KEY_ID")
        aws_secret_access_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        aws_session_token = os.getenv("AWS_SESSION_TOKEN")

        if aws_access_key_id and aws_secret_access_key:
            return boto3.client(
                "secretsmanager",
                region_name=self.region_name,
                aws_access_key_id=aws_access_key_id,
                aws_secret_access_key=aws_secret_access_key
            )
        else:
            return boto3.client("secretsmanager", region_name=self.region_name)

    def get_secret(self, secret_name):
        """Fetches a secret from AWS Secrets Manager."""
        try:
            response = self.secrets_client.get_secret_value(SecretId=secret_name)

            if "SecretString" in response:
                secret_data = json.loads(response["SecretString"])
                return secret_data
            else:
                secret_data = json.loads(response["SecretBinary"].decode("utf-8"))
                return secret_data
        except (BotoCoreError, ClientError) as e:
            return {"error": str(e)}
