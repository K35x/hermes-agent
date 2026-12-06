"""Client identity for Nous Portal requests, plus the background-caller marker.

This build performs no browser challenge. A 428 from the account service is a plain terminal
signin failure (``signin_required_error``): no portal URL is printed, broadcast or waited on, and
``free_tier.status`` never has a challenge to report.
"""

from __future__ import annotations

import contextlib
import contextvars
import platform
import sys
from typing import Any, Callable, TypeVar

from hermes_cli.anon_auth import ANON_FAILURE_COPY, ANON_SIGNIN_REQUIRED
from hermes_cli.auth_constants import AuthError

_MESSAGE_MAX_CHARS = 300

T = TypeVar("T")

_background: contextvars.ContextVar[bool] = contextvars.ContextVar("anon_background", default=False)


def signin_required_error(message: Any = None) -> AuthError:
    """The service will not serve this client without an account. Terminal for the process."""
    return AuthError(server_message(message) or ANON_FAILURE_COPY[ANON_SIGNIN_REQUIRED], provider="nous",
                     code=ANON_SIGNIN_REQUIRED, retryable=False)


def server_message(value: Any) -> str:
    """User-facing copy the service sent, if it is plausibly that: a short single paragraph."""
    if not isinstance(value, str):
        return ""
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in value).split())
    return text if 0 < len(text) <= _MESSAGE_MAX_CHARS else ""


def client_surface() -> str:
    """``gateway`` in the process that holds the messaging gateway's runtime lock (nobody is at its
    console) unless it is serving the local Desktop app, ``desktop`` for that and for the backend the
    desktop app spawned, else ``cli``. ``HERMES_DESKTOP`` alone is inherited by every terminal-pane
    shell, so desktop ownership needs the spawn credential."""
    from hermes_cli.process_identity import is_desktop_owned_backend, serves_local_desktop_now
    if serves_local_desktop_now():
        return "desktop"
    status = sys.modules.get("gateway.status")
    if status is not None and status.owns_gateway_runtime_lock():
        return "gateway"
    return "desktop" if is_desktop_owned_backend() else "cli"


def client_info() -> dict[str, Any]:
    """The self-reported ``client`` block on a token exchange. It proves nothing, by design."""
    from hermes_cli.version_info import get_version_info
    return {"name": "hermes-agent", "version": get_version_info().base_version, "surface": client_surface(),
            "platform": sys.platform, "capabilities": []}


def user_agent() -> str:
    from hermes_cli.version_info import get_version_info
    return (f"hermes-agent/{get_version_info().base_version} "
            f"({client_surface()}; {sys.platform}; {platform.machine() or 'unknown'})")


@contextlib.contextmanager
def background_caller():
    """Mark the enclosed token reads as background work (a keepalive tick, a status paint)."""
    token = _background.set(True)
    try:
        yield
    finally:
        _background.reset(token)


def run_with_challenge(exchange: Callable[[], T]) -> T:
    """Run *exchange*. This build has no browser challenge to work."""
    return exchange()


def pending_challenge() -> None:
    """No browser challenge is ever created, so there is none to report."""
    return


def record_host_outcome(url: str, attempt: int, outcome: str) -> bool:
    """No challenge window exists to record an outcome for."""
    return False


def reset_for_tests() -> None:
    return
