import hashlib
import hmac
import os
import tempfile
import urllib.parse
import xml.etree.ElementTree as ElementTree
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import httpx

from santa.backup.errors import BackupError, backup_failed, backup_not_found
from santa.backup.manifest import (
    BackupManifest,
    data_filename,
    manifest_filename,
    validate_backup_name,
)
from santa.settings import BackupSettings


class BackupStorage(Protocol):
    def write(self, manifest: BackupManifest, data: bytes) -> None: ...

    def read_manifest(self, name: str) -> BackupManifest: ...

    def read_data(self, name: str) -> bytes: ...

    def list_manifests(self) -> list[BackupManifest]: ...

    def delete(self, name: str) -> None: ...

    def exists(self, name: str) -> bool: ...


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


class LocalBackupStorage:
    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)

    def _data_path(self, name: str) -> Path:
        return self.directory / data_filename(name)

    def _manifest_path(self, name: str) -> Path:
        return self.directory / manifest_filename(name)

    def write(self, manifest: BackupManifest, data: bytes) -> None:
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        _write_atomic(self._data_path(manifest.name), data)
        _write_atomic(self._manifest_path(manifest.name), manifest.to_json())

    def read_manifest(self, name: str) -> BackupManifest:
        validate_backup_name(name)
        path = self._manifest_path(name)
        if not path.is_file():
            raise backup_not_found(name)
        return BackupManifest.from_json(path.read_bytes())

    def read_data(self, name: str) -> bytes:
        validate_backup_name(name)
        path = self._data_path(name)
        if not path.is_file():
            raise backup_not_found(name)
        return path.read_bytes()

    def list_manifests(self) -> list[BackupManifest]:
        if not self.directory.is_dir():
            return []
        manifests: list[BackupManifest] = []
        for path in sorted(self.directory.glob(f"*{manifest_filename('')}")):
            try:
                manifests.append(BackupManifest.from_json(path.read_bytes()))
            except BackupError:
                continue
        return manifests

    def delete(self, name: str) -> None:
        validate_backup_name(name)
        for path in (self._data_path(name), self._manifest_path(name)):
            if path.is_file():
                path.unlink()

    def exists(self, name: str) -> bool:
        validate_backup_name(name)
        return self._manifest_path(name).is_file() and self._data_path(name).is_file()


