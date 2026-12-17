"""Private file storage. Local filesystem for development, Supabase Storage (private bucket) for production.
Files are never publicly reachable: downloads go through an authenticated endpoint or short-lived signed URLs."""
import os
from pathlib import Path

import httpx

from ..config import get_settings


class StorageError(Exception):
    pass


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not str(p).startswith(str(self.root) + os.sep):
            raise StorageError("invalid_key")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError as e:
            raise StorageError("not_found") from e

    def copy_to(self, key: str, out) -> None:
        """Stream a stored file into a writable file object without loading it into memory."""
        import shutil
        try:
            with self._path(key).open("rb") as f:
                shutil.copyfileobj(f, out, 1024 * 1024)
        except FileNotFoundError as e:
            raise StorageError("not_found") from e

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass

    def signed_url(self, key: str, expires_in: int = 60) -> str | None:
        return None  # served through the authenticated API instead


class SupabaseStorage:
    def __init__(self, url: str, service_key: str, bucket: str):
        if not url or not service_key:
            raise StorageError("supabase_storage_not_configured")
        self.base = url.rstrip("/") + "/storage/v1"
        self.bucket = bucket
        self.headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        r = httpx.post(f"{self.base}/object/{self.bucket}/{key}", content=data,
                       headers={**self.headers, "Content-Type": content_type, "x-upsert": "false"}, timeout=60)
        if r.status_code >= 300:
            raise StorageError(f"upload_failed:{r.status_code}")

    def get(self, key: str) -> bytes:
        r = httpx.get(f"{self.base}/object/authenticated/{self.bucket}/{key}", headers=self.headers, timeout=60)
        if r.status_code >= 300:
            raise StorageError(f"download_failed:{r.status_code}")
        return r.content

    def copy_to(self, key: str, out) -> None:
        with httpx.stream("GET", f"{self.base}/object/authenticated/{self.bucket}/{key}", headers=self.headers,
                          timeout=120) as r:
            if r.status_code >= 300:
                raise StorageError(f"download_failed:{r.status_code}")
            for chunk in r.iter_bytes(1024 * 1024):
                out.write(chunk)

    def delete(self, key: str) -> None:
        httpx.request("DELETE", f"{self.base}/object/{self.bucket}", json={"prefixes": [key]}, headers=self.headers, timeout=30)

    def signed_url(self, key: str, expires_in: int = 60) -> str | None:
        r = httpx.post(f"{self.base}/object/sign/{self.bucket}/{key}", json={"expiresIn": expires_in},
                       headers=self.headers, timeout=30)
        if r.status_code >= 300:
            raise StorageError(f"sign_failed:{r.status_code}")
        return self.base + r.json()["signedURL"]


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        s = get_settings()
        _storage = (SupabaseStorage(s.supabase_url, s.supabase_service_role_key, s.supabase_bucket)
                    if s.storage_backend == "supabase" else LocalStorage(s.local_storage_path))
    return _storage


def reset_storage():
    global _storage
    _storage = None
