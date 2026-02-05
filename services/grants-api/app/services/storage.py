import uuid
from dataclasses import dataclass
from typing import BinaryIO

import boto3
from botocore.config import Config

from app.core.config import settings


@dataclass
class StoredObject:
    key: str
    url: str | None = None
    size_bytes: int | None = None


class StorageClient:
    def __init__(self) -> None:
        s3_config = Config(s3={"addressing_style": "path" if settings.s3_use_path_style else "virtual"})
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            region_name=settings.s3_region or None,
            aws_access_key_id=settings.s3_access_key_id or None,
            aws_secret_access_key=settings.s3_secret_access_key or None,
            config=s3_config,
        )

    def _make_key(self, business_id: str, filename: str) -> str:
        suffix = uuid.uuid4().hex
        safe_name = filename.replace(" ", "-")
        return f"businesses/{business_id}/{suffix}-{safe_name}"

    def upload_fileobj(self, business_id: str, fileobj: BinaryIO, filename: str, content_type: str) -> StoredObject:
        key = self._make_key(business_id, filename)
        self._client.upload_fileobj(
            fileobj,
            settings.s3_bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )
        url = None
        if settings.s3_public_base_url:
            url = f"{settings.s3_public_base_url.rstrip('/')}/{key}"
        return StoredObject(key=key, url=url)

    def download_bytes(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=settings.s3_bucket, Key=key)
        body = response["Body"].read()
        return body
