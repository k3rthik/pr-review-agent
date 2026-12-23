import hashlib
import hmac
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.config import Settings, get_settings
from app.main import RecentDeliveries, app, deliveries

SECRET = "a-test-secret-for-webhooks"


@pytest.fixture
def client() -> Iterator[TestClient]:
    app.dependency_overrides[get_settings] = lambda: Settings(github_webhook_secret=SECRET)
    deliveries.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


def payload(action: str = "opened", draft: bool = False, user_type: str = "User") -> dict[str, Any]:
    return {
        "action": action,
        "pull_request": {
            "number": 7,
            "title": "Fix login",
            "draft": draft,
            "head": {"sha": "abc"},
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


def test_a_repeated_delivery_runs_once(client: TestClient) -> None:
    assert send(client, payload()).json()["status"] == "accepted"
    assert send(client, payload()).json()["reason"] == "duplicate delivery"


def test_rejects_a_broken_payload(client: TestClient) -> None:
    assert send(client, {"action": "opened"}).status_code == 422


def test_old_deliveries_are_forgotten() -> None:
    recent = RecentDeliveries(limit=2)
    assert [recent.is_new(x) for x in ("a", "b", "c", "a")] == [True, True, True, True]


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_ignores_pull_requests_from_bots(client: TestClient) -> None:
    response = send(client, payload(user_type="Bot"))
    assert response.json()["status"] == "ignored"
