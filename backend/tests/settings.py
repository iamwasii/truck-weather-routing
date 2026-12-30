"""Test settings: independent of the developer's own .env, and never online."""

import os

os.environ.update(
    DJANGO_DEBUG="true",
    MAPS_PROVIDER="google",
    GOOGLE_MAPS_SERVER_KEY="server-key",
    GOOGLE_MAPS_BROWSER_KEY="browser-key",
)

from config.settings import *  # noqa: F403
