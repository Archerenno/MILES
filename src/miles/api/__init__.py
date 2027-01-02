"""The MILES HTTP API.

Conventions for every route in MILES:

- Build the app only with :func:`create_app`. No module creates an app or
  settings at import time.
- A feature exposes an ``APIRouter`` and registers it in
  :mod:`miles.api.router`, nowhere else. Paths in the feature's router don't
  repeat ``/api``.
- Routes that use the database take :data:`miles.api.deps.SessionDep`. Sessions
  don't commit by themselves.
- A route that writes commits once, at the end, so a failed request changes
  nothing. It always answers with a JSON body, never ``204``: a create with 201
  and the new object, a delete with ``{"deleted": <id>}``.
- Request models refuse unknown fields, trim names before checking their
  length and take a date as ``YYYY-MM-DD`` only.
- Tasks and checklists routes take :data:`miles.api.deps.TasksDep`, which
  holds the tasks lock for the request and catches up first.
- Routes that touch the database are plain ``def``, not ``async def``, so they
  don't block the event loop.
- Within ``miles``, this package imports only ``miles`` (for ``__version__``),
  :mod:`miles.config`, :mod:`miles.db` and the service packages allowed in
  ``tests/test_api_imports.py``.
- The built UI is served by :mod:`miles.api.ui` for every ``GET`` outside
  ``/api``. No feature adds a route outside ``/api``; a path there belongs to
  the frontend's router.
- A request must name ``127.0.0.1`` or ``localhost`` (any port) as its
  ``Host``; any other host gets 400 with the MILES error body before routing.
- A route that needs a setting takes :data:`miles.api.deps.SettingsDep`. No
  route returns the ``Settings`` object or a secret in it.
- A request that fails validation gets the MILES error body from
  :mod:`miles.api.errors`: ``{detail, code, errors}``, with no value the client
  sent. A validator that needs its own wording raises ``PydanticCustomError``
  with a fixed text; a plain ``ValueError`` reaches the client as a fixed
  fallback.
- A ``POST`` with nothing to send still takes an empty JSON object, so another
  site's plain form post is refused before the route does anything.
- FastAPI's ``/docs`` and ``/redoc`` pages are off. ``/openapi.json`` stays.

The database is migrated and opened when the app starts, not when it is built.
In tests, use ``TestClient`` as a context manager, or the app never starts, and
give it ``base_url="http://127.0.0.1"``, or the Host check refuses every request.
"""

from miles.api.app import create_app

__all__ = ["create_app"]
