# PR Review Agent

An agent that will review GitHub pull requests: read the change, run the tests, and comment on bugs.

**Status:** early. Today it receives GitHub webhooks, checks their signature, skips events with no new code and ignores repeated deliveries. It does not review code yet.

## Run it

You need Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
printf 'GITHUB_WEBHOOK_SECRET=%s\n' "$(openssl rand -hex 32)" > .env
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
- [ ] Save reviews in PostgreSQL and run them in a background worker
- [ ] Read the pull request diff
- [ ] Find bugs with a LangGraph agent
- [ ] Run tests in a sandbox
- [ ] Comment on the pull request
- [ ] Measure how many known bugs it finds
