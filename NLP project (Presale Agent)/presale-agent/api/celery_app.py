from dotenv import load_dotenv

load_dotenv()

from celery import Celery
from celery.signals import worker_process_init

from api.settings import get_settings

settings = get_settings()
REDIS_URL = settings.redis_url

celery_app = Celery(
    "presale",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["api.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Europe/Moscow",
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


@worker_process_init.connect
def _init_worker_process(**_kwargs):
    """Sentry + HTTP /metrics для Prometheus на воркере."""
    if settings.sentry_dsn:
        import sentry_sdk
        from sentry_sdk.integrations.celery import CeleryIntegration

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.sentry_environment,
            integrations=[CeleryIntegration(monitor_beat_tasks=False)],
            traces_sample_rate=0.1,
        )
    from api.celery_metrics import start_worker_metrics_server

    start_worker_metrics_server()
