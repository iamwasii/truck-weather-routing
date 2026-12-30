"""Shared HTTP client for upstream services."""

import logging
from typing import Any

import httpx

from ..errors import UpstreamError

logger = logging.getLogger(__name__)

RETRY_STATUSES = {502, 503, 504}

_client = httpx.Client(
    timeout=httpx.Timeout(20, connect=5),
    headers={"User-Agent": "weather-aware-routing/1.0"},
)


def request_json(service: str, method: str, url: str, **kwargs: Any) -> Any:
    """Call a service, retrying once if it is briefly unavailable.

    `service` is the name shown to the user, such as "weather service".
    """
    for attempt in range(2):
        last_attempt = attempt == 1
        try:
            response = _client.request(method, url, **kwargs)
        except httpx.TransportError as error:
            logger.warning("%s unreachable: %s", service, type(error).__name__)
            if last_attempt:
                raise UpstreamError(
                    f"The {service} can't be reached. Try again shortly."
                ) from error
            continue
        if response.is_success:
            return response.json()
        if response.status_code not in RETRY_STATUSES or last_attempt:
            break

    # The body explains the refusal. It never contains our key; the URL does.
    logger.error("%s returned %s: %s", service, response.status_code, response.text[:500])
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        raise UpstreamError(
            f"The {service} is at its request limit. Try again in a minute.", over_limit=True
        )
    raise UpstreamError(f"The {service} couldn't answer this request.", response.text)
