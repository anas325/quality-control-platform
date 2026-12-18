"""Create the `lake` bucket and a retention rule on bronze/ (GDPR retention)."""
import os
import boto3

s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT"],
                  aws_access_key_id=os.environ["S3_ACCESS_KEY"], aws_secret_access_key=os.environ["S3_SECRET_KEY"],
                  region_name="us-east-1")
if "lake" not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
    s3.create_bucket(Bucket="lake")
print("bucket lake ready")
try:
    s3.put_bucket_lifecycle_configuration(Bucket="lake", LifecycleConfiguration={"Rules": [{
        "ID": "expire-bronze", "Status": "Enabled", "Filter": {"Prefix": "bronze/"},
        "Expiration": {"Days": int(os.getenv("LAKE_RETENTION_DAYS", "90"))}}]})
    print("lifecycle rule set")
except Exception as e:  # not all S3 implementations support lifecycle
    print("lifecycle not applied:", e)
