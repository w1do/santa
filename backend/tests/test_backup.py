import json
import os
import sys
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from santa.backup.crypto import BackupCipher
from santa.backup.errors import BackupError
from santa.backup.manifest import (
    BackupManifest,
    backup_name,
    data_filename,
    manifest_filename,
    sha256_hex,
    validate_backup_name,
)
from santa.backup.rotation import rotation_plan
from santa.backup.schedule import (
    heartbeat_fresh,
    is_due,
    parse_schedule,
    read_last_run,
    run_daemon,
    touch_heartbeat,
    write_last_run,
)
from santa.backup.service import BackupService
from santa.backup.storage import BackupStorageSet, LocalBackupStorage, S3BackupStorage
from santa.core.scopes import normalize_scopes, scope_allows
from santa.settings import BackupSettings, Settings, is_weak_backup_key

BACKUP_KEY = "backup-test-key-0123456789abcdef-0123456789"
FAKE_DUMP = b"PGDMP-fake-dump-payload"


def make_settings(tmp_path: Path, **backup_overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "dir": str(tmp_path / "backups"),
        "key": SecretStr(BACKUP_KEY),
        "enabled": True,
    }
    values.update(backup_overrides)
    return Settings(
        _env_file=None,
        env="dev",
        mcp_token="test-mcp-token-0123456789",
        database_url="postgresql+asyncpg://santa:santa@localhost:5440/santa",
        backup=BackupSettings(**values),
    )


def make_manifest(name: str, created_at: datetime, data: bytes = b"x") -> BackupManifest:
    encrypted = BackupCipher(BACKUP_KEY).encrypt(data)
    return BackupManifest(
        name=name,
        created_at=created_at,
        data_file=data_filename(name),
        manifest_file=manifest_filename(name),
        encrypted_sha256=sha256_hex(encrypted),
        plaintext_sha256=sha256_hex(data),
        size_bytes=len(data),
        encrypted_size_bytes=len(encrypted),
        database="santa",
    )


