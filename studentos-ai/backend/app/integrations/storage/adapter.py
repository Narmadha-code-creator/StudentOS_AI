from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import get_settings
from app.integrations.ai.adapter import IntegrationNotConfiguredError

PRIVATE_BUCKETS = {
    "student-documents",
    "project-files",
    "profile-images",
    "certificates",
}


class StorageAdapter:
    """
    Private file storage adapter backed by Supabase Storage REST API.
    Supports 'local_dev_only' ONLY for local automated tests when explicitly enabled.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def build_object_path(self, user_id: str, ext: str) -> str:
        # Safe randomized object key scoped by user_id to enforce ownership prefix
        return f"{user_id}/{uuid.uuid4().hex}.{ext.lower().lstrip('.')}"

    async def upload(self, bucket: str, object_path: str, content: bytes, content_type: str) -> str:
        if bucket not in PRIVATE_BUCKETS:
            raise ValueError(f"Bucket '{bucket}' is not an approved private bucket.")

        if self.settings.storage_backend == "local_dev_only":
            root = Path(self.settings.local_storage_dir).resolve()
            target = (root / bucket / object_path).resolve()
            if not str(target).startswith(str(root)):
                raise ValueError("Invalid storage path traversal attempt.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            return object_path

        if not self.settings.supabase_url or not self.settings.supabase_secret_key:
            raise IntegrationNotConfiguredError(
                "Supabase Storage is not configured. Set SUPABASE_URL and SUPABASE_SECRET_KEY in backend/.env."
            )

        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{object_path}"
        headers = {
            "Authorization": f"Bearer {self.settings.supabase_secret_key}",
            "apikey": self.settings.supabase_secret_key,
            "Content-Type": content_type,
            "x-upsert": "false",
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, headers=headers, content=content)
            resp.raise_for_status()
        return object_path

    async def download(self, bucket: str, object_path: str) -> bytes:
        if bucket not in PRIVATE_BUCKETS:
            raise ValueError(f"Bucket '{bucket}' is not an approved private bucket.")

        if self.settings.storage_backend == "local_dev_only":
            root = Path(self.settings.local_storage_dir).resolve()
            target = (root / bucket / object_path).resolve()
            if not str(target).startswith(str(root)) or not target.exists():
                raise FileNotFoundError("Stored file not found.")
            return target.read_bytes()

        if not self.settings.supabase_url or not self.settings.supabase_secret_key:
            raise IntegrationNotConfiguredError("Supabase Storage is not configured.")

        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{object_path}"
        headers = {
            "Authorization": f"Bearer {self.settings.supabase_secret_key}",
            "apikey": self.settings.supabase_secret_key,
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.content

    async def delete(self, bucket: str, object_path: str) -> None:
        if self.settings.storage_backend == "local_dev_only":
            root = Path(self.settings.local_storage_dir).resolve()
            target = (root / bucket / object_path).resolve()
            if str(target).startswith(str(root)) and target.exists():
                os.remove(target)
            return

        if not self.settings.supabase_url or not self.settings.supabase_secret_key:
            return

        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}"
        headers = {
            "Authorization": f"Bearer {self.settings.supabase_secret_key}",
            "apikey": self.settings.supabase_secret_key,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.request("DELETE", url, headers=headers, json={"prefixes": [object_path]})

    async def create_signed_url(self, bucket: str, object_path: str, expires_in: int = 900) -> Optional[str]:
        if self.settings.storage_backend == "local_dev_only":
            return None
        if not self.settings.supabase_url or not self.settings.supabase_secret_key:
            return None
        url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/sign/{bucket}/{object_path}"
        headers = {
            "Authorization": f"Bearer {self.settings.supabase_secret_key}",
            "apikey": self.settings.supabase_secret_key,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, json={"expiresIn": expires_in})
            if resp.status_code >= 400:
                return None
            signed = resp.json().get("signedURL")
            if signed:
                return f"{self.settings.supabase_url.rstrip('/')}/storage/v1{signed}"
        return None


storage_adapter = StorageAdapter()
