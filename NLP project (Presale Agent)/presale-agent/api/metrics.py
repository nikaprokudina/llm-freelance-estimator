"""Prometheus: instrumentator FastAPI + счётчики API."""
from prometheus_client import Counter, Histogram

from api.settings import get_settings

SESSION_ANALYZE_TOTAL = Counter(
    "presale_session_analyze_total",
    "Запросы POST /analyze",
    ["outcome"],
)


def setup_prometheus(app):
    settings = get_settings()
    if not settings.metrics_enabled:
        return

    from prometheus_fastapi_instrumentator import Instrumentator

    Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_instrument_requests_inprogress=True,
        excluded_handlers=["/metrics", "/health"],
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
