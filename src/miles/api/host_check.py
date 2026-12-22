"""The Host check: refuse requests that don't name this computer."""

from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from miles.api.errors import error_response

# The only names a request may use to reach MILES. Anything else is refused, so a
# website can't point its own name at 127.0.0.1 and read or post to the API.
ALLOWED_HOSTS = ("127.0.0.1", "localhost")

HOST_NOT_ALLOWED = "host_not_allowed"
HOST_DETAIL = "MILES only answers at 127.0.0.1 or localhost."


class HostCheckMiddleware:
    """Answer 400 with the MILES error body unless ``Host`` is allowed.

    Starlette's own check decides, so MILES parses no header itself. Its plain-text
    refusal is dropped, because it can't be configured.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        allowed = False

        async def allow(scope: Scope, receive: Receive, send: Send) -> None:
            nonlocal allowed
            allowed = True

        async def drop(message: Message) -> None:
            pass

        check = TrustedHostMiddleware(
            allow, allowed_hosts=ALLOWED_HOSTS, www_redirect=False
        )
        await check(scope, receive, drop)
        if allowed:
            await self.app(scope, receive, send)
        else:
            refusal = error_response(400, HOST_NOT_ALLOWED, HOST_DETAIL)
            await refusal(scope, receive, send)
