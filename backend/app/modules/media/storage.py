"""Thin async wrapper around the S3 API (MinIO-compatible storage, e.g. RustFS).

Two clients: `internal` talks to S3_ENDPOINT_URL from inside the network; `public` only
signs URLs for S3_PUBLIC_ENDPOINT_URL, because the host is part of the signature and the
browser must reach it. Blocking boto3 calls run in a worker thread.
"""

import asyncio
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    content_type: str


def _client(settings: Settings, endpoint: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        region_name=settings.s3_region,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


class Storage:
    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.s3_bucket
        self._internal = _client(settings, settings.s3_endpoint_url)
        self._public = _client(settings, settings.s3_public_endpoint_url)

    # -- presigned URLs (local computation, no network) -------------------------------

    def presign_put(self, key: str, content_type: str, expires: int) -> str:
        url: str = self._public.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires,
        )
        return url

    def presign_part(self, key: str, upload_id: str, part_number: int, expires: int) -> str:
        url: str = self._public.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": part_number,
            },
            ExpiresIn=expires,
        )
        return url

    def presign_get(
        self, key: str, *, content_type: str, disposition: str | None = None, expires: int
    ) -> str:
        params = {"Bucket": self.bucket, "Key": key, "ResponseContentType": content_type}
        if disposition:
            params["ResponseContentDisposition"] = disposition
        url: str = self._public.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=expires
        )
        return url

    # -- server-side calls -------------------------------------------------------------

    async def create_multipart(self, key: str, content_type: str) -> str:
        result = await asyncio.to_thread(
            self._internal.create_multipart_upload,
            Bucket=self.bucket,
            Key=key,
            ContentType=content_type,
        )
        return str(result["UploadId"])

    async def complete_multipart(
        self, key: str, upload_id: str, parts: list[tuple[int, str]]
    ) -> None:
        await asyncio.to_thread(
            self._internal.complete_multipart_upload,
            Bucket=self.bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={"Parts": [{"PartNumber": n, "ETag": etag} for n, etag in parts]},
        )

    async def abort_multipart(self, key: str, upload_id: str) -> None:
        try:
            await asyncio.to_thread(
                self._internal.abort_multipart_upload,
                Bucket=self.bucket,
                Key=key,
                UploadId=upload_id,
            )
        except ClientError:
            logger.info("multipart upload already gone", extra={"key": key})

    async def head(self, key: str) -> ObjectInfo | None:
        try:
            result = await asyncio.to_thread(
                self._internal.head_object, Bucket=self.bucket, Key=key
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise
        return ObjectInfo(
            size=int(result["ContentLength"]), content_type=str(result.get("ContentType", ""))
        )

    async def read_head_bytes(self, key: str, length: int = 16) -> bytes:
        result = await asyncio.to_thread(
            self._internal.get_object, Bucket=self.bucket, Key=key, Range=f"bytes=0-{length - 1}"
        )
        body = result["Body"]
        try:
            data: bytes = await asyncio.to_thread(body.read)
        finally:
            body.close()
        return data

    async def download_to(self, key: str, path: str) -> None:
        await asyncio.to_thread(self._internal.download_file, self.bucket, key, path)

    async def upload_from(self, path: str, key: str, content_type: str) -> None:
        await asyncio.to_thread(
            self._internal.upload_file,
            path,
            self.bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )

    async def read_text(self, key: str) -> str:
        result = await asyncio.to_thread(self._internal.get_object, Bucket=self.bucket, Key=key)
        body = result["Body"]
        try:
            data: bytes = await asyncio.to_thread(body.read)
        finally:
            body.close()
        return data.decode("utf-8")

    async def delete_prefix(self, prefix: str) -> int:
        """Delete every object under `prefix` (which must end with "/")."""
        if not prefix.endswith("/"):
            raise ValueError("prefix must end with '/'")

        def run() -> int:
            deleted = 0
            paginator = self._internal.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                keys = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if keys:
                    self._internal.delete_objects(
                        Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True}
                    )
                    deleted += len(keys)
            return deleted

        return await asyncio.to_thread(run)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._internal.delete_object, Bucket=self.bucket, Key=key)

    async def ensure_bucket(self, cors_origins: list[str]) -> None:
        """Create the bucket if needed and allow browser uploads from the frontend origins."""
        try:
            await asyncio.to_thread(self._internal.head_bucket, Bucket=self.bucket)
        except ClientError:
            await asyncio.to_thread(self._internal.create_bucket, Bucket=self.bucket)
        await asyncio.to_thread(
            self._internal.put_bucket_cors,
            Bucket=self.bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedOrigins": cors_origins,
                        "AllowedMethods": ["PUT", "GET", "HEAD"],
                        "AllowedHeaders": ["*"],
                        # The browser needs part ETags to complete multipart uploads.
                        "ExposeHeaders": ["ETag"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )


@lru_cache
def get_storage() -> Storage:
    return Storage(get_settings())
