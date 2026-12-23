from collections import OrderedDict
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.github_events import PullRequestEvent, signature_is_valid

app = FastAPI(title="PR Review Agent")


class RecentDeliveries:
    """Remembers delivery ids, so a repeated webhook starts one review and not two.

    Day 2 moves this to PostgreSQL. In memory, a restart forgets everything.
    """

    def __init__(self, limit: int = 1000) -> None:
        self._ids: OrderedDict[str, None] = OrderedDict()
        self._limit = limit

    def is_new(self, delivery_id: str) -> bool:
        if delivery_id in self._ids:
            return False
        self._ids[delivery_id] = None
        if len(self._ids) > self._limit:
            self._ids.popitem(last=False)
        return True

    def clear(self) -> None:
        self._ids.clear()


deliveries = RecentDeliveries()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook")
async def webhook(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    x_github_event: Annotated[str, Header()],
    x_github_delivery: Annotated[str, Header()],
    x_hub_signature_256: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    body = await request.body()
    secret = settings.github_webhook_secret.get_secret_value()
    if not signature_is_valid(body, x_hub_signature_256, secret):
        raise HTTPException(401, "Invalid signature")
    if x_github_event != "pull_request":
        return {"status": "ignored", "reason": "not a pull request event"}
    try:
        event = PullRequestEvent.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, "Unexpected payload") from exc
    if not event.needs_review():
        return {"status": "ignored", "reason": "nothing new to review"}
    if not deliveries.is_new(x_github_delivery):
        return {"status": "ignored", "reason": "duplicate delivery"}
    response.status_code = 202
    review = f"{event.repository.full_name}#{event.pull_request.number}"
    return {"status": "accepted", "review": review}
