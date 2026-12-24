# PR Review Agent

An agent that will review GitHub pull requests: read the change, run the tests, and comment on bugs.

**Status:** early. Today it receives GitHub webhooks, checks their signature, skips bots and events with no new code, and saves one review per version of the code in PostgreSQL. It does not review code yet.

## Run it

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Docker.

```bash
uv sync
docker compose up -d
cp .env.example .env   # then set GITHUB_WEBHOOK_SECRET, see the comment in the file
uv run uvicorn app.main:app --reload
```

Open http://localhost:8000/docs.

## Test it

```bash
uv run pytest
uv run ruff check .
uv run mypy
```

## Plan

- [x] Receive and verify webhooks
- [x] Save reviews in PostgreSQL
- [ ] Run them in a background worker
- [ ] Read the pull request diff
- [ ] Find bugs with a LangGraph agent
- [ ] Run tests in a sandbox
- [ ] Comment on the pull request
- [ ] Measure how many known bugs it finds