def install_fake_tool(directory: Path, name: str, body: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(f"#!{sys.executable}\n{textwrap.dedent(body)}", encoding="utf-8")
    path.chmod(0o755)


def install_fake_pg_dump(directory: Path) -> None:
    install_fake_tool(
        directory,
        "pg_dump",
        """
        import sys

        output = sys.argv[sys.argv.index("-f") + 1]
        with open(output, "wb") as handle:
            handle.write(b"PGDMP-fake-dump-payload")
        """,
    )


def test_cipher_roundtrip_and_wrong_key(tmp_path: Path) -> None:
    cipher = BackupCipher(BACKUP_KEY)
    encrypted = cipher.encrypt(FAKE_DUMP)
    assert encrypted != FAKE_DUMP
    assert cipher.decrypt(encrypted) == FAKE_DUMP
    other = BackupCipher("another-strong-key-0123456789abcdef-0123")
    with pytest.raises(ValueError):
        other.decrypt(encrypted)
    with pytest.raises(ValueError):
        BackupCipher("")


def test_manifest_roundtrip_and_validation() -> None:
    now = datetime(2026, 12, 19, 21, 0, tzinfo=UTC)
    manifest = make_manifest(backup_name(now), now, FAKE_DUMP)
    restored = BackupManifest.from_json(manifest.to_json())
    assert restored == manifest
    assert restored.created_at.tzinfo is UTC
    assert manifest.name == "santa-20261219T210000Z"
    with pytest.raises(BackupError):
        BackupManifest.from_json(b"{not-json")
    with pytest.raises(ValidationError):
        make_manifest("../escape", now)
    with pytest.raises(BackupError):
        validate_backup_name("bad/name")
    with pytest.raises(ValueError):
        BackupManifest(
            name="santa-1",
            created_at=datetime(2026, 12, 19),
            data_file="santa-1.dump.enc",
            manifest_file="santa-1.manifest.json",
            encrypted_sha256="bad",
            plaintext_sha256="bad",
            size_bytes=1,
            encrypted_size_bytes=1,
            database="santa",
        )


def test_rotation_keeps_latest_per_period() -> None:
    base = datetime(2026, 11, 1, tzinfo=UTC)
    manifests = [make_manifest(f"santa-{index:03d}", base + timedelta(days=index)) for index in range(10)]
    kept, removed = rotation_plan(manifests, keep_daily=2, keep_weekly=1, keep_monthly=1)
    assert {manifest.name for manifest in kept} == {"santa-008", "santa-009"}
    assert {manifest.name for manifest in removed} == {f"santa-{index:03d}" for index in range(8)}
    kept_all, removed_all = rotation_plan(manifests, keep_daily=100, keep_weekly=100, keep_monthly=100)
    assert len(kept_all) == len(manifests)
    assert removed_all == []
    kept_none, removed_none = rotation_plan(manifests, keep_daily=0, keep_weekly=0, keep_monthly=0)
    assert kept_none == []
    assert len(removed_none) == len(manifests)
    monthly = [
        make_manifest("santa-sep", datetime(2026, 9, 10, tzinfo=UTC)),
        make_manifest("santa-oct-early", datetime(2026, 10, 1, tzinfo=UTC)),
        make_manifest("santa-oct-late", datetime(2026, 10, 31, tzinfo=UTC)),
        make_manifest("santa-nov", datetime(2026, 11, 15, tzinfo=UTC)),
    ]
    kept_monthly, removed_monthly = rotation_plan(monthly, keep_daily=0, keep_weekly=0, keep_monthly=2)
    assert {manifest.name for manifest in kept_monthly} == {"santa-oct-late", "santa-nov"}
    assert [manifest.name for manifest in removed_monthly] == ["santa-oct-early", "santa-sep"]


def test_local_storage_roundtrip(tmp_path: Path) -> None:
    storage = LocalBackupStorage(tmp_path / "backups")
    now = datetime(2026, 12, 19, tzinfo=UTC)
    manifest = make_manifest("santa-20261219T000000Z", now)
    storage.write(manifest, b"encrypted")
    assert storage.exists(manifest.name)
    assert storage.read_manifest(manifest.name) == manifest
    assert storage.read_data(manifest.name) == b"encrypted"
    assert [item.name for item in storage.list_manifests()] == [manifest.name]
    (tmp_path / "backups" / manifest_filename("broken")).write_text("{bad", encoding="utf-8")
    assert [item.name for item in storage.list_manifests()] == [manifest.name]
    storage.delete(manifest.name)
    assert not storage.exists(manifest.name)
    with pytest.raises(BackupError) as missing:
        storage.read_data(manifest.name)
    assert missing.value.code == "not_found"


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.strip("/")
        parts = path.split("/", 1)
        bucket = parts[0]
        key = parts[1] if len(parts) > 1 else ""
        assert bucket == "santa-backups"
        if request.method == "PUT":
            self.objects[key] = request.read()
            return httpx.Response(200)
        if request.method == "DELETE":
            if key not in self.objects:
                return httpx.Response(404)
            del self.objects[key]
            return httpx.Response(204)
        if request.method == "GET" and key:
            if key not in self.objects:
                return httpx.Response(404)
            return httpx.Response(200, content=self.objects[key])
        if request.method == "GET":
            keys = "".join(f"<Contents><Key>{name}</Key></Contents>" for name in sorted(self.objects))
            text = f"<ListBucketResult>{keys}<IsTruncated>false</IsTruncated></ListBucketResult>"
            return httpx.Response(200, content=text.encode("utf-8"))
        return httpx.Response(400)


def test_s3_storage_signs_requests_and_lists(tmp_path: Path) -> None:
    fake = FakeS3()
    storage = S3BackupStorage(
        endpoint="https://s3.example.test",
        bucket="santa-backups",
        access_key="access-key",
        secret_key="secret-key-value",
        transport=httpx.MockTransport(fake),
    )
    now = datetime(2026, 12, 19, tzinfo=UTC)
    manifest = make_manifest("santa-20261219T000000Z", now)
    storage.write(manifest, b"encrypted-payload")
    assert storage.exists(manifest.name)
    assert storage.read_manifest(manifest.name) == manifest
    assert storage.read_data(manifest.name) == b"encrypted-payload"
    assert [item.name for item in storage.list_manifests()] == [manifest.name]
    assert all(request.headers["Authorization"].startswith("AWS4-HMAC-SHA256") for request in fake.requests)
    assert all("secret-key-value" not in str(request.headers) for request in fake.requests)
    assert all("secret-key-value" not in str(request.url) for request in fake.requests)
    storage.delete(manifest.name)
    assert not storage.exists(manifest.name)
    storage.close()


def test_s3_storage_reports_errors(tmp_path: Path) -> None:
    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    storage = S3BackupStorage(
        endpoint="https://s3.example.test",
        bucket="santa-backups",
        access_key="access-key",
        secret_key="secret-key-value",
        transport=httpx.MockTransport(failing),
    )
    with pytest.raises(BackupError) as error:
        storage.write(make_manifest("santa-1", datetime(2026, 12, 19, tzinfo=UTC)), b"x")
    assert error.value.code == "backup_failed"
    with pytest.raises(ValueError):
        S3BackupStorage(endpoint="ftp://bad", bucket="b", access_key="a", secret_key="s")


def test_storage_set_merges_local_and_remote(tmp_path: Path) -> None:
    fake = FakeS3()
    remote = S3BackupStorage(
        endpoint="https://s3.example.test",
        bucket="santa-backups",
        access_key="access-key",
        secret_key="secret-key-value",
        transport=httpx.MockTransport(fake),
    )
    local = LocalBackupStorage(tmp_path / "backups")
    storage = BackupStorageSet(local, remote)
    now = datetime(2026, 12, 19, tzinfo=UTC)
    remote_manifest = make_manifest("santa-remote", now)
    remote.write(remote_manifest, b"encrypted")
    local_manifest = make_manifest("santa-local", now + timedelta(hours=1))
    storage.write(local_manifest, b"encrypted")
    assert {item.name for item in storage.list_manifests()} == {"santa-remote", "santa-local"}
    assert storage.read_manifest("santa-remote").name == "santa-remote"
    assert storage.exists("santa-remote")
    storage.delete("santa-remote")
    assert not storage.exists("santa-remote")


def test_backup_settings_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SANTA_BACKUP_DIR", "/tmp/from-env")
    monkeypatch.setenv("SANTA_BACKUP_KEEP_DAILY", "5")
    loaded = BackupSettings()
    assert loaded.dir == "/tmp/from-env"
    assert loaded.keep_daily == 5
    assert is_weak_backup_key("short")
    assert is_weak_backup_key("x" * 40)
    assert is_weak_backup_key("change-me-" + "a" * 40)
    assert not is_weak_backup_key(BACKUP_KEY)
    with pytest.raises(ValidationError):
        BackupSettings(schedule="25:00")
    with pytest.raises(ValidationError):
        BackupSettings(s3_endpoint="https://s3.example.test")
    full = BackupSettings(
        s3_endpoint="https://s3.example.test",
        s3_bucket="bucket",
        s3_access_key=SecretStr("key"),
        s3_secret_key=SecretStr("secret"),
    )
    assert full.s3_bucket == "bucket"


def test_prod_settings_require_strong_backup_key() -> None:
    from test_ratelimit import prod_settings

    valid = prod_settings(backup=BackupSettings(enabled=True, key=SecretStr(BACKUP_KEY)))
    assert valid.backup.key is not None
    assert valid.backup.key.get_secret_value() == BACKUP_KEY
    disabled = prod_settings(backup=BackupSettings(enabled=False))
    assert disabled.backup.enabled is False
    with pytest.raises(ValidationError):
        prod_settings(backup=BackupSettings(enabled=True, key=None))
    with pytest.raises(ValidationError):
        prod_settings(backup=BackupSettings(enabled=True, key=SecretStr("weak-key")))
    with pytest.raises(ValidationError):
        prod_settings(backup=BackupSettings(enabled=True, key=SecretStr("x" * 40)))


def test_service_create_writes_encrypted_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_dir = tmp_path / "bin"
    install_fake_pg_dump(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    settings = make_settings(tmp_path)
    service = BackupService(settings)
    first = service.create()
    second = service.create()
    assert first.name != second.name
    assert first.database == "santa"
    assert first.plaintext_sha256 == sha256_hex(FAKE_DUMP)
    assert first.size_bytes == len(FAKE_DUMP)
    directory = Path(settings.backup.dir)
    encrypted = (directory / data_filename(first.name)).read_bytes()
    assert BackupCipher(BACKUP_KEY).decrypt(encrypted) == FAKE_DUMP
    assert [item.name for item in service.list_backups()] == [second.name, first.name]
    assert service.latest().name == second.name


def test_service_requires_key_and_pg_dump(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = BackupService(make_settings(tmp_path, key=None))
    with pytest.raises(BackupError) as missing_key:
        service.create()
    assert missing_key.value.code == "backup_not_configured"
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    service = BackupService(make_settings(tmp_path))
    with pytest.raises(BackupError) as missing_tool:
        service.create()
    assert missing_tool.value.code == "backup_failed"
    with pytest.raises(BackupError):
        service.verify("santa-missing")


def test_service_detects_tampered_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "bin"
    install_fake_pg_dump(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    settings = make_settings(tmp_path)
    service = BackupService(settings)
    manifest = service.create()
    data_path = Path(settings.backup.dir) / data_filename(manifest.name)
    data_path.write_bytes(b"tampered")
    with pytest.raises(BackupError) as corrupted:
        service.verify(manifest.name)
    assert corrupted.value.code == "backup_corrupted"


def test_service_restore_refuses_live_database_without_force(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_dir = tmp_path / "bin"
    install_fake_pg_dump(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    settings = make_settings(tmp_path)
    service = BackupService(settings)
    manifest = service.create()
    with pytest.raises(BackupError) as refused:
        service.restore(manifest.name, target_database="santa")
    assert refused.value.code == "confirmation_required"
    with pytest.raises(BackupError) as invalid:
        service.restore(manifest.name, target_database="bad-name; drop")
    assert invalid.value.code == "validation_failed"


def test_service_rotate_deletes_expired_backups(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, keep_daily=1, keep_weekly=1, keep_monthly=1)
    service = BackupService(settings)
    base = datetime(2026, 10, 1, tzinfo=UTC)
    for index in range(40):
        moment = base + timedelta(days=index)
        name = f"santa-{moment.strftime('%Y%m%dT%H%M%SZ')}"
        manifest = make_manifest(name, moment)
        service.storage.write(manifest, b"encrypted")
    result = service.rotate()
    assert len(result["kept"]) == 1
    assert len(result["removed"]) == 39
    remaining = [manifest.name for manifest in service.list_backups()]
    assert remaining == result["kept"]


def test_scope_backup_manage_is_required() -> None:
    assert normalize_scopes(["backup.manage"]) == frozenset({"backup.manage"})
    assert scope_allows("backup_create", frozenset({"backup.manage"}))
    assert scope_allows("backup_list", frozenset({"backup.manage"}))
    assert scope_allows("backup_restore", frozenset({"backup.manage"}))
    assert not scope_allows("backup_create", frozenset({"content.read"}))
    assert scope_allows("backup_create", normalize_scopes(["admin"]))


def test_schedule_parsing_and_due(tmp_path: Path) -> None:
    schedule = parse_schedule("03:30")
    assert is_due(datetime(2026, 12, 19, 3, 30, tzinfo=UTC), schedule, None)
    assert not is_due(datetime(2026, 12, 19, 3, 29, tzinfo=UTC), schedule, None)
    assert not is_due(datetime(2026, 12, 19, 4, 0, tzinfo=UTC), schedule, "2026-12-19")
    with pytest.raises(ValueError):
        parse_schedule("3:30")
    directory = tmp_path / "backups"
    touch_heartbeat(directory)
    assert heartbeat_fresh(directory)
    assert read_last_run(directory) is None
    write_last_run(directory, "2026-12-19")
    assert read_last_run(directory) == "2026-12-19"
    old = datetime(2020, 1, 1, tzinfo=UTC).timestamp()
    os.utime(directory / ".heartbeat", (old, old))
    assert not heartbeat_fresh(directory)


class FakeDaemonService:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.created = 0
        self.rotated = 0

    def create(self) -> BackupManifest:
        self.created += 1
        if self.fail:
            raise BackupError("backup_failed", "Сбой")
        return make_manifest("santa-20261219T033000Z", datetime(2026, 12, 19, 3, 30, tzinfo=UTC))

    def rotate(self) -> dict[str, Any]:
        self.rotated += 1
        return {"kept": [], "removed": []}


def test_daemon_runs_once_per_day(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, schedule="03:30")
    fake = FakeDaemonService()
    run_daemon(
        settings,
        service=fake,  # type: ignore[arg-type]
        sleep=lambda _: None,
        clock=lambda: datetime(2026, 12, 19, 4, 0, tzinfo=UTC),
        iterations=2,
    )
    assert fake.created == 1
    assert fake.rotated == 1
    assert read_last_run(tmp_path / "backups") == "2026-12-19"
    assert heartbeat_fresh(tmp_path / "backups")
    failing = FakeDaemonService(fail=True)
    run_daemon(
        settings,
        service=failing,  # type: ignore[arg-type]
        sleep=lambda _: None,
        clock=lambda: datetime(2026, 12, 20, 4, 0, tzinfo=UTC),
        iterations=1,
    )
    assert failing.created == 1
    assert read_last_run(tmp_path / "backups") == "2026-12-20"
    disabled = make_settings(tmp_path, enabled=False)
    with pytest.raises(BackupError):
        run_daemon(disabled, service=fake, sleep=lambda _: None, iterations=1)  # type: ignore[arg-type]


def test_cli_list_create_rotate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from santa.backup.cli import main

    bin_dir = tmp_path / "bin"
    install_fake_pg_dump(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("SANTA_ENV", "dev")
    monkeypatch.setenv("SANTA_MCP_TOKEN", "test-mcp-token-0123456789")
    monkeypatch.setenv("SANTA_DATABASE_URL", "postgresql+asyncpg://santa:santa@localhost:5440/santa")
    monkeypatch.setenv("SANTA_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("SANTA_BACKUP_KEY", BACKUP_KEY)
    assert main(["list"]) == 0
    assert json.loads(capsys.readouterr().out) == {"backups": []}
    assert main(["create"]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["name"].startswith("santa-")
    assert main(["list"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [item["name"] for item in listed["backups"]] == [created["name"]]
    assert main(["rotate", "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["dry_run"] is True
    assert plan["removed"] == []
    assert main(["rotate"]) == 0
    assert json.loads(capsys.readouterr().out)["kept"] == [created["name"]]


def test_cli_errors_and_health(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from santa.backup.cli import main

    monkeypatch.setenv("SANTA_ENV", "dev")
    monkeypatch.setenv("SANTA_MCP_TOKEN", "test-mcp-token-0123456789")
    monkeypatch.setenv("SANTA_DATABASE_URL", "postgresql+asyncpg://santa:santa@localhost:5440/santa")
    monkeypatch.setenv("SANTA_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("SANTA_BACKUP_KEY", BACKUP_KEY)
    assert main(["verify", "santa-missing"]) == 1
    assert "не найдена" in capsys.readouterr().err
    assert main(["restore", "santa-missing"]) == 1
    assert "не найдена" in capsys.readouterr().err
    monkeypatch.setenv("SANTA_BACKUP_SCHEDULE", "bad")
    assert main(["list"]) == 1
    assert "Ошибка конфигурации" in capsys.readouterr().err
    monkeypatch.setenv("SANTA_BACKUP_SCHEDULE", "03:30")
    assert main(["health"]) == 1
    touch_heartbeat(tmp_path / "backups")
    assert main(["health"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


@pytest.mark.asyncio
async def test_mcp_backup_tools_scoped_and_confirm(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import socket

    import uvicorn
    from conftest import build_settings, create_test_app, reset_schema
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from mcp.types import CallToolResult
    from sqlalchemy import select

    from santa.models import AuditLog

    def tool_json(result: CallToolResult) -> Any:
        for block in result.content:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    continue
        raise AssertionError("В ответе инструмента нет JSON")

    bin_dir = tmp_path / "bin"
    install_fake_pg_dump(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    settings = build_settings()
    settings.backup = BackupSettings(enabled=True, dir=str(tmp_path / "backups"), key=SecretStr(BACKUP_KEY))
    token = "backup-token-0123456789"
    settings.mcp_token = None
    settings.mcp_tokens = [f"{token}:backup.manage"]
    await reset_schema(settings)
    application = create_test_app(settings)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])
    async with application.router.lifespan_context(application):
        server = uvicorn.Server(
            uvicorn.Config(application, host="127.0.0.1", port=port, lifespan="off", log_level="warning")
        )
        task = asyncio.create_task(server.serve())
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.05)
        try:
            url = f"http://127.0.0.1:{port}/mcp"
            async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as mcp_http:
                transport = streamable_http_client(url, http_client=mcp_http)
                async with transport as (read, write, _):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        names = {tool.name for tool in (await session.list_tools()).tools}
                        assert {"backup_create", "backup_list", "backup_restore"} <= names
                        created = tool_json(await session.call_tool("backup_create", {}))
                        assert created["name"].startswith("santa-")
                        listed = tool_json(await session.call_tool("backup_list", {}))
                        assert listed["backups"][0]["name"] == created["name"]
                        refused = await session.call_tool("backup_restore", {"name": created["name"]})
                        assert refused.isError is True
                        assert "confirmation_required" in str(refused.content)
            async with application.state.ctx.session_factory() as db:
                entries = list((await db.scalars(select(AuditLog).where(AuditLog.action == "mcp.backup_create"))).all())
                assert entries
        finally:
            server.should_exit = True
            await task
