"""Errors whose messages are written for the person using the app."""


class TripError(Exception):
    """The request can't be planned as entered. `field` names the input to fix."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


class UpstreamError(Exception):
    """A routing, places or weather service failed or refused the request."""

    def __init__(self, message: str, body: str = "", *, over_limit: bool = False):
        super().__init__(message)
        self.over_limit = over_limit
        self.body = body  # The service's own answer, never shown to the user
