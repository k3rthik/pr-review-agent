from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_engine, get_session
from app.github_events import PullRequestEvent, signature_is_valid
from app.reviews import Base, queue_review


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(get_engine())  # creates missing tables, never changes existing ones
    yield


app = FastAPI(title="PR Review Agent", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook")
async def webhook(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_session)],
    x_github_event: Annotated[str, Header()],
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
    review = await run_in_threadpool(queue_review, session, event)
    if review is None:
        return {"status": "ignored", "reason": "this code already has a review"}
    response.status_code = 202
    return {"status": "accepted", "review": f"{review.repository}#{review.pull_request}"}
