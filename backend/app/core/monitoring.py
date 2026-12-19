"""Error monitoring hook.

Unhandled exceptions are always logged as structured events (with the request id). If
SENTRY_DSN is set and the optional `sentry-sdk` package is installed, they are also sent to
Sentry. Request bodies, cookies and headers are never attached (send_default_pii=False).
"""

from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger("lifeos.monitoring")
_sentry: Any = None


def init_monitoring() -> None:
    global _sentry
    dsn = get_settings().sentry_dsn
    if not dsn:
        return
    try:
        import sentry_sdk
    except ImportError:
        log.warning("sentry_dsn_set_but_sdk_missing")
        return
    sentry_sdk.init(dsn=dsn, environment=get_settings().environment, send_default_pii=False, traces_sample_rate=0.0)
    _sentry = sentry_sdk
    log.info("error_monitoring_enabled", provider="sentry")


def report_exception(exc: BaseException, **context: Any) -> None:
    log.error("unhandled_exception", error_type=type(exc).__name__, **context)
    if _sentry is not None:
        _sentry.capture_exception(exc)