def _sign(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def _quote(value: str) -> str:
    return urllib.parse.quote(value, safe="-_.~")


class S3BackupStorage:
    def __init__(
        self,
        endpoint: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        region: str = "us-east-1",
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        parsed = urllib.parse.urlsplit(endpoint.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("SANTA_BACKUP_S3_ENDPOINT должен быть URL http(s)")
        self._scheme = parsed.scheme
        self._host = parsed.netloc
        self._base_path = parsed.path.rstrip("/")
        self._bucket = bucket
        self._access_key = access_key
        self._secret_key = secret_key
        self._region = region
        self._client = httpx.Client(timeout=timeout, transport=transport)

    def close(self) -> None:
        self._client.close()

    def _object_path(self, key: str) -> str:
        path = f"{self._base_path}/{_quote(self._bucket)}/{_quote(key)}"
        return path if path.startswith("/") else f"/{path}"

    def _request(
        self,
        method: str,
        key: str = "",
        query: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> httpx.Response:
        path = self._object_path(key) if key else self._object_path("").rstrip("/")
        params = query or {}
        canonical_query = "&".join(f"{_quote(name)}={_quote(value)}" for name, value in sorted(params.items()))
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        datestamp = now.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(body).hexdigest()
        canonical_headers = f"host:{self._host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n"
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join([method, path, canonical_query, canonical_headers, signed_headers, payload_hash])
        scope = f"{datestamp}/{self._region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signing_key = _sign(
            _sign(_sign(_sign(f"AWS4{self._secret_key}".encode(), datestamp), self._region), "s3"),
            "aws4_request",
        )
        signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        authorization = (
            f"AWS4-HMAC-SHA256 Credential={self._access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        url = f"{self._scheme}://{self._host}{path}"
        if canonical_query:
            url = f"{url}?{canonical_query}"
        headers = {
            "Host": self._host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
            "Authorization": authorization,
        }
        try:
            return self._client.request(method, url, content=body, headers=headers)
        except httpx.HTTPError as error:
            raise backup_failed("S3-хранилище недоступно", {"error": type(error).__name__}) from error

    def _ensure_ok(self, response: httpx.Response, action: str, key: str) -> None:
        if response.status_code >= 300:
            raise backup_failed(
                f"S3-хранилище отклонило {action}",
                {"status": response.status_code, "object": key},
            )

    def write(self, manifest: BackupManifest, data: bytes) -> None:
        data_response = self._request("PUT", data_filename(manifest.name), body=data)
        self._ensure_ok(data_response, "загрузку дампа", manifest.name)
        manifest_response = self._request("PUT", manifest_filename(manifest.name), body=manifest.to_json())
        self._ensure_ok(manifest_response, "загрузку манифеста", manifest.name)

    def read_manifest(self, name: str) -> BackupManifest:
        validate_backup_name(name)
        response = self._request("GET", manifest_filename(name))
        if response.status_code == 404:
            raise backup_not_found(name)
        self._ensure_ok(response, "чтение манифеста", name)
        return BackupManifest.from_json(response.content)

    def read_data(self, name: str) -> bytes:
        validate_backup_name(name)
        response = self._request("GET", data_filename(name))
        if response.status_code == 404:
            raise backup_not_found(name)
        self._ensure_ok(response, "чтение дампа", name)
        return response.content

    def list_manifests(self) -> list[BackupManifest]:
        keys: list[str] = []
        token: str | None = None
        while True:
            query = {"list-type": "2"}
            if token:
                query["continuation-token"] = token
            response = self._request("GET", query=query)
            self._ensure_ok(response, "список объектов", self._bucket)
            root = ElementTree.fromstring(response.content)
            for element in root.iter():
                if _local_name(element.tag) != "Contents":
                    continue
                for child in element:
                    if _local_name(child.tag) == "Key" and child.text:
                        keys.append(child.text)
            truncated = False
            next_token: str | None = None
            for element in root.iter():
                name = _local_name(element.tag)
                if name == "IsTruncated" and element.text and element.text.lower() == "true":
                    truncated = True
                if name == "NextContinuationToken" and element.text:
                    next_token = element.text
            if not truncated or not next_token:
                break
            token = next_token
        manifests: list[BackupManifest] = []
        for key in keys:
            if not key.endswith(manifest_filename("")):
                continue
            name = key.removesuffix(manifest_filename(""))
            if not name or "/" in name:
                continue
            try:
                manifests.append(self.read_manifest(name))
            except BackupError:
                continue
        return manifests

    def delete(self, name: str) -> None:
        validate_backup_name(name)
        for key in (data_filename(name), manifest_filename(name)):
            response = self._request("DELETE", key)
            if response.status_code == 404:
                continue
            self._ensure_ok(response, "удаление объекта", name)

    def exists(self, name: str) -> bool:
        validate_backup_name(name)
        try:
            self.read_manifest(name)
        except BackupError as error:
            if error.code == "not_found":
                return False
            raise
        return True


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class BackupStorageSet:
    def __init__(self, local: LocalBackupStorage, remote: S3BackupStorage | None = None) -> None:
        self.local = local
        self.remote = remote

    def write(self, manifest: BackupManifest, data: bytes) -> None:
        self.local.write(manifest, data)
        if self.remote is not None:
            self.remote.write(manifest, data)

    def read_manifest(self, name: str) -> BackupManifest:
        try:
            return self.local.read_manifest(name)
        except BackupError as error:
            if self.remote is None or error.code != "not_found":
                raise
            return self.remote.read_manifest(name)

    def read_data(self, name: str) -> bytes:
        try:
            return self.local.read_data(name)
        except BackupError as error:
            if self.remote is None or error.code != "not_found":
                raise
            return self.remote.read_data(name)

    def list_manifests(self) -> list[BackupManifest]:
        combined: dict[str, BackupManifest] = {}
        if self.remote is not None:
            for manifest in self.remote.list_manifests():
                combined[manifest.name] = manifest
        for manifest in self.local.list_manifests():
            combined[manifest.name] = manifest
        return list(combined.values())

    def delete(self, name: str) -> None:
        self.local.delete(name)
        if self.remote is not None:
            self.remote.delete(name)

    def exists(self, name: str) -> bool:
        if self.local.exists(name):
            return True
        return self.remote.exists(name) if self.remote is not None else False


def build_storage(config: BackupSettings) -> BackupStorageSet:
    local = LocalBackupStorage(config.dir)
    remote: S3BackupStorage | None = None
    if (
        config.s3_endpoint
        and config.s3_bucket
        and config.s3_access_key is not None
        and config.s3_secret_key is not None
    ):
        remote = S3BackupStorage(
            endpoint=config.s3_endpoint,
            bucket=config.s3_bucket,
            access_key=config.s3_access_key.get_secret_value(),
            secret_key=config.s3_secret_key.get_secret_value(),
            region=config.s3_region,
        )
    return BackupStorageSet(local, remote)
