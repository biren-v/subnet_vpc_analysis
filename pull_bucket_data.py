import boto3
import os
from credential import AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN, ROLE_ARN, BUCKET_NAME

def assume_role_and_get_s3_client():
    """
    Assumes the specified IAM role and returns an S3 client.
    """
    sts_client = boto3.client(
        'sts',
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        aws_session_token=AWS_SESSION_TOKEN
    )

    assumed_role_object = sts_client.assume_role(
        RoleArn=ROLE_ARN,
        RoleSessionName="AssumeRoleSession"
    )

    credentials = assumed_role_object['Credentials']

    s3_client = boto3.client(
        's3',
        aws_access_key_id=credentials['AccessKeyId'],
        aws_secret_access_key=credentials['SecretAccessKey'],
        aws_session_token=credentials['SessionToken']
    )

    return s3_client

def download_s3_objects(s3_client, bucket_name, download_dir):
    """
    Downloads all objects from the specified S3 bucket to a local directory.
    """
    if not os.path.exists(download_dir):
        os.makedirs(download_dir)

    try:
        paginator = s3_client.get_paginator('list_objects_v2')
        pages = paginator.paginate(Bucket=bucket_name)

        print(f"Downloading objects from bucket {bucket_name} to {download_dir}:")
        for page in pages:
            if 'Contents' in page:
                for obj in page['Contents']:
                    key = obj['Key']
                    # Skip directories
                    if key.endswith('/'):
                        continue

                    local_file_path = os.path.join(download_dir, key)
                    
                    # Create subdirectories if they don't exist
                    if os.path.dirname(key):
                        os.makedirs(os.path.join(download_dir, os.path.dirname(key)), exist_ok=True)

                    print(f"- Downloading {key}")
                    s3_client.download_file(bucket_name, key, local_file_path)
        print("All files downloaded successfully.")

    except Exception as e:
        print(f"Error downloading objects from bucket {bucket_name}: {e}")

if __name__ == "__main__":
    s3_client = assume_role_and_get_s3_client()
    download_s3_objects(s3_client, BUCKET_NAME, "downloaded_data")
