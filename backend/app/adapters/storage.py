"""Private object storage. Objects are only ever read through authorised API endpoints."""
from pathlib import Path
from typing import Protocol

from flask import current_app


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class FilesystemStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise ValueError("Invalid object key")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(path, "xb") as handle:  # never overwrite
            path.chmod(0o600)
            handle.write(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class S3Storage:
    """Any S3-compatible server. The bucket must exist and must not be public."""

    def __init__(self, bucket: str, endpoint_url: str | None = None, client=None):
        if client is None:
            import boto3  # credentials come from the standard AWS_* variables

            client = boto3.client("s3", endpoint_url=endpoint_url or None)
        self.client, self.bucket = client, bucket

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


def build_storage(config) -> Storage:
    if config["STORAGE_BACKEND"] == "s3":
        return S3Storage(config["S3_BUCKET"], config.get("S3_ENDPOINT_URL"))
    if config["STORAGE_BACKEND"] == "filesystem":
        return FilesystemStorage(config["STORAGE_PATH"])
    raise RuntimeError("STORAGE_BACKEND must be 'filesystem' or 's3'")


def get_storage() -> Storage:
    return current_app.extensions["storage"]
