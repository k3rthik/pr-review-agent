import hashlib
import hmac
import json
import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.database import get_session
from app.main import app
from app.reviews import Base, Review

SECRET = "a-test-secret-for-webhooks"


# CI sets TEST_DATABASE_URL to PostgreSQL. Without it, tests use SQLite in memory.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_DATABASE_URL:
    engine = create_engine(TEST_DATABASE_URL)
else:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )


@pytest.fixture
def session() -> Iterator[Session]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as value:
        yield value


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    settings = Settings(github_webhook_secret=SECRET, database_url="sqlite://")
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def payload(
    action: str = "opened", draft: bool = False, user_type: str = "User", sha: str = "abc"
) -> dict[str, Any]:
    return {
        "action": action,
        "pull_request": {
            "number": 7,
            "title": "Fix login",
            "draft": draft,
            "head": {"sha": sha},
            "user": {"type": user_type},
        },
        "repository": {"full_name": "k3rthik/demo"},
    }


def send(
    client: TestClient,
    data: Any,
    event: str = "pull_request",
    delivery: str = "d1",
    secret: str = SECRET,
) -> Response:
    body = json.dumps(data).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": delivery,
        "X-Hub-Signature-256": signature,
    }
    return client.post("/webhook", content=body, headers=headers)


@pytest.mark.parametrize("action", ["opened", "reopened", "synchronize", "ready_for_review"])
def test_accepts_pull_requests_with_new_code(client: TestClient, action: str) -> None:
    response = send(client, payload(action))
    assert response.status_code == 202
    assert response.json()["review"] == "k3rthik/demo#7"


def test_rejects_a_wrong_secret(client: TestClient) -> None:
    assert send(client, payload(), secret="someone-elses-secret").status_code == 401


def test_rejects_a_missing_signature(client: TestClient) -> None:
    headers = {"X-GitHub-Event": "pull_request", "X-GitHub-Delivery": "d1"}
    assert client.post("/webhook", json=payload(), headers=headers).status_code == 401


@pytest.mark.parametrize(
    ("data", "event"),
    [
        (payload("closed"), "pull_request"),
        (payload(draft=True), "pull_request"),
        ({"zen": "hello"}, "ping"),
    ],
)
def test_ignores_events_without_new_code(client: TestClient, data: Any, event: str) -> None:
    response = send(client, data, event)
    assert (response.status_code, response.json()["status"]) == (200, "ignored")


def test_the_same_code_is_queued_once(client: TestClient, session: Session) -> None:
    assert send(client, payload()).json()["status"] == "accepted"
    repeat = send(client, payload(), delivery="d2")
    assert repeat.json()["reason"] == "this code already has a review"
    assert len(session.scalars(select(Review)).all()) == 1


def test_new_commits_get_a_new_review(client: TestClient, session: Session) -> None:
    send(client, payload(sha="abc"))
    send(client, payload("synchronize", sha="def"))
    assert set(session.scalars(select(Review.head_sha))) == {"abc", "def"}


def test_saves_what_to_review(client: TestClient, session: Session) -> None:
    send(client, payload())
    review = session.scalars(select(Review)).one()
    assert (review.repository, review.pull_request, review.title) == (
        "k3rthik/demo",
        7,
        "Fix login",
    )
    assert review.status == "queued"


def test_ignored_events_are_not_saved(client: TestClient, session: Session) -> None:
    send(client, payload("closed"))
    assert session.scalars(select(Review)).all() == []


def test_rejects_a_broken_payload(client: TestClient) -> None:
    assert send(client, {"action": "opened"}).status_code == 422


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_ignores_pull_requests_from_bots(client: TestClient) -> None:
    response = send(client, payload(user_type="Bot"))
    assert response.json()["status"] == "ignored"
