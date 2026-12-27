"""Keeps the traceback of a failed start out of the server's log.

When the app's lifespan fails, Starlette sends the whole traceback to the server,
and uvicorn logs it. The lifespan records its error on ``app.state.startup_error``,
so ``miles.cli`` can say what is wrong, and the traceback is dropped here.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class QuietStartupMiddleware:
    """Drop the traceback of a startup failure that ``startup_error`` holds."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "lifespan":
            await self.app(scope, receive, send)
            return

        async def quiet_send(message: Message) -> None:
            if (
                message["type"] == "lifespan.startup.failed"
                and scope["app"].state.startup_error is not None
            ):
                message = {"type": message["type"]}
            await send(message)

        await self.app(scope, receive, quiet_send)
