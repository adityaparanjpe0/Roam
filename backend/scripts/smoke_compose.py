"""Exercise Vite → FastAPI → PostgreSQL only inside the disposable smoke stack."""

import os
import re
import sys
from uuid import UUID

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.llm_config import load_llm_settings
from app.core.places_config import load_places_settings
from app.core.routing_config import load_routing_settings
from app.db.session import get_engine
from app.domain.identity import VerifiedIdentity
from app.services.auth import create_login_session
from scripts.compose_dev import ALEMBIC_INI, compose_database_settings
from tests.trip_fixtures import trip_payload


def check_environment() -> None:
    # Compose exec sees the original host URL, not the running server's environment.
    settings = compose_database_settings()
    url = settings.sqlalchemy_url()
    if (
        os.environ.get("APP_ENV") != "test"
        or not re.fullmatch(r"roam_smoke_[a-f0-9]{16}", url.database or "")
        or url.username != "roam_smoke"
    ):
        raise SystemExit("Refusing to run outside the disposable smoke database.")

    forbidden = (
        "TEST_DATABASE_ADMIN_URL",
        "GOOGLE_OIDC_CLIENT_ID",
        "GOOGLE_OIDC_CLIENT_SECRET",
        "GOOGLE_PLACES_API_KEY",
        "GOOGLE_ROUTES_API_KEY",
        "GROQ_API_KEY",
    )
    if any(os.environ.get(key) for key in forbidden):
        raise SystemExit("Unexpected credentials in the smoke backend.")
    modes = (load_places_settings(), load_routing_settings(), load_llm_settings())
    if any(provider.mode != "mock" for provider in modes):
        raise SystemExit("Smoke verification requires offline providers.")
    os.environ["DATABASE_URL"] = settings.database_url.get_secret_value()


def check_stack(phase: str) -> None:
    check_environment()
    head = ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_current_head()
    with get_engine().connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version"))
        assert revision.scalar_one() == head, "Database not at Alembic head"

    headers = {"Host": "127.0.0.1:5173", "Origin": "http://127.0.0.1:5173"}
    with httpx.Client(
        base_url="http://frontend:5173", headers=headers, timeout=5, trust_env=False
    ) as client:
        assert 'id="root"' in client.get("/").raise_for_status().text
        assert client.get("/health").raise_for_status().json() == {"status": "ok"}
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/auth/google/start").status_code == 503
        callback = client.get("/auth/google/callback?code=ROAM_SMOKE_CALLBACK")
        assert callback.status_code == 503

        # Same synthetic identity across both lifetimes. No Google exchange or
        # test-only login endpoint; all HTTP requests still use real session checks.
        identity = VerifiedIdentity(
            "https://accounts.google.com", "smoke", "smoke@example.invalid", "Smoke"
        )
        session = create_login_session(identity, None)
        client.cookies.set("roam_session", session.token)
        client.cookies.set("roam_csrf", session.csrf_token)
        assert client.get("/api/auth/me").status_code == 200
        trips = "/api/v1/trips"
        payload = trip_payload()
        assert client.post(trips, json=payload).status_code == 403
        client.headers["X-CSRF-Token"] = session.csrf_token
        if phase == "create":
            created = client.post(trips, json=payload)
            assert created.status_code == 201
        items = client.get(trips).raise_for_status().json()["items"]
        assert len(items) == 1, "Expected exactly one persisted trip"
        trip_id = UUID(items[0]["id"])
        trip = client.get(f"{trips}/{trip_id}").raise_for_status().json()
        assert trip["destination_label"] == payload["destination_label"]
        assert client.post("/api/auth/logout").status_code == 204
        assert client.get("/api/auth/me").status_code == 401
    print(f"Smoke {phase}: schema, UI, proxy, session, CSRF and saved trip OK.")


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["create"], ["retrieve"]):
        raise SystemExit("Run scripts/verify-compose.sh smoke with assertions enabled.")
    check_stack(sys.argv[1])
