import os
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from app.utils.logging_utils import setup_logging

class S3Utils:
    def __init__(self, bucket_name, region_name=None):
        """
        Initialize S3Utils with a bucket name and optional region.
        AWS credentials will be read from environment variables.
        """
        self.bucket_name = bucket_name
        self.region_name = region_name or os.getenv("AWS_REGION")

        self.logger = setup_logging()
        self.logger.debug(f"Initializing S3 client for bucket '{self.bucket_name}' in region '{self.region_name}'")

        self.s3_client = self.create_s3_client()

    def create_s3_client(self):
        aws_access_key_id = os.getenv("AWS_ACCESS_KEY_ID")
        aws_secret_access_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        aws_session_token = os.getenv("AWS_SESSION_TOKEN")

        if aws_access_key_id and aws_secret_access_key:
            self.logger.debug("Using AWS credentials from environment variables for S3 client")
            params = {
                'region_name': self.region_name,
                'aws_access_key_id': aws_access_key_id,
                'aws_secret_access_key': aws_secret_access_key
            }
            if aws_session_token:
                params['aws_session_token'] = aws_session_token
            return boto3.client('s3', **params)
        else:
            self.logger.debug("Using default AWS credentials for S3 client")
            return boto3.client('s3', region_name=self.region_name)

    def put_object(self, key, data):
        """Uploads an object to S3."""
        self.logger.info(f"Uploading object to bucket '{self.bucket_name}' with key '{key}'")
        try:
            self.s3_client.put_object(Bucket=self.bucket_name, Key=key, Body=data)
            self.logger.info(f"Successfully uploaded object with key '{key}'")
            return {'message': 'Upload successful', 'key': key}
        except (BotoCoreError, ClientError) as e:
            self.logger.error(f"Failed to upload object with key '{key}': {e}")
            return {'error': str(e)}

    def get_object(self, key):
        """Retrieves an object from S3 and returns its bytes."""
        self.logger.info(f"Downloading object from bucket '{self.bucket_name}' with key '{key}'")
        try:
            response = self.s3_client.get_object(Bucket=self.bucket_name, Key=key)
            self.logger.info(f"Successfully downloaded object with key '{key}'")
            return response['Body'].read()
        except (BotoCoreError, ClientError) as e:
            self.logger.error(f"Failed to download object with key '{key}': {e}")
            return None

    def upload_fileobj(self, key, fileobj, config=None):
        """Uploads a file-like object to S3, using multipart & concurrency if `config` is passed."""
        self.logger.info(f"Uploading fileobj to bucket '{self.bucket_name}' with key '{key}'")
        try:
            if config:
                # directly use client.upload_fileobj with Config arg
                self.s3_client.upload_fileobj(
                    Fileobj = fileobj,
                    Bucket  = self.bucket_name,
                    Key     = key,
                    Config  = config
                )
            else:
                self.s3_client.upload_fileobj(
                    Fileobj = fileobj,
                    Bucket  = self.bucket_name,
                    Key     = key
                )
            self.logger.info(f"Successfully uploaded fileobj with key '{key}'")
            return {'message': 'Upload successful', 'key': key}
        except (BotoCoreError, ClientError) as e:
            self.logger.error(f"Failed to upload fileobj with key '{key}': {e}")
            return {'error': str(e)}
    
    def upload_file(self, local_file_path: str, bucket: str, s3_key: str) -> str:
        """
        Upload a file to S3.
        
        Args:
            local_file_path: Path to the local file to upload
            bucket: S3 bucket name
            s3_key: S3 key (path) where the file will be stored
            
        Returns:
            S3 URL of the uploaded file
            
        Raises:
            Exception: If upload fails
        """
        try:
            self.logger.info(f"Uploading {local_file_path} to s3://{bucket}/{s3_key}")
            
            # Check if local file exists
            if not os.path.exists(local_file_path):
                raise FileNotFoundError(f"Local file not found: {local_file_path}")
            
            # Upload the file
            self.s3_client.upload_file(local_file_path, bucket, s3_key)
            
            # Generate S3 URL
            s3_url = f"s3://{bucket}/{s3_key}"
            self.logger.info(f"Successfully uploaded file to {s3_url}")
            
            return s3_url
            
        except Exception as e:
            error_msg = f"Failed to upload {local_file_path} to s3://{bucket}/{s3_key}: {str(e)}"
            self.logger.error(error_msg)
            raise Exception(error_msg)

    def upload_file_with_metadata(
        self,
        local_file_path: str,
        bucket: str,
        s3_key: str,
        metadata: dict = None,
        cache_control: str = None,
        content_disposition: str = None
    ) -> str:
        """
        Upload a file to S3 with optional metadata, cache control, and content disposition.

        Args:
            local_file_path: Path to the local file to upload
            bucket: S3 bucket name
            s3_key: S3 key (path) where the file will be stored
            metadata: Optional metadata dictionary to attach to the object
            cache_control: Optional Cache-Control header (e.g., 'max-age=86400, public')
            content_disposition: Optional Content-Disposition header (e.g., 'inline' or 'attachment')

        Returns:
            S3 URL of the uploaded file

        Raises:
            Exception: If upload fails
        """
        try:
            self.logger.info(f"Uploading {local_file_path} to s3://{bucket}/{s3_key} with metadata")

            # Check if local file exists
            if not os.path.exists(local_file_path):
                raise FileNotFoundError(f"Local file not found: {local_file_path}")

            # Prepare extra args for metadata and headers
            extra_args = {}
            if metadata:
                extra_args['Metadata'] = metadata
                self.logger.debug(f"Uploading with metadata: {metadata}")

            if cache_control:
                extra_args['CacheControl'] = cache_control
                self.logger.debug(f"Uploading with CacheControl: {cache_control}")

            if content_disposition:
                extra_args['ContentDisposition'] = content_disposition
                self.logger.debug(f"Uploading with ContentDisposition: {content_disposition}")

            # Upload the file
            self.s3_client.upload_file(local_file_path, bucket, s3_key, ExtraArgs=extra_args)

            # Generate S3 URL
            s3_url = f"s3://{bucket}/{s3_key}"
            self.logger.info(f"Successfully uploaded file with metadata to {s3_url}")

            return s3_url

        except Exception as e:
            error_msg = f"Failed to upload {local_file_path} to s3://{bucket}/{s3_key}: {str(e)}"
            self.logger.error(error_msg)
            raise Exception(error_msg)

    def object_exists(self, key: str) -> bool:
        """Return True if the object exists in S3, False otherwise.
        On unexpected errors, logs and returns False (so the caller can proceed to upload).
        """
        try:
            self.s3_client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError as e:
            code = (getattr(e, 'response', {}) or {}).get('Error', {}).get('Code')
            if code in ('404', 'NotFound', 'NoSuchKey'):
                return False
            self.logger.warning(f"head_object error for key '{key}' (treating as not exists): {e}")
            return False
        except Exception as e:
            self.logger.warning(f"Unexpected error checking existence for key '{key}' (treating as not exists): {e}")
            return False
