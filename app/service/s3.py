import boto3
from botocore.exceptions import ClientError
from botocore.client import Config
from app.config import settings


class S3ClientManager:
    def __init__(self):
        self.access_key_id = settings.AWS_ACCESS_KEY_ID
        self.secret_access_key = settings.AWS_SECRET_ACCESS_KEY
        self.bucket_region = settings.AWS_BUCKET_REGION
        storage_endpoint = settings.AWS_STORAGE_BUCKET_NAME.strip()
        if storage_endpoint and not storage_endpoint.startswith(("http://", "https://")):
            storage_endpoint = f"https://{storage_endpoint}"
        self.endpoint_url = storage_endpoint.rstrip("/")
        self.bucket_name = settings.AWS_BUCKET_NAME

    def create_s3_client(self):
        try:
            client = boto3.client(
                's3',
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                endpoint_url=self.endpoint_url or None,
                region_name=self.bucket_region or None,
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
            return client
        except Exception as e:
            print(f"Failed to create S3 client: {e}")
            return None

    def fetch_presigned_url(self, key, expiration=3600):
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return None
        try:
            if key.endswith('.pdf'):
                response = client.generate_presigned_url(
                    'get_object',
                    Params={'Bucket': self.bucket_name, 'Key': key, 'ResponseContentType': 'application/pdf'},
                    ExpiresIn=expiration
                )
                return response
            else:
                response = client.generate_presigned_url(
                    'get_object',
                    Params={'Bucket': self.bucket_name, 'Key': key},
                    ExpiresIn=expiration
                )
                return response
        except Exception as e:
            print(f"Failed to fetch presigned URL: {e}")
            return None
    
    def upload_file_to_bucket(self, temp_filepath, key):
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return False
        try:
            response = client.upload_file(Filename=temp_filepath,Bucket=self.bucket_name,Key=key)
            if response is None:
                return True
            else:
                return False
        except ClientError as e:
            print(f"Failed to upload file: {e}")
            return False
        
    def update_presigned_url(self, object_key: str, expiration: int = 3600) -> str | None:
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return None
        try:
            response = client.generate_presigned_url(
                'put_object',
                Params={'Bucket': self.bucket_name, 'Key': object_key},
                ExpiresIn=expiration
            )
            return response
        except Exception as e:
            print(f"Failed to generate Update presigned URL: {e}")
            return None

    def delete_obj(self, key):
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return False
        try:
            response = client.delete_object(Bucket=self.bucket_name, Key=key)
            return response
        except ClientError as e:
            print(f"Failed to delete object: {e}")
            return False

    def generate_presigned_post_url(self, object_key: str, expiration: int = 3600) -> dict:
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return False
        try:
            presigned_post = client.generate_presigned_post(
                Bucket=self.bucket_name,
                Key=object_key,
                ExpiresIn=expiration
            )
            
            return presigned_post
        except ClientError as e:
            print(f"Failed to generate presigned POST URL: {e}")
            return False
    
    def set_object_public_read(self, object_key: str) -> bool:
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return False
        try:
            client.put_object_acl(
                Bucket=self.bucket_name,
                Key=object_key,
                ACL='public-read'
            )
            print(f"ACL set to public-read for {object_key}")
            return True
        except ClientError as e:
            print(f"Failed to set object ACL: {e}")
            return False
    
    def fetch_public_url(self, object_key: str) -> str:
        public_url = f"{self.endpoint_url}/{self.bucket_name}/{object_key}"
        return public_url
    
    def list_objects(self, object_key: str) -> list:
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return False
        try:
            response = client.list_objects_v2(Bucket=self.bucket_name, Prefix=object_key)
            return [obj['Key'] for obj in response.get('Contents', [])]
        except ClientError as e:
            print("Failed to fetch list of objects")
            return False
    
    def download_object(self, object_key: str):
        client = self.create_s3_client()
        if not client:
            print("S3 client is not initialized.")
            return False
        response = client.get_object(Bucket=self.bucket_name, Key=object_key)
        return response['Body'].read()