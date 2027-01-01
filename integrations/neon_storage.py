import boto3
from botocore.config import Config
from django.conf import settings

from integrations.exceptions import IntegrationNotConfiguredError

LINK_LIFETIME_SECONDS = 300


def presign_upload(*, key: str, content_type: str, size: int, cache_control: str) -> str:
    """A link that accepts one PUT of exactly this size and type. Signing is local; nothing is sent."""
    if not (settings.STORAGE_ENDPOINT_URL and settings.STORAGE_ACCESS_KEY_ID and settings.STORAGE_SECRET_ACCESS_KEY):
        raise IntegrationNotConfiguredError("File storage is not configured.")
    client = boto3.client(
        "s3",
        endpoint_url=settings.STORAGE_ENDPOINT_URL,
        aws_access_key_id=settings.STORAGE_ACCESS_KEY_ID,
        aws_secret_access_key=settings.STORAGE_SECRET_ACCESS_KEY,
        region_name="eu-central-1",
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
        ),
    )
    return client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.STORAGE_BUCKET,
            "Key": key,
            "ContentType": content_type,
            "ContentLength": size,
            "CacheControl": cache_control,
        },
        ExpiresIn=LINK_LIFETIME_SECONDS,
    )
