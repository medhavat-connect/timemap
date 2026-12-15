"""Phase 1 Verification Suite: DB Drivers, Alembic Migrations, Ed25519 CLI/Middleware, and Setup API."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient
import jwt
import pytest
from sqlalchemy import inspect

from app.cli.license_cli import main as cli_main
from app.core.config import get_settings, normalize_async_database_url
from app.core.license import generate_ed25519_keypair, sign_license_key
from app.db.session import build_async_engine, reset_db_state
from app.main import create_app


EXPECTED_14_TABLES = {
    "system_license",
    "system_settings",
    "roles",
    "users",
    "projects",
    "project_assignments",
    "timesheets",
    "timesheet_entries",
    "leave_balances",
    "leave_requests",
    "holidays",
    "api_keys",
    "webhook_subscriptions",
    "audit_logs",
}


def test_database_url_driver_normalization() -> None:
    mysql_url = normalize_async_database_url(
        "mysql+aiomysql://timemap_user:pass@localhost:3306/timemap"
    )
    pg_url = normalize_async_database_url(
        "postgresql+asyncpg://timemap_user:pass@localhost:5432/timemap"
    )
    assert mysql_url.startswith("mysql+aiomysql://")
    assert pg_url.startswith("postgresql+asyncpg://")

    mysql_engine = build_async_engine(mysql_url)
    pg_engine = build_async_engine(pg_url)
    assert mysql_engine.dialect.name == "mysql"
    assert mysql_engine.dialect.driver == "aiomysql"
    assert pg_engine.dialect.name == "postgresql"
    assert pg_engine.dialect.driver == "asyncpg"


@pytest.mark.asyncio
async def test_alembic_initial_migration_creates_all_14_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "timemap_alembic_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    engine = build_async_engine(db_url)
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: (
                alembic_cfg.attributes.__setitem__("connection", sync_conn),
                command.upgrade(alembic_cfg, "head"),
            )
        )

    async with engine.connect() as conn:
        tables = await conn.run_sync(
            lambda sync_conn: set(inspect(sync_conn).get_table_names())
        )
    assert EXPECTED_14_TABLES.issubset(tables)

    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: (
                alembic_cfg.attributes.__setitem__("connection", sync_conn),
                command.downgrade(alembic_cfg, "base"),
            )
        )
    await engine.dispose()


def test_ed25519_license_cli_keygen_sign_and_verify(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    keys_dir = tmp_path / "keys"
    assert cli_main(["keygen", "--out-dir", str(keys_dir)]) == 0
    capsys.readouterr()

    priv_path = keys_dir / "medhavat_ed25519_private.pem"
    pub_path = keys_dir / "medhavat_ed25519_public.pem"
    assert priv_path.is_file() and pub_path.is_file()

    assert (
        cli_main(
            [
                "sign",
                "--private-key",
                str(priv_path),
                "--client-id",
                "client-001",
                "--client-name",
                "Medhavat Demo Client",
                "--max-users",
                "25",
                "--domain",
                "timesheet.clientdomain.com",
                "--days",
                "365",
                "--prefixed",
            ]
        )
        == 0
    )
    signed_token = capsys.readouterr().out.strip()
    assert signed_token.startswith("MLK-")

    # Valid host passes CLI verification
    assert (
        cli_main(
            [
                "verify",
                "--public-key",
                str(pub_path),
                "--key",
                signed_token,
                "--host",
                "timesheet.clientdomain.com",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Unauthorized host fails CLI verification
    assert (
        cli_main(
            [
                "verify",
                "--public-key",
                str(pub_path),
                "--key",
                signed_token,
                "--host",
                "evil.otherdomain.com",
            ]
        )
        == 1
    )


@pytest.mark.asyncio
async def test_setup_endpoints_and_license_middleware_enforcement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private_pem, public_pem = generate_ed25519_keypair()
    db_file = tmp_path / "timemap_api_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    jwt_secret = "a" * 64
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MEDHAVAT_LICENSE_PUBLIC_KEY", public_pem.replace("\n", "\\n"))
    monkeypatch.setenv("APP_URL", "http://localhost:8080")
    monkeypatch.setenv("JWT_SECRET_KEY", jwt_secret)
    monkeypatch.setenv("LICENSE_GRACE_DAYS", "7")
    get_settings.cache_clear()

    engine = build_async_engine(db_url)
    reset_db_state(engine)

    # Run Alembic upgrade head on the test DB
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: (
                alembic_cfg.attributes.__setitem__("connection", sync_conn),
                command.upgrade(alembic_cfg, "head"),
            )
        )

    app = create_app()

    # Add dummy protected routes to exercise middleware enforcement independently of RBAC
    probe_router = APIRouter(prefix="/api/v1")

    @probe_router.get("/_license_probe")
    async def dummy_license_probe():
        return {"items": []}

    app.include_router(probe_router)

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://localhost:8080"
    ) as client:
        # 1. Before setup: status reports is_initialized=False and protected routes return 503
        status_resp = await client.get("/api/v1/setup/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["is_initialized"] is False

        pre_setup_probe = await client.get("/api/v1/_license_probe")
        assert pre_setup_probe.status_code == 503
        assert pre_setup_probe.json()["code"] == "SETUP_REQUIRED"

        # 2. Host-mismatched license rejected during initialize
        wrong_host_key = sign_license_key(
            private_key_pem=private_pem,
            client_id="wrong-host",
            client_name="Wrong Host Co",
            max_users=5,
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
            allowed_domain_or_localhost="timesheet.clientdomain.com",
        )
        bad_init = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": wrong_host_key,
                "super_admin": {
                    "employee_code": "EMP-0001",
                    "full_name": "Arjun Mehta",
                    "email": "admin@acme.local",
                    "password": "StrongPassword123",
                },
            },
        )
        assert bad_init.status_code == 403
        assert bad_init.json()["detail"]["code"] == "LICENSE_HOST_MISMATCH"

        # 3. Valid license with max_users=1 initializes cleanly
        valid_key = sign_license_key(
            private_key_pem=private_pem,
            client_id="acme-local",
            client_name="Acme Technologies Pvt Ltd",
            max_users=1,
            expires_at=datetime.now(timezone.utc) + timedelta(days=365),
            allowed_domain_or_localhost="localhost",
            prefixed=True,
        )
        init_resp = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": valid_key,
                "super_admin": {
                    "employee_code": "EMP-0001",
                    "full_name": "Arjun Mehta",
                    "email": "admin@acme.local",
                    "password": "StrongPassword123",
                },
                "settings": {
                    "company_name": "Acme Technologies",
                    "cycle_type": "FORTNIGHT",
                },
            },
        )
        assert init_resp.status_code == 201, init_resp.text
        init_body = init_resp.json()
        assert init_body["initialized"] is True
        assert init_body["license"]["max_users"] == 1
        assert init_body["license"]["active_users"] == 1
        assert set(init_body["seeded_roles"]) == {
            "Super Admin",
            "Client Admin",
            "Manager",
            "Employee",
        }

        # 4. Re-initialization blocked with 409 Conflict
        dup_resp = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": valid_key,
                "super_admin": {
                    "employee_code": "EMP-0002",
                    "full_name": "Second Admin",
                    "email": "admin2@acme.local",
                    "password": "StrongPassword123",
                },
            },
        )
        assert dup_resp.status_code == 409

        # 5. Setup status now returns is_initialized=True
        post_status = await client.get("/api/v1/setup/status")
        assert post_status.status_code == 200
        assert post_status.json()["is_initialized"] is True
        assert post_status.json()["company_name"] == "Acme Technologies"

        # 6. Protected endpoint succeeds on authorized host & sets status header
        ok_probe = await client.get("/api/v1/_license_probe")
        assert ok_probe.status_code == 200
        assert ok_probe.headers["X-Timemap-License-Status"] == "ACTIVE"

        # 7. Unauthorized Host header blocked by middleware
        spoof_probe = await client.get(
            "/api/v1/_license_probe", headers={"Host": "unauthorized.domain.com"}
        )
        assert spoof_probe.status_code == 403
        assert spoof_probe.json()["code"] == "LICENSE_HOST_MISMATCH"

        # 8. Seat limit enforcement: max_users=1 and 1 active Super Admin exists -> POST /api/v1/users returns 403
        seat_resp = await client.post("/api/v1/users", json={})
        assert seat_resp.status_code == 403
        assert seat_resp.json()["code"] == "LICENSE_SEAT_LIMIT_REACHED"

        # 9. Expiry enforcement: simulate an expired signed key in DB -> non-admin gets 403 Subscription Renewal Required,
        #    while Super Admin Bearer JWT retains access
        from sqlalchemy import select
        from app.db.session import get_session_factory
        from app.models.system import SystemLicense

        expired_issued = datetime.now(timezone.utc) - timedelta(days=400)
        expired_at = datetime.now(timezone.utc) - timedelta(days=30)
        expired_key = sign_license_key(
            private_key_pem=private_pem,
            client_id="acme-local",
            client_name="Acme Technologies Pvt Ltd",
            max_users=10,
            issued_at=expired_issued,
            expires_at=expired_at,
            allowed_domain_or_localhost="localhost",
        )
        async with get_session_factory()() as session:
            lic = (await session.execute(select(SystemLicense))).scalar_one()
            lic.license_key = expired_key
            await session.commit()

        non_admin_resp = await client.get("/api/v1/_license_probe")
        assert non_admin_resp.status_code == 403
        assert non_admin_resp.json()["code"] == "SUBSCRIPTION_RENEWAL_REQUIRED"
        assert non_admin_resp.json()["detail"] == "Subscription Renewal Required"

        admin_jwt = jwt.encode(
            {
                "sub": init_body["super_admin_id"],
                "role": "SUPER_ADMIN",
                "is_super_admin": True,
            },
            jwt_secret,
            algorithm="HS256",
        )
        admin_resp = await client.get(
            "/api/v1/_license_probe",
            headers={"Authorization": f"Bearer {admin_jwt}"},
        )
        assert admin_resp.status_code == 200
        assert admin_resp.headers["X-Timemap-License-Status"] == "EXPIRED"

    await engine.dispose()
    reset_db_state(None)
    get_settings.cache_clear()
