# Shared local Home Assistant test instance

<!-- local-home-assistant-reference-version: 2026.10.27.1 -->

Reference version: `2026.10.27.1`. This file uses the shared environment
reference while omitting local credentials and instance URLs from the repository.

The development instance runs in the `hass-dev-homeassistant` Docker container
using the `homeassistant/home-assistant:dev` image. Its configuration is mounted
at `/config` in the container. Obtain access details from the local environment
maintainer.

Use `dev/start-ha.sh` and `dev/stop-ha.sh` to control the shared container.
Use `dev/deploy-to-ha.sh` to stage this integration into its mounted
`custom_components/` directory and restart the container.

The shared instance is maintained outside this repository. Check its current
configuration and available test accounts before running integration tests.
