# Development

Install the pinned dependencies and run the repository checks:

```sh
uv sync
uv run ruff check .
uv run pytest
uv run pytest --cov=custom_components/ai_usage --cov-report=term-missing
scripts/validate-homeassistant-version.sh
```

Run the integration standards validator from the shared skill repository when
checking release metadata, Marketplace badges, workflows and documentation.
The Marketplace catalog check requires network access.

For local Home Assistant testing, read [the shared environment reference](local-home-assistant.md)
and use `dev/deploy-to-ha.sh`. The deployment helper restarts the shared Docker
container, so coordinate with others using that instance.

To generate a synthetic webhook payload without sending it:

```sh
python3 scripts/manual_collector.py
```

To send a synthetic payload to a test instance:

```sh
python3 scripts/manual_collector.py \
  --url "http://YOUR_HOME_ASSISTANT:8123/api/webhook/<WEBHOOK_ID>" \
  --provider codex \
  --short-used 80 \
  --long-used 45
```

The webhook ID is secret. Keep real IDs out of repository files and logs.
Update the payload and entity contract documents when changing their behavior.

Stable integration versions use `YYYY.M.patch`. Development releases add the
commit identity as `-dev-<short-sha>`. Prepare a stable version with the shared
skill's `update_integration_version.py` and update the changelog and compatibility
matrix in the same change.
