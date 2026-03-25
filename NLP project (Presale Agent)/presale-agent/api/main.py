from dotenv import load_dotenv

load_dotenv()

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.routes import router
from api.database import init_db
from api.metrics import setup_prometheus
from api.settings import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.sentry_dsn:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.sentry_environment,
            integrations=[
                StarletteIntegration(transaction_style="endpoint"),
                FastApiIntegration(transaction_style="endpoint"),
            ],
            traces_sample_rate=0.1,
        )
    try:
        await init_db()
        print("API стартует, БД инициализирована...")
    except Exception as e:
        print(f"БД недоступна, продолжаем без неё: {e}")
    yield
    print("API останавливается...")


app = FastAPI(
    title="Presale Agent API",
    description="Backend для Telegram-бота анализа ТЗ",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="/api/v1")

setup_prometheus(app)


@app.get("/health")
async def health():
    return {"status": "ok"}
