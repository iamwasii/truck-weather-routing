"""Test settings: independent of the developer's own .env, and never online."""

import os

os.environ.update(
    DJANGO_DEBUG="true",
    MAPS_PROVIDER="tomtom",
    TOMTOM_API_KEY="server-key",
    TOMTOM_MAP_KEY="browser-key",
)

from config.settings import *  # noqa: F403
