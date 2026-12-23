"""Checks and reads GitHub webhook deliveries."""

import hashlib
import hmac

from pydantic import BaseModel

# The pull request has new code to review only after these actions.
REVIEW_ACTIONS = {"opened", "reopened", "synchronize", "ready_for_review"}


class Commit(BaseModel):
    sha: str


class User(BaseModel):
    type: str


class PullRequest(BaseModel):
    number: int
    title: str
    draft: bool = False
    head: Commit
    user: User


class Repository(BaseModel):
    full_name: str


class PullRequestEvent(BaseModel):
    action: str
    pull_request: PullRequest
    repository: Repository

    def needs_review(self) -> bool:
        if self.pull_request.draft or self.pull_request.user.type == "Bot":
            return False
        return self.action in REVIEW_ACTIONS


def signature_is_valid(body: bytes, header: str | None, secret: str) -> bool:
    """GitHub signs the raw body with the shared secret. Anyone else cannot."""
    if header is None:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    # compare_digest takes the same time for every wrong guess.
    return hmac.compare_digest(expected.encode(), header.encode())
