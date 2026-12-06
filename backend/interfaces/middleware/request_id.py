"""Request-id middleware (rule 13).

Honours an inbound ``X-Request-Id`` header or mints a UUID, stores it on
``request.state``, binds it to the logging contextvar for the duration of the
request, and echoes it on the response. The same id lands in the error
envelope (interfaces/errors.py) and, from B3 on, in Kafka headers.
"""

import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from backend.core.logging import reset_request_id, set_request_id


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach/propagate X-Request-Id for every request."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        token = set_request_id(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-Id"] = request_id
            return response
        finally:
            reset_request_id(token)
