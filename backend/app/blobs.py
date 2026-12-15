"""Object storage for extracted text and generated audio.

Paths are built by the caller from the tenant id: docs/<tenant>/<doc>/... and
audio/<tenant>/<doc>/.... The audio prefix has a lifecycle rule in infra/10-fundamentals/storage.tf.
"""

from __future__ import annotations

import threading
from typing import Protocol


class Blobs(Protocol):
    def get(self, path: str) -> bytes | None: ...
    def put(self, path: str, data: bytes, content_type: str) -> None: ...
    def delete_prefix(self, prefix: str) -> None: ...


class MemoryBlobs:
    def __init__(self) -> None:
        self._data: dict[str, tuple[bytes, str]] = {}
        self._lock = threading.Lock()

    def get(self, path):
        with self._lock:
            item = self._data.get(path)
            return None if item is None else item[0]

    def put(self, path, data, content_type):
        with self._lock:
            self._data[path] = (data, content_type)

    def delete_prefix(self, prefix):
        with self._lock:
            for key in [k for k in self._data if k.startswith(prefix)]:
                del self._data[key]

    def paths(self) -> list[str]:
        with self._lock:
            return sorted(self._data)


class GcsBlobs:
    def __init__(self, project_id: str, bucket: str) -> None:
        from google.cloud import storage

        if not bucket:
            raise RuntimeError("DATA_BUCKET is not set")
        self._bucket = storage.Client(project=project_id or None).bucket(bucket)

    def get(self, path):
        blob = self._bucket.blob(path)
        try:
            return blob.download_as_bytes()
        except Exception as exc:
            if exc.__class__.__name__ == "NotFound":
                return None
            raise

    def put(self, path, data, content_type):
        self._bucket.blob(path).upload_from_string(data, content_type=content_type)

    def delete_prefix(self, prefix):
        for blob in self._bucket.list_blobs(prefix=prefix):
            blob.delete()
