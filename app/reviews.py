"""Stores the reviews this service has agreed to do."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.github_events import PullRequestEvent


class Base(DeclarativeBase):
    pass


class Review(Base):
    __tablename__ = "reviews"
    # One review per version of the code. The database enforces it, so two webhooks that
    # arrive at the same moment cannot both win.
    __table_args__ = (UniqueConstraint("repository", "pull_request", "head_sha"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    repository: Mapped[str] = mapped_column(String(200))
    pull_request: Mapped[int]
    head_sha: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


def queue_review(session: Session, event: PullRequestEvent) -> Review | None:
    """Save a review. Returns None when this version of the code already has one."""
    review = Review(
        repository=event.repository.full_name,
        pull_request=event.pull_request.number,
        head_sha=event.pull_request.head.sha,
        title=event.pull_request.title[:300],
    )
    session.add(review)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return None
    return review
