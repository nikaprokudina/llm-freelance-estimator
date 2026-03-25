"""Метрики Celery worker (отдельный HTTP scrape на WORKER_METRICS_PORT)."""
import os
import threading

from prometheus_client import Counter, Histogram, start_http_server

TASK_DURATION = Histogram(
    "presale_celery_task_duration_seconds",
    "Длительность задачи run_analysis",
    buckets=(0.5, 1, 2, 5, 15, 30, 60, 120, 300, 600),
)

CELERY_TASKS_TOTAL = Counter(
    "presale_celery_tasks_total",
    "Задачи Celery",
    ["status"],
)

SESSION_TOKENS_HISTOGRAM = Histogram(
    "presale_session_input_tokens_estimated",
    "Оценка input-токенов на сессию (длина текста / 4)",
    buckets=(100, 500, 1000, 2000, 4000, 8000, 16000, 32000, 64000),
)

SESSION_COST_USD = Histogram(
    "presale_session_cost_usd_estimated",
    "Оценочная стоимость сессии USD (токены × COST_PER_1K_TOKENS_USD)",
    buckets=(0.001, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0),
)

_server_started = False
_lock = threading.Lock()


def record_session_tokens_estimate(estimated_tokens: int) -> None:
    if estimated_tokens <= 0:
        return
    SESSION_TOKENS_HISTOGRAM.observe(estimated_tokens)
    from api.settings import get_settings

    cost = (estimated_tokens / 1000.0) * get_settings().cost_per_1k_tokens_usd
    SESSION_COST_USD.observe(cost)


def start_worker_metrics_server() -> None:
    global _server_started
    if os.getenv("METRICS_ENABLED", "1") == "0":
        return
    with _lock:
        if _server_started:
            return
        port = int(os.getenv("WORKER_METRICS_PORT", "9091"))
        start_http_server(port)
        _server_started = True
