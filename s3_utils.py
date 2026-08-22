import os
import boto3

BUCKET = os.environ.get("S3_BUCKET_NAME")

_client = None


def s3_client():
    global _client
    if _client is None:
        _client = boto3.client(
            "s3",
            endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
            region_name=os.environ.get("AWS_REGION"),
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
        )
    return _client


def upload_fileobj(file_stream, key, content_type):
    """Streams a file straight to S3. Raises if S3 isn't configured."""
    if not BUCKET:
        raise RuntimeError("S3_BUCKET_NAME is not set — configure AWS env vars first.")
    s3_client().upload_fileobj(
        file_stream, BUCKET, key, ExtraArgs={"ContentType": content_type}
    )


def presigned_view_url(key, expires=600):
    """Short-lived inline URL, used for previews on the browse page."""
    return s3_client().generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=expires
    )


def presigned_download_url(key, filename, expires=120):
    """Short-lived attachment URL — forces a real download instead of inline viewing."""
    return s3_client().generate_presigned_url(
        "get_object",
        Params={
            "Bucket": BUCKET,
            "Key": key,
            "ResponseContentDisposition": f'attachment; filename="{filename}"',
        },
        ExpiresIn=expires,
    )
